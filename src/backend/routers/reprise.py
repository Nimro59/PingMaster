"""Saison suivante (lot 17) : le bureau demande à chacun s'il reprend, en loisir ou en compétition, et s'il veut jouer en
équipe. Une intention, pas une inscription : la licence et les papiers se suivent dans dossiers.py. Ni paiement, ni montant.

L'adulte répond pour lui, un parent rattaché pour son enfant mineur (même règle que le droit à l'image) ; le bureau note une
réponse donnée de vive voix. Réponses vues du bureau et de l'intéressé, effacées une fois la saison finie."""
import datetime as dt
from collections import Counter
from typing import Annotated, List, Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, StringConstraints

import entrainements as ent
import push
import smartping
from championnat import _marquer
from database import get_db_connection, one, rows
from fftt import est_mineur, saison_de
from routers.dossiers import INTROUVABLE, peut_repondre
from securite import exiger, utilisateur_courant

router = APIRouter()

CHAMPS = ("choix", "licence", "equipe", "mot")
PRETE = "Le bureau n'a pas encore ouvert les réponses pour la saison prochaine."
PAS_LUI = "Pour un mineur, c'est un parent rattaché qui répond ; un adulte répond pour lui-même."


class ReponseModel(BaseModel):
    """equipe (en compétition) : toujours, à chaque journée ; parfois, pour dépanner ; non."""
    choix: Literal["oui", "hesite", "non"]
    licence: Optional[Literal["competition", "loisir"]] = None
    equipe: Optional[Literal["toujours", "parfois", "non"]] = None
    mot: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]] = None


class CampagneModel(BaseModel):
    fin: dt.date
    mot: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]] = None
    prevenir: bool = False


def visee(jour: dt.date) -> str:
    """De janvier à juin, la saison qui suit ; de juillet à décembre, celle qui vient de commencer."""
    a = saison_de(jour) + (jour.month < 7)
    return f"{a}-{a + 1}"


def campagne(cursor, club_id: int) -> Optional[dict]:
    """Celle que le bureau n'a pas close ; ouverte : les membres peuvent encore répondre."""
    cursor.execute("SELECT saison, mot, fin, ouverte_le FROM reprise_campagnes WHERE club_id = ? AND close_le IS NULL "
                   "ORDER BY saison DESC LIMIT 1", (club_id,))
    c = one(cursor)
    return c and {**c, "ouverte": c["fin"] >= ent.aujourdhui().isoformat()}


def _reponse(r: dict) -> Optional[dict]:
    return {k: r[k] for k in (*CHAMPS, "le")} if r["choix"] else None


def mes_joueurs(cursor, u: dict, saison: str) -> List[dict]:
    cursor.execute("""SELECT uj.joueur_id, uj.lien, j.prenom, j.nom, j.categorie, j.type_licence,
            r.choix, r.licence, r.equipe, r.mot, r.le
        FROM utilisateur_joueurs uj JOIN joueurs j ON j.id = uj.joueur_id
        LEFT JOIN reprises r ON r.joueur_id = j.id AND r.saison = ?
        WHERE uj.utilisateur_id = ? AND uj.statut = 'valide' AND j.actif = 1 AND COALESCE(j.type_licence, '') <> 'non_licencie'
        ORDER BY uj.id""", (saison, u["id"]))
    return [{"joueur_id": r["joueur_id"], "prenom": r["prenom"], "nom": r["nom"], "type_licence": r["type_licence"],
             "repondre": peut_repondre(r["lien"], r["categorie"]), "reponse": _reponse(r)} for r in rows(cursor)]


def a_repondre(cursor, u: dict) -> int:
    c = campagne(cursor, u["club_id"])
    return sum(1 for j in mes_joueurs(cursor, u, c["saison"]) if j["repondre"] and not j["reponse"]) if c and c["ouverte"] else 0


