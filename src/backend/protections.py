"""Protections HTTP de l'API : environnement, en-têtes de sécurité, HTTPS, CORS, débit et taille des requêtes,
erreurs imprévues.

Variables d'environnement :
- RENDER       : posée par Render, elle signale la production (documentation fermée, HSTS, HTTPS exigé,
                 démarrage refusé si une variable indispensable manque ou est trop faible) ;
- CORS_ORIGINS : origines web autorisées, séparées par des virgules (par défaut le site pingmaster-web).
"""
import asyncio
import math
import os
import re
import threading
import time
from collections import Counter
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
        for nom, effet in (("CLOUDINARY_URL", "photos désactivées"), ("VAPID_PRIVE", "pas de notification web"),
                           ("FFTT_ID", "données FFTT indisponibles"), ("FFTT_MDP", "données FFTT indisponibles"),
                           ("FFTT_SERIE", "données FFTT indisponibles")):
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
        # « /photos%0A » : Starlette < 1.11.1 l'envoie à /photos, sans les limites propres à ce chemin (REGLES, ENVOIS)
        if scope["path"].endswith("\n"):
            await JSONResponse({"detail": "Not Found"}, status_code=404)(scope, receive, envoyer)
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

    def _niveau(self, cle: str, t: float) -> float:
        jetons, avant = self._etats.get(cle, (self.capacite, t))
        return min(self.capacite, jetons + max(0.0, t - avant) * self.debit)

    def attente(self, cle: str, t: float) -> float:
        """Secondes à attendre (0 : la requête passerait), sans rien prélever."""
        with self._verrou:
            return max(0.0, (1 - self._niveau(cle, t)) / self.debit)

    def prendre(self, cle: str, t: float) -> float:
        """0 si la requête passe, sinon les secondes à attendre."""
        with self._verrou:
            jetons = self._niveau(cle, t)
            self._etats.pop(cle, None)
            attente = 0.0
            if jetons >= 1:
                jetons -= 1
            else:
                attente = (1 - jetons) / self.debit
            self._etats[cle] = (jetons, t)
            if len(self._etats) > self.max_cles:
                del self._etats[next(iter(self._etats))]
            return attente

    def rendre(self, cle: str):
        """Rend le jeton prélevé pour une requête que la route a refusée sans la traiter."""
        with self._verrou:
            if cle in self._etats:
                jetons, avant = self._etats[cle]
                self._etats[cle] = (jetons + 1, avant)

    def vider(self):
        with self._verrou:
            self._etats.clear()

    def __len__(self) -> int:
        return len(self._etats)


class Regle(NamedTuple):
    nom: str
    methodes: Tuple[str, ...]
    chemin: Optional[Pattern]
    portee: str  # ip ou compte (l'adresse IP à défaut de jeton valide)
    seau: Seau
    # Portée ip, en IPv6 : un second plafond pour tout le réseau /48 (box, tunnel gratuit), sans quoi changer de /64 à
    # chaque requête donnerait des compteurs neufs ; plus large que celui d'une adresse (abonnés mobiles d'un même /48)
    reseau: Optional[Seau] = None
    # Prélèvement rendu quand la route refuse la requête faute de place de calcul (« Serveur occupé », que l'app
    # renvoie) : seul le plafond général par adresse borne encore un flot de ces requêtes
    rendu: bool = True


LECTURE, ECRITURE = ("GET", "HEAD"), ("POST", "PUT", "PATCH", "DELETE")

