"""Notifications push, en tâche de fond, sans donnée personnelle dans le journal : téléphones Android par l'API Expo,
navigateurs (version web, iPhone compris) par le protocole Web Push signé VAPID.

Variables d'environnement, relues à chaque envoi :
- PUSH_POUR         : absente ou vide = tout le monde ; « aucun » = aucun envoi ; « 12,57 » = seulement ces comptes ;
                      toute autre valeur = aucun envoi (mode d'essai et arrêt d'urgence) ;
- EXPO_ACCESS_TOKEN : si elle existe, en-tête « Authorization: Bearer » (sécurité renforcée d'Expo) ;
- VAPID_PRIVE       : clé privée P-256 brute en base64url (32 octets) ; sans elle, aucune notification web.

poster(), poster_web(), attendre() et maintenant() sont remplacées dans les tests (aucun réseau, horloge réglable) :
le module les appelle toujours par leur nom, le remplacement est donc vu partout.
"""
import base64
import json
import os
import re
import threading
import time
from collections import Counter, deque
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Deque, Dict, Iterable, List, NamedTuple, Optional, Sequence, Set, Tuple

import requests
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi import BackgroundTasks
from py_vapid import Vapid02
from pywebpush import WebPusher

import direct
import qualites
from database import get_db_connection, rows

URL_ENVOI = "https://exp.host/--/api/v2/push/send"
URL_RECUS = "https://exp.host/--/api/v2/push/getReceipts"
# Le projet Expo de l'app, tel qu'Expo le nomme dans « details » (propriétaire/slug, ou projectId de app.json)
PROJETS = ("@nimro59/pingmaster", "55b83377-e55c-41cd-8dc6-c69d58fe4aba")
PAR_ENVOI = 100
PAR_LECTURE = 1000
DELAI = (5, 15)  # secondes : connexion, réponse
DELAI_COURT = (5, 10)
PAUSES = (2, 4)  # entre deux essais : 3 essais en tout
RELECTURE_ESSAI = 5
MAX_TITRE, MAX_CORPS = 100, 240
RECU_APRES = timedelta(minutes=15)
RECU_GARDE = timedelta(hours=24)  # Expo efface les reçus au bout de 24 h
APPAREIL_GARDE = timedelta(days=180)
JOUR = 24 * 3600
FCM = {"InvalidCredentials", "MismatchSenderId"}
DESINSCRIT = "UPDATE appareils SET actif = 0 WHERE id = ? AND maj_le <= ?"
# Contact exigé par les services Web Push (Apple refuse un « sub » absent) : l'adresse publique de l'API
SUJET = "https://pingmaster-api.onrender.com"
FINS_WEB = {404, 410}  # abonnement expiré ou retiré par le navigateur


class Categorie(NamedTuple):
    code: str
    libelle: str
    detail: str
    defaut: bool
    priorite: str
    ttl: int  # secondes pendant lesquelles Expo tente encore la livraison
    qualites: Tuple[str, ...] = ()  # rôles qui la reçoivent (qualites.py) ; aucun : tout le monde, sans coupure par rôle
    canal: Optional[str] = None  # canal Android, sinon le code : une app pas à jour n'affiche rien dans un canal inconnu


# Ordre de l'écran Réglages → Notifications. Sans choix enregistré, une catégorie prend son défaut, tant que l'un des rôles
# qui la reçoivent n'est pas coupé.
CATEGORIES = (
    Categorie("annonces", "Annonces importantes", "Salle fermée, assemblée, urgence", True, "high", 3 * JOUR, ("membre",)),
    Categorie("entrainements", "Entraînements", "Séance annulée ou déplacée", True, "high", JOUR, ("joueur", "entraineur")),
    Categorie("championnat", "Championnat et critérium", "Convocation, disponibilités, veille de match, points du mois", True,
              "high", 2 * JOUR, ("joueur",)),
    Categorie("tournois", "Tournois internes", "Ton match est appelé à une table", True, "high", 3600, ("joueur",)),
    Categorie("agenda", "Mes inscriptions à l'agenda", "La veille, ou si le rendez-vous change", True, "high", JOUR, ("membre",)),
    Categorie("sondages", "Sondages", "Un sondage attend ton avis", True, "normal", 3 * JOUR, ("membre",)),
    Categorie("evenements", "Événements", "Chaque nouveau rendez-vous du club", False, "high", 3 * JOUR, ("membre",)),
    Categorie("mentions", "Mentions", "Quelqu'un écrit ton nom dans un canal", False, "high", JOUR),
    Categorie("messages", "Canaux suivis", "Nouveau message, une fois par conversation tant que tu ne l'as pas lue", True, "high",
              JOUR),
    Categorie("prives", "Messages privés et groupes", "Un membre t'écrit, ou écrit dans un de tes groupes", True, "high", JOUR,
              canal="messages"),
    Categorie("organisation", "Organisation des équipes", "Refus, équipe à compléter, calendrier modifié ; visiteur annoncé, pour "
              "le bureau", True, "high", JOUR, ("capitaine", "bureau"), "general"),
    Categorie("affiliations", "Licences et rattachements", "Rattachement à valider, licence validée à la FFTT", True, "high",
              3 * JOUR, ("bureau",), "general"),
    Categorie("materiel", "Matériel signalé", "Table, filet, balles : à prendre en charge", True, "normal", 3 * JOUR,
              ("entraineur", "bureau"), "general"),
    Categorie("securite", "Alertes de sécurité", "Connexion suspecte, nouvel administrateur", True, "high", JOUR, ("admin",)),
)
GENERAL = Categorie("general", "Notification d'essai", "", True, "high", 3600)  # sans interrupteur
PAR_CODE = {c.code: c for c in CATEGORIES + (GENERAL,)}


