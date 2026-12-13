"""Protections HTTP de l'API : environnement, en-têtes de sécurité, HTTPS, CORS, débit et taille des requêtes.

Variables d'environnement :
- RENDER       : posée par Render, elle signale la production (documentation fermée, HSTS, HTTPS exigé,
                 démarrage refusé si une variable indispensable manque ou est trop faible) ;
- CORS_ORIGINS : origines web autorisées, séparées par des virgules (par défaut le site pingmaster-web).
"""
import math
import os
import re
import threading
from typing import Dict, List, Mapping, NamedTuple, Optional, Pattern, Tuple

from starlette.concurrency import run_in_threadpool
from starlette.datastructures import MutableHeaders
from starlette.requests import Request
from starlette.responses import JSONResponse

import push
import securite
from routers.licencies import LIMITES as ENVOIS

PRODUCTION = bool(os.getenv("RENDER"))

# ---------------------------------------------------------------------------
# Variables d'environnement
# ---------------------------------------------------------------------------
ORIGINE_WEB = "https://pingmaster-web.onrender.com"
# Expo web en développement (la version web locale peut appeler l'API de production) : pas de cookie, donc sans risque
ORIGINES_LOCALES = (r"https?://(localhost|127\.0\.0\.1|\[::1\]|10(\.\d{1,3}){3}|192\.168(\.\d{1,3}){2}"
                    r"|172\.(1[6-9]|2\d|3[01])(\.\d{1,3}){2})(:\d{1,5})?")
ORIGINE = re.compile(r"https://[a-z0-9.-]+(:\d{1,5})?")
MIN_SECRET = 32


def origines(brut: Optional[str] = None) -> List[str]:
    texte = brut if brut is not None else os.getenv("CORS_ORIGINS") or ""
    return [o for o in (v.strip().rstrip("/").lower() for v in texte.split(",")) if ORIGINE.fullmatch(o)] or [ORIGINE_WEB]


def controler(env: Mapping[str, str], production: bool) -> Tuple[List[str], List[str]]:
    """(erreurs, alertes) : une erreur empêche le démarrage en production, une alerte est seulement affichée."""
    erreurs, alertes = [], []

    def lire(nom: str) -> str:
        return (env.get(nom) or "").strip()

    if len(lire("JWT_SECRET")) < MIN_SECRET:
        (erreurs if production else alertes).append(f"JWT_SECRET absente ou de moins de {MIN_SECRET} caractères.")
    rounds = lire("BCRYPT_ROUNDS")
    if production and rounds and (not rounds.isdigit() or int(rounds) < 12):
        erreurs.append("BCRYPT_ROUNDS inférieur à 12.")
    if production and not lire("DATABASE_URL"):
        erreurs.append("DATABASE_URL absente : la base SQLite de Render serait effacée à chaque déploiement.")
    if len(lire("TASKS_TOKEN")) < 32:
        alertes.append("TASKS_TOKEN absente ou trop courte : la tâche quotidienne sera refusée.")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", lire("ADMIN_EMAIL")):
        alertes.append("ADMIN_EMAIL absente ou invalide : pas de compte de secours si le club perd ses admins.")
    if production:
        for nom, effet in (("CLOUDINARY_URL", "photos désactivées"), ("VAPID_PRIVE", "pas de notification web")):
            if not lire(nom):
                alertes.append(f"{nom} absente : {effet}.")
        if lire("PUSH_POUR"):
            alertes.append("PUSH_POUR définie : les notifications ne partent que vers les comptes d'essai.")
    brut = lire("CORS_ORIGINS")
    if brut and any(v.strip() and v.strip().rstrip("/").lower() not in origines(brut) for v in brut.split(",")):
        alertes.append("CORS_ORIGINS : origine ignorée (https://hôte attendu).")
    return erreurs, alertes


def verifier_environnement(env: Mapping[str, str] = os.environ, production: bool = PRODUCTION):
    erreurs, alertes = controler(env, production)
    for message in alertes:
        print(f"[environnement] ATTENTION : {message}")
    if erreurs:
        raise RuntimeError("Démarrage refusé : " + " ".join(erreurs))


# ---------------------------------------------------------------------------
# En-têtes de sécurité et HTTPS
# ---------------------------------------------------------------------------
ENTETES = (
    ("x-content-type-options", "nosniff"),
    ("x-frame-options", "DENY"),
    ("referrer-policy", "no-referrer"),
    ("cross-origin-opener-policy", "same-origin"),
    ("permissions-policy", "camera=(), microphone=(), geolocation=(), payment=()"),
    ("cache-control", "no-store"),
)
CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
HSTS = "max-age=31536000; includeSubDomains"
DOCUMENTATION = ("/docs", "/redoc")  # développement seulement : Swagger UI et ReDoc chargent leurs scripts


