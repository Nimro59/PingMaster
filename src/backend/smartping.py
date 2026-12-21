"""Données de la FFTT (API Smartping 2.0) : appels signés, un par un et plafonnés, cache de 24 h, interrupteur.

Seul ce serveur interroge l'API, avec les seuls paramètres du club : son numéro d'affiliation, les licences de ses
joueurs et les identifiants renvoyés par l'API (dossier de demande, §8.2). Une réponse ne garde que les champs utilisés
(§5) : ni certificat médical, ni coordonnées ; nationalité, mutation et grades seulement pour les usages internes
(FFTT_INTERNE=1). Cache (table fftt_cache) jamais servi au-delà de 24 h (CGU, art. 4.2) : la tâche quotidienne relit tout
ce qui a plus de 6 h (renouveler), les pages ne relisent qu'après 23 h ; purgé par la tâche et à chaque coupure. Après une
panne, plus d'appel pendant une minute (REPOS).

Variables d'environnement : FFTT_ID, FFTT_MDP, FFTT_SERIE (identifiants : jamais dans le code ni dans les journaux),
FFTT_ACTIF=0 (tout couper), FFTT_REGISTRE=1 (registre des licenciés tenu par l'API, une fois l'accord écrit de la FFTT
obtenu), FFTT_INTERNE=1 (usages internes, non publiés, de la nationalité, de la mutation et des grades, à l'accord de la
FFTT), FFTT_ADVERSAIRES=1 (feuilles des autres rencontres des poules, à la demande : à annoncer un mois avant à la FFTT, le
dossier ne prévoit que celles du club), FFTT_URL (adresse de l'API), FFTT_MAX_JOUR (appels par jour au plus), FFTT_FIN (fin
de l'habilitation, AAAA-MM-JJ).
"""
import hashlib
import hmac
import json
import os
import re
import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Dict, List, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo

import requests
from defusedxml import ElementTree

import fftt
import journal
from database import get_db_connection
from import_licencies import cle_licence

PARIS = ZoneInfo("Europe/Paris")
URL = (os.getenv("FFTT_URL") or "https://www.fftt.com/mobile/pxml").rstrip("/")
FRAIS = timedelta(hours=23)
GARDE = timedelta(hours=24)
RENOUVELE = timedelta(hours=6)  # tâche quotidienne : tout est relu, même si elle part plus tôt que la veille
ESPACE = 0.3  # secondes au moins entre deux appels
RELANCE = 2.0  # secondes avant l'unique relance d'un appel en panne
REPOS = 60.0  # secondes sans appel après une panne : les pages ne restent pas bloquées sur une FFTT injoignable
DELAI = 10
MAX_OCTETS = 2_000_000
MAX_JOUR = int(os.getenv("FFTT_MAX_JOUR") or 1500)
FIN = os.getenv("FFTT_FIN") or "2028-12-15"

NON_CONFIGURE = "Données FFTT non configurées sur le serveur."
COUPE = "Données FFTT coupées par l'administrateur."
HORS_SERVICE = "Données FFTT momentanément indisponibles : réessaie plus tard."
PLAFOND = "Données FFTT : trop d'appels aujourd'hui, réessaie demain."
SANS_NUMERO = "Numéro d'affiliation du club manquant ou invalide (Admin › Club)."

