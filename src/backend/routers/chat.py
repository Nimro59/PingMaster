"""Messagerie du club : canaux (lot 7), messages privés entre adultes (lot 14), discussions des matchs et des journées (lot 15) ;
réponses, réactions, photos, transfert, recherche, messages reçus et lus (lot 16). Règles dans canaux.py et messagerie.py ; les
groupes des membres sont dans routers/salons.py. /chat reste le canal Général des versions précédentes de l'application."""
from typing import Annotated, List, Literal, Optional, Tuple

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Path, Query
from pydantic import BaseModel, Field, StrictBool, StringConstraints

import canaux as can
import direct
import messagerie
import nuage
import push
import salons
from database import get_db_connection, one, rows
from securite import a_le_role, utilisateur_courant

router = APIRouter(dependencies=[Depends(utilisateur_courant)])

MAX_ID = 2**31 - 1
CompteId = Annotated[int, Field(ge=1, le=MAX_ID)]
PAGE = 50
SAUT = 500  # messages lus d'un coup pour remonter jusqu'à l'un d'eux
AUTOUR = 10  # messages qui précèdent celui-là
INTROUVABLE = "Canal introuvable."
CLE = r"^[A-Za-z0-9_-]{8,64}$"


class ContenuModel(BaseModel):
    contenu: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    mentions: List[CompteId] = Field(default_factory=list, max_length=10)


class MessageModel(ContenuModel):
    reponse_a: Optional[CompteId] = None
    cle: Optional[Annotated[str, StringConstraints(pattern=CLE)]] = None


class ReactionModel(BaseModel):
    emoji: Literal[messagerie.REACTIONS]


class TransfertModel(BaseModel):
    canaux: List[CompteId] = Field(min_length=1, max_length=5)


class EcritModel(BaseModel):
    version: Annotated[str, StringConstraints(max_length=40)]


class EpingleModel(BaseModel):
    epingle: StrictBool


class SuiviModel(BaseModel):
    suivi: StrictBool


class BlocageModel(BaseModel):
    bloque: StrictBool


def canal_visible(conn, u: dict, canal_id: int) -> dict:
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
    m = messagerie.du_message(conn.cursor(), u["club_id"], message_id)
    if m is None or m["canal_id"] is None:
        raise HTTPException(status_code=404, detail="Message introuvable.")
    try:
        c = canal_visible(conn, u, m["canal_id"])
    except HTTPException:
        c = None
    if c is None or m["id"] <= messagerie.depuis(c):
        raise HTTPException(status_code=404, detail="Message introuvable.")
    return m, c


def _resumes(cursor, u: dict, canaux: List[dict]) -> List[dict]:
    """Non-lus, dernier message (extrait) et suivi des notifications de chaque canal."""
    ids = [c["id"] for c in canaux]
    nl = can.non_lus(cursor, u, ids)
    suivis = can.suivis(cursor, u, canaux)
    derniers = {}
    if ids:
        cursor.execute(f"SELECT {messagerie.CHAMPS} FROM messages WHERE id IN (SELECT MAX(id) FROM messages WHERE canal_id IN "
                       f"({', '.join('?' * len(ids))}) GROUP BY canal_id)", tuple(ids))
        derniers = {m["canal_id"]: m for m in rows(cursor)}
    return [{"id": c["id"], "code": c["code"], "type": c["type"], "nom": c["nom"], "non_lus": nl.get(c["id"], 0),
             "suivi": suivis[c["id"]], "epingler": c["epingler"],
             "dernier": {"id": d["id"], "auteur": d["auteur"], "contenu": messagerie.extrait(d), "date": d["date"]}
             if (d := derniers.get(c["id"])) else None, **({"match": c["match"]} if "match" in c else {})} for c in canaux]