# ---------------------------------------------------------------------------
# Fonctions remplacées dans les tests
# ---------------------------------------------------------------------------
def maintenant() -> datetime:
    """Horloge UTC de tous les compteurs et de toutes les dates du lot."""
    return datetime.now(timezone.utc).replace(microsecond=0)


def poster(url: str, corps: Any, entetes: Dict[str, str], delai: Tuple[int, int] = DELAI) -> Tuple[int, Any]:
    """Seul appel réseau : (statut HTTP, réponse JSON ou None). Corps en UTF-8, accents non échappés."""
    r = requests.post(url, data=json.dumps(corps, ensure_ascii=False).encode(), headers=entetes, timeout=delai)
    try:
        return r.status_code, r.json()
    except ValueError:
        return r.status_code, None


def poster_web(abonnement: dict, donnees: str, entetes: Dict[str, str], ttl: int, session: Any = None) -> int:
    """Seul appel réseau du web : chiffre le message pour ce navigateur (aes128gcm) et renvoie le statut HTTP."""
    pousseur = WebPusher(abonnement, requests_session=session)
    return pousseur.send(donnees, entetes, ttl=ttl, content_encoding="aes128gcm", timeout=DELAI_COURT).status_code


def attendre(secondes: float):
    time.sleep(secondes)


def horodatage(moment: Optional[datetime] = None) -> str:
    """Texte ISO UTC à la seconde, toujours au même format : l'ordre des textes est celui des dates."""
    return (moment or maintenant()).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------------------
# Compteurs en mémoire (anti-rafale, limites), réglés sur maintenant()
# ---------------------------------------------------------------------------
_verrou = threading.RLock()
_COMPTEURS: List["Compteur"] = []


class Compteur:
    """Au plus `maximum` passages par clé sur une fenêtre glissante. Mémoire bornée ; un redémarrage
    l'efface (au pire, une notification de plus)."""

    def __init__(self, maximum: int, fenetre: timedelta, max_cles: int = 5000):
        self.maximum, self.fenetre, self.max_cles = maximum, fenetre.total_seconds(), max_cles
        self._passages: Dict[Any, Deque[float]] = {}
        _COMPTEURS.append(self)

    def _recents(self, cle: Any, t: float) -> int:
        file = self._passages.get(cle)
        while file and t - file[0] >= self.fenetre:
            file.popleft()
        if not file:
            self._passages.pop(cle, None)
            return 0
        return len(file)

    def libre(self, cle: Any) -> bool:
        with _verrou:
            return self._recents(cle, maintenant().timestamp()) < self.maximum

    def noter(self, cle: Any):
        with _verrou:
            t = maintenant().timestamp()
            self._recents(cle, t)
            if cle not in self._passages and len(self._passages) >= self.max_cles:
                for vieille in [c for c, f in self._passages.items() if t - f[-1] >= self.fenetre]:
                    del self._passages[vieille]
                while len(self._passages) >= self.max_cles:
                    del self._passages[next(iter(self._passages))]
            self._passages.setdefault(cle, deque(maxlen=self.maximum)).append(t)

    def prendre(self, cle: Any) -> bool:
        """Compte un passage s'il reste de la place."""
        with _verrou:
            if not self.libre(cle):
                return False
            self.noter(cle)
            return True

    def liberer(self, cle: Any):
        """Oublie ses passages : le prochain compte comme le premier."""
        with _verrou:
            self._passages.pop(cle, None)

    def __len__(self) -> int:
        return len(self._passages)


MESSAGES = Compteur(1, timedelta(minutes=10))  # par (destinataire, canal), jusqu'à ce qu'il lise le canal
MENTION_COUPLE = Compteur(1, timedelta(minutes=2))  # par (auteur, destinataire)
MENTION_AUTEUR = Compteur(30, timedelta(hours=1))  # par auteur
ESSAI = Compteur(1, timedelta(minutes=1))  # par compte
DEMANDE = Compteur(1, timedelta(minutes=10))  # rattachements demandés, par compte
RETRAIT = Compteur(30, timedelta(hours=1))  # par adresse IP (retrait sans session)


