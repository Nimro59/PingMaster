"""Notifications push : appareils (jetons Expo des téléphones Android, abonnements Web Push des navigateurs),
préférences par catégorie, notification d'essai.

Jeton et abonnement ne sont jamais renvoyés ni écrits dans le journal. Présence, longueur et format sont vérifiés
dans les routes : une erreur 422 de pydantic recopierait dans la réponse le corps reçu, jeton compris.
"""
import json
import re
from typing import Any, Optional

from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, StrictBool

import push
from database import get_db_connection
from securite import a_le_role, adresse_ip, utilisateur_courant

router = APIRouter()

# Entre les crochets : ASCII imprimable, sans espace ni « ] ». Un caractère de contrôle (NUL) ou un demi-caractère
# UTF-16 ferait échouer l'écriture en base (500) au lieu du refus ou de la réponse toujours identique du retrait
JETON = re.compile(r"Expo(nent)?PushToken\[[\x21-\x5c\x5e-\x7e]{1,200}\]")
# Adresse d'envoi d'un navigateur : seulement les services Web Push de Chrome, Firefox, Safari (iPhone compris) et Edge.
# Le serveur écrit à cette adresse : jamais à une machine choisie par qui s'abonne
WEB = re.compile(r"https://(fcm\.googleapis\.com|updates\.push\.services\.mozilla\.com|web\.push\.apple\.com"
                 r"|[a-z0-9-]{1,63}\.notify\.windows\.com)/[\x21-\x5b\x5d-\x7e]{1,900}")
B64 = re.compile(r"[A-Za-z0-9_-]{1,120}={0,2}")
MAX_JETON = 1024
MAX_APPAREILS = 10
INVALIDE = "Jeton de notification invalide."


class AppareilModel(BaseModel):
    token: Optional[str] = None
    plateforme: Optional[str] = None
    cles: Any = None


class RetraitModel(BaseModel):
    token: Optional[str] = None


class PrefModel(BaseModel):
    active: StrictBool


def _pref(cat: push.Categorie, active: bool) -> dict:
    return {"categorie": cat.code, "libelle": cat.libelle, "active": active}


def _categories(u: dict):
    """Catégories que ce compte voit et règle (les alertes de sécurité : admins seulement)."""
    return [c for c in push.CATEGORIES if a_le_role(u, c.role)]


def _connu(token: Optional[str]) -> bool:
    return token is not None and len(token) <= MAX_JETON and bool(JETON.fullmatch(token) or WEB.fullmatch(token))


def _cles(cles: Any) -> Optional[str]:
    """JSON des clés d'un abonnement si ce sont celles d'un navigateur : point P-256 (65 octets) et secret de 16 octets."""
    if not isinstance(cles, dict) or set(cles) != {"p256dh", "auth"}:
        return None
    p256dh, auth = cles["p256dh"], cles["auth"]
    if not all(isinstance(c, str) and B64.fullmatch(c) for c in (p256dh, auth)):
        return None
    try:
        point, secret = push.b64(p256dh), push.b64(auth)
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), point)
    except ValueError:
        return None
    return json.dumps({"p256dh": p256dh, "auth": auth}) if len(point) == 65 and len(secret) == 16 else None


@router.get("/moi/notifications/web")
def cle_web(u: dict = Depends(utilisateur_courant)):
    """Clé publique VAPID que le navigateur associe à son abonnement (applicationServerKey)."""
    vapid = push.cle_vapid()
    if vapid is None:
        raise HTTPException(status_code=503, detail="Notifications web pas encore activées sur le serveur.")
    return {"cle": vapid[1]}


@router.post("/moi/appareils")
def enregistrer_appareil(data: AppareilModel, u: dict = Depends(utilisateur_courant)):
    """Enregistre ou rafraîchit ce téléphone (jeton Expo) ou ce navigateur (abonnement Web Push). Un appareil déjà
    connu passe au compte connecté (autre compte sur le même appareil), avec la version de sa session.
    10 appareils au plus par compte : les plus anciens sont effacés."""
    forme = {"android": JETON, "web": WEB}.get(data.plateforme or "")
    if data.token is None or len(data.token) > MAX_JETON or not (forme or JETON).fullmatch(data.token):
        raise HTTPException(status_code=422, detail=INVALIDE)
    if forme is None:
        raise HTTPException(status_code=422, detail="Plateforme non prise en charge : android ou web.")
    cles = None
    if data.plateforme == "web":
        cles = _cles(data.cles)
        if cles is None:
            raise HTTPException(status_code=422, detail="Clés de notification invalides.")
    t = push.horodatage()
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO appareils (utilisateur_id, expo_token, plateforme, cles, version, actif, cree_le, maj_le) "
            "VALUES (?, ?, ?, ?, ?, 1, ?, ?) ON CONFLICT (expo_token) DO UPDATE SET "
            "utilisateur_id = excluded.utilisateur_id, plateforme = excluded.plateforme, cles = excluded.cles, "
            "version = excluded.version, actif = 1, maj_le = excluded.maj_le",
            (u["id"], data.token, data.plateforme, cles, u["jeton_version"], t, t),
        )
        cursor.execute("SELECT id FROM appareils WHERE utilisateur_id = ? ORDER BY maj_le DESC, id DESC", (u["id"],))
        push.effacer_appareils(cursor, [r[0] for r in cursor.fetchall()][MAX_APPAREILS:])
        conn.commit()
    finally:
        conn.close()
    return {"status": "enregistré"}


@router.post("/appareils/retrait")
def retirer_appareil(data: RetraitModel, request: Request):
    """Sans session (déconnexion, autorisation retirée) : qui détient le jeton Expo ou l'adresse d'un navigateur peut
    déjà lui écrire, le retirer ne donne aucun droit de plus. Réponse identique pour un jeton connu, inconnu ou mal formé."""
    if data.token is None or len(data.token) > MAX_JETON:
        raise HTTPException(status_code=422, detail=INVALIDE)
    if not push.RETRAIT.prendre(adresse_ip(request)):
        raise HTTPException(status_code=429, detail="Trop de demandes. Réessaie plus tard.")
    if _connu(data.token):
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
    return [_pref(c, choix.get(c.code, c.defaut)) for c in _categories(u)]


@router.put("/moi/notifications/{categorie}")
def modifier_preference(categorie: str, data: PrefModel, u: dict = Depends(utilisateur_courant)):
    cat = next((c for c in _categories(u) if c.code == categorie), None)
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
