"""Salle ouverte (fin du lot 7) : un porteur de clé, désigné par le bureau, indique que la salle est ouverte, ou qu'il n'y
a pas d'entraînement ce soir. L'état ne vaut que pour la journée (heure de Paris) ; sans état, la salle est ouverte
comme d'habitude les jours du club. Affiché sur l'accueil, sans notification (décision de Gabriel du 12/11/2026)."""
from typing import Annotated, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, StrictBool, StringConstraints

import entrainements as ent
import push
from database import get_db_connection, one, rows
from securite import a_le_role, exiger, utilisateur_courant

router = APIRouter()


class EtatModel(BaseModel):
    statut: Literal["ouverte", "fermee"]
    message: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]] = None


class PorteurModel(BaseModel):
    porte_cle: StrictBool


def annonceur(u: dict) -> bool:
    return bool(u.get("porte_cle")) or a_le_role(u, "bureau")


def etat_du_jour(cursor, club_id: int) -> Optional[dict]:
    cursor.execute("""SELECT s.statut, s.message, s.le, u.prenom, u.nom FROM salle_etats s
        LEFT JOIN utilisateurs u ON u.id = s.par WHERE s.club_id = ? AND s.jour = ?""",
                   (club_id, ent.aujourdhui().isoformat()))
    e = one(cursor)
    if e is None:
        return None
    return {"statut": e["statut"], "message": e["message"], "le": e["le"],
            "par": push.nom_court(e["prenom"], e["nom"]) if e["prenom"] else "Ancien membre"}


def _vue(cursor, u: dict) -> dict:
    res = {"etat": etat_du_jour(cursor, u["club_id"]), "annoncer": annonceur(u), "gerer": a_le_role(u, "bureau")}
    if res["gerer"]:
        cursor.execute("SELECT id, prenom, nom FROM utilisateurs WHERE club_id = ? AND actif = 1 AND porte_cle = 1 "
                       "ORDER BY LOWER(prenom), LOWER(nom), id", (u["club_id"],))
        res["porteurs"] = rows(cursor)
    return res


@router.get("/salle")
def lire_salle(u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    try:
        return _vue(conn.cursor(), u)
    finally:
        conn.close()


@router.post("/salle")
def annoncer(data: EtatModel, u: dict = Depends(utilisateur_courant)):
    """« Salle ouverte » ou « pas d'entraînement ce soir », pour aujourd'hui (remplace l'état du jour)."""
    if not annonceur(u):
        raise HTTPException(status_code=403, detail="Action réservée : porteurs de clé et bureau.")
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("INSERT INTO salle_etats (club_id, jour, statut, message, par, le) VALUES (?, ?, ?, ?, ?, ?) "
                       "ON CONFLICT (club_id, jour) DO UPDATE SET statut = excluded.statut, message = excluded.message, "
                       "par = excluded.par, le = excluded.le",
                       (u["club_id"], ent.aujourdhui().isoformat(), data.statut, data.message or None, u["id"],
                        push.horodatage()))
        conn.commit()
        return _vue(cursor, u)
    finally:
        conn.close()


@router.delete("/salle")
def effacer(u: dict = Depends(utilisateur_courant)):
    """Retour à « comme d'habitude » pour aujourd'hui."""
    if not annonceur(u):
        raise HTTPException(status_code=403, detail="Action réservée : porteurs de clé et bureau.")
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM salle_etats WHERE club_id = ? AND jour = ?", (u["club_id"], ent.aujourdhui().isoformat()))
        conn.commit()
        return _vue(cursor, u)
    finally:
        conn.close()


@router.put("/salle/porteurs/{utilisateur_id}")
def porteur(utilisateur_id: int, data: PorteurModel, u: dict = Depends(exiger("bureau"))):
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("UPDATE utilisateurs SET porte_cle = ? WHERE id = ? AND club_id = ? AND actif = 1",
                       (int(data.porte_cle), utilisateur_id, u["club_id"]))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Compte introuvable.")
        conn.commit()
        return _vue(cursor, u)
    finally:
        conn.close()
