"""Données de la FFTT en pages publiques, sans compte (CGU de l'API, art. 3) : joueurs du club par points et fiche FFTT
de chacun. Limitées au club ; un joueur y est désigné par son identifiant FFTT, jamais par son numéro de licence.
Interrupteur et état de l'accès pour l'admin."""
from fastapi import APIRouter, Depends, HTTPException, Path, Request
from pydantic import BaseModel

import smartping
from comptes import club_public
from database import get_db_connection
from fftt import phase_de
from routers.joueurs import par_points, phase_json
from routers.licencies import aujourdhui
from securite import exiger, journaliser

router = APIRouter()

CLUB_PUBLIC = 1  # club unique : le multi-club n'est pas exposé
PUBLICS = ("id", "prenom", "nom", "points", "clt", "categorie", "sexe", "classe", "progression")


class InterrupteurModel(BaseModel):
    coupe: bool


@router.get("/public/joueurs")
def joueurs_publics():
    """Licenciés du club dont la licence est validée cette saison, par points (sans points en dernier)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        club = club_public(cursor, CLUB_PUBLIC)["nom"]
        liste, recu = smartping.licencies(cursor, CLUB_PUBLIC)
    except smartping.Indisponible as e:
        raise HTTPException(status_code=503, detail=str(e)) from None
    finally:
        conn.close()
    actifs = sorted((o for o in liste if o["actif"]), key=lambda o: (*par_points(o), o["nom"], o["prenom"]))
    return {"club": club, "source": "FFTT", "maj": recu, "phase": phase_json(phase_de(aujourdhui())),
            "joueurs": [{k: o[k] for k in PUBLICS} for o in actifs]}


@router.get("/public/joueurs/{ident}")
def fiche_publique(ident: str = Path(pattern=r"^\d{1,12}$")):
    """Fiche FFTT : points (mensuels, officiels, début de saison), classement, rangs, points par phase, parties."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        club = club_public(cursor, CLUB_PUBLIC)["nom"]
        f = smartping.fiche(cursor, CLUB_PUBLIC, ident)
    except smartping.Indisponible as e:
        raise HTTPException(status_code=503, detail=str(e)) from None
    except LookupError:
        raise HTTPException(status_code=404, detail="Joueur introuvable parmi les licenciés du club.") from None
    finally:
        conn.close()
    return {**f, "club": club, "source": "FFTT", "phase": phase_json(phase_de(aujourdhui()))}


@router.get("/admin/fftt")
def etat_fftt(u: dict = Depends(exiger("admin"))):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        return {**smartping.etat(cursor), "numero": smartping.numero_club(cursor, u["club_id"]) is not None}
    finally:
        conn.close()


@router.put("/admin/fftt")
def interrupteur(data: InterrupteurModel, request: Request, u: dict = Depends(exiger("admin"))):
    """Coupé : plus aucun appel à la FFTT et cache vidé sur-le-champ, sans redéploiement (dossier, §8.2)."""
    smartping.couper(data.coupe)
    journaliser("fftt_coupe", request, utilisateur_id=u["id"], detail="coupées" if data.coupe else "rétablies")
    return etat_fftt(u)
