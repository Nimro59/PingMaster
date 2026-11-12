"""Messagerie du club par canaux (lot 7). /chat reste le canal Général des versions précédentes de l'application."""
from typing import Annotated, List, Optional, Tuple

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, Field, StrictBool, StringConstraints

import canaux as can
import push
from database import get_db_connection, insert, one, rows
from securite import a_le_role, utilisateur_courant

router = APIRouter(dependencies=[Depends(utilisateur_courant)])

CompteId = Annotated[int, Field(ge=1, le=2**31 - 1)]
PAGE = 50
EXTRAIT = 120
INTROUVABLE = "Canal introuvable."
CHAMPS = "id, club_id, canal_id, auteur, auteur_id, contenu, date, mentions, epingle_le"


class MessageModel(BaseModel):
    contenu: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    mentions: List[CompteId] = Field(default_factory=list, max_length=10)


class EpingleModel(BaseModel):
    epingle: StrictBool


class SuiviModel(BaseModel):
    suivi: StrictBool


def _mentions(texte: Optional[str]) -> List[int]:
    return [int(x) for x in texte.split(",") if x.isdigit()] if texte else []


def _message(m: dict) -> dict:
    return {"id": m["id"], "canal_id": m["canal_id"], "auteur": m["auteur"], "auteur_id": m["auteur_id"],
            "contenu": m["contenu"], "date": m["date"], "mentions": _mentions(m["mentions"]),
            "epingle": m["epingle_le"] is not None}


def _suivi(cursor, u: dict, c: dict) -> bool:
    cursor.execute("SELECT suivi FROM canal_etats WHERE utilisateur_id = ? AND canal_id = ?", (u["id"], c["id"]))
    r = cursor.fetchone()
    return can.suivi_defaut(c["code"]) if r is None or r[0] is None else bool(r[0])


def _canal(conn, u: dict, canal_id: int) -> dict:
    """Canal ouvert que voit le compte (404 sinon : un canal invisible n'existe pas pour lui)."""
    cursor = conn.cursor()
    vus = can.visibles(cursor, u)
    conn.commit()
    c = next((x for x in vus if x["id"] == canal_id), None)
    if c is None:
        raise HTTPException(status_code=404, detail=INTROUVABLE)
    return c


def _general(conn, u: dict) -> dict:
    vus = can.visibles(conn.cursor(), u)
    conn.commit()
    return next(c for c in vus if c["code"] == "general")


def _du_message(conn, u: dict, message_id: int) -> Tuple[dict, dict]:
    cursor = conn.cursor()
    cursor.execute(f"SELECT {CHAMPS} FROM messages WHERE id = ? AND club_id = ?", (message_id, u["club_id"]))
    m = one(cursor)
    if m is None or m["canal_id"] is None:
        raise HTTPException(status_code=404, detail="Message introuvable.")
    try:
        return m, _canal(conn, u, m["canal_id"])
    except HTTPException:
        raise HTTPException(status_code=404, detail="Message introuvable.") from None


def _lire(cursor, c: dict, avant: Optional[int] = None, n: int = PAGE) -> List[dict]:
    """Les n derniers messages du canal (avant un identifiant), du plus ancien au plus récent."""
    filtre = " AND id < ?" if avant is not None else ""
    cursor.execute(f"SELECT {CHAMPS} FROM messages WHERE canal_id = ?{filtre} ORDER BY id DESC LIMIT ?",
                   (c["id"],) + ((avant,) if avant is not None else ()) + (n,))
    return rows(cursor)[::-1]


