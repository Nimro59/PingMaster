"""Signalements du matériel et de la salle (fin du lot 7) : table abîmée, filet, balles, éclairage... Tout membre
signale ; l'encadrement suit le traitement. Ni prêt de matériel ni créneaux de salle : la salle est ouverte à tous
(décision de Gabriel du 12/11/2026)."""
from datetime import timedelta
from typing import Annotated, Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, StringConstraints

import push
import qualites
from database import get_db_connection, insert, one, rows
from securite import a_le_role, exiger, utilisateur_courant

router = APIRouter(dependencies=[Depends(utilisateur_courant)])

Categorie = Literal["table", "filet", "separations", "balles", "eclairage", "sol", "vestiaires", "autre"]
Statut = Literal["ouvert", "en_cours", "resolu"]
LIBELLES = {"table": "table", "filet": "filet", "separations": "séparations", "balles": "balles", "eclairage": "éclairage",
            "sol": "sol", "vestiaires": "vestiaires", "autre": "autre problème"}
GARDE_RESOLUS = timedelta(days=30)  # un problème résolu reste affiché un mois
ORDRE = "CASE statut WHEN 'ouvert' THEN 0 WHEN 'en_cours' THEN 1 ELSE 2 END"
CHAMPS = "id, auteur_id, categorie, objet, detail, statut, reponse, cree_le, maj_le"


class SignalementModel(BaseModel):
    categorie: Categorie
    objet: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)]] = None
    detail: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class SuiviModel(BaseModel):
    statut: Optional[Statut] = None
    reponse: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]] = None


def ouverts(cursor, club_id: int) -> int:
    cursor.execute("SELECT COUNT(*) FROM signalements WHERE club_id = ? AND statut = 'ouvert'", (club_id,))
    return cursor.fetchone()[0]


def _vue(cursor, u: dict, liste: list) -> list:
    comptes = sorted({x["auteur_id"] for x in liste if x["auteur_id"]})
    noms = {}
    if comptes:
        cursor.execute(f"SELECT id, prenom, nom FROM utilisateurs WHERE id IN ({', '.join('?' * len(comptes))})",
                       tuple(comptes))
        noms = {r["id"]: push.nom_court(r["prenom"], r["nom"]) for r in rows(cursor)}
    gerer = a_le_role(u, "entraineur")
    return [{**{k: x[k] for k in ("id", "categorie", "objet", "detail", "statut", "reponse", "cree_le", "maj_le")},
             "auteur": noms.get(x["auteur_id"], "Ancien membre"), "moi": x["auteur_id"] == u["id"], "gerer": gerer}
            for x in liste]


def _signalement(cursor, sid: int, club_id: int) -> dict:
    cursor.execute(f"SELECT {CHAMPS} FROM signalements WHERE id = ? AND club_id = ?", (sid, club_id))
    x = one(cursor)
    if x is None:
        raise HTTPException(status_code=404, detail="Signalement introuvable.")
    return x


@router.get("/signalements")
def lister(u: dict = Depends(utilisateur_courant)):
    """Ouverts, en cours, puis résolus depuis moins d'un mois ; du plus récent au plus ancien."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(f"SELECT {CHAMPS} FROM signalements WHERE club_id = ? AND (statut <> 'resolu' OR maj_le >= ?) "
                       f"ORDER BY {ORDRE}, id DESC",
                       (u["club_id"], push.horodatage(push.maintenant() - GARDE_RESOLUS)))
        return _vue(cursor, u, rows(cursor))
    finally:
        conn.close()


@router.post("/signalements")
def signaler(data: SignalementModel, taches: BackgroundTasks, u: dict = Depends(utilisateur_courant)):
    """L'encadrement est prévenu ; ce qui est écrit ne se lit que dans l'application."""
    t = push.horodatage()
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        sid = insert(cursor, "INSERT INTO signalements (club_id, auteur_id, categorie, objet, detail, statut, cree_le, maj_le) "
                             "VALUES (?, ?, ?, ?, ?, 'ouvert', ?, ?)",
                     (u["club_id"], u["id"], data.categorie, data.objet or None, data.detail, t, t))
        conn.commit()
        push.notifier(taches, u["club_id"], "materiel", f"Matériel signalé : {data.objet or LIBELLES[data.categorie]}",
                      f"Par {push.nom_court(u['prenom'], u['nom'])}, à prendre en charge.", "/signalements",
                      comptes=qualites.comptes(cursor, u["club_id"], "entraineur", "bureau"), sauf=(u["id"],),
                      tag=f"signalement-{sid}")
        return _vue(cursor, u, [_signalement(cursor, sid, u["club_id"])])[0]
    finally:
        conn.close()


@router.patch("/signalements/{sid}")
def suivre(sid: int, data: SuiviModel, u: dict = Depends(exiger("entraineur"))):
    """Statut et réponse (« Filet changé ») ; réponse vide : effacée."""
    champs = {k: getattr(data, k) for k in data.model_fields_set}
    if "statut" in champs and data.statut is None:
        raise HTTPException(status_code=400, detail="Statut obligatoire.")
    if "reponse" in champs:
        champs["reponse"] = data.reponse or None
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        _signalement(cursor, sid, u["club_id"])
        if champs:
            cursor.execute(f"UPDATE signalements SET {', '.join(f'{k} = ?' for k in champs)}, traite_par = ?, maj_le = ? "
                           "WHERE id = ?", (*champs.values(), u["id"], push.horodatage(), sid))
            conn.commit()
        return _vue(cursor, u, [_signalement(cursor, sid, u["club_id"])])[0]
    finally:
        conn.close()


@router.delete("/signalements/{sid}")
def retirer(sid: int, u: dict = Depends(utilisateur_courant)):
    """Son auteur tant que personne ne l'a pris en charge ; le bureau et l'admin à tout moment."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        x = _signalement(cursor, sid, u["club_id"])
        if not a_le_role(u, "bureau"):
            if x["auteur_id"] != u["id"]:
                raise HTTPException(status_code=403, detail="Action réservée : auteur du signalement, bureau ou admin.")
            if x["statut"] != "ouvert":
                raise HTTPException(status_code=409, detail="Déjà pris en charge : il ne peut plus être retiré.")
        cursor.execute("DELETE FROM signalements WHERE id = ?", (sid,))
        conn.commit()
    finally:
        conn.close()
    return {"status": "supprimé"}
