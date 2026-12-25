"""Tâches quotidiennes du lot 7 : rappel la veille des événements où l'on vient, anonymisation des joueurs inactifs ;
messages privés (lot 14), discussions des matchs (lot 15) et groupes (lot 16) effacés après un an ; ménage du lot 17.

Anonymisation (RGPD, décision de Gabriel du 09/11/2026) : une fiche sans licence depuis 3 saisons est anonymisée, jamais
supprimée (présences, compositions et résultats de tournoi y font référence). La saison de la désactivation compte :
un joueur absent de l'import de septembre 2026 est anonymisé le 1er juillet 2029.
"""
from datetime import date, timedelta
from typing import List, Optional

import canaux
import entrainements as ent
import push
from championnat import _marquer
from database import get_db_connection, rows
from fftt import saison_de

SAISONS = 3
GARDE_MESSAGES = timedelta(days=365)
GARDE_ESSAIS = timedelta(days=30)
ANONYME = ("Ancien", "Licencié")
# Ce qui ne sert qu'à la personne : effacé ; présences, compositions, tournois et passagers restent, anonymes
EFFACES = ("points_historique", "utilisateur_joueurs", "joueur_groupes", "officiels", "droit_image", "dossiers",
           "disponibilites", "venues", "reprises", "entraide_inscrits")


def rappels_agenda(jour: Optional[date] = None) -> int:
    """La veille d'un événement « réponse demandée », rappel (catégorie « agenda ») à ceux qui viennent. `jour` : le soir
    concerné, hier si la tâche a du retard."""
    jour = jour or ent.aujourdhui()
    demain = (jour + timedelta(days=1)).isoformat()
    envoyes = 0
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM evenements WHERE date = ? AND reponse = 1 AND COALESCE(statut, 'prevu') <> 'annule' "
                       "ORDER BY id", (demain,))
        for e in rows(cursor):
            cursor.execute("SELECT utilisateur_id FROM reponses_evenement WHERE evenement_id = ? AND statut = 'oui'", (e["id"],))
            comptes = [r[0] for r in cursor.fetchall()]
            if not comptes or ent.passe(demain, e["heure"]) or not _marquer(cursor, f"evt-veille:{e['id']}"):
                continue
            conn.commit()
            q = push.quand(date.fromisoformat(demain), e["heure"], e["lieu"])
            push.diffuser(e["club_id"] or 1, "agenda", f"{ent.dit(date.fromisoformat(demain))} : {e['titre']}",
                          q[0].upper() + q[1:], f"/?tab=agenda&evt={e['id']}", comptes, (), f"evt-{e['id']}")
            envoyes += 1
        conn.commit()
    finally:
        conn.close()
    return envoyes


def purger_messages(jour: Optional[date] = None) -> int:
    """Efface les messages de plus d'un an des conversations privées, des groupes et des discussions de match ; les canaux
    gardent les leurs."""
    limite = f"{(jour or ent.aujourdhui()) - GARDE_MESSAGES} 00:00:00"
    conn = get_db_connection()
    try:
        n = canaux.effacer_messages(conn.cursor(), "date < ? AND canal_id IN (SELECT id FROM canaux WHERE membre1_id IS NOT NULL "
                                                   "OR code LIKE ? OR code LIKE ? OR code LIKE ?)",
                                    (limite, "match:%", "journee:%", "salon:%"))
        conn.commit()
    finally:
        conn.close()
    return n


def menage(jour: Optional[date] = None) -> int:
    """Ce qui ne sert plus : réponses pour une saison passée ; prénom, contact et mot des visiteurs après 30 jours (leur nombre
    sert au bilan de la saison) ; visites et coups de main d'avant la saison dernière."""
    jour = jour or ent.aujourdhui()
    saison, avant = saison_de(jour), f"{saison_de(jour) - 1}-07-01"
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        n = 0
        for requete, valeur in (
                ("DELETE FROM reprises WHERE saison < ?", f"{saison}-{saison + 1}"),
                ("DELETE FROM reprise_campagnes WHERE saison < ?", f"{saison}-{saison + 1}"),
                ("UPDATE essais SET prenom = '', contact = NULL, mot = NULL WHERE prenom <> '' AND date < ?",
                 (jour - GARDE_ESSAIS).isoformat()),
                ("DELETE FROM essais WHERE date < ?", avant),
                ("DELETE FROM entraide_inscrits WHERE tache_id IN (SELECT id FROM entraide_taches WHERE jour < ?)", avant),
                ("DELETE FROM entraide_taches WHERE jour < ?", avant)):
            cursor.execute(requete, (valeur,))
            n += cursor.rowcount
        conn.commit()
    finally:
        conn.close()
    return n


def _jour(valeur) -> Optional[date]:
    try:
        return date.fromisoformat(str(valeur)[:10])
    except ValueError:
        return None


def anonymiser(jour: Optional[date] = None) -> int:
    """Note la date de désactivation des joueurs (import, bureau), l'efface à la réactivation, puis anonymise les fiches
    inactives depuis SAISONS saisons. Renvoie le nombre de fiches anonymisées."""
    jour = jour or ent.aujourdhui()
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("UPDATE joueurs SET inactif_depuis = ? WHERE actif = 0 AND inactif_depuis IS NULL", (jour.isoformat(),))
        cursor.execute("UPDATE joueurs SET inactif_depuis = NULL WHERE actif = 1 AND inactif_depuis IS NOT NULL")
        cursor.execute("SELECT id, inactif_depuis FROM joueurs WHERE actif = 0 AND anonymise_le IS NULL")
        saison = saison_de(jour)
        cibles: List[int] = []
        for jid, depuis in cursor.fetchall():
            d = _jour(depuis)
            if d is None:
                cursor.execute("UPDATE joueurs SET inactif_depuis = ? WHERE id = ?", (jour.isoformat(), jid))
            elif saison_de(d) + SAISONS <= saison:
                cibles.append(jid)
        for i in range(0, len(cibles), 500):
            lot = tuple(cibles[i:i + 500])
            marques = ", ".join("?" * len(lot))
            cursor.execute(f"""UPDATE joueurs SET prenom = ?, nom = ?, licence = NULL, points = NULL, sexe = NULL,
                categorie = NULL, type_licence = NULL, main = NULL, style = NULL, etranger = 0, mute_saison = NULL, mutation_exceptionnelle = 0,
                club_quitte = NULL, maj_le = ?, anonymise_le = ? WHERE id IN ({marques})""",
                           (*ANONYME, jour.isoformat(), jour.isoformat(), *lot))
            for table in EFFACES:
                cursor.execute(f"DELETE FROM {table} WHERE joueur_id IN ({marques})", lot)
            cursor.execute(f"UPDATE presences SET motif_texte = NULL WHERE joueur_id IN ({marques})", lot)
        conn.commit()
    finally:
        conn.close()
    return len(cibles)
