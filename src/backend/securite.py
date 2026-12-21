"""Comptes : mots de passe, jetons JWT, rôles, limitation des tentatives et journal de sécurité.

Variables d'environnement :
- JWT_SECRET    : clé de signature des jetons, 32 caractères au moins (obligatoire en production : protections.py) ;
- ADMIN_EMAIL   : le compte de cet e-mail devient admin tant que le club n'a aucun admin actif ;
- BCRYPT_ROUNDS : coût bcrypt (12 par défaut et au moins en production, 4 dans les tests) ;
- IP_ENTETES    : en-têtes qui portent l'adresse du client, par ordre de confiance (par défaut
                  « cf-connecting-ip,true-client-ip » : Render est derrière Cloudflare, qui réécrit CF-Connecting-IP).
"""
import hashlib
import ipaddress
import itertools
import os
import secrets
import sys
import threading
import time
from collections import Counter, deque
from contextlib import contextmanager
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
BCRYPT_SIMULTANES, BCRYPT_ANONYMES = 3, 2
OCCUPE = "Serveur occupé : réessaie dans quelques secondes."
OCCUPEE = "pingmaster.occupe"  # marque, dans le scope ASGI, d'une requête refusée faute de place (protections.Debit)
_calculs = threading.BoundedSemaphore(BCRYPT_SIMULTANES)
_tenus: Dict[str, str] = {}  # places prises : « compte:12 » ou « ip:<source>#<n> » -> compte, discrete ou active
_numeros = itertools.count()
_fil = threading.local()


@contextmanager
def calcul(request: Optional[Request] = None, compte: Optional[int] = None):
    """Une place parmi les calculs bcrypt simultanés, sinon 429 immédiat, sans compter d'échec ni rien prélever sur le
    débit de la route (que l'app renvoie) : un afflux de mots de passe n'occupe que BCRYPT_SIMULTANES fils de l'API.
    `compte` : compte déjà prouvé (jeton d'appareil, session), qui prend une place à la fois et rejoint les anonymes
    au-delà de SEUILS["calcul"] calculs en 15 minutes.
    Une requête anonyme (inscription, connexion sans jeton d'appareil) n'a droit qu'à BCRYPT_ANONYMES places, et les
    sources actives (SEUILS["source"] calculs anonymes en 15 minutes, réussis ou non, d'une adresse IPv4 ou d'un réseau
    IPv6 /48) n'en prennent qu'une à elles toutes : un afflux, même venu de nombreuses sources, laisse une place aux
    comptes prouvés et une aux sources discrètes (nouveau membre, appareil neuf), qui peuvent aussi prendre les deux
    (inscriptions groupées au gymnase).
    Le fil qui tient déjà une place la garde : une route la prend avant de compter une tentative, qu'un refus ici ne
    doit pas compter, et pour tous ses calculs."""
    if getattr(_fil, "tenu", False):
        yield
        return
    with _verrou:
        t = time.monotonic()
        connu = compte is not None and not _depasse([("calcul", str(compte))], t)
        source = _source(request)
        cle = f"compte:{compte}" if connu else f"ip:{source}#{next(_numeros)}"
        sorte = "compte" if connu else "active" if _depasse([("source", source)], t) else "discrete"
        prises = Counter(_tenus.values())
        libre = connu or (prises["discrete"] + prises["active"] < BCRYPT_ANONYMES
                          and (sorte == "discrete" or not prises["active"]))
        pris = cle not in _tenus and libre and _calculs.acquire(blocking=False)
        if pris:
            _tenus[cle] = sorte
            _ajouter([("calcul", str(compte))] if connu else [("source", source)], t)
    if not pris:
        if request is not None:
            request.scope[OCCUPEE] = True
        journaliser("limite_debit", request, detail="calculs de mots de passe")
        raise HTTPException(status_code=429, detail=OCCUPE, headers={"Retry-After": "2"})
    _fil.tenu = True
    try:
        yield
    finally:
        _fil.tenu = False
        with _verrou:
            del _tenus[cle]
        _calculs.release()


def hacher(mdp: str) -> str:
    with calcul():
        return bcrypt.hashpw(mdp.encode()[:72], bcrypt.gensalt(BCRYPT_ROUNDS)).decode()


def verifier(mdp: str, mdp_hash: Optional[str]) -> bool:
    if not mdp_hash:
        return False
    with calcul():
        try:
            return bcrypt.checkpw(mdp.encode()[:72], mdp_hash.encode())
        except ValueError:
            return False


