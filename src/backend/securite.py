"""Comptes : mots de passe, jetons JWT, rôles, limitation des tentatives et journal de sécurité.

Variables d'environnement :
- JWT_SECRET    : clé de signature des jetons, 32 caractères au moins (obligatoire en production : protections.py) ;
- ADMIN_EMAIL   : le compte de cet e-mail devient admin tant que le club n'a aucun admin actif ;
- BCRYPT_ROUNDS : coût bcrypt (12 par défaut et au moins en production, 4 dans les tests) ;
- IP_ENTETES    : en-têtes qui portent l'adresse du client, par ordre de confiance (par défaut
                  « cf-connecting-ip,true-client-ip » : Render est derrière Cloudflare, qui réécrit CF-Connecting-IP).
"""
import ipaddress
import os
import secrets
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Deque, Dict, List, Optional, Tuple

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

import journal
import push
from database import get_db_connection, one

ROLES = ("membre", "entraineur", "bureau", "admin")
RANG = {r: i for i, r in enumerate(ROLES)}
LIBELLES = {"membre": "membre", "entraineur": "entraîneur", "bureau": "bureau", "admin": "admin"}

ALGO = "HS256"
DUREE_JETON = timedelta(days=30)
DUREE_MDP_TEMP = timedelta(hours=72)
TEMP_EXPIRE = "Mot de passe temporaire expiré : demandes-en un nouveau à un administrateur."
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


def fin_mdp_temporaire() -> str:
    return push.horodatage(push.maintenant() + DUREE_MDP_TEMP)


def mdp_temp_expire(u: dict) -> bool:
    """Mot de passe temporaire périmé (72 h) : il n'ouvre plus de session et les siennes sont refusées."""
    fin = u.get("mdp_temp_expire")
    return bool(u.get("doit_changer_mdp")) and bool(fin) and fin < push.horodatage()


# ---------------------------------------------------------------------------
# Jetons
# ---------------------------------------------------------------------------
def creer_jeton(utilisateur_id: int, version: int) -> str:
    maintenant = datetime.now(timezone.utc)
    payload = {"sub": str(utilisateur_id), "ver": version, "iat": maintenant, "exp": maintenant + DUREE_JETON}
    return jwt.encode(payload, JWT_SECRET, algorithm=ALGO)


def sujet(jeton: str) -> Optional[int]:
    """Compte d'un jeton signé et non expiré, sans requête SQL (limitation du débit), sinon None."""
    try:
        return int(jwt.decode(jeton, JWT_SECRET, algorithms=[ALGO], options={"require": ["exp", "sub"]})["sub"])
    except (jwt.PyJWTError, ValueError, TypeError, KeyError):
        return None


def _refus(detail: str) -> HTTPException:
    return HTTPException(status_code=401, detail=detail, headers={"WWW-Authenticate": "Bearer"})


_bearer = HTTPBearer(auto_error=False)
AVANT_MDP = {("GET", "/moi"), ("POST", "/moi/mdp"), ("GET", "/club")}


def utilisateur_courant(
    request: Request, cred: Optional[HTTPAuthorizationCredentials] = Depends(_bearer)
) -> dict:
    """Compte actif derrière l'en-tête « Authorization: Bearer <jeton> » (401 sinon).
    Mot de passe temporaire : seules les routes de AVANT_MDP restent ouvertes (403), et 72 heures au plus (401)."""
    if cred is None:
        raise _refus("Connexion requise.")
    try:
        payload = jwt.decode(cred.credentials, JWT_SECRET, algorithms=[ALGO], options={"require": ["exp", "sub"]})
        utilisateur_id = int(payload["sub"])
    except jwt.ExpiredSignatureError:
        raise _refus("Session expirée : reconnecte-toi.")
    except (jwt.PyJWTError, ValueError):
        journaliser("jeton_invalide", request)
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
    if u["doit_changer_mdp"]:
        if mdp_temp_expire(u):
            raise _refus(TEMP_EXPIRE)
        # Chemin réellement routé : request.url se reconstruit à partir de l'en-tête Host, que le client choisit
        if (request.method, request.scope["path"]) not in AVANT_MDP:
            raise HTTPException(status_code=403, detail="Change ton mot de passe temporaire avant de continuer.")
    return u


def a_le_role(u: dict, role_min: str) -> bool:
    return RANG.get(u["role"], 0) >= RANG[role_min]


def exiger(role_min: str):
    """Dépendance FastAPI : compte connecté d'au moins ce rôle (403 sinon, inscrit au journal)."""

    def dependance(request: Request, u: dict = Depends(utilisateur_courant)) -> dict:
        if not a_le_role(u, role_min):
            journaliser("refus_droits", request, utilisateur_id=u["id"], detail=f"{request.method} {request.scope['path']}")
            raise HTTPException(status_code=403, detail=f"Action réservée : {LIBELLES[role_min]}.")
        return u

    return dependance


