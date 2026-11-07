"""Comptes : mots de passe, jetons JWT, rôles et limitation des tentatives.

Variables d'environnement :
- JWT_SECRET    : clé de signature des jetons (absente : clé aléatoire, sessions perdues au redémarrage) ;
- ADMIN_EMAIL   : le compte de cet e-mail devient admin tant que le club n'a aucun admin actif ;
- BCRYPT_ROUNDS : coût bcrypt (12 par défaut, 4 dans les tests).
"""
import os
import secrets
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Deque, Dict, List, Optional

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from database import get_db_connection, one

ROLES = ("membre", "entraineur", "bureau", "admin")
RANG = {r: i for i, r in enumerate(ROLES)}
LIBELLES = {"membre": "membre", "entraineur": "entraîneur", "bureau": "bureau", "admin": "admin"}

ALGO = "HS256"
DUREE_JETON = timedelta(days=30)
BCRYPT_ROUNDS = int(os.getenv("BCRYPT_ROUNDS") or 12)
JWT_SECRET = os.getenv("JWT_SECRET") or ""
if not JWT_SECRET:
    JWT_SECRET = secrets.token_urlsafe(48)
    print("[securite] ATTENTION : JWT_SECRET absente, clé aléatoire générée (sessions perdues au redémarrage).")


def admin_email() -> str:
    return (os.getenv("ADMIN_EMAIL") or "").strip().lower()


def est_admin_email(email: str) -> bool:
    return bool(admin_email()) and email.strip().lower() == admin_email()


# ---------------------------------------------------------------------------
# Mots de passe (bcrypt n'utilise que les 72 premiers octets)
# ---------------------------------------------------------------------------
def hacher(mdp: str) -> str:
    return bcrypt.hashpw(mdp.encode()[:72], bcrypt.gensalt(BCRYPT_ROUNDS)).decode()


def verifier(mdp: str, mdp_hash: Optional[str]) -> bool:
    if not mdp_hash:
        return False
    try:
        return bcrypt.checkpw(mdp.encode()[:72], mdp_hash.encode())
    except ValueError:
        return False


_faux_hash: Optional[str] = None


def verifier_factice(mdp: str):
    """Même durée de réponse qu'un compte existant (évite de deviner les e-mails inscrits)."""
    global _faux_hash
    if _faux_hash is None:
        _faux_hash = hacher(secrets.token_hex(8))
    verifier(mdp, _faux_hash)


def normaliser_code(code: str) -> str:
    """Code club insensible aux espaces autour et à la casse (saisie au clavier du téléphone)."""
    return code.strip().upper()


def mdp_temporaire(longueur: int = 10) -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"  # sans 0 O 1 l I
    while True:
        mdp = "".join(secrets.choice(alphabet) for _ in range(longueur))
        if any(ch.isdigit() for ch in mdp) and any(ch.isalpha() for ch in mdp):
            return mdp


# ---------------------------------------------------------------------------
# Jetons
# ---------------------------------------------------------------------------
def creer_jeton(utilisateur_id: int, version: int) -> str:
    payload = {"sub": str(utilisateur_id), "ver": version, "exp": datetime.now(timezone.utc) + DUREE_JETON}
    return jwt.encode(payload, JWT_SECRET, algorithm=ALGO)


def _refus(detail: str) -> HTTPException:
    return HTTPException(status_code=401, detail=detail, headers={"WWW-Authenticate": "Bearer"})


_bearer = HTTPBearer(auto_error=False)
AVANT_MDP = {("GET", "/moi"), ("POST", "/moi/mdp"), ("GET", "/club")}


