"""Sauvegarde du club : ses données dans un fichier JSON téléchargé par un admin, et leur remise en place dans une base
neuve (l'offre gratuite de Neon ne remonte que 6 heures en arrière).

    python sauvegarde.py pingmaster-2026-12-21.json

Base visée : DATABASE_URL, SQLite sans elle ; elle ne doit contenir ni compte ni licencié. Les mots de passe ne sont pas
dans le fichier : les téléphones déjà connectés le restent, l'admin reçoit un mot de passe temporaire (affiché une fois)
et en crée pour ceux qui se reconnectent.
"""
import json
import sys
from datetime import datetime, timedelta
from typing import Dict, List, NamedTuple, Optional

import push
from database import IS_PG, MIGRATIONS, colonnes, get_db_connection, initialiser_db
from securite import admin_email, fin_mdp_temporaire, hacher, mdp_temporaire

FORMAT = 1
TELECHARGEMENTS = push.Compteur(5, timedelta(hours=1))  # par compte

# Parents avant enfants : c'est aussi l'ordre de la remise en place
TABLES = ("club", "utilisateurs", "joueurs", "utilisateur_joueurs", "preferences_notif", "imports",
          "groupes", "joueur_groupes", "creneaux", "fermetures", "seances", "presences",
          "equipes", "equipe_joueurs", "rencontres", "disponibilites", "compositions", "covoiturages", "passagers",
          "officiels", "regles", "matchs", "tournois", "participants_tournoi", "matchs_tournoi",
          "posts", "evenements", "reponses_evenement", "entraide_taches", "entraide_inscrits", "canaux", "canal_etats", "messages",
          "reactions", "documents", "photos", "droit_image", "dossiers", "reprise_campagnes", "reprises", "tenues",
          "sondages", "sondage_options", "sondage_votes", "signalements")
# Jetons d'envoi, journal, données de la FFTT (24 h au plus), états d'un jour ou d'un envoi, visiteurs à l'essai (30 jours) : rien
# à remettre en place ; blocages et groupes des membres : ils ne regardent que ceux qui s'y écrivent
ABSENTES = ("appareils", "tickets_push", "journal_securite", "fftt_cache", "points_historique", "reglages", "rappels",
            "lives", "salle_etats", "schema_version", "blocages", "salon_membres", "venues", "essais")
# Secrets des comptes et du club ; motif d'une absence (« malade », « blessure »), qui ne sort jamais de l'application
OMISES = {"club": {"code_invitation_hash"},
          "utilisateurs": {"mdp_hash", "mdp_temp_expire", "doit_changer_mdp"},
          "presences": {"motif", "motif_texte"}}
# Un vote anonyme ne sort pas avec son auteur, ni ce qui s'écrit en privé ou dans un groupe
_PRIVES = " WHERE canal_id IS NULL OR canal_id NOT IN (SELECT id FROM canaux WHERE membre1_id IS NOT NULL OR code LIKE 'salon:%')"
_DU_CLUB = f"(SELECT id FROM messages{_PRIVES})"
FILTRES = {"sondage_votes": " WHERE sondage_id IN (SELECT id FROM sondages WHERE anonyme = 0)",
           "canaux": " WHERE membre1_id IS NULL AND code NOT LIKE 'salon:%'", "canal_etats": _PRIVES, "messages": _PRIVES,
           "reactions": f" WHERE message_id IN {_DU_CLUB}", "photos": f" WHERE cible <> 'message' OR cible_id IN {_DU_CLUB}"}
SANS_MDP = "!"  # empreinte qu'aucun mot de passe ne donne
NEUVE = "La base contient déjà des comptes ou des licenciés : la remise en place demande une base neuve."


class Restauration(NamedTuple):
    lignes: Dict[str, int]
    email: Optional[str]
    mdp: Optional[str]


def _valeur(table: str, colonne: str, v):
    if isinstance(v, datetime):
        return v.isoformat(sep=" ", timespec="seconds")
    # Booléen sous PostgreSQL, 0 ou 1 sous SQLite : le même fichier va aux deux
    return bool(v) if (table, colonne) == ("matchs_tournoi", "termine") and v is not None else v


def _lire(cursor, table: str) -> dict:
    noms = sorted(colonnes(cursor, table) - OMISES.get(table, set()))
    cursor.execute(f"SELECT {', '.join(noms)} FROM {table}{FILTRES.get(table, '')}")
    return {"colonnes": noms, "lignes": [[_valeur(table, c, v) for c, v in zip(noms, r)] for r in cursor.fetchall()]}


