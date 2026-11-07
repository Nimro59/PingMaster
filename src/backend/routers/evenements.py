"""Événements du club (calendrier)."""
import re

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from database import get_db_connection, rows
from securite import exiger, utilisateur_courant

router = APIRouter(dependencies=[Depends(utilisateur_courant)])


class EventModel(BaseModel):
    titre: str = Field(min_length=1)
    date: str
    heure: str = ""
    type: str = "entrainement"
    lieu: str = "Salle du Club"
    description: str = ""


def date_iso(valeur: str) -> str:
    """Normalise une date « JJ-MM-AAAA » (ou JJ/MM/AAAA) en « AAAA-MM-JJ » pour un tri correct."""
    m = re.match(r"^\s*(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})\s*$", valeur)
    return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}" if m else valeur.strip()


@router.post("/evenements")
def ajouter_evenement(evt: EventModel, u: dict = Depends(exiger("entraineur"))):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO evenements (club_id, titre, date, heure, type, lieu, description) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (u["club_id"], evt.titre, date_iso(evt.date), evt.heure, evt.type, evt.lieu, evt.description),
    )
    conn.commit()
    conn.close()
    return {"message": "Évènement ajouté !"}


@router.get("/evenements")
def lire_evenements(u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM evenements WHERE club_id = ? ORDER BY date ASC, heure ASC", (u["club_id"],))
    events = rows(cursor)
    conn.close()
    return events