# Polling de l'app : chat 2 s, directs 3 s, canaux 10 s, tournoi 15 s ; tout un gymnase peut partager une adresse IP.
# Photos : l'app les envoie une à une, un album de rencontre en compte jusqu'à 30.
REGLES: List[Regle] = [
    Regle("ip", LECTURE + ECRITURE, None, "ip", Seau(1000, 3000), Seau(2000, 6000), rendu=False),
    Regle("lecture", LECTURE, None, "compte", Seau(240, 240)),
    Regle("ecriture", ECRITURE, None, "compte", Seau(60, 60)),
    Regle("connexion", ("POST",), re.compile(r"/auth/connexion"), "ip", Seau(40, 4), Seau(80, 8)),
    Regle("inscription", ("POST",), re.compile(r"/auth/inscription"), "ip", Seau(20, 20 / 60), Seau(30, 30 / 60)),
    Regle("essai", ("POST",), re.compile(r"/public/essai"), "ip", Seau(5, 5 / 60), Seau(10, 10 / 60)),
    Regle("tache", ("POST",), re.compile(r"/taches/(quotidiennes|tour)"), "ip", Seau(5, 5 / 60), Seau(10, 10 / 60)),
    Regle("photos", ("POST",), re.compile(r"/photos"), "compte", Seau(60, 2)),
    Regle("import", ("POST",), re.compile(r"/admin/licencies/import|/championnat/import"), "compte", Seau(10, 1)),
    Regle("message", ("POST",), re.compile(r"/chat|/canaux/[^/]+/messages|/prives/[^/]+|/messages/[^/]+/transfert"), "compte",
          Seau(60, 20)),
    Regle("salon", ("POST",), re.compile(r"/salons(/[^/]+/membres)?"), "compte", Seau(20, 20 / 60)),
    Regle("recherche", ("GET",), re.compile(r"/messages/recherche"), "compte", Seau(20, 20)),
    Regle("signalement", ("POST",), re.compile(r"/signalements"), "compte", Seau(5, 5 / 60)),
    Regle("sondage", ("POST",), re.compile(r"/sondages"), "compte", Seau(5, 10 / 60)),
    Regle("invite", ("POST",), re.compile(r"/tournois/invite"), "compte", Seau(40, 2)),  # un appel à la FFTT chacun
]
# Comptes créés dans tout le club : décomptés par la route d'inscription, à la création seulement (code club valide)
INSCRIPTIONS = Seau(200, 200 / 1440)
EXEMPTES = {("GET", "/"), ("HEAD", "/")}  # réveil du serveur (GitHub) et contrôles de santé de Render
TROP = "Trop de requêtes : réessaie dans un instant."
DEBIT_ACTIF = True


def vider_debit():
    for seau in [s for r in REGLES for s in (r.seau, r.reseau) if s is not None] + [INSCRIPTIONS]:
        seau.vider()


def reessai(attente: float) -> Dict[str, str]:
    return {"Retry-After": str(max(1, math.ceil(round(attente, 3))))}


def quota_inscription() -> float:
    """0 si un compte peut être créé (il est alors décompté), sinon les secondes à attendre."""
    return INSCRIPTIONS.prendre("club", push.maintenant().timestamp()) if DEBIT_ACTIF else 0.0


def _compte(scope) -> Optional[Tuple[int, str]]:
    """(compte, clé de ses compteurs) du jeton présenté, signature et version vérifiées sans requête SQL (un jeton forgé
    ou révoqué ne donne rien)."""
    autorisation = _entete(scope, b"authorization").decode("latin-1")
    if autorisation[:7].lower() != "bearer ":
        return None
    return securite.sujet(autorisation[7:].strip())