def confirmer_mdp(request: Request, u: dict, mdp: str, objet: str):
    """Mot de passe redemandé avant une action irréversible ou l'envoi de toutes les données (jeton volé, téléphone
    prêté) ; 400 s'il est faux, avec le même plafond d'essais qu'une connexion."""
    with calcul(request, u["id"]):
        tentative = reserver(request, str(u["id"]), "compte")
        bon = verifier(mdp, u["mdp_hash"])
    if not bon:
        journaliser("connexion_echec", request, utilisateur_id=u["id"], detail=objet)
        raise HTTPException(status_code=400, detail="Mot de passe incorrect.")
    liberer(tentative)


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
# Dernière version de jeton vue par compte (base relue, jeton émis) : sujet() écarte sans SQL un jeton révoqué. Un compte
# supprimé reçoit SUPPRIME, qu'aucun jeton n'atteint.
_versions: Dict[int, int] = {}
SUPPRIME = sys.maxsize


def creer_jeton(utilisateur_id: int, version: int) -> str:
    _versions[utilisateur_id] = version
    maintenant = datetime.now(timezone.utc)
    payload = {"sub": str(utilisateur_id), "ver": version, "iat": maintenant, "exp": maintenant + DUREE_JETON}
    return jwt.encode(payload, JWT_SECRET, algorithm=ALGO)


def sujet(jeton: str) -> Optional[Tuple[int, str]]:
    """(compte, clé de ses compteurs de débit) d'un jeton signé et non expiré, sans requête SQL, sinon None. Un jeton
    plus ancien que la dernière version vue pour son compte (révoqué) ne donne rien : il retombe sur l'adresse IP et
    n'épuise pas les compteurs du titulaire. Tant qu'aucune version du compte n'a été vue (redémarrage), la clé porte
    celle du jeton : un jeton révoqué n'atteint pas les compteurs du jeton en cours, même sur une route qui ne relit
    pas la base."""
    try:
        p = jwt.decode(jeton, JWT_SECRET, algorithms=[ALGO], options={"require": ["exp", "sub"]})
        uid, ver = int(p["sub"]), p.get("ver")
    except (jwt.PyJWTError, ValueError, TypeError, KeyError):
        return None
    if not isinstance(ver, int):
        return None
    connue = _versions.get(uid)
    if connue is None:
        return uid, f"{uid}:{ver}"
    return (uid, str(uid)) if ver >= connue else None


def _refus(detail: str) -> HTTPException:
    return HTTPException(status_code=401, detail=detail, headers={"WWW-Authenticate": "Bearer"})


def fermer_sessions(cursor, u: dict) -> int:
    """Ferme toutes les sessions du compte (jeton_version + 1, en SQL) et renvoie la nouvelle version, relue dans la
    même transaction. Si une autre action l'a déjà changée depuis l'authentification de la requête, rien n'est écrit
    et la session est refusée (401) : sinon, le jeton renouvelé ici survivrait à cette action."""
    cursor.execute("UPDATE utilisateurs SET jeton_version = jeton_version + 1 WHERE id = ? AND jeton_version = ?",
                   (u["id"], u["jeton_version"]))
    if cursor.rowcount != 1:
        raise _refus("Session expirée : reconnecte-toi.")
    cursor.execute("SELECT jeton_version FROM utilisateurs WHERE id = ?", (u["id"],))
    return cursor.fetchone()[0]


def retenir_version(cursor, utilisateur_id: int):
    """Version de session relue en base, après des sessions fermées par un admin (désactivation, mot de passe
    temporaire) ou avant d'accorder une place d'envoi : sujet() écarte aussitôt les anciens jetons du compte, même s'il
    n'a fait aucune requête depuis le démarrage du serveur."""
    cursor.execute("SELECT jeton_version FROM utilisateurs WHERE id = ?", (utilisateur_id,))
    ligne = cursor.fetchone()
    _versions[utilisateur_id] = ligne[0] if ligne else SUPPRIME


def version(utilisateur_id: int) -> Optional[int]:
    """Dernière version de session vue pour ce compte, None tant que le serveur (redémarré) ne la connaît pas."""
    return _versions.get(utilisateur_id)


def relire_version(utilisateur_id: int):
    conn = get_db_connection()
    try:
        retenir_version(conn.cursor(), utilisateur_id)
    finally:
        conn.close()


# Jeton d'appareil (« device cookie » de l'OWASP), remis à chaque connexion réussie et présenté à la suivante : il
# soustrait l'appareil aux plafonds d'échecs par e-mail, par adresse et par réseau (reserver). Signé par une clé
# dérivée : il n'ouvre aucune session, et un jeton de session n'en est pas un. Rien n'est stocké, ni adresse IP ni liste
# d'appareils.
DUREE_APPAREIL = timedelta(days=365)
_CLE_APPAREIL = hashlib.sha256(f"appareil:{JWT_SECRET}".encode()).hexdigest()


