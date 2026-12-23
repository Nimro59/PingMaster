"""Messagerie du club : canaux (lot 7), messages privés entre adultes (lot 14), discussions des matchs et des journées (lot 15) ;
règles dans canaux.py. /chat reste le canal Général des versions précédentes de l'application."""
from typing import Annotated, List, Optional, Tuple

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Path, Query
from pydantic import BaseModel, Field, StrictBool, StringConstraints

import canaux as can
import push
from database import get_db_connection, insert, one, rows
from securite import a_le_role, utilisateur_courant

router = APIRouter(dependencies=[Depends(utilisateur_courant)])

MAX_ID = 2**31 - 1
CompteId = Annotated[int, Field(ge=1, le=MAX_ID)]
PAGE = 50
EXTRAIT = 120
INTROUVABLE = "Canal introuvable."
PRIVE_FERME = "Cette conversation est fermée : tu ne peux pas y écrire."
CHAMPS = "id, club_id, canal_id, auteur, auteur_id, contenu, date, mentions, epingle_le"


class MessageModel(BaseModel):
    contenu: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    mentions: List[CompteId] = Field(default_factory=list, max_length=10)


class EpingleModel(BaseModel):
    epingle: StrictBool


class SuiviModel(BaseModel):
    suivi: StrictBool


class BlocageModel(BaseModel):
    bloque: StrictBool


def _mentions(texte: Optional[str]) -> List[int]:
    return [int(x) for x in texte.split(",") if x.isdigit()] if texte else []


def _message(m: dict) -> dict:
    return {"id": m["id"], "canal_id": m["canal_id"], "auteur": m["auteur"], "auteur_id": m["auteur_id"],
            "contenu": m["contenu"], "date": m["date"], "mentions": _mentions(m["mentions"]),
            "epingle": m["epingle_le"] is not None}


def _suivi(cursor, u: dict, c: dict) -> bool:
    cursor.execute("SELECT suivi FROM canal_etats WHERE utilisateur_id = ? AND canal_id = ?", (u["id"], c["id"]))
    r = cursor.fetchone()
    return can.suivi_defaut(c) if r is None or r[0] is None else bool(r[0])


def _canal(conn, u: dict, canal_id: int) -> dict:
    """Canal ouvert que voit le compte (404 sinon : un canal invisible n'existe pas pour lui)."""
    cursor = conn.cursor()
    vus = can.visibles(cursor, u)
    c = next((x for x in vus if x["id"] == canal_id), None) or can.par_id(cursor, u, canal_id)
    conn.commit()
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
    prive = c["type"] == "prive"
    if prive and not can.Prives(cursor, u).ouvert(c["autre"]):
        raise HTTPException(status_code=403, detail=PRIVE_FERME)
    ids = [m["id"] for m in can.membres(cursor, u["club_id"], c)]
    autres = [i for i in ids if i != u["id"]]
    # En privé, pas de mention : elle passerait outre des notifications coupées
    mentions = [] if prive else [m for m in dict.fromkeys(msg.mentions) if m in set(autres)]
    mid = insert(cursor, "INSERT INTO messages (club_id, canal_id, auteur, auteur_id, contenu, mentions) "
                         "VALUES (?, ?, ?, ?, ?, ?)",
                 (u["club_id"], c["id"], f"{u['prenom']} {u['nom']}", u["id"], msg.contenu,
                  ",".join(map(str, mentions)) or None))
    can.marquer_lu(cursor, u["id"], c["id"], mid)
    abonnes = can.abonnes(cursor, c, autres)
    conn.commit()
    push.discussion(taches, u["club_id"], c["id"], "Message privé" if prive else c["nom"], u["id"],
                    push.nom_court(u["prenom"], u["nom"]), mentions, abonnes)
    return mid


def _resumes(cursor, u: dict, canaux: List[dict]) -> List[dict]:
    """Non-lus, dernier message (extrait) et suivi des notifications de chaque canal."""
    ids = [c["id"] for c in canaux]
    nl = can.non_lus(cursor, u, ids)
    cursor.execute("SELECT canal_id, suivi FROM canal_etats WHERE utilisateur_id = ? AND suivi IS NOT NULL", (u["id"],))
    choix = {r[0]: bool(r[1]) for r in cursor.fetchall()}
    derniers = {}
    if ids:
        cursor.execute(f"SELECT {CHAMPS} FROM messages WHERE id IN (SELECT MAX(id) FROM messages WHERE canal_id IN "
                       f"({', '.join('?' * len(ids))}) GROUP BY canal_id)", tuple(ids))
        derniers = {m["canal_id"]: m for m in rows(cursor)}
    return [{"id": c["id"], "code": c["code"], "type": c["type"], "nom": c["nom"], "non_lus": nl.get(c["id"], 0),
             "suivi": choix.get(c["id"], can.suivi_defaut(c)), "epingler": c["epingler"],
             "dernier": {"id": d["id"], "auteur": d["auteur"], "contenu": d["contenu"][:EXTRAIT], "date": d["date"]}
             if (d := derniers.get(c["id"])) else None, **({"match": c["match"]} if "match" in c else {})} for c in canaux]