def reinitialiser():
    """Vide tous les compteurs (tests)."""
    with _verrou:
        for c in _COMPTEURS:
            c._passages.clear()


# ---------------------------------------------------------------------------
# Journal : des compteurs, jamais de jeton, de titre, de texte, de nom ni de message d'Expo
# ---------------------------------------------------------------------------
_CODE = re.compile(r"[A-Za-z_]{1,40}")


def _code(valeur: Any, defaut: str = "autre") -> str:
    return valeur if isinstance(valeur, str) and _CODE.fullmatch(valeur) else defaut


def _n(n: int, mot: str) -> str:
    return f"{n} {mot}{'s' if n > 1 else ''}"


def _dico(c: Dict[str, int]) -> str:
    return "{" + ", ".join(f"{k}: {v}" for k, v in sorted(c.items())) + "}"


def _alerte_fcm(erreurs: Dict[str, int]):
    if erreurs.keys() & FCM:
        print("[notif] configuration FCM à vérifier (clé FCM v1 chez Expo)")
    if erreurs.keys() & {"VAPID absente", "web HTTP 401", "web HTTP 403"}:
        print("[notif] clé VAPID à vérifier (variable VAPID_PRIVE sur Render)")


@dataclass
class Bilan:
    appareils: int = 0
    acceptes: int = 0
    ecartes: int = 0  # PUSH_POUR
    retenus: int = 0  # limites de la discussion
    etrangers: int = 0  # jetons d'un autre projet Expo, désactivés
    erreurs: "Counter[str]" = field(default_factory=Counter)

    def journal(self, nom: str):
        if not (self.appareils or self.ecartes or self.retenus or self.etrangers):
            return
        morceaux = [_n(self.appareils, "appareil"), _n(self.acceptes, "accepté"), f"{_n(self.ecartes, 'écarté')} (PUSH_POUR)"]
        if self.retenus:
            morceaux.append(f"{_n(self.retenus, 'retenu')} (limites)")
        if self.etrangers:
            morceaux.append(f"autre projet : {self.etrangers}")
        print(f"[notif] {nom} : {', '.join(morceaux)}, erreurs {_dico(self.erreurs)}")
        _alerte_fcm(self.erreurs)


# ---------------------------------------------------------------------------
# Destinataires
# ---------------------------------------------------------------------------
_ID = re.compile(r"[0-9]{1,12}")


def permis() -> Optional[Set[int]]:
    """Comptes autorisés par PUSH_POUR : None = tout le monde ; ensemble vide = personne (« aucun », valeur illisible)."""
    valeur = (os.getenv("PUSH_POUR") or "").strip()
    if not valeur:
        return None
    ids = [m.strip() for m in valeur.split(",")]
    return {int(m) for m in ids} if all(_ID.fullmatch(m) for m in ids) else set()


def _marques(n: int) -> str:
    return ", ".join("?" * n)


def actives(cursor, siennes: Dict[int, Set[str]], cats: Sequence[Categorie]) -> Dict[int, Set[str]]:
    """{compte : catégories qu'il reçoit}, d'après les qualités de chacun : son choix pour la catégorie, sinon son défaut tant
    que l'une des qualités qui la reçoivent n'est pas coupée."""
    ids = tuple(sorted(siennes))
    if not ids:
        return {}
    cursor.execute(f"SELECT utilisateur_id, categorie, active FROM preferences_notif WHERE utilisateur_id IN ({_marques(len(ids))}) "
                   f"AND categorie IN ({_marques(len(cats))})", (*ids, *(c.code for c in cats)))
    choix = {(uid, code): bool(active) for uid, code, active in cursor.fetchall()}
    coupees = qualites.coupees(cursor, ids)

    def defaut(uid: int, c: Categorie) -> bool:
        return c.defaut and (not c.qualites or bool(siennes[uid] & set(c.qualites) - coupees.get(uid, set())))
    return {uid: {c.code for c in cats if choix.get((uid, c.code), defaut(uid, c))} for uid in ids}


def _appareils(cursor, club_id: int, cat: Categorie, comptes: Optional[Sequence[int]], sauf: Sequence[int]) -> List[dict]:
    """Compte du club et actif ; appareil actif dont la session n'a pas été coupée (même contrôle que securite.py) ; catégorie
    reçue par le compte (general : toujours)."""
    query = ("SELECT a.id, a.utilisateur_id, a.expo_token, a.plateforme, a.cles, a.bandeau FROM appareils a "
             "JOIN utilisateurs u ON u.id = a.utilisateur_id "
             "WHERE u.club_id = ? AND u.actif = 1 AND a.actif = 1 AND a.version = u.jeton_version")
    params: List[Any] = [club_id]
    if comptes is not None:
        query += f" AND u.id IN ({_marques(len(comptes))})"
        params += list(comptes)
    if sauf:
        query += f" AND u.id NOT IN ({_marques(len(sauf))})"
        params += list(sauf)
    cursor.execute(query + " ORDER BY a.id", tuple(params))
    appareils = rows(cursor)
    if cat.code == GENERAL.code or not appareils:
        return appareils
    siennes, uids = qualites.du_club(cursor, club_id), {a["utilisateur_id"] for a in appareils}
    recoivent = actives(cursor, {uid: q for uid, q in siennes.items() if uid in uids}, (cat,))
    return [a for a in appareils if cat.code in recoivent.get(a["utilisateur_id"], ())]