def _envoyer(conn, taches: BackgroundTasks, u: dict, c: dict, msg: MessageModel) -> int:
    """Auteur et club viennent du compte connecté. Mentions : identifiants de comptes (pas le texte « @Prénom »,
    ambigu) ; seuls les membres actifs du canal, sans l'auteur ni doublon, sont gardés."""
    cursor = conn.cursor()
    ids = [m["id"] for m in can.membres(cursor, u["club_id"], c)]
    autres = [i for i in ids if i != u["id"]]
    mentions = [m for m in dict.fromkeys(msg.mentions) if m in set(autres)]
    mid = insert(cursor, "INSERT INTO messages (club_id, canal_id, auteur, auteur_id, contenu, mentions) "
                         "VALUES (?, ?, ?, ?, ?, ?)",
                 (u["club_id"], c["id"], f"{u['prenom']} {u['nom']}", u["id"], msg.contenu,
                  ",".join(map(str, mentions)) or None))
    can.marquer_lu(cursor, u["id"], c["id"], mid)
    abonnes = can.abonnes(cursor, c, autres)
    conn.commit()
    push.discussion(taches, u["club_id"], c["id"], c["nom"], u["id"], push.nom_court(u["prenom"], u["nom"]),
                    mentions, abonnes)
    return mid


