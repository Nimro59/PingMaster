"""Messagerie interne du club."""
from typing import Annotated, List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel, Field, StringConstraints

import push
from database import get_db_connection, rows
from securite import utilisateur_courant

router = APIRouter(dependencies=[Depends(utilisateur_courant)])

CompteId = Annotated[int, Field(ge=1, le=2**31 - 1)]


class MessageModel(BaseModel):
    contenu: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    mentions: List[CompteId] = Field(default_factory=list, max_length=10)


def _mentions(texte: Optional[str]) -> List[int]:
    return [int(x) for x in texte.split(",") if x.isdigit()] if texte else []


@router.post("/chat")
def envoyer_message(msg: MessageModel, taches: BackgroundTasks, u: dict = Depends(utilisateur_courant)):
    """Auteur et club viennent du compte connecté (champs « auteur » / « club_id » envoyés ignorés).
    Mentions : identifiants de comptes (pas le texte « @Prénom », ambigu) ; seuls les comptes actifs du club,
    sans l'auteur ni doublon, sont gardés. Notifications sans le texte du message."""
    demandes = list(dict.fromkeys(msg.mentions))
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        mentions: List[int] = []
        if demandes:
            cursor.execute(
                "SELECT id FROM utilisateurs WHERE club_id = ? AND actif = 1 AND id <> ? "
                f"AND id IN ({', '.join('?' * len(demandes))})",
                (u["club_id"], u["id"], *demandes),
            )
            gardes = {r[0] for r in cursor.fetchall()}
            mentions = [m for m in demandes if m in gardes]
        cursor.execute(
            "INSERT INTO messages (club_id, auteur, auteur_id, contenu, mentions) VALUES (?, ?, ?, ?, ?)",
            (u["club_id"], f"{u['prenom']} {u['nom']}", u["id"], msg.contenu,
             ",".join(map(str, mentions)) or None),
        )
        conn.commit()
    finally:
        conn.close()
    push.discussion(taches, u["club_id"], u["id"], push.nom_court(u["prenom"], u["nom"]), mentions)
    return {"status": "envoyé"}


@router.get("/chat")
def lire_chat(u: dict = Depends(utilisateur_courant)):
    """Les 50 derniers messages du club, du plus ancien au plus récent."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM (
                SELECT id, club_id, auteur, auteur_id, contenu, date, mentions FROM messages
                WHERE club_id = ? ORDER BY id DESC LIMIT 50
            ) derniers ORDER BY id ASC
        """, (u["club_id"],))
        msgs = rows(cursor)
    finally:
        conn.close()
    for m in msgs:
        m["mentions"] = _mentions(m["mentions"])
    return msgs


@router.get("/chat/membres")
def lire_membres(u: dict = Depends(utilisateur_courant)):
    """Comptes actifs du club, pour proposer les mentions : prénom et nom seulement."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, prenom, nom FROM utilisateurs WHERE club_id = ? AND actif = 1 "
            "ORDER BY LOWER(prenom), LOWER(nom), id",
            (u["club_id"],),
        )
        return rows(cursor)
    finally:
        conn.close()
