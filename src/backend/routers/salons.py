"""Groupes créés par les membres (lot 16) ; règles dans salons.py. Lire, écrire, réagir, suivre et chercher passent par le canal du
groupe (routers/chat.py)."""
from typing import Annotated, List

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Path
from pydantic import BaseModel, Field, StrictBool, StringConstraints

import canaux as can
import direct
import messagerie
import push
import salons
from database import get_db_connection, one
from routers.chat import MAX_ID, CompteId
from securite import utilisateur_courant

router = APIRouter(dependencies=[Depends(utilisateur_courant)])

MAX_MEMBRES = 100
Nom = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
INTROUVABLE = "Groupe introuvable."


class NomModel(BaseModel):
    nom: Nom


class MembresModel(BaseModel):
    membres: List[CompteId] = Field(min_length=1, max_length=MAX_MEMBRES)


class SalonModel(NomModel, MembresModel):
    pass


class GerantModel(BaseModel):
    gere: StrictBool


def _salon(cursor, u: dict, canal_id: int, gere: bool = True) -> dict:
    """Groupe dont je suis membre (404 sinon) ; gere : réservé à qui le gère."""
    s = next((c for c in can.visibles(cursor, u) if c["id"] == canal_id and c["type"] == "salon"), None)
    if s is None:
        raise HTTPException(status_code=404, detail=INTROUVABLE)
    if gere and not s["gere"]:
        raise HTTPException(status_code=403, detail="Action réservée à qui gère le groupe.")
    return s


def _joignables(cursor, u: dict, ids: List[int]) -> List[dict]:
    """Membres du club à qui je peux écrire en privé : eux seuls peuvent être ajoutés."""
    p = can.Prives(cursor, u)
    if not p.disponible:
        raise HTTPException(status_code=403, detail="Les groupes sont réservés aux adultes du club.")
    if not p.actif:
        raise HTTPException(status_code=403, detail="Tu as coupé les messages privés : rouvre-les dans tes réglages.")
    ids = [i for i in dict.fromkeys(ids) if i != u["id"]]
    if not ids or not all(p.ouvert(i) for i in ids):
        raise HTTPException(status_code=404, detail="Un de ces membres ne peut pas être ajouté.")
    return [p.joignables[i] for i in ids]


def _noms(membres: List[dict]) -> str:
    noms = [push.nom_court(m["prenom"], m["nom"]) for m in membres]
    return noms[0] if len(noms) == 1 else f"{', '.join(noms[:-1])} et {noms[-1]}"


def _prevenir(taches: BackgroundTasks, u: dict, canal_id: int, nom: str, membres: List[dict]):
    push.notifier(taches, u["club_id"], "prives", nom, f"{push.nom_court(u['prenom'], u['nom'])} t'a ajouté au groupe.",
                  f"/canal/{canal_id}", comptes=[m["id"] for m in membres], tag=f"canal-{canal_id}")


