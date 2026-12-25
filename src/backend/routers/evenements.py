"""Événements du club (agenda) : création, modification, annulation, suppression, réponses « je viens » ;
notifications « evenements » (tout le club) et « agenda » (ceux qui viennent)."""
import re
from collections import defaultdict
from typing import Annotated, Dict, List, Literal, Optional, Tuple

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import AfterValidator, BaseModel, Field

import entraide
import push
from database import get_db_connection, insert, one, rows
from securite import a_le_role, exiger, utilisateur_courant

router = APIRouter(dependencies=[Depends(utilisateur_courant)])

ACTIF = "COALESCE(statut, 'prevu') <> 'annule'"
MAX_ACCOMPAGNANTS = 10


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
    reponse: bool = False
    prevenir: Optional[bool] = None


class EventModif(BaseModel):
    titre: Optional[str] = Field(default=None, min_length=1, max_length=120)
    date: Optional[str] = Field(default=None, max_length=20)
    heure: Optional[Net] = Field(default=None, max_length=20)
    type: Optional[str] = Field(default=None, max_length=30)
    lieu: Optional[Net] = Field(default=None, max_length=120)
    description: Optional[str] = Field(default=None, max_length=2000)
    reponse: Optional[bool] = None
    prevenir: Optional[bool] = None


class AnnulationModel(BaseModel):
    motif: Optional[str] = Field(default=None, max_length=200)
    prevenir: Optional[bool] = None


class ReponseModel(BaseModel):
    statut: Literal["oui", "non"]
    accompagnants: int = Field(default=0, ge=0, le=MAX_ACCOMPAGNANTS)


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


def venants(cursor, evt_id: int) -> List[int]:
    cursor.execute("SELECT utilisateur_id FROM reponses_evenement WHERE evenement_id = ? AND statut = 'oui'", (evt_id,))
    return [r[0] for r in cursor.fetchall()]


def _notifier(taches: BackgroundTasks, u: dict, evt_id: int, titre: str, corps: str, tous: bool = True,
              viennent: Optional[List[int]] = None):
    """Ceux qui ont répondu « je viens » : catégorie « agenda », même sans « Prévenir les membres » ; les autres :
    « evenements ». tag : sur Android, la modification puis l'annulation remplacent la notification précédente."""
    lien, tag, viennent = f"/?tab=agenda&evt={evt_id}", f"evt-{evt_id}", [v for v in viennent or [] if v != u["id"]]
    if viennent:
        push.notifier(taches, u["club_id"], "agenda", titre, corps, lien, comptes=viennent, tag=tag)
    if tous:
        push.notifier(taches, u["club_id"], "evenements", titre, corps, lien, sauf=(u["id"], *viennent), tag=tag)


def reponses(cursor, u: dict, evts: List[dict]):
    """Réponses des événements « réponse demandée » : la sienne, le nombre de personnes attendues (accompagnants
    compris), les prénoms de ceux qui viennent ; la liste complète pour son auteur, le bureau et l'admin. entraide : ce
    qui manque à la liste « Qui fait quoi » d'un événement à venir."""
    ids = [e["id"] for e in evts if e.get("reponse")]
    par: Dict[int, List[dict]] = defaultdict(list)
    if ids:
        cursor.execute(f"""SELECT r.evenement_id, r.utilisateur_id, r.statut, r.accompagnants, u.prenom, u.nom
            FROM reponses_evenement r JOIN utilisateurs u ON u.id = r.utilisateur_id
            WHERE r.evenement_id IN ({', '.join('?' * len(ids))}) ORDER BY LOWER(u.prenom), LOWER(u.nom), u.id""",
                       tuple(ids))
        for r in rows(cursor):
            par[r["evenement_id"]].append(r)
    listes = entraide.resumes(cursor, u["club_id"], [e["id"] for e in evts if push.a_venir(push.jour(e["date"]))])
    for e in evts:
        e["entraide"] = listes.get(e["id"])
        e["reponse"] = bool(e.get("reponse"))
        if not e["reponse"]:
            continue
        rs = par[e["id"]]
        oui = [r for r in rs if r["statut"] == "oui"]
        moi = next((r for r in rs if r["utilisateur_id"] == u["id"]), None)
        e["ma_reponse"] = {"statut": moi["statut"], "accompagnants": moi["accompagnants"]} if moi else None
        e["attendus"] = sum(1 + r["accompagnants"] for r in oui)
        e["venants"] = [push.nom_court(r["prenom"], r["nom"]) for r in oui]
        if e["auteur_id"] == u["id"] or a_le_role(u, "bureau"):
            e["reponses"] = [{"nom": f"{r['prenom']} {r['nom']}", "statut": r["statut"],
                              "accompagnants": r["accompagnants"]} for r in rs]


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
            "INSERT INTO evenements (club_id, titre, date, heure, type, lieu, description, auteur_id, reponse) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (u["club_id"], evt.titre, jour, evt.heure, evt.type, evt.lieu, evt.description, u["id"], int(evt.reponse)),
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
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM evenements WHERE club_id = ? ORDER BY date ASC, heure ASC", (u["club_id"],))
        events = rows(cursor)
        reponses(cursor, u, events)
    finally:
        conn.close()
    return events


