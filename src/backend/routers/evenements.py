"""Événements du club (calendrier) : création, modification, annulation, suppression ; notifications « evenements »."""
import re
from typing import Annotated, Optional, Tuple

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import AfterValidator, BaseModel, Field

import push
from database import get_db_connection, insert, one, rows
from securite import a_le_role, exiger, utilisateur_courant

router = APIRouter(dependencies=[Depends(utilisateur_courant)])

ACTIF = "COALESCE(statut, 'prevu') <> 'annule'"


def net(valeur: Optional[str]) -> str:
    """Espaces en trop retirés : « 14:00 » et « 14:00  » sont la même heure."""
    return " ".join((valeur or "").split())


Net = Annotated[str, AfterValidator(net)]


class EventModel(BaseModel):
    titre: str = Field(min_length=1, max_length=120)
    date: str = Field(max_length=20)
    heure: Net = Field(default="", max_length=20)
    type: str = Field(default="entrainement", max_length=30)
    lieu: Net = Field(default="Salle du Club", max_length=120)
    description: str = Field(default="", max_length=2000)
    prevenir: Optional[bool] = None


class EventModif(BaseModel):
    titre: Optional[str] = Field(default=None, min_length=1, max_length=120)
    date: Optional[str] = Field(default=None, max_length=20)
    heure: Optional[Net] = Field(default=None, max_length=20)
    type: Optional[str] = Field(default=None, max_length=30)
    lieu: Optional[Net] = Field(default=None, max_length=120)
    description: Optional[str] = Field(default=None, max_length=2000)
    prevenir: Optional[bool] = None


class AnnulationModel(BaseModel):
    motif: Optional[str] = Field(default=None, max_length=200)
    prevenir: Optional[bool] = None


def date_iso(valeur: str) -> str:
    """Normalise une date « JJ-MM-AAAA » (ou JJ/MM/AAAA) en « AAAA-MM-JJ » pour un tri correct."""
    m = re.match(r"^\s*(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})\s*$", valeur)
    return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}" if m else valeur.strip()


def prevenir(demande: Optional[bool], type_: Optional[str]) -> bool:
    """« Prévenir les membres » absent : faux pour un entraînement, vrai sinon (création, modification, annulation)."""
    return type_ != "entrainement" if demande is None else demande


def _rendez_vous(e: dict) -> Tuple[str, str, str]:
    """Date, heure et lieu comparés comme ils s'affichent (une ligne ancienne peut garder des espaces en trop)."""
    return date_iso(e["date"] or ""), net(e["heure"]), net(e["lieu"])


def _notifier(taches: BackgroundTasks, u: dict, evt_id: int, titre: str, corps: str):
    # tag : sur Android, la modification puis l'annulation remplacent la notification de création
    push.notifier(taches, u["club_id"], "evenements", titre, corps, f"/?tab=agenda&evt={evt_id}",
                  sauf=(u["id"],), tag=f"evt-{evt_id}")


def _modifiable(cursor, evt_id: int, u: dict) -> dict:
    """Son auteur (entraîneur et plus), le bureau, l'admin ; un événement ancien, sans auteur : bureau et admin."""
    cursor.execute("SELECT * FROM evenements WHERE id = ? AND club_id = ?", (evt_id, u["club_id"]))
    e = one(cursor)
    if e is None:
        raise HTTPException(status_code=404, detail="Événement introuvable.")
    if e["auteur_id"] != u["id"] and not a_le_role(u, "bureau"):
        raise HTTPException(status_code=403, detail="Action réservée : auteur, bureau ou admin.")
    return e