def _choisir(cursor, club_id: int, cat: Categorie, comptes: Optional[Iterable[int]], sauf: Iterable[int],
             bilan: Bilan) -> List[dict]:
    comptes = None if comptes is None else sorted({int(c) for c in comptes})
    if comptes == []:
        return []
    appareils = _appareils(cursor, club_id, cat, comptes, sorted({int(s) for s in sauf if s is not None}))
    pour = permis()
    if pour is None:
        return appareils
    gardes = [a for a in appareils if a["utilisateur_id"] in pour]
    bilan.ecartes += len(appareils) - len(gardes)
    return gardes


def _limiter(appareils: List[dict], accepter: Callable[[int], bool]) -> List[dict]:
    """Limite décidée par personne (pas par appareil), sous verrou : deux envois simultanés ne la dépassent pas."""
    with _verrou:
        gardes = {uid for uid in dict.fromkeys(a["utilisateur_id"] for a in appareils) if accepter(uid)}
    return [a for a in appareils if a["utilisateur_id"] in gardes]


# ---------------------------------------------------------------------------
# Envoi
# ---------------------------------------------------------------------------
def entetes() -> Dict[str, str]:
    h = {"accept": "application/json", "accept-encoding": "gzip, deflate", "content-type": "application/json"}
    jeton = (os.getenv("EXPO_ACCESS_TOKEN") or "").strip()
    if jeton:
        h["authorization"] = f"Bearer {jeton}"
    return h


def _court(texte: str, n: int) -> str:
    texte = " ".join(str(texte).split())
    return texte if len(texte) <= n else texte[:n - 1].rstrip() + "…"


def message_expo(jeton: str, cat: Categorie, titre: str, corps: str, lien: str, tag: Optional[str] = None,
                 bandeau: Any = False) -> dict:
    """Un message par appareil ; data sans nom, e-mail ni identifiant de personne. Toujours sous les 4 096 octets. bandeau :
    l'application a créé le canal « conversations » (l'importance d'un canal ne change plus une fois créé sur le téléphone)."""
    canal = cat.canal or cat.code
    m = {"to": jeton, "title": _court(titre, MAX_TITRE), "body": _court(corps, MAX_CORPS),
         "data": {"lien": lien, "categorie": cat.code}, "channelId": "conversations" if bandeau and canal == "messages" else canal,
         "sound": "default", "priority": cat.priorite, "ttl": cat.ttl}
    if tag:
        m["tag"] = tag  # Android : remplace la notification de même tag déjà affichée
    return m


def _demander(url: str, corps: Any, essais: int = 3, delai: Tuple[int, int] = DELAI) -> Tuple[Optional[int], Any]:
    """Nouvel essai après une erreur réseau, un 429 ou un 5xx, avec des pauses de 2 puis 4 s.
    Statut None : réseau injoignable."""
    statut, rep = None, None
    for essai in range(essais):
        if essai:
            attendre(PAUSES[essai - 1])
        try:
            statut, rep = poster(url, corps, entetes(), delai)
        except requests.RequestException:
            statut, rep = None, None
            continue
        if statut != 429 and statut < 500:
            break
    return statut, rep


def _erreurs_requete(rep: Any) -> List[dict]:
    errs = rep.get("errors") if isinstance(rep, dict) else None
    return [e for e in errs if isinstance(e, dict)] if isinstance(errs, list) else []


def _echec(statut: Optional[int], rep: Any) -> str:
    if statut is None:
        return "réseau"
    codes = [e.get("code") for e in _erreurs_requete(rep)]
    return _code(codes[0], f"HTTP {statut}") if codes else f"HTTP {statut}"


def _code_detail(reponse: dict) -> str:
    details = reponse.get("details")
    return _code(details.get("error") if isinstance(details, dict) else None)


def _etrangers(rep: Any) -> Set[str]:
    """PUSH_TOO_MANY_EXPERIENCE_IDS : jetons des autres projets Expo d'après « details » (jetons rangés par projet).
    On garde le projet de l'app, à défaut le groupe le plus nombreux. Vide si la réponse est illisible."""
    for e in _erreurs_requete(rep):
        details = e.get("details")
        if e.get("code") != "PUSH_TOO_MANY_EXPERIENCE_IDS" or not isinstance(details, dict):
            continue
        groupes = {p: {j for j in v if isinstance(j, str)} for p, v in details.items() if isinstance(v, list)}
        if not groupes:
            return set()
        garde = next((p for p in PROJETS if p in groupes), None) or max(groupes, key=lambda p: len(groupes[p]))
        return set().union(*(v for p, v in groupes.items() if p != garde))
    return set()


