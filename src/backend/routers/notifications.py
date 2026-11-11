"""Notifications push : téléphones (jetons Expo), préférences par catégorie, notification d'essai.

Le jeton Expo n'est jamais renvoyé ni écrit dans le journal. Présence, longueur et format du jeton sont vérifiés
dans les routes : une erreur 422 de pydantic recopierait dans la réponse le corps reçu, jeton compris.
"""
import re
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, StrictBool

import push
from database import get_db_connection
from securite import adresse_ip, utilisateur_courant

router = APIRouter()

# Entre les crochets : ASCII imprimable, sans espace ni « ] ». Un caractère de contrôle (NUL) ou un demi-caractère
# UTF-16 ferait échouer l'écriture en base (500) au lieu du refus ou de la réponse toujours identique du retrait
JETON = re.compile(r"Expo(nent)?PushToken\[[\x21-\x5c\x5e-\x7e]{1,200}\]")
MAX_JETON = 255
MAX_APPAREILS = 10
PLATEFORMES = ("android",)
INVALIDE = "Jeton de notification invalide."


class AppareilModel(BaseModel):
    token: Optional[str] = None
    plateforme: Optional[str] = None


class RetraitModel(BaseModel):
    token: Optional[str] = None


class PrefModel(BaseModel):
    active: StrictBool


def _pref(cat: push.Categorie, active: bool) -> dict:
    return {"categorie": cat.code, "libelle": cat.libelle, "active": active}


@router.post("/moi/appareils")
def enregistrer_appareil(data: AppareilModel, u: dict = Depends(utilisateur_courant)):
    """Enregistre ou rafraîchit ce téléphone. Un jeton déjà connu passe au compte connecté (autre compte sur le même
    téléphone), avec la version de sa session. 10 appareils au plus par compte : les plus anciens sont effacés."""
    if data.token is None or len(data.token) > MAX_JETON or not JETON.fullmatch(data.token):
        raise HTTPException(status_code=422, detail=INVALIDE)
    if data.plateforme not in PLATEFORMES:
        raise HTTPException(status_code=422, detail="Plateforme non prise en charge : android seulement.")
    t = push.horodatage()
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO appareils (utilisateur_id, expo_token, plateforme, version, actif, cree_le, maj_le) "
            "VALUES (?, ?, ?, ?, 1, ?, ?) ON CONFLICT (expo_token) DO UPDATE SET "
            "utilisateur_id = excluded.utilisateur_id, plateforme = excluded.plateforme, version = excluded.version, "
            "actif = 1, maj_le = excluded.maj_le",
            (u["id"], data.token, data.plateforme, u["jeton_version"], t, t),
        )
        cursor.execute("SELECT id FROM appareils WHERE utilisateur_id = ? ORDER BY maj_le DESC, id DESC", (u["id"],))
        push.effacer_appareils(cursor, [r[0] for r in cursor.fetchall()][MAX_APPAREILS:])
        conn.commit()
    finally:
        conn.close()
    return {"status": "enregistré"}


@router.post("/appareils/retrait")
def retirer_appareil(data: RetraitModel, request: Request):
    """Sans session (déconnexion, autorisation retirée) : qui détient le jeton Expo peut déjà écrire à ce téléphone,
    le retirer ne donne aucun droit de plus. Réponse identique pour un jeton connu, inconnu ou mal formé."""
    if data.token is None or len(data.token) > MAX_JETON:
        raise HTTPException(status_code=422, detail=INVALIDE)
    if not push.RETRAIT.prendre(adresse_ip(request)):
        raise HTTPException(status_code=429, detail="Trop de demandes. Réessaie plus tard.")
    if JETON.fullmatch(data.token):
        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT id FROM appareils WHERE expo_token = ?", (data.token,))
            push.effacer_appareils(cursor, [r[0] for r in cursor.fetchall()])
            conn.commit()
        finally:
            conn.close()
    return {"status": "retiré"}


@router.get("/moi/notifications")
def lire_preferences(u: dict = Depends(utilisateur_courant)):
    """Catégories dans l'ordre de l'écran ; sans choix enregistré, la valeur par défaut."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT categorie, active FROM preferences_notif WHERE utilisateur_id = ?", (u["id"],))
        choix = {r[0]: bool(r[1]) for r in cursor.fetchall()}
    finally:
        conn.close()
    return [_pref(c, choix.get(c.code, c.defaut)) for c in push.CATEGORIES]


@router.put("/moi/notifications/{categorie}")
def modifier_preference(categorie: str, data: PrefModel, u: dict = Depends(utilisateur_courant)):
    cat = next((c for c in push.CATEGORIES if c.code == categorie), None)
    if cat is None:
        raise HTTPException(status_code=404, detail="Catégorie inconnue.")
    conn = get_db_connection()
    try:
        conn.cursor().execute(
            "INSERT INTO preferences_notif (utilisateur_id, categorie, active) VALUES (?, ?, ?) "
            "ON CONFLICT (utilisateur_id, categorie) DO UPDATE SET active = excluded.active",
            (u["id"], cat.code, int(data.active)),
        )
        conn.commit()
    finally:
        conn.close()
    return _pref(cat, data.active)


@router.post("/moi/notifications/essai")
def notification_essai(u: dict = Depends(utilisateur_courant)):
    """Envoi immédiat à ses propres appareils, même catégories coupées, puis relecture des reçus environ 5 s après."""
    if not push.ESSAI.prendre(u["id"]):
        raise HTTPException(status_code=429, detail="Une notification d'essai par minute au plus.")
    return push.essai(u["club_id"], u["id"])
