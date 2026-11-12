"""Scores en direct (scoreboard), enregistrés en base : un redémarrage du serveur ne coupe plus les directs.
Un direct peut être lié à une rencontre du championnat ; celui d'un match de tournoi a pour clé « tournoi-<id> »."""
import json
from datetime import timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

import push
from database import get_db_connection, one, rows, verrou_club
from securite import a_le_role, utilisateur_courant

router = APIRouter(dependencies=[Depends(utilisateur_courant)])

MAX_LIVES = 20
OUBLI = timedelta(hours=6)  # direct abandonné sans « Arrêter » : retiré après 6 h sans mise à jour


class LiveUpdateModel(BaseModel):
    match_id: str = Field(min_length=1, max_length=64)
    joueur1: str = Field(max_length=80)
    joueur2: str = Field(max_length=80)
    score1: int = Field(ge=0)
    score2: int = Field(ge=0)
    set1: int = Field(ge=0)
    set2: int = Field(ge=0)
    service: int = Field(ge=1, le=2)
    rencontre_id: Optional[int] = Field(default=None, ge=1, le=2**31 - 1)


def _verifier_auteur(live: Optional[dict], u: dict):
    """Seul le compte qui tient le direct, ou l'encadrement, le modifie ou l'arrête."""
    if live and live["compte_id"] != u["id"] and not a_le_role(u, "entraineur"):
        raise HTTPException(status_code=403, detail="Ce direct est tenu par un autre membre.")


def _live(cursor, club_id: int, cle: str) -> Optional[dict]:
    cursor.execute("SELECT * FROM lives WHERE club_id = ? AND cle = ?", (club_id, cle))
    return one(cursor)


@router.get("/lives")
def get_lives(u: dict = Depends(utilisateur_courant)):
    """« wtt » reste vide : les versions précédentes de l'application lisent encore cette clé."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM lives WHERE club_id = ? AND maj_le < ?",
                       (u["club_id"], push.horodatage(push.maintenant() - OUBLI)))
        conn.commit()
        cursor.execute("SELECT donnees, rencontre_id FROM lives WHERE club_id = ? ORDER BY ordre", (u["club_id"],))
        lives = rows(cursor)
    finally:
        conn.close()
    club = []
    for x in lives:
        d = json.loads(x["donnees"])
        if x["rencontre_id"]:
            d["rencontre_id"] = x["rencontre_id"]
        club.append(d)
    return {"club": club, "wtt": []}


@router.post("/lives/update")
def update_live(data: LiveUpdateModel, u: dict = Depends(utilisateur_courant)):
    donnees = json.dumps(data.model_dump(exclude={"rencontre_id"}), ensure_ascii=False)
    t = push.horodatage()
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        verrou_club(cursor, u["club_id"])
        if data.rencontre_id is not None:
            cursor.execute("SELECT 1 FROM rencontres WHERE id = ? AND club_id = ?", (data.rencontre_id, u["club_id"]))
            if cursor.fetchone() is None:
                raise HTTPException(status_code=404, detail="Rencontre introuvable.")
        live = _live(cursor, u["club_id"], data.match_id)
        _verifier_auteur(live, u)
        if live:
            cursor.execute("UPDATE lives SET donnees = ?, rencontre_id = COALESCE(?, rencontre_id), maj_le = ? "
                           "WHERE club_id = ? AND cle = ?", (donnees, data.rencontre_id, t, u["club_id"], data.match_id))
        else:
            cursor.execute("SELECT cle FROM lives WHERE club_id = ? ORDER BY ordre", (u["club_id"],))
            cles = [r[0] for r in cursor.fetchall()]
            for vieux in cles[:max(0, len(cles) - MAX_LIVES + 1)]:  # les directs démarrés le plus tôt
                cursor.execute("DELETE FROM lives WHERE club_id = ? AND cle = ?", (u["club_id"], vieux))
            cursor.execute("SELECT COALESCE(MAX(ordre), 0) + 1 FROM lives WHERE club_id = ?", (u["club_id"],))
            ordre = cursor.fetchone()[0]
            cursor.execute("INSERT INTO lives (club_id, cle, compte_id, donnees, rencontre_id, ordre, maj_le) "
                           "VALUES (?, ?, ?, ?, ?, ?, ?)",
                           (u["club_id"], data.match_id, u["id"], donnees, data.rencontre_id, ordre, t))
        conn.commit()
    finally:
        conn.close()
    return {"status": "ok"}


@router.delete("/lives/{match_id}")
def stop_live(match_id: str, u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        _verifier_auteur(_live(cursor, u["club_id"], match_id), u)
        cursor.execute("DELETE FROM lives WHERE club_id = ? AND cle = ?", (u["club_id"], match_id))
        conn.commit()
    finally:
        conn.close()
    return {"status": "stopped"}