def jeton_appareil(utilisateur_id: int) -> str:
    payload = {"sub": str(utilisateur_id), "jti": secrets.token_urlsafe(12),
               "exp": datetime.now(timezone.utc) + DUREE_APPAREIL}
    return jwt.encode(payload, _CLE_APPAREIL, algorithm=ALGO)


def appareil_connu(jeton: Optional[str], utilisateur_id: Optional[int]) -> Optional[str]:
    """Identifiant d'un jeton d'appareil valide pour ce compte (clé de son compteur d'échecs), sinon None."""
    if not jeton or utilisateur_id is None:
        return None
    try:
        p = jwt.decode(jeton, _CLE_APPAREIL, algorithms=[ALGO], options={"require": ["exp", "sub", "jti"]})
    except jwt.PyJWTError:
        return None
    return p["jti"] if p["sub"] == str(utilisateur_id) else None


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
    if u:
        _versions[u["id"]] = u["jeton_version"]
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
    """kw : utilisateur_id (le compte qui agit, absent pour une requête anonyme), cible_id, detail (journal.noter)."""
    ip = adresse_ip(request) if request is not None else None
    journal.noter(type_, ip, reseau=cles_ip(ip)[0] if ip else None, **kw)


# ---------------------------------------------------------------------------
# Limitation des tentatives (en mémoire, une instance) : échecs des 15 dernières minutes, par sorte de clé.
# Connexion : 10 par couple (e-mail, adresse), 50 par e-mail, 60 par adresse et 100 par réseau /48 en IPv6, sauf avec
# un jeton d'appareil valide pour le compte, qui n'a que son propre compteur (10) : un tiers ne bloque pas le titulaire
# sur un appareil déjà connecté, et le Wi-Fi du gymnase garde de la marge. Les sortes « calcul » et « source » comptent,
# elles, les calculs bcrypt (réussis ou non) d'un compte prouvé et d'une source anonyme (voir calcul()).
# ---------------------------------------------------------------------------
FENETRE = 15 * 60
MAX_CLES = 5000
SEUILS = {"couple": 10, "email": 50, "ip": 60, "reseau": 100, "code": 10, "tache": 10, "compte": 10, "appareil": 10,
          "calcul": 20, "source": 5}
FAMILLES = {"connexion": ("couple", "email", "ip", "reseau"), "code": ("code", "reseau"), "tache": ("tache",),
            "compte": ("compte",)}
TROP = "Trop de tentatives. Réessaie dans quelques minutes."
_echecs: Dict[str, Dict[str, Deque[float]]] = {sorte: {} for sorte in SEUILS}
_verrou = threading.Lock()

Cles = List[Tuple[str, str]]


def cles_ip(ip: str) -> Tuple[str, str]:
    """(adresse, réseau) : une adresse IPv6 compte pour son /64, qu'un seul client possède, et pour son /48, qu'une box
    ou un tunnel gratuit fournit aussi ; une adresse IPv4 n'a pas de réseau."""
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return ip, ""
    if a.version == 6 and a.ipv4_mapped:
        a = a.ipv4_mapped
    if a.version == 4:
        return str(a), ""
    return str(ipaddress.ip_network(f"{a}/64", strict=False)), str(ipaddress.ip_network(f"{a}/48", strict=False))


def _source(request: Optional[Request]) -> str:
    """Ce qu'un seul client possède : le réseau /48 d'une adresse IPv6, l'adresse IPv4."""
    if request is None:
        return ""
    ip, reseau = cles_ip(adresse_ip(request))
    return reseau or ip


def _cles(request: Request, famille: str, cle: str) -> Cles:
    ip, reseau = cles_ip(adresse_ip(request))
    valeurs = {"couple": f"{cle}|{ip}", "email": cle, "ip": ip, "reseau": reseau, "code": ip, "tache": ip,
               "compte": cle}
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


def reserver(request: Request, cle: str = "", famille: str = "connexion", appareil: Optional[str] = None) -> Cles:
    """Vérifie et compte d'avance une tentative, d'un seul geste : des requêtes simultanées ne passent pas toutes
    sous le seuil. liberer() retire la tentative quand elle réussit. `appareil` (appareil_connu) : la tentative ne
    relève que du compteur de ce jeton d'appareil, tant qu'il reste sous son seuil."""
    cles = _cles(request, famille, cle)
    with _verrou:
        t = time.monotonic()
        if appareil and not _depasse([("appareil", appareil)], t):
            cles = [("appareil", appareil)]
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