def utilisateur_courant(
    request: Request, cred: Optional[HTTPAuthorizationCredentials] = Depends(_bearer)
) -> dict:
    """Compte actif derrière l'en-tête « Authorization: Bearer <jeton> » (401 sinon).
    Mot de passe temporaire : seules les routes de AVANT_MDP restent ouvertes (403 sinon)."""
    if cred is None:
        raise _refus("Connexion requise.")
    try:
        payload = jwt.decode(cred.credentials, JWT_SECRET, algorithms=[ALGO], options={"require": ["exp", "sub"]})
        utilisateur_id = int(payload["sub"])
    except jwt.ExpiredSignatureError:
        raise _refus("Session expirée : reconnecte-toi.")
    except (jwt.PyJWTError, ValueError):
        raise _refus("Session invalide : reconnecte-toi.")
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM utilisateurs WHERE id = ?", (utilisateur_id,))
        u = one(cursor)
    finally:
        conn.close()
    if not u or not u["actif"]:
        raise _refus("Compte introuvable ou désactivé.")
    if payload.get("ver") != u["jeton_version"]:
        raise _refus("Session expirée : reconnecte-toi.")
    if u["doit_changer_mdp"] and (request.method, request.url.path) not in AVANT_MDP:
        raise HTTPException(status_code=403, detail="Change ton mot de passe temporaire avant de continuer.")
    return u


def a_le_role(u: dict, role_min: str) -> bool:
    return RANG.get(u["role"], 0) >= RANG[role_min]


def exiger(role_min: str):
    """Dépendance FastAPI : compte connecté d'au moins ce rôle (403 sinon)."""

    def dependance(u: dict = Depends(utilisateur_courant)) -> dict:
        if not a_le_role(u, role_min):
            raise HTTPException(status_code=403, detail=f"Action réservée : {LIBELLES[role_min]}.")
        return u

    return dependance


# ---------------------------------------------------------------------------
# Limitation des tentatives (en mémoire, par adresse IP et par e-mail de connexion)
# ---------------------------------------------------------------------------
MAX_ECHECS = 10
FENETRE = 15 * 60
MAX_CLES = 5000
_echecs: Dict[str, Deque[float]] = {}
_verrou = threading.Lock()


def adresse_ip(request: Request) -> str:
    """Render (derrière Cloudflare) pose True-Client-IP et CF-Connecting-IP ; la première valeur
    de X-Forwarded-For, elle, peut venir du client : ce n'est qu'un repli (développement)."""
    for entete in ("true-client-ip", "cf-connecting-ip"):
        valeur = request.headers.get(entete, "").strip()
        if valeur:
            return valeur[:64]
    transmis = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if transmis:
        return transmis[:64]
    return request.client.host if request.client else "inconnue"


def _cles(request: Request, email: str) -> List[str]:
    return [f"ip:{adresse_ip(request)}"] + ([f"email:{email}"] if email else [])


def _recents(cle: str, maintenant: float) -> int:
    file = _echecs.get(cle)
    while file and maintenant - file[0] > FENETRE:
        file.popleft()
    if not file:
        _echecs.pop(cle, None)
        return 0
    return len(file)


def _purger(maintenant: float):
    """Mémoire bornée : compteurs expirés retirés, puis les plus anciens si c'est encore plein."""
    for cle in [c for c, file in _echecs.items() if maintenant - file[-1] > FENETRE]:
        del _echecs[cle]
    while len(_echecs) >= MAX_CLES:
        del _echecs[next(iter(_echecs))]


def verifier_limite(request: Request, email: str = ""):
    """429 si l'adresse IP, ou l'e-mail (normalisé) de connexion, a trop d'échecs récents."""
    with _verrou:
        maintenant = time.monotonic()
        if any(_recents(cle, maintenant) >= MAX_ECHECS for cle in _cles(request, email)):
            raise HTTPException(status_code=429, detail="Trop de tentatives. Réessaie dans quelques minutes.")


def noter_echec(request: Request, email: str = ""):
    with _verrou:
        maintenant = time.monotonic()
        for cle in _cles(request, email):
            _recents(cle, maintenant)
            if cle not in _echecs and len(_echecs) >= MAX_CLES:
                _purger(maintenant)
            _echecs.setdefault(cle, deque(maxlen=MAX_ECHECS)).append(maintenant)


def reinitialiser_limite():
    with _verrou:
        _echecs.clear()