@router.post("/salons")
def creer_salon(data: SalonModel, taches: BackgroundTasks, u: dict = Depends(utilisateur_courant)):
    """Groupe de membres adultes, qu'on gère. Ceux qu'on y met sont prévenus."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        membres = _joignables(cursor, u, data.membres)
        cid = salons.creer(cursor, u, data.nom, [m["id"] for m in membres])
        messagerie.annoncer(cursor, u, cid, f"{push.nom_court(u['prenom'], u['nom'])} a créé le groupe avec {_noms(membres)}")
        conn.commit()
    finally:
        conn.close()
    _prevenir(taches, u, cid, data.nom, membres)
    return {"id": cid}


@router.patch("/salons/{canal_id}")
def renommer_salon(canal_id: int, data: NomModel, u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        s = _salon(cursor, u, canal_id)
        if data.nom != s["nom"]:
            cursor.execute("UPDATE canaux SET nom = ? WHERE id = ?", (data.nom, canal_id))
            messagerie.annoncer(cursor, u, canal_id, f"{push.nom_court(u['prenom'], u['nom'])} a renommé le groupe « {data.nom} »")
        conn.commit()
        direct.change(canal_id)
    finally:
        conn.close()
    return {"nom": data.nom}


@router.post("/salons/{canal_id}/membres")
def ajouter_membres(canal_id: int, data: MembresModel, taches: BackgroundTasks, u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        s = _salon(cursor, u, canal_id)
        nouveaux = [i for i in data.membres if i not in s["membres"]]
        if not nouveaux:
            return {"membres": len(s["membres"])}
        membres = _joignables(cursor, u, nouveaux)
        n = len(s["membres"]) + len(membres)
        if n > MAX_MEMBRES:
            raise HTTPException(status_code=409, detail=f"{MAX_MEMBRES} membres au plus.")
        salons.ajouter(cursor, canal_id, [m["id"] for m in membres])
        messagerie.annoncer(cursor, u, canal_id, f"{push.nom_court(u['prenom'], u['nom'])} a ajouté {_noms(membres)}")
        conn.commit()
        direct.change(canal_id)
    finally:
        conn.close()
    _prevenir(taches, u, canal_id, s["nom"], membres)
    return {"membres": n}


@router.put("/salons/{canal_id}/membres/{compte_id}")
def confier_gestion(canal_id: int, data: GerantModel, compte_id: int = Path(ge=1, le=MAX_ID),
                    u: dict = Depends(utilisateur_courant)):
    """Confie la gestion du groupe à un membre, ou la lui retire ; il en reste toujours au moins un."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        s = _salon(cursor, u, canal_id)
        if compte_id not in s["membres"]:
            raise HTTPException(status_code=404, detail="Ce membre n'est pas dans le groupe.")
        if not data.gere and salons.gerants(cursor, canal_id) == [compte_id]:
            raise HTTPException(status_code=409, detail="Confie d'abord la gestion du groupe à un autre membre.")
        cursor.execute("UPDATE salon_membres SET gere = ? WHERE canal_id = ? AND utilisateur_id = ?",
                       (int(data.gere), canal_id, compte_id))
        conn.commit()
        direct.change(canal_id)
    finally:
        conn.close()
    return {"gere": data.gere}


@router.delete("/salons/{canal_id}/membres/{compte_id}")
def retirer_membre(canal_id: int, compte_id: int = Path(ge=1, le=MAX_ID), u: dict = Depends(utilisateur_courant)):
    """Quitter le groupe, ou en retirer un membre (qui le gère). Le groupe s'efface avec son dernier membre."""
    moi = compte_id == u["id"]
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        s = _salon(cursor, u, canal_id, gere=not moi)
        if compte_id not in s["membres"]:
            raise HTTPException(status_code=404, detail="Ce membre n'est pas dans le groupe.")
        cursor.execute("SELECT prenom, nom FROM utilisateurs WHERE id = ?", (compte_id,))
        x = one(cursor)
        qui = push.nom_court(u["prenom"], u["nom"])
        if len(s["membres"]) > 1:
            messagerie.annoncer(cursor, u, canal_id, f"{qui} a quitté le groupe" if moi else
                                f"{qui} a retiré {push.nom_court(x['prenom'], x['nom'])}")
        salons.retirer(cursor, canal_id, compte_id)
        conn.commit()
        direct.change(canal_id)
    finally:
        conn.close()
    return {"status": "retiré"}


@router.delete("/salons/{canal_id}")
def supprimer_salon(canal_id: int, u: dict = Depends(utilisateur_courant)):
    """Efface le groupe et tous ses messages, pour tout le monde."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        _salon(cursor, u, canal_id)
        can.effacer(cursor, "id = ?", (canal_id,))
        conn.commit()
        direct.change(canal_id)
    finally:
        conn.close()
    return {"status": "supprimé"}
