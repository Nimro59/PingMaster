"""Lecture des comptes : club, rattachements aux licenciés, profil « Moi », ce qu'un compte voit des fiches."""
from typing import Dict, FrozenSet, List, NamedTuple, Optional

import entrainements as ent
from database import one, rows
from fftt import est_mineur, phase_de
from securite import a_le_role

_CHAMPS = "id, nom, numero_affiliation, ville, salle_nom, salle_adresse"


def horodatage(valeur) -> Optional[str]:
    return None if valeur is None else str(valeur)


def club_public(cursor, club_id: int) -> dict:
    cursor.execute(f"SELECT {_CHAMPS} FROM club WHERE id = ?", (club_id,))
    return one(cursor) or {"id": club_id, "nom": "", "numero_affiliation": None, "ville": None,
                           "salle_nom": None, "salle_adresse": None}


def liens(cursor, utilisateur_ids: List[int]) -> Dict[int, List[dict]]:
    """Rattachements (Lien[]) de chaque compte demandé ; main et style du licencié une fois le rattachement validé."""
    resultat: Dict[int, List[dict]] = {u: [] for u in utilisateur_ids}
    if not utilisateur_ids:
        return resultat
    marques = ", ".join("?" * len(utilisateur_ids))
    cursor.execute(f"""
        SELECT uj.id, uj.utilisateur_id, uj.joueur_id, j.nom, j.prenom, uj.lien, uj.statut,
               CASE WHEN uj.statut = 'valide' THEN j.main END AS main, CASE WHEN uj.statut = 'valide' THEN j.style END AS style
        FROM utilisateur_joueurs uj JOIN joueurs j ON j.id = uj.joueur_id
        WHERE uj.utilisateur_id IN ({marques}) ORDER BY uj.id
    """, tuple(utilisateur_ids))
    for r in rows(cursor):
        resultat[r.pop("utilisateur_id")].append(r)
    return resultat


def equipes_du_compte(cursor, u: dict) -> List[dict]:
    """Équipes de la phase en cours dont le compte est capitaine ou où joue l'un de ses licenciés rattachés."""
    jour = ent.aujourdhui()
    cursor.execute("""
        SELECT DISTINCT e.id, e.nom, e.numero, e.championnat, e.capitaine_id FROM equipes e
        LEFT JOIN equipe_joueurs ej ON ej.equipe_id = e.id
        LEFT JOIN utilisateur_joueurs uj ON uj.joueur_id = ej.joueur_id AND uj.utilisateur_id = ? AND uj.statut = 'valide'
        WHERE e.club_id = ? AND e.saison = ? AND e.phase = ? AND (e.capitaine_id = ? OR uj.id IS NOT NULL)
        ORDER BY e.championnat DESC, e.numero
    """, (u["id"], u["club_id"], ent.saison(jour), phase_de(jour).numero, u["id"]))
    return [{"id": e["id"], "nom": e["nom"], "numero": e["numero"], "capitaine": e["capitaine_id"] == u["id"]}
            for e in rows(cursor)]


def sans_main(cursor, u: dict) -> int:
    """Joueurs de compétition du compte (lui, ses enfants) qui n'ont pas dit leur main : elle sert à former les doubles."""
    cursor.execute("""SELECT COUNT(DISTINCT j.id) FROM utilisateur_joueurs uj JOIN joueurs j ON j.id = uj.joueur_id
        WHERE uj.utilisateur_id = ? AND uj.statut = 'valide' AND j.actif = 1 AND j.main IS NULL
          AND COALESCE(j.type_licence, '') NOT IN ('loisir', 'non_licencie')""", (u["id"],))
    return cursor.fetchone()[0]


def profil(cursor, u: dict) -> dict:
    """Réponse « Moi » d'un compte (sans aucune donnée secrète)."""
    return {
        "id": u["id"],
        "email": u["email"],
        "prenom": u["prenom"],
        "nom": u["nom"],
        "role": u["role"],
        "telephone": u.get("telephone"),
        "annuaire": bool(u.get("annuaire")),
        "prive": bool(u.get("prive")),
        "lecture": bool(u.get("lecture")),
        "doit_changer_mdp": bool(u["doit_changer_mdp"]),
        "club": club_public(cursor, u["club_id"]),
        "joueurs": liens(cursor, [u["id"]])[u["id"]],
        "equipes": equipes_du_compte(cursor, u),
    }


def compte(cursor, utilisateur_id: int) -> Optional[dict]:
    cursor.execute("SELECT * FROM utilisateurs WHERE id = ?", (utilisateur_id,))
    return one(cursor)


def admins_actifs(cursor, club_id: int, sauf: Optional[int] = None) -> int:
    """Nombre d'administrateurs actifs du club (en excluant éventuellement un compte)."""
    cursor.execute(
        "SELECT COUNT(*) FROM utilisateurs WHERE club_id = ? AND role = 'admin' AND actif = 1 AND id <> ?",
        (club_id, sauf if sauf is not None else -1),
    )
    return cursor.fetchone()[0]


def joueurs_rattaches(cursor, utilisateur_id: int) -> set:
    """Licenciés pour lesquels le compte agit (rattachements validés : soi, ses enfants)."""
    cursor.execute(
        "SELECT joueur_id FROM utilisateur_joueurs WHERE utilisateur_id = ? AND statut = 'valide'",
        (utilisateur_id,),
    )
    return {r[0] for r in cursor.fetchall()}


class Regard(NamedTuple):
    """Ce qu'un compte voit des fiches des joueurs (RGPD, mineurs) : la règle de toutes les routes.

    - n° et type de licence : bureau et admin, soi et ses enfants rattachés ;
    - assiduité d'un mineur ou d'une catégorie inconnue : encadrement, soi et ses enfants ;
    - détail des présences (motifs, mois par mois) : encadrement, soi et ses enfants ;
    - fiche d'un joueur inactif : bureau et admin, soi et ses enfants.
    Un champ caché est retiré de la réponse (clé absente), jamais mis à vide.
    """
    bureau: bool
    encadrant: bool
    proches: FrozenSet[int]

    def voit_fiche(self, j: dict) -> bool:
        return bool(j["actif"]) or self.bureau or j["id"] in self.proches

    def voit_assiduite(self, j: dict) -> bool:
        return self.encadrant or j["id"] in self.proches or not est_mineur(j.get("categorie"))

    def filtrer(self, j: dict) -> dict:
        caches = set()
        if not (self.bureau or j["id"] in self.proches):
            caches |= {"licence", "type_licence"}
        if not self.voit_assiduite(j):
            caches.add("assiduite")
        if not (self.encadrant or j["id"] in self.proches):
            caches.add("presences")
        return {k: v for k, v in j.items() if k not in caches}


def regard(cursor, u: dict) -> Regard:
    return Regard(a_le_role(u, "bureau"), a_le_role(u, "entraineur"), frozenset(joueurs_rattaches(cursor, u["id"])))