# ---------------------------------------------------------------------------
# Canaux
# ---------------------------------------------------------------------------
@router.get("/canaux")
def lister_canaux(u: dict = Depends(utilisateur_courant)):
    """Canaux que voit le compte, avec non-lus, dernier message (extrait) et suivi des notifications."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        vus = can.visibles(cursor, u)
        conn.commit()
        ids = [c["id"] for c in vus]
        nl = can.non_lus(cursor, u, ids)
        cursor.execute("SELECT canal_id, suivi FROM canal_etats WHERE utilisateur_id = ? AND suivi IS NOT NULL", (u["id"],))
        choix = {r[0]: bool(r[1]) for r in cursor.fetchall()}
        derniers = {}
        if ids:
            cursor.execute(f"SELECT {CHAMPS} FROM messages WHERE id IN (SELECT MAX(id) FROM messages WHERE canal_id IN "
                           f"({', '.join('?' * len(ids))}) GROUP BY canal_id)", tuple(ids))
            derniers = {m["canal_id"]: m for m in rows(cursor)}
    finally:
        conn.close()
    res = []
    for c in vus:
        d = derniers.get(c["id"])
        res.append({"id": c["id"], "code": c["code"], "type": c["type"], "nom": c["nom"], "non_lus": nl.get(c["id"], 0),
                    "suivi": choix.get(c["id"], can.suivi_defaut(c["code"])), "epingler": c["epingler"],
                    "dernier": {"auteur": d["auteur"], "contenu": d["contenu"][:EXTRAIT], "date": d["date"]} if d else None})
    return res


@router.get("/canaux/{canal_id}/messages")
def lire_canal(canal_id: int, avant: Optional[int] = Query(None, ge=1), u: dict = Depends(utilisateur_courant)):
    """Page de 50 messages (avant un identifiant pour remonter) et messages épinglés. La dernière page marque le canal lu."""
    conn = get_db_connection()
    try:
        c = _canal(conn, u, canal_id)
        cursor = conn.cursor()
        msgs = _lire(cursor, c, avant)
        cursor.execute(f"SELECT {CHAMPS} FROM messages WHERE canal_id = ? AND epingle_le IS NOT NULL "
                       "ORDER BY epingle_le DESC, id DESC LIMIT 10", (c["id"],))
        epingles = rows(cursor)
        if avant is None and msgs:
            can.marquer_lu(cursor, u["id"], c["id"], msgs[-1]["id"])
            conn.commit()
        suivi = _suivi(cursor, u, c)
    finally:
        conn.close()
    return {"canal": {"id": c["id"], "code": c["code"], "type": c["type"], "nom": c["nom"], "suivi": suivi,
                      "epingler": c["epingler"], "moderer": a_le_role(u, "bureau")},
            "messages": [_message(m) for m in msgs], "epingles": [_message(m) for m in epingles],
            "plus": len(msgs) == PAGE}


@router.post("/canaux/{canal_id}/messages")
def ecrire(canal_id: int, msg: MessageModel, taches: BackgroundTasks, u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    try:
        mid = _envoyer(conn, taches, u, _canal(conn, u, canal_id), msg)
    finally:
        conn.close()
    return {"status": "envoyé", "id": mid}


@router.get("/canaux/{canal_id}/membres")
def membres_canal(canal_id: int, u: dict = Depends(utilisateur_courant)):
    """Membres du canal (prénom et nom), pour proposer les mentions."""
    conn = get_db_connection()
    try:
        return can.membres(conn.cursor(), u["club_id"], _canal(conn, u, canal_id))
    finally:
        conn.close()


@router.put("/canaux/{canal_id}/suivi")
def suivre(canal_id: int, data: SuiviModel, u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    try:
        c = _canal(conn, u, canal_id)
        conn.cursor().execute(
            "INSERT INTO canal_etats (utilisateur_id, canal_id, suivi) VALUES (?, ?, ?) "
            "ON CONFLICT (utilisateur_id, canal_id) DO UPDATE SET suivi = excluded.suivi",
            (u["id"], c["id"], int(data.suivi)))
        conn.commit()
    finally:
        conn.close()
    return {"suivi": data.suivi}


@router.post("/messages/{message_id}/epingle")
def epingler(message_id: int, data: EpingleModel, u: dict = Depends(utilisateur_courant)):
    """Encadrement (entraîneur, bureau, admin) dans ses canaux ; le capitaine dans le canal de son équipe."""
    conn = get_db_connection()
    try:
        m, c = _du_message(conn, u, message_id)
        if not c["epingler"]:
            raise HTTPException(status_code=403, detail="Action réservée : encadrement, ou capitaine de l'équipe.")
        conn.cursor().execute("UPDATE messages SET epingle_le = ?, epingle_par = ? WHERE id = ?",
                              (push.horodatage(), u["id"], m["id"]) if data.epingle else (None, None, m["id"]))
        conn.commit()
    finally:
        conn.close()
    return {"epingle": data.epingle}


@router.delete("/messages/{message_id}")
def supprimer_message(message_id: int, u: dict = Depends(utilisateur_courant)):
    """Son auteur, ou le bureau et l'admin (modération). Personne n'est prévenu."""
    conn = get_db_connection()
    try:
        m, _ = _du_message(conn, u, message_id)
        if m["auteur_id"] != u["id"] and not a_le_role(u, "bureau"):
            raise HTTPException(status_code=403, detail="Action réservée : auteur du message, bureau ou admin.")
        conn.cursor().execute("DELETE FROM messages WHERE id = ?", (m["id"],))
        conn.commit()
    finally:
        conn.close()
    return {"status": "supprimé"}


# ---------------------------------------------------------------------------
# Versions précédentes de l'application : la discussion unique est le canal Général
# ---------------------------------------------------------------------------
@router.post("/chat")
def envoyer_message(msg: MessageModel, taches: BackgroundTasks, u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    try:
        _envoyer(conn, taches, u, _general(conn, u), msg)
    finally:
        conn.close()
    return {"status": "envoyé"}


@router.get("/chat")
def lire_chat(u: dict = Depends(utilisateur_courant)):
    """Les 50 derniers messages de Général, du plus ancien au plus récent."""
    conn = get_db_connection()
    try:
        c = _general(conn, u)
        cursor = conn.cursor()
        msgs = _lire(cursor, c)
        if msgs:
            can.marquer_lu(cursor, u["id"], c["id"], msgs[-1]["id"])
        conn.commit()
    finally:
        conn.close()
    return [{**{k: m[k] for k in ("id", "club_id", "auteur", "auteur_id", "contenu", "date")},
             "mentions": _mentions(m["mentions"])} for m in msgs]


@router.get("/chat/membres")
def lire_membres(u: dict = Depends(utilisateur_courant)):
    """Comptes actifs du club, pour proposer les mentions : prénom et nom seulement."""
    conn = get_db_connection()
    try:
        return can.membres(conn.cursor(), u["club_id"], _general(conn, u))
    finally:
        conn.close()