# ---------------------------------------------------------------------------
# Adresse du client et journal
# ---------------------------------------------------------------------------
ENTETES_IP = tuple(e.strip().lower() for e in (os.getenv("IP_ENTETES") or "cf-connecting-ip,true-client-ip").split(",")
                   if e.strip())


def adresse_ip(request: Request) -> str:
    """Premier en-tête de ENTETES_IP présent, posé par le proxy ; à défaut (développement), la première valeur de
    X-Forwarded-For, puis l'adresse de la connexion."""
    for entete in ENTETES_IP:
        valeur = request.headers.get(entete, "").strip()
        if valeur:
            return valeur[:64]
    transmis = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if transmis:
        return transmis[:64]
    return request.client.host if request.client else "inconnue"


def journaliser(type_: str, request: Optional[Request] = None, **kw):
    journal.noter(type_, adresse_ip(request) if request is not None else None, **kw)


# ---------------------------------------------------------------------------
# Limitation des tentatives (en mémoire, une instance) : échecs des 15 dernières minutes, par sorte de clé.
# Connexion : 10 par couple (e-mail, adresse), 50 par e-mail, 60 par adresse ; un tiers ne bloque donc plus le
# titulaire d'un compte avec dix mauvais mots de passe, et le Wi-Fi du gymnase garde de la marge.
# ---------------------------------------------------------------------------
FENETRE = 15 * 60
MAX_CLES = 5000
SEUILS = {"couple": 10, "email": 50, "ip": 60, "code": 10, "tache": 10, "compte": 10}
FAMILLES = {"connexion": ("couple", "email", "ip"), "code": ("code",), "tache": ("tache",), "compte": ("compte",)}
TROP = "Trop de tentatives. Réessaie dans quelques minutes."
_echecs: Dict[str, Dict[str, Deque[float]]] = {sorte: {} for sorte in SEUILS}
_verrou = threading.Lock()

Cles = List[Tuple[str, str]]


def _ip_cle(request: Request) -> str:
    """Une adresse IPv6 compte pour son préfixe /64 : un seul client en possède des milliards."""
    ip = adresse_ip(request)
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    return str(ipaddress.ip_network(f"{a}/64", strict=False)) if a.version == 6 else ip


def _cles(request: Request, famille: str, cle: str) -> Cles:
    ip = _ip_cle(request)
    valeurs = {"couple": f"{cle}|{ip}", "email": cle, "ip": ip, "code": ip, "tache": ip, "compte": cle}
    return [(sorte, valeurs[sorte]) for sorte in FAMILLES[famille] if valeurs[sorte]]


def _recents(file: Deque[float], t: float) -> int:
    while file and t - file[0] > FENETRE:
        file.popleft()
    return len(file)


def _depasse(cles: Cles, t: float) -> bool:
    return any(_recents(_echecs[s].get(v, deque()), t) >= SEUILS[s] for s, v in cles)


def _ajouter(cles: Cles, t: float):
    for sorte, v in cles:
        table = _echecs[sorte]
        if v not in table and len(table) >= MAX_CLES:
            for vieille in [c for c, f in table.items() if not _recents(f, t)]:
                del table[vieille]
            # Mémoire bornée : on oublie d'abord les compteurs les moins chargés, pas celui d'un compte visé
            while len(table) >= MAX_CLES:
                del table[min(table, key=lambda c: (len(table[c]), table[c][-1]))]
        table.setdefault(v, deque(maxlen=SEUILS[sorte])).append(t)


def _bloque(request: Request, famille: str):
    journaliser("connexion_bloquee", request, detail=famille)
    raise HTTPException(status_code=429, detail=TROP)


def verifier_limite(request: Request, cle: str = "", famille: str = "connexion"):
    """429 si l'une des clés de la famille a trop d'échecs récents."""
    with _verrou:
        trop = _depasse(_cles(request, famille, cle), time.monotonic())
    if trop:
        _bloque(request, famille)


def noter_echec(request: Request, cle: str = "", famille: str = "connexion"):
    with _verrou:
        _ajouter(_cles(request, famille, cle), time.monotonic())


def reserver(request: Request, cle: str = "", famille: str = "connexion") -> Cles:
    """Vérifie et compte d'avance une tentative, d'un seul geste : des requêtes simultanées ne passent pas toutes
    sous le seuil. liberer() retire la tentative quand elle réussit."""
    cles = _cles(request, famille, cle)
    with _verrou:
        t = time.monotonic()
        trop = _depasse(cles, t)
        if not trop:
            _ajouter(cles, t)
    if trop:
        _bloque(request, famille)
    return cles


def liberer(cles: Cles):
    with _verrou:
        for sorte, v in cles:
            file = _echecs[sorte].get(v)
            if file:
                file.pop()
                if not file:
                    del _echecs[sorte][v]


def reinitialiser_limite():
    with _verrou:
        for table in _echecs.values():
            table.clear()