# Élément de chaque enregistrement et champs gardés, par flux. Plusieurs éléments : chaque enregistrement porte le
# nom du sien dans « _ ». Jamais les coordonnées du correspondant d'un club (xml_club_detail).
CHAMPS: Dict[str, Dict[str, Tuple[str, ...]]] = {
    "xml_licence_b": {"licence": ("idlicence", "licence", "nom", "prenom", "sexe", "cat", "type", "validation",
                                  "point", "pointm", "apointm", "initm")},
    "xml_joueur": {"joueur": ("licence", "nom", "prenom", "club", "point", "valcla", "valinit", "apoint", "clast", "clpro",
                              "clglob", "aclglob", "rangdep", "rangreg", "clnat")},
    "xml_histo_classement": {"histo": ("saison", "phase", "point", "echelon", "place")},
    "xml_partie_mysql": {"partie": ("idpartie", "date", "advnompre", "advclaof", "vd", "pointres", "coefchamp")},
    "xml_partie": {"partie": ("idpartie", "date", "nom", "classement", "epreuve", "victoire", "forfait", "coefchamp")},
    "xml_equipe": {"equipe": ("idequipe", "libequipe", "libdivision", "liendivision", "idepr", "libepr")},
    "xml_result_equ": {"tour": ("libelle", "equa", "equb", "scorea", "scoreb", "lien", "dateprevue", "datereelle",
                                "heurereelle"),
                       "classement": ("poule", "clt", "equipe", "joue", "pts", "numero", "vic", "def", "nul", "pf",
                                      "pg", "pp", "idequipe")},
    "xml_chp_renc": {"resultat": ("equa", "equb", "resa", "resb"), "joueur": ("xja", "xca", "xjb", "xcb"),
                     "partie": ("ja", "scorea", "jb", "scoreb", "detail")},
    "xml_club_detail": {"club": ("numero", "nom", "nomsalle", "adressesalle1", "adressesalle2", "adressesalle3",
                                 "codepsalle", "villesalle", "latitude", "longitude")},
    "xml_organisme": {"organisme": ("libelle", "id", "code")},
    "xml_epreuve": {"epreuve": ("idepreuve", "libelle", "typepreuve")},
    "xml_division": {"division": ("iddivision", "libelle")},
    "xml_result_indiv": {"tour": ("libelle", "lien", "date"), "classement": ("rang", "nom", "prenom", "clt", "club", "points"),
                         "partie": ("libelle", "vain", "perd", "forfait")},
    "xml_res_cla": {"classement": ("rang", "nom", "clt", "club", "points")},
}
INTERNES = ("mutation", "natio", "arb", "ja")  # xml_licence_b, usages internes seulement (dossier, §6)


class Indisponible(Exception):
    """Données FFTT inaccessibles ; le message s'affiche tel quel."""


class _Panne(Exception):
    """Réseau, statut HTTP ou XML illisible : une relance."""


class _Refus(Exception):
    """L'API refuse l'accès (identifiants, signature) : pas de relance."""


def identifiants() -> Optional[Tuple[str, str, str]]:
    ids = tuple((os.getenv(k) or "").strip() for k in ("FFTT_ID", "FFTT_MDP", "FFTT_SERIE"))
    actif = (os.getenv("FFTT_ACTIF") or "1").strip() != "0"
    return ids if actif and all(ids) else None  # type: ignore[return-value]


def registre() -> bool:
    return (os.getenv("FFTT_REGISTRE") or "").strip() == "1"


def interne() -> bool:
    return (os.getenv("FFTT_INTERNE") or "").strip() == "1"


def adversaires() -> bool:
    return (os.getenv("FFTT_ADVERSAIRES") or "").strip() == "1"


def _champs(script: str) -> Dict[str, Tuple[str, ...]]:
    if script == "xml_licence_b" and interne():
        return {"licence": CHAMPS[script]["licence"] + INTERNES}
    return CHAMPS[script]


def signer(tm: str, mdp: str) -> str:
    """Timestamp signé (spécification §Conventions) : HMAC-SHA1 du timestamp, avec pour clé le MD5 hexadécimal du
    mot de passe. Le mot de passe lui-même ne quitte jamais le serveur."""
    cle = hashlib.md5(mdp.encode()).hexdigest()
    return hmac.new(cle.encode(), tm.encode(), hashlib.sha1).hexdigest()


def horodatage(maintenant: Optional[datetime] = None) -> str:
    """AAAAMMJJHHMMSSmmm, heure de Paris."""
    m = (maintenant or datetime.now(PARIS)).astimezone(PARIS)
    return m.strftime("%Y%m%d%H%M%S") + f"{m.microsecond // 1000:03d}"