def _tickets(cursor, lot: List[dict], rep: Any, bilan: Bilan) -> List[str]:
    """Un ticket par message, dans l'ordre : « ok » enregistré (reçu à lire plus tard), DeviceNotRegistered désactivé."""
    data = rep.get("data") if isinstance(rep, dict) else None
    if not isinstance(data, list) or len(data) != len(lot):
        bilan.erreurs["tickets manquants"] += len(lot)
        return []
    t = horodatage()
    acceptes, desinscrits = [], []
    for a, ticket in zip(lot, data):
        ticket = ticket if isinstance(ticket, dict) else {}
        if ticket.get("status") == "ok":
            bilan.acceptes += 1
            if isinstance(ticket.get("id"), str) and 0 < len(ticket["id"]) <= 100:
                acceptes.append((ticket["id"], a["id"], t))
            continue
        code = _code_detail(ticket)
        bilan.erreurs[code] += 1
        if code == "DeviceNotRegistered":
            desinscrits.append((a["id"], t))
    cursor.executemany("INSERT INTO tickets_push (id, appareil_id, cree_le) VALUES (?, ?, ?) ON CONFLICT (id) DO NOTHING",
                       acceptes)
    cursor.executemany(DESINSCRIT, desinscrits)
    return [x[0] for x in acceptes]


def _envoyer(conn, cat: Categorie, appareils: List[dict], titre: str, corps: str, lien: str, tag: Optional[str],
             bilan: Bilan) -> List[str]:
    """Android par lots de 100 chez Expo, puis les navigateurs un par un. Renvoie les tickets Expo acceptés."""
    # Jamais de transaction ouverte pendant un appel réseau (jusqu'à 51 s avec les essais) : sous PostgreSQL, même la
    # lecture des destinataires en ouvre une, et ses verrous feraient attendre une migration, puis toutes les routes
    conn.commit()
    cursor = conn.cursor()
    bilan.appareils += len(appareils)
    web = [a for a in appareils if a.get("plateforme") == "web"]
    appareils = [a for a in appareils if a.get("plateforme") != "web"]
    _envoyer_web(conn, cat, web, titre, corps, lien, tag, bilan)
    tickets: List[str] = []
    for i in range(0, len(appareils), PAR_ENVOI):
        lot = appareils[i:i + PAR_ENVOI]
        statut, rep = _demander(URL_ENVOI, [message_expo(a["expo_token"], cat, titre, corps, lien, tag, a["bandeau"]) for a in lot])
        etrangers = _etrangers(rep) if statut == 400 else set()
        if etrangers:
            # Expo rejette tout le lot : jetons étrangers désactivés, le reste renvoyé une seule fois
            ids = [a["id"] for a in lot if a["expo_token"] in etrangers]
            if ids:
                cursor.execute(f"UPDATE appareils SET actif = 0 WHERE id IN ({_marques(len(ids))})", tuple(ids))
                conn.commit()
            bilan.etrangers += len(ids)
            lot = [a for a in lot if a["expo_token"] not in etrangers]
            if not lot:
                continue
            statut, rep = _demander(URL_ENVOI, [message_expo(a["expo_token"], cat, titre, corps, lien, tag, a["bandeau"]) for a in lot])
        if statut == 200:
            tickets += _tickets(cursor, lot, rep, bilan)
        else:
            bilan.erreurs[_echec(statut, rep)] += len(lot)
        conn.commit()
    return tickets


# ---------------------------------------------------------------------------
# Web Push (version web, iPhone compris) : un envoi par navigateur, chiffré pour lui ; pas de reçu à relire
# ---------------------------------------------------------------------------
def b64(texte: str) -> bytes:
    """base64url, avec ou sans « = » final ; ValueError si le texte est illisible."""
    return base64.urlsafe_b64decode(texte + "=" * (-len(texte) % 4))


def cle_vapid() -> Optional[Tuple[Vapid02, str]]:
    """(clé de signature, clé publique en base64url pour le navigateur) ; None si VAPID_PRIVE est absente ou illisible."""
    try:
        octets = b64((os.getenv("VAPID_PRIVE") or "").strip())
        if len(octets) != 32:
            return None
        prive = ec.derive_private_key(int.from_bytes(octets, "big"), ec.SECP256R1())
    except (ValueError, TypeError):
        return None
    publique = prive.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    return Vapid02(private_key=prive), base64.urlsafe_b64encode(publique).rstrip(b"=").decode()