def _entete(scope, nom: bytes) -> bytes:
    for cle, valeur in scope["headers"]:
        if cle == nom:
            return valeur
    return b""


class EnTetes:
    """En-têtes de sécurité sur chaque réponse ; en production, HSTS et refus d'une requête arrivée en HTTP clair
    (un refus plutôt qu'une redirection : le jeton est déjà parti en clair, c'est le client qu'il faut corriger)."""

    def __init__(self, app, production: Optional[bool] = None):
        self.app, self.production = app, PRODUCTION if production is None else production

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        documentation = scope["path"].startswith(DOCUMENTATION)

        async def envoyer(message):
            if message["type"] == "http.response.start":
                h = MutableHeaders(scope=message)
                for cle, valeur in ENTETES:
                    if cle not in h:
                        h[cle] = valeur
                if not documentation and "content-security-policy" not in h:
                    h["content-security-policy"] = CSP
                if self.production:
                    h["strict-transport-security"] = HSTS
            await send(message)

        if self.production and _entete(scope, b"x-forwarded-proto") == b"http":
            await JSONResponse({"detail": "HTTPS obligatoire."}, status_code=400)(scope, receive, envoyer)
            return
        await self.app(scope, receive, envoyer)


# ---------------------------------------------------------------------------
# Limitation du débit (en mémoire : une seule instance Render)
# ---------------------------------------------------------------------------
class Seau:
    """Seau à jetons par clé : `capacite` requêtes d'affilée, puis `par_minute` en régime établi.
    Mémoire bornée : au-delà de `max_cles`, la clé restée inactive le plus longtemps est oubliée."""

    def __init__(self, capacite: int, par_minute: float, max_cles: int = 20000):
        self.capacite, self.debit, self.max_cles = capacite, par_minute / 60, max_cles
        self._etats: Dict[str, Tuple[float, float]] = {}
        self._verrou = threading.Lock()

    def prendre(self, cle: str, t: float) -> float:
        """0 si la requête passe, sinon les secondes à attendre."""
        with self._verrou:
            jetons, avant = self._etats.pop(cle, (self.capacite, t))
            jetons = min(self.capacite, jetons + max(0.0, t - avant) * self.debit)
            attente = 0.0
            if jetons >= 1:
                jetons -= 1
            else:
                attente = (1 - jetons) / self.debit
            self._etats[cle] = (jetons, t)
            if len(self._etats) > self.max_cles:
                del self._etats[next(iter(self._etats))]
            return attente

    def vider(self):
        with self._verrou:
            self._etats.clear()

    def __len__(self) -> int:
        return len(self._etats)


class Regle(NamedTuple):
    nom: str
    methodes: Tuple[str, ...]
    chemin: Optional[Pattern]
    portee: str  # ip, compte (l'adresse IP à défaut de jeton valide) ou global
    seau: Seau


LECTURE, ECRITURE = ("GET", "HEAD"), ("POST", "PUT", "PATCH", "DELETE")

# Polling de l'app : chat 2 s, directs 3 s, canaux 10 s, tournoi 15 s ; tout un gymnase peut partager une adresse IP
REGLES: List[Regle] = [
    Regle("ip", LECTURE + ECRITURE, None, "ip", Seau(1000, 3000)),
    Regle("lecture", LECTURE, None, "compte", Seau(240, 240)),
    Regle("ecriture", ECRITURE, None, "compte", Seau(60, 60)),
    Regle("connexion", ("POST",), re.compile(r"/auth/connexion"), "ip", Seau(40, 4)),
    Regle("inscription", ("POST",), re.compile(r"/auth/inscription"), "ip", Seau(20, 20 / 60)),
    Regle("inscriptions", ("POST",), re.compile(r"/auth/inscription"), "global", Seau(200, 200 / 1440)),
    Regle("tache", ("POST",), re.compile(r"/taches/quotidiennes"), "ip", Seau(5, 5 / 60)),
    Regle("photos", ("POST",), re.compile(r"/photos"), "compte", Seau(20, 2)),
    Regle("import", ("POST",), re.compile(r"/admin/licencies/import|/championnat/import"), "compte", Seau(10, 1)),
    Regle("message", ("POST",), re.compile(r"/chat|/canaux/\d+/messages"), "compte", Seau(30, 5)),
    Regle("signalement", ("POST",), re.compile(r"/signalements"), "compte", Seau(5, 5 / 60)),
    Regle("sondage", ("POST",), re.compile(r"/sondages"), "compte", Seau(5, 10 / 60)),
]
EXEMPTES = {("GET", "/"), ("HEAD", "/")}  # réveil du serveur (GitHub) et contrôles de santé de Render
TROP = "Trop de requêtes : réessaie dans un instant."
DEBIT_ACTIF = True


def vider_debit():
    for regle in REGLES:
        regle.seau.vider()