def _http(url: str, params: Dict[str, str]) -> bytes:
    try:
        with requests.get(url, params=params, timeout=DELAI, stream=True, allow_redirects=False,
                          headers={"User-Agent": "PingMaster"}) as r:
            if r.status_code != 200:
                raise _Panne(f"HTTP {r.status_code}")
            contenu = r.raw.read(MAX_OCTETS + 1, decode_content=True)
    except requests.RequestException as e:
        # Jamais l'URL : elle porte le timestamp signé
        raise _Panne(type(e).__name__) from None
    if len(contenu) > MAX_OCTETS:
        raise _Panne("réponse trop volumineuse")
    return contenu


transport: Callable[[str, Dict[str, str]], bytes] = _http  # remplacé dans les tests


def _lire(contenu: bytes, script: str) -> List[dict]:
    try:
        racine = ElementTree.fromstring(contenu)
    except Exception:
        raise _Panne("XML illisible") from None
    if racine.tag == "autorisation":
        raise _Refus((racine.findtext("motif") or "accès refusé")[:80])
    gardes = _champs(script)
    res = []
    for e in racine:
        if e.tag in gardes:
            r = {c.tag: (c.text or "").strip()[:400] for c in e if c.tag in gardes[e.tag]}
            res.append({**r, "_": e.tag} if len(gardes) > 1 else r)
    return res


_verrou = threading.Lock()  # un appel à la fois ; tenu pendant l'appel
_etat = {"jour": None, "appels": 0, "dernier": 0.0, "erreur": None, "succes": None, "repos": 0.0}


def _appeler(script: str, params: Dict[str, str]) -> List[dict]:
    """Sous _verrou. Une relance espacée après une panne ; jamais après un refus."""
    ids = identifiants()
    if ids is None:
        raise Indisponible(NON_CONFIGURE)
    ident, mdp, serie = ids
    if time.monotonic() < _etat["repos"]:
        raise Indisponible(HORS_SERVICE)
    aujourdhui = date.today()
    if _etat["jour"] != aujourdhui:
        _etat.update(jour=aujourdhui, appels=0)
    for essai in range(2):
        if _etat["appels"] >= MAX_JOUR:
            raise Indisponible(PLAFOND)
        attente = ESPACE - (time.monotonic() - _etat["dernier"])
        if attente > 0:
            time.sleep(attente)
        _etat["appels"] += 1
        tm = horodatage()
        try:
            enregistrements = _lire(transport(f"{URL}/{script}.php",
                                              {"serie": serie, "tm": tm, "tmc": signer(tm, mdp), "id": ident, **params}),
                                    script)
            _etat.update(dernier=time.monotonic(), succes=_iso(_maintenant()), erreur=None)
            return enregistrements
        except _Refus as e:
            _etat.update(dernier=time.monotonic(), erreur=f"Refus de la FFTT : {e}")
            print(f"[fftt] accès refusé ({script}) : {e}")
            journal.noter("fftt_refus", detail=f"{script} : {e}")
            raise Indisponible(HORS_SERVICE) from None
        except _Panne as e:
            _etat.update(dernier=time.monotonic(), erreur=f"{script} : {e}")
            print(f"[fftt] panne ({script}, essai {essai + 1}) : {e}")
            if essai == 0:
                time.sleep(RELANCE)
    _etat["repos"] = time.monotonic() + REPOS
    raise Indisponible(HORS_SERVICE)


def initialiser() -> bool:
    """Initialisation du numéro de série (une seule fois, pour tout nouveau numéro) : vrai si l'accès est autorisé."""
    ids = identifiants()
    if ids is None:
        raise Indisponible(NON_CONFIGURE)
    ident, mdp, serie = ids
    tm = horodatage()
    contenu = transport(f"{URL}/xml_initialisation.php", {"serie": serie, "tm": tm, "tmc": signer(tm, mdp), "id": ident})
    return ElementTree.fromstring(contenu).findtext("appli") == "1"


# ---------------------------------------------------------------------------
# Cache et interrupteur
# ---------------------------------------------------------------------------
def _maintenant() -> datetime:
    return datetime.now(timezone.utc)


