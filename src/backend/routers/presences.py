"""Présences et statistiques d'assiduité."""
import datetime as dt
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from comptes import joueurs_rattaches
from database import get_db_connection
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


@router.get("/stats/assiduite")
def get_assiduite(u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT j.id, j.nom, j.prenom,
               COUNT(p.id) AS total_seances,
               SUM(CASE WHEN p.statut = 'present' THEN 1 ELSE 0 END) AS presences_reelles
        FROM presences p
        JOIN joueurs j ON p.joueur_id = j.id
        WHERE j.club_id = ?
        GROUP BY j.id, j.nom, j.prenom
        ORDER BY presences_reelles DESC
    """, (u["club_id"],))
    stats = cursor.fetchall()
    conn.close()
    resultat = []
    for joueur_id, nom, prenom, total, present in stats:
        present = int(present or 0)
        resultat.append({
            "joueur_id": joueur_id,
            "nom": f"{prenom} {nom}",
            "total": total,
            "present": present,
            "pourcentage": round(present / total * 100) if total else 0,
        })
    return resultat