def _compte(scope) -> Optional[int]:
    """Compte du jeton présenté, signature vérifiée sans requête SQL (un jeton forgé ne donne rien)."""
    autorisation = _entete(scope, b"authorization").decode("latin-1")
    if autorisation[:7].lower() != "bearer ":
        return None
    return securite.sujet(autorisation[7:].strip())


class Debit:
    """429 (avec Retry-After) dès qu'une règle de REGLES est dépassée. Le compteur d'un compte vient de son jeton :
    un jeton forgé ou expiré retombe sur l'adresse IP, il ne fabrique pas de nouveau compteur."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        methode = scope.get("method", "")
        if scope["type"] != "http" or not DEBIT_ACTIF or (methode, scope["path"]) in EXEMPTES:
            await self.app(scope, receive, send)
            return
        requete = Request(scope)
        ip = securite.adresse_ip(requete)
        compte = _compte(scope)
        t = push.maintenant().timestamp()
        attente, bloquante = 0.0, None
        for regle in REGLES:
            if methode not in regle.methodes or (regle.chemin and not regle.chemin.fullmatch(scope["path"])):
                continue
            cle = ("global" if regle.portee == "global"
                   else f"compte:{compte}" if regle.portee == "compte" and compte is not None else f"ip:{ip}")
            delai = regle.seau.prendre(f"{regle.nom}:{cle}", t)
            if delai > attente:
                attente, bloquante = delai, regle.nom
        if bloquante is None:
            await self.app(scope, receive, send)
            return
        await run_in_threadpool(securite.journaliser, "limite_debit", requete, utilisateur_id=compte, detail=bloquante)
        reponse = JSONResponse({"detail": TROP}, status_code=429, headers={"Retry-After": str(max(1, math.ceil(round(attente, 3))))})
        await reponse(scope, receive, send)


# ---------------------------------------------------------------------------
# Taille des requêtes
# ---------------------------------------------------------------------------
MAX_CORPS = 256 * 1024  # le plus gros corps légitime : une annonce de 5 000 caractères, une liste de 500 identifiants
TROP_GROS = "Requête trop volumineuse."
INCONNUE = "Taille du fichier inconnue (en-tête Content-Length manquant)."
FORMULAIRE = "Envoi de fichier attendu (multipart/form-data)."


class _TropRecu(Exception):
    pass


async def _refus(statut: int, motif: str, scope, receive, send, entetes: Optional[dict] = None):
    await JSONResponse({"detail": motif}, status_code=statut, headers=entetes)(scope, receive, send)


class TailleCorps:
    """Corps de requête limité à MAX_CORPS, ou au plafond de ENVOIS pour un fichier. Une taille annoncée trop grande
    est refusée (413) avant toute lecture ; les octets reçus sont aussi comptés (envoi par morceaux, Content-Length
    mensonger). Un fichier n'est lu que si sa taille est annoncée (411), avec un jeton valide (401) et hors urlencoded (415) :
    sans compte, rien n'est chargé en mémoire."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in ECRITURE:
            await self.app(scope, receive, send)
            return
        envoi = ENVOIS.get(scope["path"]) if scope["method"] == "POST" else None
        maximum, trop_gros = envoi or (MAX_CORPS, TROP_GROS)
        taille = _entete(scope, b"content-length")
        morceaux = bool(_entete(scope, b"transfer-encoding"))
        if envoi:
            # Avec Transfer-Encoding, le serveur ignore Content-Length : la taille réelle est inconnue
            if morceaux or not taille.isdigit():
                return await _refus(411, INCONNUE, scope, receive, send)
            if int(taille) > maximum:
                return await _refus(413, trop_gros, scope, receive, send)
            if _compte(scope) is None:
                return await _refus(401, "Connexion requise.", scope, receive, send, {"WWW-Authenticate": "Bearer"})
            # Le parseur urlencoded de Starlette 0.50 est vulnérable (GHSA-82w8-qh3p-5jfq) et l'app n'envoie que du multipart
            if _entete(scope, b"content-type").lower().startswith(b"application/x-www-form-urlencoded"):
                return await _refus(415, FORMULAIRE, scope, receive, send)
        elif taille.isdigit() and not morceaux and int(taille) > maximum:
            return await _refus(413, trop_gros, scope, receive, send)
        recu, trop, repondu = 0, False, False

        async def recevoir():
            nonlocal recu, trop
            message = await receive()
            recu += len(message.get("body", b""))
            if recu > maximum:
                trop = True
                raise _TropRecu
            return message

        async def envoyer(message):
            # FastAPI répond 400 à la lecture interrompue : remplacé par le 413
            nonlocal repondu
            if not trop:
                await send(message)
            elif not repondu:
                repondu = True
                await _refus(413, trop_gros, scope, receive, send)

        try:
            await self.app(scope, recevoir, envoyer)
        except _TropRecu:
            if not repondu:
                await _refus(413, trop_gros, scope, receive, send)
