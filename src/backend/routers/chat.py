"""Messagerie interne du club."""
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, StringConstraints

from database import get_db_connection, rows
from securite import utilisateur_courant

router = APIRouter(dependencies=[Depends(utilisateur_courant)])


class MessageModel(BaseModel):
    contenu: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


@router.post("/chat")
def envoyer_message(msg: MessageModel, u: dict = Depends(utilisateur_courant)):
    """Auteur et club viennent du compte connecté (champs « auteur » / « club_id » envoyés ignorés)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO messages (club_id, auteur, auteur_id, contenu) VALUES (?, ?, ?, ?)",
        (u["club_id"], f"{u['prenom']} {u['nom']}", u["id"], msg.contenu),
    )
    conn.commit()
    conn.close()
    return {"status": "envoyé"}


@router.get("/chat")
def lire_chat(u: dict = Depends(utilisateur_courant)):
    """Les 50 derniers messages du club, du plus ancien au plus récent."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT * FROM (
            SELECT id, club_id, auteur, auteur_id, contenu, date FROM messages
            WHERE club_id = ? ORDER BY id DESC LIMIT 50
        ) derniers ORDER BY id ASC
    """, (u["club_id"],))
    msgs = rows(cursor)
    conn.close()
    return msgs