class Debit:
    """429 (avec Retry-After) dès qu'une règle de REGLES est dépassée ; rien n'est alors prélevé dans les autres. Le
    compteur d'un compte vient de son jeton (securite.sujet) : un jeton forgé ou expiré retombe sur l'adresse IP (son
    /64 en IPv6, qu'un seul client possède, et son réseau /48), il ne fabrique pas de nouveau compteur ; un jeton
    révoqué n'atteint pas les compteurs du titulaire. Une requête que la route refuse faute de place de calcul
    (securite.calcul) rend ce qu'elle avait pris, hors plafond général : les inscriptions groupées d'un gymnase, que
    l'app renvoie, n'épuisent pas le débit de son adresse."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        methode = scope.get("method", "")
        if scope["type"] != "http" or not DEBIT_ACTIF or (methode, scope["path"]) in EXEMPTES:
            await self.app(scope, receive, send)
            return
        requete = Request(scope)
        ip, reseau = securite.cles_ip(securite.adresse_ip(requete))
        compte = _compte(scope)
        t = push.maintenant().timestamp()
        seaux = []
        for r in REGLES:
            if methode in r.methodes and (r.chemin is None or r.chemin.fullmatch(scope["path"])):
                seaux.append((r.nom, r.seau, f"{r.nom}:" + (f"compte:{compte[1]}" if r.portee == "compte" and compte
                                                             else f"ip:{ip}"), r.rendu))
                if r.reseau is not None and reseau:
                    seaux.append((f"{r.nom} (réseau)", r.reseau, f"{r.nom}:reseau:{reseau}", r.rendu))
        attente, bloquante = max(((seau.attente(cle, t), nom) for nom, seau, cle, _ in seaux), default=(0.0, ""))
        if not attente:
            for _, seau, cle, _ in seaux:
                seau.prendre(cle, t)
            await self.app(scope, receive, send)
            if scope.get(securite.OCCUPEE):
                for _, seau, cle, rendu in seaux:
                    if rendu:
                        seau.rendre(cle)
            return
        await run_in_threadpool(securite.journaliser, "limite_debit", requete, utilisateur_id=compte[0] if compte else None,
                                detail=bloquante)
        await JSONResponse({"detail": TROP}, status_code=429, headers=reessai(attente))(scope, receive, send)


# ---------------------------------------------------------------------------
# Taille des requêtes
# ---------------------------------------------------------------------------
MAX_CORPS = 256 * 1024  # le plus gros corps légitime : une annonce de 5 000 caractères, une liste de 500 identifiants
TROP_GROS = "Requête trop volumineuse."
INCONNUE = "Taille du fichier inconnue (en-tête Content-Length manquant)."
FORMULAIRE = "Envoi de fichier attendu (multipart/form-data)."
# Un fichier reçu reste en mémoire le temps de la requête (photo : 10 Mo, plusieurs copies ; classeur : jusqu'à 75 Mo
# une fois lu) : envois simultanés bornés, au-delà refus immédiat, que l'app réessaie après Retry-After
ENVOIS_SIMULTANES, ENVOIS_PAR_COMPTE, PAUSE_ENVOI = 3, 1, 3
# Une place n'est gardée que par un envoi qui avance (téléphone passé du Wi-Fi à la 4G, connexion coupée sans être
# fermée, goutte-à-goutte) : arrêt (408) après ATTENTE_ENVOI secondes sans octet reçu, ou avec ATTENTE_ENVOI secondes de
# retard sur un débit de DEBIT_ENVOI octets par seconde (0,1 Mbit/s : une photo de 10 Mo passe en 15 minutes). L'envoi
# qui prend la dernière place libre doit finir en DERNIERE_PLACE secondes. Après un arrêt, le compte et sa source
# (adresse IPv4, réseau IPv6 /48) ne prennent plus la dernière place pendant PENALITE secondes : des envois lents
# relancés aussitôt en laissent toujours une aux autres.
ATTENTE_ENVOI, DEBIT_ENVOI, DERNIERE_PLACE, PENALITE = 30.0, 12_500, 120.0, 15 * 60
EN_COURS = "Un envoi est déjà en cours : réessaie quand il sera terminé."
LENT = "Envoi trop lent ou interrompu : réessaie avec une meilleure connexion."
_envois: Counter = Counter()  # envois en cours par compte
_lents: Dict[str, float] = {}  # « compte:12 » ou « source:<adresse> » -> fin de la pénalité (time.monotonic)


class _Interrompu(Exception):
    pass


async def _refus(statut: int, motif: str, scope, receive, send, entetes: Optional[dict] = None):
    await JSONResponse({"detail": motif}, status_code=statut, headers=entetes)(scope, receive, send)


class TailleCorps:
    """Corps de requête limité à MAX_CORPS, ou au plafond de ENVOIS pour un fichier. Une taille annoncée trop grande
    est refusée (413) avant toute lecture ; les octets reçus sont aussi comptés (envoi par morceaux, Content-Length
    mensonger). Un fichier n'est lu que si sa taille est annoncée (411), avec un jeton valide (401), hors urlencoded (415)
    et s'il reste une place parmi les envois en cours (429) : sans compte, rien n'est chargé en mémoire. Sa place est
    rendue (408) quand il n'avance plus assez (voir ATTENTE_ENVOI)."""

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
        place, lents, limite = None, (), math.inf
        if envoi:
            # Avec Transfer-Encoding, le serveur ignore Content-Length : la taille réelle est inconnue
            if morceaux or not taille.isdigit():
                return await _refus(411, INCONNUE, scope, receive, send)
            if int(taille) > maximum:
                return await _refus(413, trop_gros, scope, receive, send)
            compte = _compte(scope)
            if compte is not None and securite.version(compte[0]) is None:
                # Serveur redémarré : version de session relue (un SELECT) avant d'accorder une place, ainsi rangée par
                # compte ; un jeton révoqué ou d'un compte supprimé est refusé
                await run_in_threadpool(securite.relire_version, compte[0])
                compte = _compte(scope)
            if compte is None:
                return await _refus(401, "Connexion requise.", scope, receive, send, {"WWW-Authenticate": "Bearer"})
            # L'app n'envoie que du multipart
            if _entete(scope, b"content-type").lower().startswith(b"application/x-www-form-urlencoded"):
                return await _refus(415, FORMULAIRE, scope, receive, send)
            ip, reseau = securite.cles_ip(securite.adresse_ip(Request(scope)))
            cle, lents, t = compte[1], (f"compte:{compte[0]}", f"source:{reseau or ip}"), time.monotonic()
            libres = ENVOIS_SIMULTANES - sum(_envois.values())
            if _envois[cle] >= ENVOIS_PAR_COMPTE or libres < (2 if any(_lents.get(c, 0) > t for c in lents) else 1):
                motif = EN_COURS if _envois[cle] else securite.OCCUPE
                # Serveur occupé par les envois des autres : usage normal (après une rencontre), sans alerte aux admins
                if motif == EN_COURS:
                    await run_in_threadpool(securite.journaliser, "limite_debit", Request(scope),
                                            utilisateur_id=compte[0], detail="envois simultanés")
                return await _refus(429, motif, scope, receive, send, {"Retry-After": str(PAUSE_ENVOI)})
            # Sans attente entre le contrôle et la prise : la boucle d'événements ne traite pas d'autre requête entre-temps
            _envois[cle] += 1
            place = cle
            if libres == 1:
                limite = t + DERNIERE_PLACE
        elif taille.isdigit() and not morceaux and int(taille) > maximum:
            return await _refus(413, trop_gros, scope, receive, send)
        recu, refus, repondu, fini = 0, None, False, place is None
        debut = time.monotonic()

        async def recevoir():
            nonlocal recu, refus, fini
            if fini:
                message = await receive()
            else:
                fin = min(limite, debut + ATTENTE_ENVOI + recu / DEBIT_ENVOI)
                try:
                    message = await asyncio.wait_for(receive(), max(0.0, min(ATTENTE_ENVOI, fin - time.monotonic())))
                except asyncio.TimeoutError:
                    refus = (408, LENT)
                    raise _Interrompu
                fini = not message.get("more_body", False)
            recu += len(message.get("body", b""))
            if recu > maximum:
                refus = (413, trop_gros)
                raise _Interrompu
            return message

        async def envoyer(message):
            # FastAPI répond 400 à une lecture interrompue : remplacé par son vrai motif
            nonlocal repondu
            if refus is None:
                await send(message)
            elif not repondu:
                repondu = True
                await _refus(*refus, scope, receive, send)

        try:
            await self.app(scope, recevoir, envoyer)
        except _Interrompu:
            if not repondu:
                await _refus(*refus, scope, receive, send)
        finally:
            if place is not None:
                _envois[place] -= 1
                if not _envois[place]:
                    del _envois[place]
            if refus and refus[0] == 408:
                # Un arrêt survient 30 s au plus tôt après la prise d'une place : la table reste petite
                t = time.monotonic()
                for c in [c for c, f in _lents.items() if f <= t]:
                    del _lents[c]
                _lents.update(dict.fromkeys(lents, t + PENALITE))


# ---------------------------------------------------------------------------
# Erreurs imprévues
# ---------------------------------------------------------------------------
INTERNE = "Erreur interne du serveur."


class ErreurInterne:
    """Erreur imprévue : 500 générique, qui repasse par CORS et EnTetes (le gestionnaire d'exceptions de Starlette
    répond en dehors de tous les middlewares). Le journal ne garde que le type de l'erreur (un message SQL peut contenir
    des données personnelles) ; l'erreur est ensuite relancée pour la trace du serveur."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        commence = False

        async def envoyer(message):
            nonlocal commence
            commence = commence or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, receive, envoyer)
        except Exception as e:
            print(f"[api] erreur interne {type(e).__name__} : {scope['method']} {scope['path']}")
            await run_in_threadpool(securite.journaliser, "erreur_interne", Request(scope), detail=type(e).__name__)
            if not commence:
                await JSONResponse({"detail": INTERNE}, status_code=500)(scope, receive, send)
            raise