# ---------------------------------------------------------------------------
# Canaux
# ---------------------------------------------------------------------------
@router.get("/canaux")
def lister_canaux(matchs: bool = False, u: dict = Depends(utilisateur_courant)):
    """Canaux ouverts que voit le compte (messages privés et groupes à part : /prives). matchs : aussi les discussions des matchs
    et des journées proches, que les versions précédentes de l'app ne savent pas afficher ; celles où l'on ne joue pas
    (bureau) n'y sont que si quelqu'un y a écrit."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        vus = [c for c in can.visibles(cursor, u) if c["type"] not in can.ENTRE_NOUS]
        proches = can.du_moment(cursor, u) if matchs else []
        can.marquer_recus(cursor, u)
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


def _dernier_lu(cursor, uid: int, canal_id: int) -> Optional[int]:
    cursor.execute("SELECT dernier_lu FROM canal_etats WHERE utilisateur_id = ? AND canal_id = ?", (uid, canal_id))
    r = cursor.fetchone()
    return r[0] if r else None


@router.get("/canaux/{canal_id}/messages")
def lire_canal(canal_id: int, avant: Optional[int] = Query(None, ge=1, le=MAX_ID),
               jusqua: Optional[int] = Query(None, ge=1, le=MAX_ID), si: Optional[str] = Query(None, max_length=40),
               u: dict = Depends(utilisateur_courant)):
    """Page de 50 messages (avant un identifiant pour remonter ; jusqua : remonte d'un coup jusqu'à celui-là, 500 au plus) et
    messages épinglés. La dernière page marque le canal lu ; vu : dernier message lu avant elle. si : version déjà reçue (vide à
    la première lecture) ; tant que rien n'a changé, la réponse n'est que {inchange, version, ecrivent}. Sans lui, c'est une
    version précédente de l'app, qui ne sait pas afficher un groupe."""
    if si is not None and avant is None and direct.recue(canal_id, u["id"], si):
        direct.regarde(canal_id, u["id"])
        if si == direct.version(canal_id):
            return {"inchange": True, "version": si, "ecrivent": direct.ecrivent(canal_id, u["id"])}
    conn = get_db_connection()
    try:
        c = canal_visible(conn, u, canal_id)
        if c["type"] == "salon" and si is None and avant is None:
            raise HTTPException(status_code=426, detail="Mets l'application à jour pour ouvrir ce groupe : ferme-la, puis rouvre-la.")
        direct.acceder(c["id"], u["id"])
        version = direct.version(c["id"])
        cursor = conn.cursor()
        if avant is not None and jusqua is not None:
            msgs = messagerie.lire(cursor, c, SAUT, avant, jusqua)
            precedents = messagerie.lire(cursor, c, AUTOUR, msgs[0]["id"] if msgs else avant)
            msgs, plus = precedents + msgs, len(precedents) == AUTOUR
        else:
            msgs = messagerie.lire(cursor, c, PAGE, avant)
            plus = len(msgs) == PAGE
        epingles = messagerie.epingles(cursor, c)
        vu = _dernier_lu(cursor, u["id"], c["id"])
        if avant is None:
            direct.regarde(c["id"], u["id"])
            if msgs and msgs[-1]["id"] > (vu or 0):
                can.marquer_lu(cursor, u["id"], c["id"], msgs[-1]["id"])
                conn.commit()
                push.MESSAGES.liberer((u["id"], c["id"]))
                version = direct.avancer(c["id"], version)
        suivi = can.suivis(cursor, u, [c])[c["id"]]
        lecteurs = can.lecteurs(cursor, u, c) if any(m["auteur_id"] == u["id"] for m in msgs) else []
        messages = messagerie.vues(cursor, u, msgs, lecteurs)
        epinglees = messagerie.vues(cursor, u, epingles)
        propre = {}
        if c["type"] == "prive":
            p = can.Prives(cursor, u)
            propre = {"autre": c["autre"], "ouvert": p.ouvert(c["autre"]), "bloque": c["autre"] in p.bloques}
        elif c["type"] == "salon":
            propre = {"gere": c["gere"], "membres": len(c["membres"])}
    finally:
        conn.close()
    return {"canal": {"id": c["id"], "code": c["code"], "type": c["type"], "nom": c["nom"], "suivi": suivi,
                      "epingler": c["epingler"], "moderer": _modere(u, c), "photos": nuage.actif(), **propre,
                      **({"match": c["match"]} if "match" in c else {})},
            "messages": messages, "epingles": epinglees, "plus": plus, "vu": vu, "version": version,
            "ecrivent": direct.ecrivent(c["id"], u["id"])}


def _modere(u: dict, c: dict) -> bool:
    """Peut supprimer le message d'un autre : le bureau dans les canaux du club, qui gère le groupe dans un groupe, personne en
    privé."""
    return c.get("gere", False) if c["type"] in can.ENTRE_NOUS else a_le_role(u, "bureau")


@router.post("/canaux/{canal_id}/ecrit", status_code=204)
def signaler_ecrit(canal_id: int, data: EcritModel, u: dict = Depends(utilisateur_courant)):
    """Le compte est en train d'écrire. version : celle de sa dernière lecture, qui prouve qu'il voit le canal."""
    if direct.recue(canal_id, u["id"], data.version):
        direct.ecrit(canal_id, u["id"], u["prenom"])


@router.get("/canaux/{canal_id}/photos")
def lire_photos(canal_id: int, u: dict = Depends(utilisateur_courant)):
    """Photos de la conversation, la plus récente d'abord (60 au plus)."""
    conn = get_db_connection()
    try:
        return messagerie.dernieres_photos(conn.cursor(), u, canal_visible(conn, u, canal_id))
    finally:
        conn.close()


