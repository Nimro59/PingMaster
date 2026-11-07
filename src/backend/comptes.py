"""Lecture des comptes : club, rattachements aux licenciés, profil « Moi »."""
from typing import Dict, List, Optional

from database import one, rows

_CHAMPS = "id, nom, numero_affiliation, ville, salle_nom, salle_adresse"


def horodatage(valeur) -> Optional[str]:
    return None if valeur is None else str(valeur)


def club_public(cursor, club_id: int) -> dict:
    cursor.execute(f"SELECT {_CHAMPS} FROM club WHERE id = ?", (club_id,))
    return one(cursor) or {"id": club_id, "nom": "", "numero_affiliation": None, "ville": None,
                           "salle_nom": None, "salle_adresse": None}


def liens(cursor, utilisateur_ids: List[int]) -> Dict[int, List[dict]]:
    """Rattachements (Lien[]) de chaque compte demandé."""
    resultat: Dict[int, List[dict]] = {u: [] for u in utilisateur_ids}
    if not utilisateur_ids:
        return resultat
    marques = ", ".join("?" * len(utilisateur_ids))
    cursor.execute(f"""
        SELECT uj.id, uj.utilisateur_id, uj.joueur_id, j.nom, j.prenom, uj.lien, uj.statut
        FROM utilisateur_joueurs uj JOIN joueurs j ON j.id = uj.joueur_id
        WHERE uj.utilisateur_id IN ({marques}) ORDER BY uj.id
    """, tuple(utilisateur_ids))
    for r in rows(cursor):
        resultat[r.pop("utilisateur_id")].append(r)
    return resultat


def profil(cursor, u: dict) -> dict:
    """Réponse « Moi » d'un compte (sans aucune donnée secrète)."""
    return {
        "id": u["id"],
        "email": u["email"],
        "prenom": u["prenom"],
        "nom": u["nom"],
        "role": u["role"],
        "doit_changer_mdp": bool(u["doit_changer_mdp"]),
        "club": club_public(cursor, u["club_id"]),
        "joueurs": liens(cursor, [u["id"]])[u["id"]],
        "equipes": [],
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