def _iso(m: datetime) -> str:
    return m.strftime("%Y-%m-%dT%H:%M:%SZ")


def _date(iso: str) -> datetime:
    return datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _cle(script: str, params: Dict[str, str]) -> str:
    # Avec les usages internes, la liste du club garde d'autres champs : une autre réponse
    interieur = "#interne" if script == "xml_licence_b" and interne() else ""
    return script + "?" + "&".join(f"{k}={v}" for k, v in sorted(params.items())) + interieur


def _coupe(cursor) -> bool:
    cursor.execute("SELECT valeur FROM reglages WHERE cle = 'fftt_coupe'")
    r = cursor.fetchone()
    return bool(r and r[0] == "1")


def _consulter(cle: str) -> Tuple[bool, Optional[Tuple[List[dict], datetime]]]:
    """(coupé, (enregistrements, reçu le) du cache ou None)."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        coupe = _coupe(cursor)
        cursor.execute("SELECT contenu, recu FROM fftt_cache WHERE cle = ?", (cle,))
        c = cursor.fetchone()
        return coupe, (json.loads(c[0]), _date(c[1])) if c else None
    finally:
        conn.close()


def _garder(cle: str, enregistrements: List[dict], recu: datetime):
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("INSERT INTO fftt_cache (cle, contenu, recu) VALUES (?, ?, ?) ON CONFLICT (cle) DO UPDATE "
                       "SET contenu = excluded.contenu, recu = excluded.recu",
                       (cle, json.dumps(enregistrements, ensure_ascii=False), _iso(recu)))
        conn.commit()
    finally:
        conn.close()


_frais: ContextVar[timedelta] = ContextVar("frais", default=FRAIS)


@contextmanager
def renouveler():
    """Le temps de la tâche quotidienne, toute réponse de plus de RENOUVELE est relue : les pages du lendemain n'attendent
    pas la FFTT."""
    jeton = _frais.set(RENOUVELE)
    try:
        yield
    finally:
        _frais.reset(jeton)


def depuis(recu: str) -> timedelta:
    """Âge maximal d'une réponse à lire avec une autre, reçue à `recu` : pas plus ancienne qu'elle."""
    return min(_frais.get(), _maintenant() - _date(recu) + timedelta(minutes=1))


def lire(script: str, frais: Optional[timedelta] = None, **params: str) -> Tuple[List[dict], str]:
    """(enregistrements, date de réception ISO) : du cache s'il a moins de `frais` (FRAIS par défaut), sinon de l'API ; si
    l'API est en panne, du cache encore 24 h. Lève Indisponible sinon."""
    cle, age = _cle(script, params), _frais.get() if frais is None else frais
    coupe, en_cache = _consulter(cle)
    if coupe:
        raise Indisponible(COUPE)
    if en_cache and _maintenant() - en_cache[1] < age:
        return en_cache[0], _iso(en_cache[1])
    with _verrou:
        coupe, en_cache = _consulter(cle)  # rempli pendant l'attente du verrou ?
        if coupe:
            raise Indisponible(COUPE)
        if en_cache and _maintenant() - en_cache[1] < age:
            return en_cache[0], _iso(en_cache[1])
        try:
            enregistrements = _appeler(script, params)
        except Indisponible:
            if en_cache and _maintenant() - en_cache[1] < GARDE:
                return en_cache[0], _iso(en_cache[1])
            raise
        recu = _maintenant()
        _garder(cle, enregistrements, recu)
        return enregistrements, _iso(recu)


def _du_cache(cursor, demandes: Sequence[Tuple[str, Dict[str, str]]], age: timedelta) -> Dict[str, Tuple[List[dict], str]]:
    cles, limite = sorted({_cle(s, p) for s, p in demandes}), _maintenant() - age
    res: Dict[str, Tuple[List[dict], str]] = {}
    for i in range(0, len(cles), 200):
        lot = cles[i:i + 200]
        cursor.execute(f"SELECT cle, contenu, recu FROM fftt_cache WHERE cle IN ({', '.join('?' * len(lot))})", tuple(lot))
        res.update({c: (json.loads(t), recu) for c, t, recu in cursor.fetchall() if _date(recu) > limite})
    return res