def message_web(cat: Categorie, titre: str, corps: str, lien: str, tag: Optional[str] = None) -> str:
    """Lu par public/sw.js de l'app ; mêmes règles que message_expo() (aucune donnée de personne), bien sous 4 Ko."""
    m = {"title": _court(titre, MAX_TITRE), "body": _court(corps, MAX_CORPS), "lien": lien, "categorie": cat.code}
    if tag:
        m["tag"] = tag
    return json.dumps(m, ensure_ascii=False)


def _origine(url: str) -> str:
    return "/".join(url.split("/", 3)[:3])


def _envoyer_web(conn, cat: Categorie, appareils: List[dict], titre: str, corps: str, lien: str, tag: Optional[str],
                 bilan: Bilan):
    if not appareils:
        return
    vapid = cle_vapid()
    if vapid is None:
        bilan.erreurs["VAPID absente"] += len(appareils)
        return
    donnees, t = message_web(cat, titre, corps, lien, tag), horodatage()
    expire = int(maintenant().timestamp()) + 12 * 3600
    desinscrits = []
    for a in appareils:
        try:
            # Jeton VAPID propre à chaque service (aud = son origine) ; « high » : livré même en économie d'énergie
            entetes = {"Urgency": "high" if cat.priorite == "high" else "normal",
                       **vapid[0].sign({"sub": SUJET, "aud": _origine(a["expo_token"]), "exp": expire})}
            statut = poster_web({"endpoint": a["expo_token"], "keys": json.loads(a.get("cles") or "")}, donnees,
                                entetes, cat.ttl)
        except requests.RequestException:
            bilan.erreurs["web réseau"] += 1
            continue
        except Exception as e:
            # Clés illisibles : le navigateur se réabonne à son lancement suivant. Jamais le message (il cite l'adresse)
            bilan.erreurs[f"web {type(e).__name__}"] += 1
            continue
        if 200 <= statut < 300:
            bilan.acceptes += 1
        elif statut in FINS_WEB:
            bilan.erreurs["DeviceNotRegistered"] += 1
            desinscrits.append((a["id"], t))
        else:
            bilan.erreurs[f"web HTTP {statut}"] += 1
    conn.cursor().executemany(DESINSCRIT, desinscrits)
    conn.commit()


# ---------------------------------------------------------------------------
# Reçus et ménage
# ---------------------------------------------------------------------------
def lire_recus(conn, ids: Optional[Sequence[str]] = None, essais: int = 3, delai: Tuple[int, int] = DELAI,
               limite: Optional[int] = None) -> Tuple["Counter[str]", int]:
    """Reçus des tickets âgés de 15 minutes à 24 h (ou des tickets donnés), par lots de 1 000 : (compteurs, tickets effacés).
    Reçu lu : ticket effacé. DeviceNotRegistered : appareil désactivé, sauf s'il s'est réenregistré depuis le ticket.
    Reçu pas encore prêt : ticket gardé pour la lecture suivante."""
    cursor = conn.cursor()
    if ids is not None:
        if not ids:
            return Counter(), 0
        cursor.execute(f"SELECT id, appareil_id, cree_le FROM tickets_push WHERE id IN ({_marques(len(ids))}) ORDER BY id",
                       tuple(ids))
    else:
        t = maintenant()
        query = "SELECT id, appareil_id, cree_le FROM tickets_push WHERE cree_le <= ? AND cree_le > ? ORDER BY cree_le, id"
        params: List[Any] = [horodatage(t - RECU_APRES), horodatage(t - RECU_GARDE)]
        if limite:
            query += " LIMIT ?"
            params.append(limite)
        cursor.execute(query, tuple(params))
    tickets = rows(cursor)
    conn.commit()  # lecture terminée avant l'appel à Expo (voir _envoyer)
    recus: "Counter[str]" = Counter()
    effaces = 0
    for i in range(0, len(tickets), PAR_LECTURE):
        lot = tickets[i:i + PAR_LECTURE]
        statut, rep = _demander(URL_RECUS, {"ids": [x["id"] for x in lot]}, essais, delai)
        donnees = rep.get("data") if statut == 200 and isinstance(rep, dict) else None
        if not isinstance(donnees, dict):
            recus[_echec(statut, rep)] += 1
            break
        lus, desinscrits = [], []
        for x in lot:
            recu = donnees.get(x["id"])
            if not isinstance(recu, dict):
                continue
            code = "ok" if recu.get("status") == "ok" else _code_detail(recu)
            recus[code] += 1
            lus.append((x["id"],))
            if code == "DeviceNotRegistered":
                desinscrits.append((x["appareil_id"], x["cree_le"]))
        cursor.executemany(DESINSCRIT, desinscrits)
        cursor.executemany("DELETE FROM tickets_push WHERE id = ?", lus)
        conn.commit()
        effaces += len(lus)
    return recus, effaces


