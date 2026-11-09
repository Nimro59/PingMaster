"""Présences et statistiques d'assiduité."""
import datetime as dt
from typing import Dict, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from comptes import joueurs_rattaches, regard
from database import get_db_connection, rows
from securite import a_le_role, utilisateur_courant

router = APIRouter(dependencies=[Depends(utilisateur_courant)])


class PresenceModel(BaseModel):
    joueur_id: int
    date: dt.date
    statut: Literal["present", "absent"] = "present"


def jour_courant(jour: dt.date) -> bool:
    """Date du jour (UTC, comme l'application), à un jour près pour les décalages d'horloge."""
    return abs((jour - dt.datetime.now(dt.timezone.utc).date()).days) <= 1


@router.post("/presences")
def noter_presence(data: PresenceModel, u: dict = Depends(utilisateur_courant)):
    """Un membre pointe sa présence du jour, pour lui et ses enfants rattachés ;
    l'encadrement pointe et corrige pour tout le club, à toute date."""
    encadrant = a_le_role(u, "entraineur")
    date = data.date.isoformat()
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        if not encadrant:
            if data.joueur_id not in joueurs_rattaches(cursor, u["id"]):
                raise HTTPException(status_code=403, detail="Tu ne peux pointer que pour toi ou tes enfants rattachés.")
            if data.statut != "present" or not jour_courant(data.date):
                raise HTTPException(
                    status_code=403, detail="Tu ne peux pointer que ta présence du jour : l'encadrement corrige le reste."
                )
        cursor.execute("SELECT id FROM joueurs WHERE id = ? AND club_id = ?", (data.joueur_id, u["club_id"]))
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="Licencié introuvable.")
        # Un seul pointage par joueur et par jour : on met à jour s'il existe déjà
        cursor.execute("SELECT id, statut FROM presences WHERE joueur_id = ? AND date = ?", (data.joueur_id, date))
        existe = cursor.fetchone()
        if existe and not encadrant and existe[1] != data.statut:
            raise HTTPException(status_code=409, detail="Ce pointage a déjà été corrigé par l'encadrement.")
        if existe:
            cursor.execute("UPDATE presences SET statut = ? WHERE id = ?", (data.statut, existe[0]))
        else:
            cursor.execute(
                "INSERT INTO presences (club_id, joueur_id, date, statut) VALUES (?, ?, ?, ?)",
                (u["club_id"], data.joueur_id, date, data.statut),
            )
        conn.commit()
    finally:
        conn.close()
    return {"status": "noté"}


def assiduites(cursor, club_id: int, joueur_id: Optional[int] = None) -> Dict[int, dict]:
    """{joueur_id: {total, present, pourcentage}} des joueurs pointés au moins une fois."""
    filtre, params = (" AND j.id = ?", (club_id, joueur_id)) if joueur_id is not None else ("", (club_id,))
    cursor.execute(f"""
        SELECT j.id, COUNT(p.id), SUM(CASE WHEN p.statut = 'present' THEN 1 ELSE 0 END)
        FROM presences p JOIN joueurs j ON p.joueur_id = j.id
        WHERE j.club_id = ?{filtre}
        GROUP BY j.id
    """, params)
    res = {}
    for jid, total, present in cursor.fetchall():
        present = int(present or 0)
        res[jid] = {"total": total, "present": present, "pourcentage": round(present / total * 100) if total else 0}
    return res


@router.get("/stats/assiduite")
def get_assiduite(u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        vue = regard(cursor, u)
        stats = assiduites(cursor, u["club_id"])
        cursor.execute("SELECT id, nom, prenom, categorie, actif FROM joueurs WHERE club_id = ?", (u["club_id"],))
        joueurs = [j for j in rows(cursor) if j["id"] in stats and vue.voit_fiche(j) and vue.voit_assiduite(j)]
    finally:
        conn.close()
    joueurs.sort(key=lambda j: (-stats[j["id"]]["present"], j["id"]))
    return [{"joueur_id": j["id"], "nom": f"{j['prenom']} {j['nom']}", **stats[j["id"]]} for j in joueurs]