@router.get("/messages/recherche")
def rechercher(q: str = Query(min_length=2, max_length=80), canal: Optional[int] = Query(None, ge=1, le=MAX_ID),
               u: dict = Depends(utilisateur_courant)):
    """Messages qui contiennent tous les mots, accents et majuscules ignorés, dans mes conversations (ou une seule) ; les plus
    récents d'abord, 40 au plus."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        canaux = [canal_visible(conn, u, canal)] if canal is not None else can.visibles(cursor, u) + can.du_moment(cursor, u)
        conn.commit()
        return messagerie.chercher(cursor, canaux, q, 40)
    finally:
        conn.close()


@router.get("/messages/{message_id}/lectures")
def lire_lectures(message_id: int, u: dict = Depends(utilisateur_courant)):
    """Qui a lu mon message, qui l'a reçu sans l'ouvrir, et les autres : pour son auteur seulement."""
    conn = get_db_connection()
    try:
        m, c = _du_message(conn, u, message_id)
        if m["auteur_id"] != u["id"]:
            raise HTTPException(status_code=403, detail="Seul l'auteur d'un message voit qui l'a lu.")
        return can.etat(can.lecteurs(conn.cursor(), u, c), m)
    finally:
        conn.close()


@router.post("/canaux/{canal_id}/messages")
def ecrire(canal_id: int, msg: MessageModel, taches: BackgroundTasks, u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    try:
        mid = messagerie.envoyer(conn, taches, u, canal_visible(conn, u, canal_id), msg.contenu, msg.mentions, msg.reponse_a, msg.cle)
    finally:
        conn.close()
    return {"status": "envoyé", "id": mid}


@router.patch("/messages/{message_id}")
def modifier(message_id: int, data: ContenuModel, u: dict = Depends(utilisateur_courant)):
    """Son auteur, dans le quart d'heure. Personne n'est prévenu ; le message porte la mention « modifié »."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        m, c = _du_message(conn, u, message_id)
        if m["auteur_id"] != u["id"]:
            raise HTTPException(status_code=403, detail="Seul son auteur modifie un message.")
        if not messagerie.modifiable(m):
            raise HTTPException(status_code=409, detail="Un message se modifie dans le quart d'heure qui suit son envoi.")
        messagerie.verifier_ouvert(cursor, u, c)
        autres = [x["id"] for x in can.membres(cursor, u["club_id"], c) if x["id"] != u["id"]]
        cursor.execute("UPDATE messages SET contenu = ?, mentions = ?, modifie_le = ? WHERE id = ?",
                       (data.contenu, ",".join(map(str, messagerie.mentions_gardees(c, data.mentions, autres))) or None,
                        push.horodatage(), m["id"]))
        conn.commit()
        direct.change(c["id"])
    finally:
        conn.close()
    return {"status": "modifié"}


@router.post("/messages/{message_id}/transfert")
def transferer(message_id: int, data: TransfertModel, taches: BackgroundTasks, u: dict = Depends(utilisateur_courant)):
    """Copie le message (texte et photo) dans 5 conversations au plus, avec la mention « transféré »."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        m, _ = _du_message(conn, u, message_id)
        if m["systeme"]:
            raise HTTPException(status_code=400, detail="Ce message ne se transfère pas.")
        cursor.execute("SELECT public_id, version, largeur, hauteur, octets FROM photos WHERE cible = 'message' AND cible_id = ?",
                       (m["id"],))
        photo = one(cursor)
        cibles = [canal_visible(conn, u, i) for i in dict.fromkeys(data.canaux)]
        for c in cibles:
            messagerie.verifier_ouvert(cursor, u, c)
        ids = [messagerie.envoyer(conn, taches, u, c, m["contenu"], transfere=True, photo=photo) for c in cibles]
    finally:
        conn.close()
    return {"status": "envoyé", "ids": ids}


@router.get("/messages/{message_id}/reactions")
def lire_reactions(message_id: int, u: dict = Depends(utilisateur_courant)):
    """Qui a réagi, et comment, pour les membres de la conversation."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        m, _ = _du_message(conn, u, message_id)
        cursor.execute("SELECT r.emoji, x.id, x.prenom, x.nom FROM reactions r JOIN utilisateurs x ON x.id = r.utilisateur_id "
                       "WHERE r.message_id = ? ORDER BY r.le, x.id", (m["id"],))
        return rows(cursor)
    finally:
        conn.close()


@router.put("/messages/{message_id}/reaction")
def reagir(message_id: int, data: ReactionModel, u: dict = Depends(utilisateur_courant)):
    """Un emoji par personne et par message : le nouveau remplace l'ancien. Personne n'est notifié."""
    return _reagir(message_id, data.emoji, u)


@router.delete("/messages/{message_id}/reaction")
def retirer_reaction(message_id: int, u: dict = Depends(utilisateur_courant)):
    return _reagir(message_id, None, u)