def en_cache(cursor, demandes: Sequence[Tuple[str, Dict[str, str]]]) -> Dict[str, List[dict]]:
    """Réponses de moins de 24 h déjà en cache, sans aucun appel (pages du club, contrôles des compositions), par
    clé (cle()) ; rien si coupé."""
    if not demandes or _coupe(cursor):
        return {}
    return {c: recs for c, (recs, _) in _du_cache(cursor, demandes, GARDE).items()}


def lire_lot(demandes: Sequence[Tuple[str, Dict[str, str]]], budget: float = 60.0) -> Dict[str, Tuple[List[dict], str]]:
    """Comme lire(), pour plusieurs demandes : une seule lecture du cache, puis un appel par réponse manquante pendant
    `budget` secondes au plus. Une réponse indisponible ou pas encore lue est absente ; lève Indisponible si la FFTT est
    coupée, ou si aucune réponse n'est disponible."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        if _coupe(cursor):
            raise Indisponible(COUPE)
        res = _du_cache(cursor, demandes, _frais.get())
    finally:
        conn.close()
    fin, erreur = time.monotonic() + budget, None
    for script, params in demandes:
        if _cle(script, params) in res:
            continue
        if time.monotonic() > fin:
            break
        try:
            res[_cle(script, params)] = lire(script, **params)
        except Indisponible as e:
            erreur = erreur or e
    if erreur and not res:
        raise erreur
    return res


def cle(script: str, **params: str) -> str:
    return _cle(script, params)


def purger() -> int:
    """Supprime les réponses de plus de 24 h (tâche quotidienne)."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM fftt_cache WHERE recu < ?", (_iso(_maintenant() - GARDE),))
        n = cursor.rowcount
        conn.commit()
        return n
    finally:
        conn.close()


def perimer():
    """Actualisation demandée par l'admin : chaque réponse sera relue à la prochaine lecture (l'ancienne sert encore si la
    FFTT est en panne), sauf les feuilles des rencontres jouées, qui ne changent plus."""
    limite = _iso(_maintenant() - FRAIS - timedelta(minutes=1))
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("UPDATE fftt_cache SET recu = ? WHERE recu > ? AND cle NOT LIKE ?", (limite, limite, "xml_chp_renc?%"))
        conn.commit()
    finally:
        conn.close()