@router.post("/evenements")
def ajouter_evenement(evt: EventModel, taches: BackgroundTasks, u: dict = Depends(exiger("entraineur"))):
    """Notification seulement pour un événement à venir, avec « Prévenir les membres » ; date illisible : aucune."""
    jour = date_iso(evt.date)
    conn = get_db_connection()
    try:
        eid = insert(
            conn.cursor(),
            "INSERT INTO evenements (club_id, titre, date, heure, type, lieu, description, auteur_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (u["club_id"], evt.titre, jour, evt.heure, evt.type, evt.lieu, evt.description, u["id"]),
        )
        conn.commit()
    finally:
        conn.close()
    d = push.jour(jour)
    if prevenir(evt.prevenir, evt.type) and push.a_venir(d):
        q = push.quand(d, evt.heure, evt.lieu)
        _notifier(taches, u, eid, f"Nouvel événement : {evt.titre}", q[0].upper() + q[1:])
    return {"message": "Évènement ajouté !", "id": eid}


@router.get("/evenements")
def lire_evenements(u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM evenements WHERE club_id = ? ORDER BY date ASC, heure ASC", (u["club_id"],))
    events = rows(cursor)
    conn.close()
    return events


@router.patch("/evenements/{evt_id}")
def modifier_evenement(evt_id: int, data: EventModif, taches: BackgroundTasks,
                       u: dict = Depends(exiger("entraineur"))):
    """Champs absents (ou nuls) inchangés. Seul un changement de date, d'heure ou de lieu prévient :
    corriger le titre, la description ou le type ne prévient personne."""
    champs = {k: v for k, v in data.model_dump(exclude={"prevenir"}).items() if v is not None}
    if "date" in champs:
        champs["date"] = date_iso(champs["date"])
    champs["maj_le"] = push.horodatage()
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        e = _modifiable(cursor, evt_id, u)
        cursor.execute(f"UPDATE evenements SET {', '.join(f'{k} = ?' for k in champs)} WHERE id = ? AND {ACTIF}",
                       (*champs.values(), evt_id))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=409, detail="Événement annulé : il ne peut plus être modifié.")
        conn.commit()
    finally:
        conn.close()
    apres = {**e, **champs}
    d = push.jour(apres["date"])
    if _rendez_vous(apres) != _rendez_vous(e) and prevenir(data.prevenir, apres["type"]) and push.a_venir(d):
        _notifier(taches, u, evt_id, f"Événement modifié : {apres['titre']}",
                  f"Désormais {push.quand(d, apres['heure'], apres['lieu'])}")
    return apres


@router.post("/evenements/{evt_id}/annulation")
def annuler_evenement(evt_id: int, taches: BackgroundTasks, data: Optional[AnnulationModel] = None,
                      u: dict = Depends(exiger("entraineur"))):
    """Corps facultatif (sans motif, l'app n'en envoie pas). Le motif s'affiche dans l'agenda, jamais dans la
    notification : il peut être personnel."""
    data = data or AnnulationModel()
    motif = (data.motif or "").strip() or None
    t = push.horodatage()
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        e = _modifiable(cursor, evt_id, u)
        cursor.execute(
            f"UPDATE evenements SET statut = 'annule', motif_annulation = ?, maj_le = ? WHERE id = ? AND {ACTIF}",
            (motif, t, evt_id),
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=409, detail="Événement déjà annulé.")
        conn.commit()
    finally:
        conn.close()
    d = push.jour(e["date"])
    if prevenir(data.prevenir, e["type"]) and push.a_venir(d):
        _notifier(taches, u, evt_id, f"Événement annulé : {e['titre']}",
                  f"Prévu {push.quand(d, e['heure'])}." + (" Motif dans l'app." if motif else ""))
    return {**e, "statut": "annule", "motif_annulation": motif, "maj_le": t}


@router.delete("/evenements/{evt_id}")
def supprimer_evenement(evt_id: int, u: dict = Depends(exiger("entraineur"))):
    """Personne n'est prévenu : pour prévenir, on annule."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        _modifiable(cursor, evt_id, u)
        cursor.execute("DELETE FROM evenements WHERE id = ?", (evt_id,))
        conn.commit()
    finally:
        conn.close()
    return {"status": "supprimé"}