def exporter(club_id: int) -> dict:
    """Contenu du fichier. Un vote anonyme n'y est qu'un total : pas même l'admin ne sait qui a choisi quoi. Aucun message
    privé, ni d'un groupe."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        # Toutes les tables au même instant : une fiche créée pendant la lecture n'y serait qu'à moitié
        cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ" if IS_PG else "BEGIN")
        cursor.execute("SELECT COUNT(*) FROM club WHERE id <> ?", (club_id,))
        if cursor.fetchone()[0]:
            raise ValueError("La sauvegarde ne sait lire que la base d'un seul club.")
        tables = {t: _lire(cursor, t) for t in TABLES}
        cursor.execute("SELECT v.option_id, COUNT(*) FROM sondage_votes v JOIN sondages s ON s.id = v.sondage_id "
                       "WHERE s.anonyme = 1 GROUP BY v.option_id ORDER BY v.option_id")
        anonymes = [[r[0], r[1]] for r in cursor.fetchall()]
    finally:
        conn.close()
    le = push.maintenant()
    return {"application": "PingMaster", "format": FORMAT, "schema": MIGRATIONS[-1][0], "le": push.horodatage(le),
            "source": f"Équipes et calendrier du championnat : FFTT {le.year}",
            "votes_anonymes": {"colonnes": ["option_id", "voix"], "lignes": anonymes}, "tables": tables}


def _inserer(cursor, table: str, t: dict, ajout: Dict[str, object]):
    connues = colonnes(cursor, table)
    garde = [(i, c) for i, c in enumerate(t["colonnes"]) if c in connues]
    noms = [c for _, c in garde] + list(ajout)
    cursor.executemany(f"INSERT INTO {table} ({', '.join(noms)}) VALUES ({', '.join('?' * len(noms))})",
                       [tuple(ligne[i] for i, _ in garde) + tuple(ajout.values()) for ligne in t["lignes"]])
    if IS_PG and "id" in connues:
        cursor.execute("SELECT pg_get_serial_sequence(?, 'id')", (table,))
        suite = cursor.fetchone()[0]
        if suite:
            cursor.execute(f"SELECT setval(?, (SELECT COALESCE(MAX(id), 0) FROM {table}) + 1, false)", (suite,))


def _ouvrir_admin(cursor):
    """Mot de passe temporaire pour un admin (celui d'ADMIN_EMAIL d'abord) : sans lui, personne n'entre. Sans aucun admin,
    le compte d'ADMIN_EMAIL, qui le devient à sa connexion."""
    cursor.execute("SELECT id, email FROM utilisateurs WHERE actif = 1 AND (role = 'admin' OR email = ?) ORDER BY "
                   "CASE WHEN role = 'admin' THEN 0 ELSE 1 END, CASE WHEN email = ? THEN 0 ELSE 1 END, id",
                   (admin_email(), admin_email()))
    r = cursor.fetchone()
    if not r:
        return None, None
    mdp = mdp_temporaire()
    cursor.execute("UPDATE utilisateurs SET mdp_hash = ?, doit_changer_mdp = 1, mdp_temp_expire = ? WHERE id = ?",
                   (hacher(mdp), fin_mdp_temporaire(), r[0]))
    return r[1], mdp


def restaurer(contenu: dict) -> Restauration:
    """Remet chaque ligne avec son identifiant, tout ou rien. ValueError si le fichier ou la base ne conviennent pas."""
    if not isinstance(contenu, dict) or contenu.get("format") != FORMAT or not isinstance(contenu.get("tables"), dict):
        raise ValueError("Ce fichier n'est pas une sauvegarde de PingMaster.")
    if contenu.get("schema", 0) > MIGRATIONS[-1][0]:
        raise ValueError("Cette sauvegarde vient d'une version plus récente : mets d'abord le code à jour.")
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        for table in ("utilisateurs", "joueurs"):
            cursor.execute(f"SELECT COUNT(*) FROM {table}")
            if cursor.fetchone()[0]:
                raise ValueError(NEUVE)
        # Posés par les migrations dans toute base neuve : ceux du fichier, s'il en a, les remplacent
        for table in ("canaux", "regles", "entraide_taches", "club"):
            if table in contenu["tables"]:
                cursor.execute(f"DELETE FROM {table}")
        lignes: Dict[str, int] = {}
        for table in TABLES:
            t = contenu["tables"].get(table)
            if t and t["lignes"]:
                _inserer(cursor, table, t, {"mdp_hash": SANS_MDP} if table == "utilisateurs" else {})
                lignes[table] = len(t["lignes"])
        email, mdp = _ouvrir_admin(cursor)
        conn.commit()
        return Restauration(lignes, email, mdp)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def main(arguments: List[str]) -> str:
    if len(arguments) != 1:
        raise ValueError("indique le fichier : python sauvegarde.py <fichier.json>")
    with open(arguments[0], encoding="utf-8") as f:
        contenu = json.load(f)
    initialiser_db()
    r = restaurer(contenu)
    acces = f"\nCompte {r.email} : mot de passe temporaire {r.mdp} (72 h)." if r.mdp else "\nAucun compte admin dans le fichier."
    return "\n".join(f"{n:6} {table}" for table, n in r.lignes.items()) + acces


if __name__ == "__main__":
    try:
        print(main(sys.argv[1:]))
    except (OSError, ValueError, KeyError) as e:
        sys.exit(f"Remise en place impossible : {e}")