def _recus_apres(conn):
    """Après un envoi accepté par Expo, jamais avant : un seul essai, délai court, 1 000 reçus au plus ;
    la tâche quotidienne lit le reste. Expo injoignable : rien à lire, aucune attente de plus."""
    recus, _ = lire_recus(conn, essais=1, delai=DELAI_COURT, limite=PAR_LECTURE)
    if recus:
        print(f"[notif] reçus : {_dico(recus)}")
        _alerte_fcm(recus)


def effacer_appareils(cursor, ids: Sequence[int]) -> int:
    """Appareils et leurs tickets (sans clé étrangère, effacés d'abord) : nombre de tickets effacés."""
    tickets = 0
    for i in range(0, len(ids), 500):
        part = tuple(ids[i:i + 500])
        cursor.execute(f"DELETE FROM tickets_push WHERE appareil_id IN ({_marques(len(part))})", part)
        tickets += cursor.rowcount
        cursor.execute(f"DELETE FROM appareils WHERE id IN ({_marques(len(part))})", part)
    return tickets


def menage(conn) -> Tuple[int, int]:
    """Tickets de plus de 24 h ; appareils désinscrits, de session coupée (mot de passe changé ou réinitialisé,
    compte désactivé) ou non rafraîchis depuis 180 jours, avec leurs tickets : (tickets effacés, appareils effacés)."""
    cursor = conn.cursor()
    t = maintenant()
    cursor.execute("DELETE FROM tickets_push WHERE cree_le <= ?", (horodatage(t - RECU_GARDE),))
    tickets = cursor.rowcount
    cursor.execute("""
        SELECT a.id FROM appareils a LEFT JOIN utilisateurs u ON u.id = a.utilisateur_id
        WHERE a.actif = 0 OR u.id IS NULL OR a.version <> COALESCE(u.jeton_version, -1) OR a.maj_le <= ?
    """, (horodatage(t - APPAREIL_GARDE),))
    ids = [r[0] for r in cursor.fetchall()]
    tickets += effacer_appareils(cursor, ids)
    conn.commit()
    return tickets, len(ids)


def quotidien() -> dict:
    """Tâche quotidienne : reçus en attente, puis ménage. Rien que des compteurs (réponse visible dans le journal GitHub)."""
    conn = get_db_connection()
    try:
        recus, lus = lire_recus(conn)
        tickets, appareils = menage(conn)
    finally:
        conn.close()
    print(f"[notif] tâche quotidienne : reçus {_dico(recus)}, "
          f"{_n(lus + tickets, 'ticket')} et {_n(appareils, 'appareil')} effacés")
    _alerte_fcm(recus)
    return {"recus": dict(recus), "tickets_effaces": lus + tickets, "appareils_effaces": appareils}


# ---------------------------------------------------------------------------
# Points d'entrée
# ---------------------------------------------------------------------------
def nom_court(prenom: str, nom: str) -> str:
    """« Prénom N. » : jamais le nom complet dans une notification."""
    prenom, nom = " ".join((prenom or "").split()), (nom or "").strip()
    return f"{prenom} {nom[0].upper()}." if nom else prenom


# strftime("%a") suit la langue du système (anglaise sur Render) : jours écrits en dur
JOURS = ("lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim.")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def jour(valeur: Optional[str]) -> Optional[date]:
    """Date « AAAA-MM-JJ » d'un événement ; None si elle est illisible (le serveur accepte encore une date libre)."""
    if not isinstance(valeur, str) or not _DATE.fullmatch(valeur):
        return None
    try:
        return date.fromisoformat(valeur)
    except ValueError:
        return None


def a_venir(d: Optional[date]) -> bool:
    """Aujourd'hui ou plus tard, en UTC et sur la date seule, comme les présences : aucun fuseau à gérer."""
    return d is not None and d >= maintenant().date()


def quand(d: date, heure: Optional[str] = "", lieu: Optional[str] = "") -> str:
    """« sam. 14/11 à 14:00, Salle du club » ; sans heure : « sam. 14/11, … »."""
    texte = f"{JOURS[d.weekday()]} {d:%d/%m}"
    heure, lieu = " ".join((heure or "").split()), " ".join((lieu or "").split())
    if heure:
        texte += f" à {heure}"
    return f"{texte}, {lieu}" if lieu else texte


def _en_fond(tache: Callable[..., None], *args: Any):
    """Une erreur imprévue n'écrit que sa classe : son message ou sa trace peuvent contenir un jeton."""
    try:
        tache(*args)
    except Exception as e:
        print(f"[notif] échec : {type(e).__name__}")