@router.get("/reprise")
def lire(u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        c = campagne(cursor, u["club_id"])
        return {"campagne": c, "joueurs": mes_joueurs(cursor, u, c["saison"]) if c else []}
    finally:
        conn.close()


def _ecrire(cursor, u: dict, joueur_id: int, saison: str, data: ReponseModel):
    """Qui arrête n'a plus ni licence, ni équipe ; en loisir, pas d'équipe."""
    reste = data.choix != "non"
    licence = data.licence if reste else None
    equipe = data.equipe if licence == "competition" else None
    cursor.execute("INSERT INTO reprises (joueur_id, saison, choix, licence, equipe, mot, par, le) "
                   "VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (joueur_id, saison) DO UPDATE SET choix = excluded.choix, "
                   "licence = excluded.licence, equipe = excluded.equipe, mot = excluded.mot, par = excluded.par, "
                   "le = excluded.le",
                   (joueur_id, saison, data.choix, licence, equipe, data.mot or None, u["id"], push.horodatage()))


@router.put("/reprise/{joueur_id}")
def repondre(joueur_id: int, data: ReponseModel, u: dict = Depends(utilisateur_courant)):
    """Jusqu'à la date donnée par le bureau ; la réponse se change autant de fois qu'on veut."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        c = campagne(cursor, u["club_id"])
        j = next((x for x in mes_joueurs(cursor, u, c["saison"]) if x["joueur_id"] == joueur_id), None) if c else None
        if c is None:
            raise HTTPException(status_code=409, detail=PRETE)
        if j is None:
            raise HTTPException(status_code=404, detail=INTROUVABLE)
        if not j["repondre"]:
            raise HTTPException(status_code=403, detail=PAS_LUI)
        if not c["ouverte"]:
            raise HTTPException(status_code=409, detail="La date est passée : préviens le bureau directement.")
        _ecrire(cursor, u, joueur_id, c["saison"], data)
        conn.commit()
        return next(x for x in mes_joueurs(cursor, u, c["saison"]) if x["joueur_id"] == joueur_id)
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Bureau
# ---------------------------------------------------------------------------
def _lignes(cursor, club_id: int, saison: str) -> List[dict]:
    """Licenciés du club, et ceux qui ont répondu puis quitté la liste (licence pas renouvelée)."""
    cursor.execute("""SELECT j.id AS joueur_id, j.licence AS numero, j.prenom, j.nom, j.categorie, j.type_licence,
            r.choix, r.licence, r.equipe, r.mot, r.le,
            (SELECT COUNT(*) FROM utilisateur_joueurs uj WHERE uj.joueur_id = j.id AND uj.statut = 'valide') AS comptes
        FROM joueurs j LEFT JOIN reprises r ON r.joueur_id = j.id AND r.saison = ?
        WHERE j.club_id = ? AND (j.actif = 1 OR r.choix IS NOT NULL) AND COALESCE(j.type_licence, '') <> 'non_licencie'
        ORDER BY LOWER(j.nom), LOWER(j.prenom), j.id""", (saison, club_id))
    return rows(cursor)


def _bilan(cursor, club_id: int) -> dict:
    c = campagne(cursor, club_id)
    saison = c["saison"] if c else visee(ent.aujourdhui())
    if c is None:
        return {"campagne": None, "saison": saison, "resume": None, "joueurs": [], "maj": None}
    lignes = _lignes(cursor, club_id, saison)
    points = [{"id": j["joueur_id"], "licence": j["numero"]} for j in lignes]
    maj = smartping.avec_points(cursor, club_id, points)
    par = {p["id"]: p["points"] for p in points}
    choix = Counter(j["choix"] or "sans" for j in lignes)
    # Qui hésite n'est compté ni en loisir, ni en compétition
    oui = [j for j in lignes if j["choix"] == "oui"]
    return {"campagne": c, "saison": saison, "maj": maj,
            "resume": {**{k: choix[k] for k in ("oui", "hesite", "non", "sans")},
                       **{k: sum(1 for j in oui if j["licence"] == k) for k in ("competition", "loisir")},
                       **{k: sum(1 for j in oui if j["equipe"] == k) for k in ("toujours", "parfois")}},
            "joueurs": [{**{k: j[k] for k in ("joueur_id", "prenom", "nom", "categorie", "type_licence", "comptes")},
                         "mineur": est_mineur(j["categorie"]), "points": par[j["joueur_id"]], "reponse": _reponse(j)}
                        for j in lignes]}


@router.get("/admin/reprise")
def bilan(u: dict = Depends(exiger("bureau"))):
    conn = get_db_connection()
    try:
        return _bilan(conn.cursor(), u["club_id"])
    finally:
        conn.close()


def _sans_reponse(cursor, club_id: int, saison: str) -> List[int]:
    """Comptes qui peuvent répondre pour un licencié qui ne l'a pas fait."""
    cursor.execute("""SELECT uj.utilisateur_id, uj.lien, j.categorie FROM utilisateur_joueurs uj
        JOIN joueurs j ON j.id = uj.joueur_id
        WHERE j.club_id = ? AND j.actif = 1 AND uj.statut = 'valide' AND COALESCE(j.type_licence, '') <> 'non_licencie'
        AND NOT EXISTS (SELECT 1 FROM reprises r WHERE r.joueur_id = j.id AND r.saison = ?)""", (club_id, saison))
    return sorted({r["utilisateur_id"] for r in rows(cursor) if peut_repondre(r["lien"], r["categorie"])})


def _demander(taches: BackgroundTasks, u: dict, comptes: List[int], saison: str, fin: str):
    if comptes:
        push.notifier(taches, u["club_id"], "annonces", f"Saison {saison} : tu reprends ?",
                      f"Réponds en un geste avant le {dt.date.fromisoformat(fin):%d/%m}, pour toi ou ton enfant.", "/reprise",
                      comptes=comptes, tag="reprise")


@router.post("/admin/reprise")
def ouvrir(data: CampagneModel, taches: BackgroundTasks, u: dict = Depends(exiger("bureau"))):
    """Ouvre les réponses pour la saison visée, ou change la date et le mot de celles qui sont ouvertes."""
    jour = ent.aujourdhui()
    if not jour <= data.fin <= jour + dt.timedelta(days=200):
        raise HTTPException(status_code=400, detail="Choisis une date à venir, dans les six mois.")
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        c = campagne(cursor, u["club_id"])
        saison = c["saison"] if c else visee(jour)
        cursor.execute("INSERT INTO reprise_campagnes (club_id, saison, mot, fin, ouverte_le) VALUES (?, ?, ?, ?, ?) "
                       "ON CONFLICT (club_id, saison) DO UPDATE SET mot = excluded.mot, fin = excluded.fin, close_le = NULL",
                       (u["club_id"], saison, data.mot or None, data.fin.isoformat(), push.horodatage()))
        conn.commit()
        if data.prevenir:
            _demander(taches, u, _sans_reponse(cursor, u["club_id"], saison), saison, data.fin.isoformat())
        return _bilan(cursor, u["club_id"])
    finally:
        conn.close()


@router.post("/admin/reprise/cloture")
def clore(u: dict = Depends(exiger("bureau"))):
    """Plus rien ne s'affiche chez les membres. Les réponses restent, et reviennent si le bureau rouvre la même saison."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("UPDATE reprise_campagnes SET close_le = ? WHERE club_id = ? AND close_le IS NULL",
                       (push.horodatage(), u["club_id"]))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=409, detail="Aucune réponse n'est demandée en ce moment.")
        conn.commit()
        return _bilan(cursor, u["club_id"])
    finally:
        conn.close()


@router.put("/admin/reprise/{joueur_id}")
def noter(joueur_id: int, data: ReponseModel, u: dict = Depends(exiger("bureau"))):
    """Réponse donnée de vive voix, même après la date."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        c = campagne(cursor, u["club_id"])
        if c is None:
            raise HTTPException(status_code=409, detail="Ouvre d'abord les réponses pour la saison prochaine.")
        if joueur_id not in {j["joueur_id"] for j in _lignes(cursor, u["club_id"], c["saison"])}:
            raise HTTPException(status_code=404, detail=INTROUVABLE)
        _ecrire(cursor, u, joueur_id, c["saison"], data)
        conn.commit()
        return _bilan(cursor, u["club_id"])
    finally:
        conn.close()


@router.post("/admin/reprise/relance")
def relancer(taches: BackgroundTasks, u: dict = Depends(exiger("bureau"))):
    """Ceux qui n'ont pas répondu, une fois par jour et par compte au plus."""
    jour = ent.aujourdhui().isoformat()
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        c = campagne(cursor, u["club_id"])
        if c is None or not c["ouverte"]:
            raise HTTPException(status_code=409, detail="Les réponses ne sont pas ouvertes : donne d'abord une nouvelle date.")
        comptes = [x for x in _sans_reponse(cursor, u["club_id"], c["saison"]) if _marquer(cursor, f"reprise:{x}:{jour}")]
        sans_compte = sum(1 for j in _lignes(cursor, u["club_id"], c["saison"]) if not j["choix"] and not j["comptes"])
        conn.commit()
        _demander(taches, u, comptes, c["saison"], c["fin"])
        return {"relances": len(comptes), "sans_compte": sans_compte}
    finally:
        conn.close()