def _reagir(message_id: int, emoji: Optional[str], u: dict) -> dict:
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        m, c = _du_message(conn, u, message_id)
        if m["systeme"]:
            raise HTTPException(status_code=400, detail="On ne réagit pas à ce message.")
        messagerie.verifier_ouvert(cursor, u, c)
        if emoji:
            cursor.execute("INSERT INTO reactions (message_id, utilisateur_id, emoji, le) VALUES (?, ?, ?, ?) ON CONFLICT "
                           "(message_id, utilisateur_id) DO UPDATE SET emoji = excluded.emoji, le = excluded.le",
                           (m["id"], u["id"], emoji, push.horodatage()))
        else:
            cursor.execute("DELETE FROM reactions WHERE message_id = ? AND utilisateur_id = ?", (m["id"], u["id"]))
        conn.commit()
        direct.change(c["id"])
        return {"reactions": messagerie.reactions(cursor, u, [m["id"]]).get(m["id"], [])}
    finally:
        conn.close()


@router.get("/canaux/{canal_id}/membres")
def membres_canal(canal_id: int, u: dict = Depends(utilisateur_courant)):
    """Membres du canal (prénom et nom), pour proposer les mentions ; dans un groupe, gere : qui le gère."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        c = canal_visible(conn, u, canal_id)
        membres = can.membres(cursor, u["club_id"], c)
        if c["type"] != "salon":
            return membres
        gerants = set(salons.gerants(cursor, c["id"]))
        return [{**m, "gere": m["id"] in gerants} for m in membres]
    finally:
        conn.close()


@router.put("/canaux/{canal_id}/suivi")
def suivre(canal_id: int, data: SuiviModel, u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    try:
        c = canal_visible(conn, u, canal_id)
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
        direct.change(c["id"])
    finally:
        conn.close()
    return {"epingle": data.epingle}


@router.delete("/messages/{message_id}")
def supprimer_message(message_id: int, u: dict = Depends(utilisateur_courant)):
    """Son auteur ; un autre dans un canal du club (bureau et admin) ou dans un groupe (qui le gère), jamais en privé. Personne
    n'est prévenu."""
    conn = get_db_connection()
    try:
        m, c = _du_message(conn, u, message_id)
        if m["systeme"] or (m["auteur_id"] != u["id"] and not _modere(u, c)):
            raise HTTPException(status_code=403, detail="Action réservée : auteur du message, bureau ou admin.")
        can.effacer_messages(conn.cursor(), "id = ?", (m["id"],))
        conn.commit()
        direct.change(c["id"])
    finally:
        conn.close()
    return {"status": "supprimé"}


# ---------------------------------------------------------------------------
# Messages privés, entre adultes du club : lecture, envoi, suivi et suppression passent par le canal de la conversation
# ---------------------------------------------------------------------------
@router.get("/prives")
def lister_prives(u: dict = Depends(utilisateur_courant)):
    """Mes conversations commencées, la plus récente d'abord, et mes groupes (salons). disponible : réservé aux adultes ; actif :
    réglage du compte."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        vus = [c for c in can.visibles(cursor, u) if c["type"] in can.ENTRE_NOUS]
        can.marquer_recus(cursor, u)
        conn.commit()
        p = can.Prives(cursor, u)
        paires = list(zip(_resumes(cursor, u, vus), vus))
    finally:
        conn.close()
    prives = [{**r, "autre": c["autre"], "ouvert": p.ouvert(c["autre"]), "bloque": c["autre"] in p.bloques}
              for r, c in paires if c["type"] == "prive" and r["dernier"]]
    groupes = [{**r, "membres": len(c["membres"]), "gere": c["gere"]} for r, c in paires if c["type"] == "salon"]
    recent = lambda r: r["dernier"]["id"] if r["dernier"] else 0
    return {"disponible": p.disponible, "actif": p.actif, "conversations": sorted(prives, key=recent, reverse=True),
            "salons": sorted(groupes, key=recent, reverse=True)}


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
        messagerie.envoyer(conn, taches, u, _general(conn, u), msg.contenu, msg.mentions)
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
        msgs = messagerie.lire(cursor, c, PAGE)
        if msgs:
            can.marquer_lu(cursor, u["id"], c["id"], msgs[-1]["id"])
        conn.commit()
    finally:
        conn.close()
    return [{**{k: m[k] for k in ("id", "club_id", "auteur", "auteur_id", "date")}, "contenu": m["contenu"] or messagerie.PHOTO,
             "mentions": messagerie.mentions_de(m["mentions"])} for m in msgs]


@router.get("/chat/membres")
def lire_membres(u: dict = Depends(utilisateur_courant)):
    """Comptes actifs du club, pour proposer les mentions : prénom et nom seulement."""
    conn = get_db_connection()
    try:
        return can.membres(conn.cursor(), u["club_id"], _general(conn, u))
    finally:
        conn.close()
