"""Sondages rapides (fin du lot 7) : date d'un repas, choix d'un créneau... Créés par l'encadrement ; votes nominatifs
(prénoms visibles des membres) ou anonymes (totaux seulement, pour tous, auteur compris), au choix du créateur
(décision de Gabriel du 12/11/2026)."""
from collections import defaultdict
from typing import Annotated, Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field, StringConstraints

import entrainements as ent
import push
from database import get_db_connection, insert, one, rows
from securite import a_le_role, exiger, utilisateur_courant

router = APIRouter(dependencies=[Depends(utilisateur_courant)])

CLOTURE = r"^\d{4}-\d{2}-\d{2}T([01]\d|2[0-3]):[0-5]\d$"
Choix = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
INTROUVABLE = "Sondage introuvable."


class SondageModel(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    options: List[Choix] = Field(min_length=2, max_length=10)
    multiple: bool = False
    anonyme: bool = False
    cloture: Optional[str] = Field(default=None, pattern=CLOTURE)
    prevenir: bool = False


class VoteModel(BaseModel):
    """Liste vide : vote retiré."""
    options: List[int] = Field(max_length=10)


def maintenant() -> str:
    return ent.maintenant().strftime("%Y-%m-%dT%H:%M")


def ouvert(s: dict) -> bool:
    return s["clos_le"] is None and (not s["cloture"] or maintenant() < s["cloture"])


def a_repondre(cursor, u: dict) -> int:
    """Sondages ouverts du club où le compte n'a pas encore voté (accueil)."""
    cursor.execute("""SELECT s.id, s.cloture, s.clos_le FROM sondages s WHERE s.club_id = ? AND s.clos_le IS NULL
        AND NOT EXISTS (SELECT 1 FROM sondage_votes v WHERE v.sondage_id = s.id AND v.utilisateur_id = ?)""",
                   (u["club_id"], u["id"]))
    return sum(1 for s in rows(cursor) if ouvert(s))


def _vues(cursor, u: dict, sondages: List[dict]) -> List[dict]:
    ids = [s["id"] for s in sondages]
    options: Dict[int, List[dict]] = defaultdict(list)
    votes: Dict[int, List[dict]] = defaultdict(list)
    auteurs: Dict[int, str] = {}
    if ids:
        marques = ", ".join("?" * len(ids))
        cursor.execute(f"SELECT id, sondage_id, libelle FROM sondage_options WHERE sondage_id IN ({marques}) "
                       "ORDER BY sondage_id, ordre", tuple(ids))
        for o in rows(cursor):
            options[o["sondage_id"]].append(o)
        cursor.execute(f"""SELECT v.sondage_id, v.option_id, v.utilisateur_id, ut.prenom, ut.nom FROM sondage_votes v
            JOIN utilisateurs ut ON ut.id = v.utilisateur_id WHERE v.sondage_id IN ({marques})
            ORDER BY LOWER(ut.prenom), LOWER(ut.nom), ut.id""", tuple(ids))
        for v in rows(cursor):
            votes[v["sondage_id"]].append(v)
        comptes = sorted({s["auteur_id"] for s in sondages if s["auteur_id"]})
        if comptes:
            cursor.execute(f"SELECT id, prenom, nom FROM utilisateurs WHERE id IN ({', '.join('?' * len(comptes))})",
                           tuple(comptes))
            auteurs = {r["id"]: push.nom_court(r["prenom"], r["nom"]) for r in rows(cursor)}
    res = []
    for s in sondages:
        vs = votes[s["id"]]
        anonyme = bool(s["anonyme"])
        res.append({
            "id": s["id"], "question": s["question"], "multiple": bool(s["multiple"]), "anonyme": anonyme,
            "cloture": s["cloture"], "ouvert": ouvert(s), "cree_le": s["cree_le"],
            "auteur": auteurs.get(s["auteur_id"], "Ancien membre"), "auteur_id": s["auteur_id"],
            "gerer": s["auteur_id"] == u["id"] or a_le_role(u, "bureau"),
            "votants": len({v["utilisateur_id"] for v in vs}),
            "a_vote": any(v["utilisateur_id"] == u["id"] for v in vs),
            "options": [{"id": o["id"], "libelle": o["libelle"],
                         "votes": sum(1 for v in vs if v["option_id"] == o["id"]),
                         "moi": any(v["option_id"] == o["id"] and v["utilisateur_id"] == u["id"] for v in vs),
                         **({} if anonyme else {"noms": [push.nom_court(v["prenom"], v["nom"]) for v in vs
                                                         if v["option_id"] == o["id"]]})}
                        for o in options[s["id"]]],
        })
    return res


def _sondage(cursor, sondage_id: int, club_id: int) -> dict:
    cursor.execute("SELECT * FROM sondages WHERE id = ? AND club_id = ?", (sondage_id, club_id))
    s = one(cursor)
    if s is None:
        raise HTTPException(status_code=404, detail=INTROUVABLE)
    return s


def _gerer(s: dict, u: dict):
    if s["auteur_id"] != u["id"] and not a_le_role(u, "bureau"):
        raise HTTPException(status_code=403, detail="Action réservée : auteur du sondage, bureau ou admin.")


@router.get("/sondages")
def lister_sondages(u: dict = Depends(utilisateur_courant)):
    """Ouverts d'abord, puis clos ; du plus récent au plus ancien."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM sondages WHERE club_id = ? ORDER BY id DESC", (u["club_id"],))
        vues = _vues(cursor, u, rows(cursor))
    finally:
        conn.close()
    return sorted(vues, key=lambda s: not s["ouvert"])


@router.post("/sondages")
def creer_sondage(data: SondageModel, taches: BackgroundTasks, u: dict = Depends(exiger("entraineur"))):
    """« Prévenir » : notification « sondages » à tout le club, sauf l'auteur."""
    if len({o.lower() for o in data.options}) != len(data.options):
        raise HTTPException(status_code=400, detail="Deux choix identiques.")
    if data.cloture and data.cloture <= maintenant():
        raise HTTPException(status_code=400, detail="La clôture est déjà passée.")
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        sid = insert(cursor, "INSERT INTO sondages (club_id, auteur_id, question, multiple, anonyme, cloture, cree_le) "
                             "VALUES (?, ?, ?, ?, ?, ?, ?)",
                     (u["club_id"], u["id"], data.question, int(data.multiple), int(data.anonyme), data.cloture,
                      push.horodatage()))
        cursor.executemany("INSERT INTO sondage_options (sondage_id, libelle, ordre) VALUES (?, ?, ?)",
                           [(sid, o, i) for i, o in enumerate(data.options)])
        conn.commit()
        vue = _vues(cursor, u, [_sondage(cursor, sid, u["club_id"])])[0]
    finally:
        conn.close()
    if data.prevenir:
        push.notifier(taches, u["club_id"], "sondages", f"Sondage : {data.question}", "Donne ton avis dans l'app.",
                      "/sondages", sauf=(u["id"],), tag=f"sondage-{sid}")
    return vue


@router.put("/sondages/{sondage_id}/vote")
def voter(sondage_id: int, data: VoteModel, u: dict = Depends(utilisateur_courant)):
    """Remplace le vote du compte ; un seul choix sauf sondage à choix multiples."""
    choix = list(dict.fromkeys(data.options))
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        s = _sondage(cursor, sondage_id, u["club_id"])
        if not ouvert(s):
            raise HTTPException(status_code=409, detail="Sondage clos : le vote est fermé.")
        cursor.execute("SELECT id FROM sondage_options WHERE sondage_id = ?", (sondage_id,))
        valides = {r[0] for r in cursor.fetchall()}
        if not set(choix) <= valides:
            raise HTTPException(status_code=400, detail="Choix inconnu pour ce sondage.")
        if len(choix) > 1 and not s["multiple"]:
            raise HTTPException(status_code=400, detail="Un seul choix pour ce sondage.")
        cursor.execute("DELETE FROM sondage_votes WHERE sondage_id = ? AND utilisateur_id = ?", (sondage_id, u["id"]))
        t = push.horodatage()
        cursor.executemany("INSERT INTO sondage_votes (sondage_id, option_id, utilisateur_id, vote_le) VALUES (?, ?, ?, ?)",
                           [(sondage_id, o, u["id"], t) for o in choix])
        conn.commit()
        return _vues(cursor, u, [s])[0]
    finally:
        conn.close()


@router.post("/sondages/{sondage_id}/cloture")
def clore(sondage_id: int, u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        s = _sondage(cursor, sondage_id, u["club_id"])
        _gerer(s, u)
        if not ouvert(s):
            raise HTTPException(status_code=409, detail="Sondage déjà clos.")
        cursor.execute("UPDATE sondages SET clos_le = ? WHERE id = ?", (push.horodatage(), sondage_id))
        conn.commit()
        return _vues(cursor, u, [_sondage(cursor, sondage_id, u["club_id"])])[0]
    finally:
        conn.close()


@router.delete("/sondages/{sondage_id}")
def supprimer_sondage(sondage_id: int, u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        _gerer(_sondage(cursor, sondage_id, u["club_id"]), u)
        for table in ("sondage_votes", "sondage_options"):
            cursor.execute(f"DELETE FROM {table} WHERE sondage_id = ?", (sondage_id,))
        cursor.execute("DELETE FROM sondages WHERE id = ?", (sondage_id,))
        conn.commit()
    finally:
        conn.close()
    return {"status": "supprimé"}
