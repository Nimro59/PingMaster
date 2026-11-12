"""Tenues du club (fin du lot 7) : maillot et short dessinés par l'application à partir d'un modèle (couleurs, motif,
col, texte), pour la tenue actuelle et les anciennes. Ni photo ni commande : les tenues sont comprises dans la licence
(décision de Gabriel du 12/11/2026) ; c'est de la modélisation et de la visualisation."""
import json
from typing import Annotated, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, StringConstraints

import push
from database import get_db_connection, insert, one, rows
from securite import exiger, utilisateur_courant

router = APIRouter(dependencies=[Depends(utilisateur_courant)])

Hex = Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")]
Nom = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Periode = Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)]
CHAMPS = "id, nom, periode, actuelle, modele"


class Maillot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fond: Hex
    manches: Hex
    col: Hex
    col_forme: Literal["rond", "v", "polo"] = "rond"
    motif: Literal["uni", "bande", "diagonale", "rayures", "cotes", "epaules", "degrade"] = "uni"
    motif_couleur: Hex
    texte: Annotated[str, StringConstraints(strip_whitespace=True, max_length=24)] = ""
    texte_couleur: Hex


class Short(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fond: Hex
    motif: Literal["uni", "bande", "cotes"] = "uni"
    motif_couleur: Hex


class Modele(BaseModel):
    model_config = ConfigDict(extra="forbid")
    maillot: Maillot
    short: Short


class TenueModel(BaseModel):
    nom: Nom
    periode: Optional[Periode] = None
    actuelle: bool = False
    modele: Modele


class TenueModif(BaseModel):
    nom: Optional[Nom] = None
    periode: Optional[Periode] = None
    actuelle: Optional[bool] = None
    modele: Optional[Modele] = None


def _tenue(t: dict) -> dict:
    return {**t, "actuelle": bool(t["actuelle"]), "modele": json.loads(t["modele"])}


def _lire(cursor, tenue_id: int, club_id: int) -> dict:
    cursor.execute(f"SELECT {CHAMPS} FROM tenues WHERE id = ? AND club_id = ?", (tenue_id, club_id))
    t = one(cursor)
    if t is None:
        raise HTTPException(status_code=404, detail="Tenue introuvable.")
    return _tenue(t)


@router.get("/tenues")
def lister_tenues(u: dict = Depends(utilisateur_courant)):
    """Tenues actuelles d'abord, puis les anciennes, de la période la plus récente à la plus ancienne."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(f"SELECT {CHAMPS} FROM tenues WHERE club_id = ? "
                       "ORDER BY actuelle DESC, periode IS NULL, periode DESC, id DESC", (u["club_id"],))
        return [_tenue(t) for t in rows(cursor)]
    finally:
        conn.close()


@router.post("/tenues")
def ajouter_tenue(data: TenueModel, u: dict = Depends(exiger("bureau"))):
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        tid = insert(cursor, "INSERT INTO tenues (club_id, nom, periode, actuelle, modele, maj_le) VALUES (?, ?, ?, ?, ?, ?)",
                     (u["club_id"], data.nom, data.periode or None, int(data.actuelle),
                      json.dumps(data.modele.model_dump(), ensure_ascii=False), push.horodatage()))
        conn.commit()
        return _lire(cursor, tid, u["club_id"])
    finally:
        conn.close()


@router.patch("/tenues/{tenue_id}")
def modifier_tenue(tenue_id: int, data: TenueModif, u: dict = Depends(exiger("bureau"))):
    """Champs envoyés seulement ; « periode » vide l'efface."""
    champs = {k: getattr(data, k) for k in data.model_fields_set}
    if "modele" in champs:
        if data.modele is None:
            raise HTTPException(status_code=400, detail="Le dessin de la tenue est obligatoire.")
        champs["modele"] = json.dumps(data.modele.model_dump(), ensure_ascii=False)
    if "nom" in champs and data.nom is None:
        raise HTTPException(status_code=400, detail="Le nom de la tenue est obligatoire.")
    if "actuelle" in champs:
        champs["actuelle"] = int(bool(data.actuelle))
    if "periode" in champs:
        champs["periode"] = data.periode or None
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        _lire(cursor, tenue_id, u["club_id"])
        if champs:
            champs["maj_le"] = push.horodatage()
            cursor.execute(f"UPDATE tenues SET {', '.join(f'{k} = ?' for k in champs)} WHERE id = ?",
                           (*champs.values(), tenue_id))
            conn.commit()
        return _lire(cursor, tenue_id, u["club_id"])
    finally:
        conn.close()


@router.delete("/tenues/{tenue_id}")
def supprimer_tenue(tenue_id: int, u: dict = Depends(exiger("bureau"))):
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        _lire(cursor, tenue_id, u["club_id"])
        cursor.execute("DELETE FROM tenues WHERE id = ?", (tenue_id,))
        conn.commit()
    finally:
        conn.close()
    return {"status": "supprimé"}