@router.put("/evenements/{evt_id}/reponse")
def repondre(evt_id: int, data: ReponseModel, u: dict = Depends(utilisateur_courant)):
    """« Je viens » (avec accompagnants) ou « je ne viens pas », jusqu'au jour de l'événement inclus."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM evenements WHERE id = ? AND club_id = ?", (evt_id, u["club_id"]))
        e = one(cursor)
        if e is None:
            raise HTTPException(status_code=404, detail="Événement introuvable.")
        if not e["reponse"]:
            raise HTTPException(status_code=409, detail="Aucune réponse n'est demandée pour cet événement.")
        if e["statut"] == "annule" or not push.a_venir(push.jour(e["date"])):
            raise HTTPException(status_code=409, detail="Événement annulé ou passé : les réponses sont closes.")
        cursor.execute(
            "INSERT INTO reponses_evenement (evenement_id, utilisateur_id, statut, accompagnants, maj_le) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT (evenement_id, utilisateur_id) DO UPDATE SET statut = excluded.statut, "
            "accompagnants = excluded.accompagnants, maj_le = excluded.maj_le",
            (evt_id, u["id"], data.statut, data.accompagnants if data.statut == "oui" else 0, push.horodatage()))
        conn.commit()
        evts = [e]
        reponses(cursor, u, evts)
    finally:
        conn.close()
    return evts[0]


@router.patch("/evenements/{evt_id}")
def modifier_evenement(evt_id: int, data: EventModif, taches: BackgroundTasks,
                       u: dict = Depends(exiger("entraineur"))):
    """Champs absents (ou nuls) inchangés. Seul un changement de date, d'heure ou de lieu prévient :
    corriger le titre, la description ou le type ne prévient personne."""
    champs = {k: v for k, v in data.model_dump(exclude={"prevenir"}).items() if v is not None}
    if "date" in champs:
        champs["date"] = date_iso(champs["date"])
    if "reponse" in champs:
        champs["reponse"] = int(champs["reponse"])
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
        viennent = venants(cursor, evt_id) if e["reponse"] else []
        apres = {**e, **champs}
        reponses(cursor, u, [apres])
    finally:
        conn.close()
    d = push.jour(apres["date"])
    if _rendez_vous(apres) != _rendez_vous(e) and push.a_venir(d):
        _notifier(taches, u, evt_id, f"Événement modifié : {apres['titre']}",
                  f"Désormais {push.quand(d, apres['heure'], apres['lieu'])}", prevenir(data.prevenir, apres["type"]),
                  viennent)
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
        viennent = venants(cursor, evt_id) if e["reponse"] else []
        apres = {**e, "statut": "annule", "motif_annulation": motif, "maj_le": t}
        reponses(cursor, u, [apres])
    finally:
        conn.close()
    d = push.jour(e["date"])
    if push.a_venir(d):
        _notifier(taches, u, evt_id, f"Événement annulé : {e['titre']}",
                  f"Prévu {push.quand(d, e['heure'])}." + (" Motif dans l'app." if motif else ""),
                  prevenir(data.prevenir, e["type"]), viennent)
    return apres


@router.delete("/evenements/{evt_id}")
def supprimer_evenement(evt_id: int, u: dict = Depends(exiger("entraineur"))):
    """Personne n'est prévenu : pour prévenir, on annule."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        _modifiable(cursor, evt_id, u)
        cursor.execute("DELETE FROM reponses_evenement WHERE evenement_id = ?", (evt_id,))
        entraide.effacer_evenement(cursor, evt_id)
        cursor.execute("DELETE FROM evenements WHERE id = ?", (evt_id,))
        conn.commit()
    finally:
        conn.close()
    return {"status": "supprimé"}
