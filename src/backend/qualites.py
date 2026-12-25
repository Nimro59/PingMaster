"""À quel titre un compte est prévenu (lot 16) : joueur ou parent, membre du club, capitaine, entraîneur, bureau, administrateur.

Un compte a souvent plusieurs rôles (le trésorier joue aussi en équipe 3). Il garde ou coupe d'un geste tout ce qui vient de
chacun ; un choix plus précis (une catégorie de notifications, un canal) passe devant. Ces choix sont des préférences comme
les autres (preferences_notif), sous le code « role:bureau »."""
from typing import Dict, Iterable, List, NamedTuple, Set

import entrainements as ent
from database import rows

COUPE = "role:"


class Qualite(NamedTuple):
    code: str
    libelle: str
    detail: str


QUALITES = (
    Qualite("joueur", "Joueur ou parent", "Convocations, disponibilités, séances annulées, tournois, canal de ton équipe"),
    Qualite("membre", "Membre du club", "Annonces importantes, sondages, rappels de l'agenda"),
    Qualite("capitaine", "Capitaine", "Refus, équipe à compléter, calendrier modifié, canal de ton équipe"),
    Qualite("entraineur", "Entraîneur", "Tes séances, visiteurs annoncés, matériel signalé, canaux Entraîneurs et Parents"),
    Qualite("bureau", "Bureau", "Licences et rattachements, équipes, visiteurs annoncés, matériel signalé, canal Bureau"),
    Qualite("admin", "Administrateur", "Alertes de sécurité"),
)
PAR_CODE = {q.code: q for q in QUALITES}
PAR_ROLE = {"entraineur": {"entraineur"}, "bureau": {"bureau"}, "admin": {"bureau", "admin"}}


def du_club(cursor, club_id: int) -> Dict[int, Set[str]]:
    """Qualités de chaque compte actif. Entraîneur : son rôle, ou un membre du bureau qui a la charge d'un créneau de la saison ;
    capitaine : d'une équipe de la saison."""
    cursor.execute("SELECT id, role FROM utilisateurs WHERE club_id = ? AND actif = 1", (club_id,))
    res = {uid: {"joueur", "membre", *PAR_ROLE.get(role, ())} for uid, role in cursor.fetchall()}
    saison = ent.saison(ent.aujourdhui())
    for qualite, requete in (
            ("entraineur", "SELECT DISTINCT entraineur_id FROM creneaux WHERE club_id = ? AND saison = ? AND actif = 1"),
            ("capitaine", "SELECT DISTINCT capitaine_id FROM equipes WHERE club_id = ? AND saison = ?")):
        cursor.execute(requete, (club_id, saison))
        for (uid,) in cursor.fetchall():
            if uid in res and (qualite == "capitaine" or "bureau" in res[uid]):
                res[uid].add(qualite)
    return res


def comptes(cursor, club_id: int, *codes: str) -> List[int]:
    """Comptes actifs qui ont l'une de ces qualités."""
    return sorted(uid for uid, siennes in du_club(cursor, club_id).items() if siennes & set(codes))


def coupees(cursor, uids: Iterable[int]) -> Dict[int, Set[str]]:
    """{compte : qualités dont il a coupé les notifications}."""
    ids = tuple(sorted(set(uids)))
    if not ids:
        return {}
    cursor.execute(f"SELECT utilisateur_id, categorie FROM preferences_notif WHERE active = 0 AND categorie LIKE ? "
                   f"AND utilisateur_id IN ({', '.join('?' * len(ids))})", (f"{COUPE}%", *ids))
    res: Dict[int, Set[str]] = {}
    for r in rows(cursor):
        res.setdefault(r["utilisateur_id"], set()).add(r["categorie"][len(COUPE):])
    return res