def couper(coupe: bool):
    """Interrupteur de l'admin : coupé, plus aucun appel et le cache est vidé sur-le-champ."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("INSERT INTO reglages (cle, valeur) VALUES ('fftt_coupe', ?) ON CONFLICT (cle) DO UPDATE "
                       "SET valeur = excluded.valeur", ("1" if coupe else "0",))
        if coupe:
            cursor.execute("DELETE FROM fftt_cache")
        conn.commit()
    finally:
        conn.close()


def etat(cursor) -> dict:
    cursor.execute("SELECT COUNT(*), MAX(recu) FROM fftt_cache")
    n, recu = cursor.fetchone()
    return {"configure": identifiants() is not None, "coupe": _coupe(cursor), "registre": registre(), "interne": interne(),
            "adversaires": adversaires(), "appels_jour": _etat["appels"] if _etat["jour"] == date.today() else 0,
            "dernier_succes": _etat["succes"] or recu, "derniere_erreur": _etat["erreur"], "reponses": n, "fin": FIN}


# ---------------------------------------------------------------------------
# Données du club
# ---------------------------------------------------------------------------
def numero_club(cursor, club_id: int) -> Optional[str]:
    cursor.execute("SELECT numero_affiliation FROM club WHERE id = ?", (club_id,))
    r = cursor.fetchone()
    numero = re.sub(r"\s", "", (r[0] or "") if r else "")
    return numero if re.fullmatch(r"\d{8}", numero) else None


def licencies(cursor, club_id: int) -> Tuple[List[dict], str]:
    """Licenciés du club selon la FFTT (fftt.licencie), actifs ou non, et date de réception."""
    numero = numero_club(cursor, club_id)
    if numero is None:
        raise Indisponible(SANS_NUMERO)
    enregistrements, recu = lire("xml_licence_b", club=numero)
    return [fftt.licencie(r) for r in enregistrements if r.get("licence")], recu


def licencies_lus(cursor, club_id: int) -> List[dict]:
    """Licenciés du club d'après le cache seul, sans aucun appel (accueil, dossiers) ; vide si rien n'est lu."""
    numero = numero_club(cursor, club_id)
    if numero is None:
        return []
    demande = ("xml_licence_b", {"club": numero})
    return [fftt.licencie(r) for r in en_cache(cursor, [demande]).get(cle(demande[0], **demande[1]), []) if r.get("licence")]


def officiels(cursor, club_id: int) -> Tuple[Dict[str, dict], Optional[str]]:
    """Licenciés FFTT du club par clé de licence, et date de réception ; ({}, None) si indisponibles."""
    try:
        liste, recu = licencies(cursor, club_id)
    except Indisponible:
        return {}, None
    return {cle_licence(o["licence"]): o for o in liste}, recu


def avec_points(cursor, club_id: int, joueurs: List[dict]) -> Optional[str]:
    """Points de la FFTT dans chaque joueur (d'après son numéro de licence ; aucun s'il est inconnu de la FFTT ou si
    les données sont indisponibles), et statuts étranger et muté avec les usages internes ; renvoie la date de
    réception."""
    par_licence, recu = officiels(cursor, club_id)
    for j in joueurs:
        o = par_licence.get(cle_licence(j.get("licence")))
        j["points"] = o["points"] if o else None
        if o and "interne" in o and "etranger" in j:
            # Usages internes (FFTT_INTERNE=1) : étranger et muté de la FFTT à la place des cases du bureau
            j["etranger"], j["mute_saison"] = int(o["interne"]["etranger"]), o["interne"]["mute_saison"]
    return recu


def fiche(cursor, club_id: int, ident: str) -> dict:
    """Fiche FFTT d'un licencié actif du club, désigné par l'identifiant FFTT (jamais par sa licence). LookupError si
    inconnu ; données secondaires manquantes (incomplet) si un flux est indisponible."""
    liste, recu = licencies(cursor, club_id)
    o = next((x for x in liste if x["id"] == ident and x["actif"]), None)
    if o is None:
        raise LookupError(ident)
    lic = o["licence"]
    morceaux: Dict[str, Optional[List[dict]]] = {}
    for script, param in (("xml_joueur", "licence"), ("xml_histo_classement", "numlic"),
                          ("xml_partie_mysql", "licence"), ("xml_partie", "numlic")):
        try:
            morceaux[script], _ = lire(script, **{param: lic})
        except Indisponible:
            morceaux[script] = None
    joueur = (morceaux["xml_joueur"] or [None])[0]
    return {**fftt.fiche(o, joueur, morceaux["xml_histo_classement"] or [], morceaux["xml_partie_mysql"],
                         morceaux["xml_partie"] or []), "maj": recu, "incomplet": None in morceaux.values()}


def invite(licence: str) -> dict:
    """Joueur d'un autre club inscrit à un tournoi interne, d'après le numéro donné par l'organisateur : nom, club et
    points. Rien n'est gardé, hors du cache de 24 h. LookupError si la FFTT ne le connaît pas."""
    recs, _ = lire("xml_joueur", licence=licence)
    j = recs[0] if recs else {}
    if not j.get("nom"):
        raise LookupError(licence)
    mensuels = fftt.nombre(j.get("point"))
    return {"nom": j["nom"], "prenom": j.get("prenom") or "", "club": j.get("club") or "",
            "points": mensuels if mensuels is not None else fftt.nombre(j.get("valcla"))}


if __name__ == "__main__":
    # Nouveau numéro de série (FFTT_SERIE) : à initialiser une fois, avant toute mise en service
    print("Accès autorisé" if initialiser() else "Accès refusé")