# ---------------------------------------------------------------------------
# Canaux
# ---------------------------------------------------------------------------
@router.get("/canaux")
def lister_canaux(matchs: bool = False, u: dict = Depends(utilisateur_courant)):
    """Canaux ouverts que voit le compte (conversations privées à part : /prives). matchs : aussi les discussions des matchs
    et des journées proches, que les versions précédentes de l'app ne savent pas afficher ; celles où l'on ne joue pas
    (bureau) n'y sont que si quelqu'un y a écrit."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        vus = [c for c in can.visibles(cursor, u) if c["type"] != "prive"]
        proches = can.du_moment(cursor, u) if matchs else []
        conn.commit()
        res = _resumes(cursor, u, vus + proches)
        return res[:len(vus)] + [r for r, c in zip(res[len(vus):], proches) if c["direct"] or r["dernier"]]
    finally:
        conn.close()


@router.get("/rencontres/{rencontre_id}/discussions")
def lire_discussions(rencontre_id: int, u: dict = Depends(utilisateur_courant)):
    """Discussion du match, puis de sa journée : joueurs de l'équipe et convoqués (et leurs parents), capitaine, bureau ; pour
    la journée, ceux de toutes les équipes. Vide si le compte n'en voit aucune."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        vus = can.de_la_rencontre(cursor, u, rencontre_id)
        conn.commit()
        return _resumes(cursor, u, vus)
    finally:
        conn.close()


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
        prive = {}
        if c["type"] == "prive":
            p = can.Prives(cursor, u)
            prive = {"autre": c["autre"], "ouvert": p.ouvert(c["autre"]), "bloque": c["autre"] in p.bloques}
    finally:
        conn.close()
    return {"canal": {"id": c["id"], "code": c["code"], "type": c["type"], "nom": c["nom"], "suivi": suivi,
                      "epingler": c["epingler"], "moderer": a_le_role(u, "bureau") and not prive, **prive,
                      **({"match": c["match"]} if "match" in c else {})},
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
    """Son auteur, ou le bureau et l'admin (modération, sauf dans une conversation privée). Personne n'est prévenu."""
    conn = get_db_connection()
    try:
        m, c = _du_message(conn, u, message_id)
        if m["auteur_id"] != u["id"] and (c["type"] == "prive" or not a_le_role(u, "bureau")):
            raise HTTPException(status_code=403, detail="Action réservée : auteur du message, bureau ou admin.")
        conn.cursor().execute("DELETE FROM messages WHERE id = ?", (m["id"],))
        conn.commit()
    finally:
        conn.close()
    return {"status": "supprimé"}


# ---------------------------------------------------------------------------
# Messages privés, entre adultes du club : lecture, envoi, suivi et suppression passent par le canal de la conversation
# ---------------------------------------------------------------------------
@router.get("/prives")
def lister_prives(u: dict = Depends(utilisateur_courant)):
    """Mes conversations commencées, la plus récente d'abord. disponible : réservé aux adultes ; actif : réglage du compte."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        vus = [c for c in can.visibles(cursor, u) if c["type"] == "prive"]
        conn.commit()
        p = can.Prives(cursor, u)
        res = [{**r, "autre": c["autre"], "ouvert": p.ouvert(c["autre"]), "bloque": c["autre"] in p.bloques}
               for r, c in zip(_resumes(cursor, u, vus), vus) if r["dernier"]]
    finally:
        conn.close()
    return {"disponible": p.disponible, "actif": p.actif,
            "conversations": sorted(res, key=lambda r: r["dernier"]["id"], reverse=True)}


@router.get("/prives/contacts")
def lister_contacts(u: dict = Depends(utilisateur_courant)):
    """Membres à qui écrire : adultes, qui acceptent les messages privés, sans blocage entre nous."""
    conn = get_db_connection()
    try:
        return can.Prives(conn.cursor(), u).contacts()
    finally:
        conn.close()


@router.get("/prives/blocages")
def lister_blocages(u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT u.id, u.prenom, u.nom FROM blocages b JOIN utilisateurs u ON u.id = b.bloque_id "
                       "WHERE b.utilisateur_id = ? ORDER BY LOWER(u.prenom), LOWER(u.nom), u.id", (u["id"],))
        return rows(cursor)
    finally:
        conn.close()


@router.post("/prives/{compte_id}")
def ouvrir_prive(compte_id: int = Path(ge=1, le=MAX_ID), u: dict = Depends(utilisateur_courant)):
    """Canal de ma conversation avec un membre, créé au besoin."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        p = can.Prives(cursor, u)
        if not p.disponible:
            raise HTTPException(status_code=403, detail="Les messages privés sont réservés aux adultes du club.")
        if not p.ouvert(compte_id):
            raise HTTPException(status_code=404, detail="Ce membre ne reçoit pas de message privé de ta part.")
        cid = can.conversation(cursor, u["club_id"], u["id"], compte_id)
        conn.commit()
        return {"id": cid}
    finally:
        conn.close()


@router.put("/prives/{compte_id}/blocage")
def bloquer(data: BlocageModel, compte_id: int = Path(ge=1, le=MAX_ID), u: dict = Depends(utilisateur_courant)):
    """Bloqué : ni lui ni moi ne pouvons plus nous écrire en privé. Il n'en est pas averti."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT 1 FROM utilisateurs WHERE id = ? AND club_id = ? AND id <> ?", (compte_id, u["club_id"], u["id"]))
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="Membre introuvable.")
        if data.bloque:
            cursor.execute("INSERT INTO blocages (utilisateur_id, bloque_id, le) VALUES (?, ?, ?) "
                           "ON CONFLICT (utilisateur_id, bloque_id) DO NOTHING", (u["id"], compte_id, push.horodatage()))
        else:
            cursor.execute("DELETE FROM blocages WHERE utilisateur_id = ? AND bloque_id = ?", (u["id"], compte_id))
        conn.commit()
    finally:
        conn.close()
    return {"bloque": data.bloque}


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