def notifier(taches: BackgroundTasks, club_id: int, categorie: str, titre: str, corps: str, lien: str,
             comptes: Optional[Iterable[int]] = None, sauf: Iterable[int] = (), tag: Optional[str] = None):
    """Envoi après la réponse, en tâche de fond : l'auteur n'attend pas Expo.
    comptes : comptes visés (None = tout le club) ; sauf : comptes exclus, l'auteur toujours compris."""
    if categorie not in PAR_CODE:
        raise ValueError(f"Catégorie inconnue : {categorie}")
    taches.add_task(_en_fond, diffuser, club_id, categorie, titre, corps, lien,
                    None if comptes is None else tuple(comptes), tuple(sauf), tag)


def diffuser(club_id: int, categorie: str, titre: str, corps: str, lien: str,
             comptes: Optional[Sequence[int]] = None, sauf: Sequence[int] = (), tag: Optional[str] = None):
    """Tâche de fond de notifier(), avec sa propre connexion. Les reçus en attente sont lus après l'envoi."""
    cat = PAR_CODE[categorie]
    bilan = Bilan()
    conn = get_db_connection()
    try:
        _envoyer(conn, cat, _choisir(conn.cursor(), club_id, cat, comptes, sauf, bilan), titre, corps, lien, tag, bilan)
        bilan.journal(cat.code)
        if bilan.acceptes:
            _recus_apres(conn)
    finally:
        conn.close()


def discussion(taches: BackgroundTasks, club_id: int, canal_id: int, canal: str, auteur_id: int, auteur: str,
               mentions: Iterable[int] = (), abonnes: Iterable[int] = (), categorie: str = "messages",
               repondu: Optional[int] = None):
    """Après un message d'un canal : celui à qui il répond et les mentions d'abord, puis les abonnés (« messages », ou « prives »),
    sauf l'auteur, ceux qui ont la conversation à l'écran et ceux qui viennent d'être notifiés. Titre : le nom du canal ;
    jamais le texte ; auteur = nom_court()."""
    taches.add_task(_en_fond, _discussion, club_id, canal_id, canal, auteur_id, auteur, tuple(mentions), tuple(abonnes),
                    categorie, repondu)


def _mention(auteur_id: int) -> Callable[[int], bool]:
    def accepter(uid: int) -> bool:
        if not (MENTION_COUPLE.libre((auteur_id, uid)) and MENTION_AUTEUR.libre(auteur_id)):
            return False
        MENTION_COUPLE.noter((auteur_id, uid))
        MENTION_AUTEUR.noter(auteur_id)
        return True
    return accepter


def _discussion(club_id: int, canal_id: int, canal: str, auteur_id: int, auteur: str, mentions: Sequence[int],
                abonnes: Sequence[int], categorie: str, repondu: Optional[int]):
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        acceptes = 0
        notifies: Set[int] = direct.regardent(canal_id)
        etapes = [("mentions", () if repondu is None else (repondu,), _mention(auteur_id), f"{auteur} t'a répondu", None),
                  ("mentions", mentions, _mention(auteur_id), f"{auteur} t'a mentionné", None),
                  (categorie, abonnes, lambda uid: MESSAGES.prendre((uid, canal_id)), f"Nouveau message de {auteur}",
                   f"canal-{canal_id}")]
        for code, comptes, accepter, corps, tag in etapes:
            if not comptes:
                continue
            cat, bilan = PAR_CODE[code], Bilan()
            tous = _choisir(cursor, club_id, cat, comptes, (auteur_id, *notifies), bilan)
            appareils = _limiter(tous, accepter)
            bilan.retenus = len(tous) - len(appareils)
            notifies |= {a["utilisateur_id"] for a in appareils}
            _envoyer(conn, cat, appareils, canal, corps, f"/canal/{canal_id}", tag, bilan)
            bilan.journal(code)
            acceptes += bilan.acceptes
        if acceptes:
            _recus_apres(conn)
    finally:
        conn.close()


def essai(club_id: int, utilisateur_id: int) -> dict:
    """Notification d'essai (general, sans interrupteur) envoyée tout de suite à ses propres appareils, puis reçus
    relus environ 5 s après : une clé FCM absente (InvalidCredentials) se voit aussitôt."""
    bilan = Bilan()
    conn = get_db_connection()
    try:
        appareils = _choisir(conn.cursor(), club_id, GENERAL, (utilisateur_id,), (), bilan)
        tickets = _envoyer(conn, GENERAL, appareils, "PingMaster", "Notification d'essai : tout fonctionne.",
                           "/notifications", None, bilan)
        if tickets:
            attendre(RELECTURE_ESSAI)
            recus, _ = lire_recus(conn, ids=tickets, essais=1, delai=DELAI_COURT)
            bilan.erreurs.update({k: v for k, v in recus.items() if k != "ok"})
    except Exception as e:
        print(f"[notif] échec : {type(e).__name__}")
        bilan.erreurs["échec"] += 1
    finally:
        conn.close()
    bilan.journal(GENERAL.code)
    return {"appareils": bilan.appareils, "acceptes": bilan.acceptes, "ecartes": bilan.ecartes,
            "erreurs": dict(bilan.erreurs)}
