"""Critérium fédéral d'après la FFTT (lot 12) : parcours des joueurs du club tour par tour, classement et parties de
chaque groupe, classement général des divisions où la FFTT le publie (lot 13) ; tours dans l'agenda du club, rappel la
veille aux joueurs du club, résultats notifiés après un tour.

Repères gardés en base (réglage « criterium », décision de Gabriel du 16/12/2026) : épreuve de la saison, nom du club à
la FFTT, calendrier des tours du comité et divisions où jouent des joueurs du club (identifiant, libellé, niveau ;
tours : tableau, groupe, date). Ni nom de joueur ni résultat : classements et parties restent dans le cache de 24 h.
Les divisions du comité, de la ligue, de la zone et du national ne sont parcourues qu'à la première lecture de la
saison, du jour d'un tour aux trois jours suivants et chaque lundi : quelques dizaines d'appels par week-end de tour
(dossier, §8). Les pages lisent le cache, ou l'API au besoin ; l'accueil lit le cache seul.
"""
import json
import re
from collections import defaultdict
from datetime import date, timedelta
from typing import Callable, Dict, List, Optional, Sequence, Tuple
from urllib.parse import parse_qsl

import championnat as champ
import entrainements as ent
import equipes_fftt as ef
import push
import smartping
from database import get_db_connection, insert, one
from fftt import cle, date_fr, decoupe, entier

NIVEAUX = {"F": "National", "Z": "Zone", "L": "Ligue", "D": "Comité"}  # du plus haut au plus bas
ORDRE = {n: i for i, n in enumerate(NIVEAUX)}
# Ligue (2 premiers chiffres du numéro d'affiliation) -> zone, d'après les libellés de xml_organisme
ZONES = {"01": "04", "02": "05", "03": "02", "04": "01", "05": "04", "06": "05", "07": "06", "08": "01", "09": "06",
         "10": "03", "11": "03", "12": "02", "13": "04"}
APRES = 3  # jours après un tour pendant lesquels les divisions sont reparcourues (montées, descentes, saisies tardives)
ATTENTE = 3  # jours après un tour au-delà desquels les résultats partent même si un groupe n'est pas saisi
PERIME = 7  # jours après un tour au-delà desquels ses résultats ne sont plus notifiés
EVENEMENT = "Critérium fédéral, tour {}"
SCRIPT = "xml_result_indiv"


# ---------------------------------------------------------------------------
# Lecture des flux
# ---------------------------------------------------------------------------
def codes(numero: str) -> List[Tuple[str, str]]:
    """Organismes du club d'après son numéro d'affiliation (« 02710041 » : ligue 02, comité 71) : (niveau, code)."""
    ligue, dep = numero[:2], numero[2:4]
    return [("D", f"D{dep}"), ("L", f"L{ligue}"), ("Z", f"Z{ZONES.get(ligue, '07')}"), ("F", "FEDE")]


def tour_de(r: dict) -> Optional[dict]:
    """Un tableau d'une division (« T2 Gr1 », lien « …&cx_tableau=258148 », date)."""
    t = dict(parse_qsl(r.get("lien") or "")).get("cx_tableau", "")
    lib = r.get("libelle") or ""
    m = re.search(r"\bT(?:our)?\s*(\d{1,2})\b", lib, re.I)
    if not (re.fullmatch(r"\d{1,9}", t) and m):
        return None
    g = re.search(r"\bGr(?:oupe)?\s*([0-9A-Za-z]{1,3})\b", lib, re.I)
    return {"tableau": t, "tour": int(m.group(1)), "groupe": g.group(1) if g else None, "date": date_fr(r.get("date"))}


def division_de(libelle: Optional[str]) -> str:
    """« D71_SENIORS M 71 D1 (M,F) » -> « Seniors M D1 » ; « Z05_N2_Seniors Messieurs (M) » -> « N2 Seniors Messieurs »."""
    t = " ".join((libelle or "").split())
    m = re.match(r"([A-Z]{1,4})(\d{0,3})_", t)
    if m:
        t = t[m.end():]
        if m.group(1) == "D" and m.group(2):
            t = re.sub(rf"(?<=\s){m.group(2)}\s", "", t)  # numéro du comité
    t = re.sub(r"\s*\((?:M|F|M,F)\)$", "", t).replace("_", " ")
    mots = (w.capitalize() if w.rstrip(".").isalpha() and w.isupper() and len(w) > 2 else w for w in t.split())
    return " ".join(mots)[:60]


def ligne_de(r: dict) -> dict:
    """Une ligne du classement d'un tableau. Rang 999 : non classé (absent) ; points du critérium « 50E » -> 50."""
    rang = entier(r.get("rang"))
    m = re.match(r"\s*(\d{1,4})", r.get("points") or "")
    return {"rang": rang if rang and rang < 999 else None, "nom": " ".join((r.get("nom") or "").split()),
            "prenom": " ".join((r.get("prenom") or "").split()), "clt": entier(r.get("clt")),
            "club": " ".join((r.get("club") or "").split()), "points": int(m.group(1)) if m else None}


def partie_de(r: dict) -> dict:
    return {"phase": " ".join((r.get("libelle") or "").split()), "vainqueur": " ".join((r.get("vain") or "").split()),
            "perdant": " ".join((r.get("perd") or "").split()), "forfait": bool((r.get("forfait") or "").strip())}


def _lignes(recs: Sequence[dict]) -> List[dict]:
    return [ligne_de(r) for r in recs if r.get("_") == "classement"]


def general_de(r: dict) -> dict:
    """Une ligne du classement général d'une division (xml_res_cla) : « NOM Prénom » dans un seul champ, points « 240F »,
    classement « 1234 » ou « N183 - 2598 »."""
    pts = re.search(r"(\d{3,4})\s*$", r.get("clt") or "")
    nom, prenom = decoupe(r.get("nom") or "")
    return {**ligne_de({**r, "nom": nom, "prenom": prenom}), "clt": int(pts.group(1)) if pts else None}


# ---------------------------------------------------------------------------
# Repères de la saison
# ---------------------------------------------------------------------------
def reperes(cursor) -> Optional[dict]:
    cursor.execute("SELECT valeur FROM reglages WHERE cle = 'criterium'")
    r = cursor.fetchone()
    try:
        rep = json.loads(r[0]) if r and r[0] else None
    except ValueError:
        return None
    return rep if isinstance(rep, dict) and isinstance(rep.get("divisions"), list) else None


def _garder(cursor, rep: dict):
    cursor.execute("INSERT INTO reglages (cle, valeur) VALUES ('criterium', ?) ON CONFLICT (cle) DO UPDATE "
                   "SET valeur = excluded.valeur", (json.dumps(rep, ensure_ascii=False),))


def _organismes(numero: str) -> List[Tuple[str, str]]:
    """(niveau, identifiant FFTT) des organismes du club ; la FFTT les renvoie tous quel que soit le type demandé."""
    voulus = codes(numero)
    ids: Dict[str, str] = {}
    for niveau, _ in voulus:
        if all(c in ids for _, c in voulus):
            break
        recs, _ = smartping.lire("xml_organisme", type=niveau)
        ids.update({r["code"]: r["id"] for r in recs if r.get("code") and re.fullmatch(r"\d{1,6}", r.get("id") or "")})
    return [(niveau, ids[c]) for niveau, c in voulus if c in ids]


def _epreuve(organisme: str) -> Optional[str]:
    """Critérium fédéral de la saison : l'épreuve de type C la plus récente (une par saison)."""
    recs, _ = smartping.lire("xml_epreuve", organisme=organisme, type="I")
    ids = [int(r["idepreuve"]) for r in recs if r.get("typepreuve") == "C" and "criterium" in cle(r.get("libelle"))
           and re.fullmatch(r"\d{1,9}", r.get("idepreuve") or "")]
    return str(max(ids)) if ids else None


def parcourir(cursor, club_id: int, jour: date) -> dict:
    """Repères de la saison d'après la FFTT : une division est au club si un joueur du club figure au classement d'un
    de ses tours joués. Lève smartping.Indisponible. Rien n'est écrit ici (le cache s'écrit sur une autre connexion)."""
    numero = smartping.numero_club(cursor, club_id)
    if numero is None:
        raise smartping.Indisponible(smartping.SANS_NUMERO)
    recs, _ = smartping.lire("xml_club_detail", club=numero)
    nom = " ".join(((recs[0].get("nom") if recs else "") or "").split())
    rep: dict = {"saison": ent.saison(jour), "epreuve": None, "club": nom, "parcouru": jour.isoformat(), "calendrier": {},
                 "divisions": []}
    orgs = _organismes(numero) if nom else []
    epr = _epreuve(orgs[0][1]) if orgs else None
    if not epr:
        return rep
    rep["epreuve"] = epr
    du_club = cle(nom)
    debut, fin = (x.isoformat() for x in ent.bornes(rep["saison"]))
    for niveau, org in orgs:
        for d in smartping.lire("xml_division", organisme=org, epreuve=epr, type="I")[0]:
            ident = d.get("iddivision") or ""
            if not re.fullmatch(r"\d{1,9}", ident):
                continue
            lignes = _lignes(smartping.lire(SCRIPT, action="classement", epr=epr, res_division=ident)[0])
            present = any(cle(x["club"]) == du_club for x in lignes)
            if not present and (niveau != "D" or rep["calendrier"]):
                continue
            # Hors de la saison : épreuve de la saison passée, tant que la FFTT n'a pas créé la nouvelle
            tours = sorted((t for t in map(tour_de, smartping.lire(SCRIPT, action="poule", epr=epr, res_division=ident)[0])
                            if t and t["date"] and debut <= t["date"] <= fin), key=lambda t: (t["tour"], t["groupe"] or ""))
            if niveau == "D" and not rep["calendrier"]:
                for t in tours:
                    k = str(t["tour"])
                    rep["calendrier"][k] = min(rep["calendrier"].get(k, t["date"]), t["date"])
            if present and tours:
                rep["divisions"].append({"id": ident, "libelle": division_de(d.get("libelle")), "niveau": niveau,
                                         "tours": tours})
    rep["divisions"].sort(key=lambda x: (ORDRE[x["niveau"]], x["libelle"]))
    return rep


def a_parcourir(rep: Optional[dict], jour: date) -> bool:
    if rep and rep.get("parcouru") == jour.isoformat():
        return False
    if not rep or rep.get("saison") != ent.saison(jour) or not rep.get("epreuve"):
        return True
    return jour.weekday() == 0 or any(0 <= (jour - date.fromisoformat(d)).days <= APRES
                                      for t in calendrier(rep).values() for d in t.values())


def a_jour(club_id: int) -> dict:
    """Repères de la saison en cours, parcourus sur-le-champ s'ils manquent (première lecture de la saison)."""
    jour = ent.aujourdhui()
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        rep = reperes(cursor)
        if rep and rep.get("saison") == ent.saison(jour) and (rep.get("epreuve") or rep.get("parcouru") == jour.isoformat()):
            return rep
        rep = parcourir(cursor, club_id, jour)
        _garder(cursor, rep)
        conn.commit()
        return rep
    finally:
        conn.close()


def calendrier(rep: dict) -> Dict[int, Dict[str, str]]:
    """tour -> {niveau : date} : comité, puis niveaux des divisions du club."""
    res: Dict[int, Dict[str, str]] = defaultdict(dict)
    for t, d in (rep.get("calendrier") or {}).items():
        res[int(t)]["D"] = d
    for div in rep["divisions"]:
        for t in div["tours"]:
            if t["date"]:
                avant = res[t["tour"]].get(div["niveau"])
                res[t["tour"]][div["niveau"]] = min(avant, t["date"]) if avant else t["date"]
    return dict(res)


def _dates(par_niveau: Dict[str, str]) -> List[dict]:
    return [{"niveau": NIVEAUX[n], "date": d} for n, d in sorted(par_niveau.items(), key=lambda x: (x[1], ORDRE[x[0]]))]


def prochain(rep: dict, jour: date) -> Optional[dict]:
    """Prochain tour (aujourd'hui compris) et ses dates par niveau."""
    a_venir = sorted((t, d) for t, d in calendrier(rep).items() if min(d.values()) >= jour.isoformat())
    return {"tour": a_venir[0][0], "dates": _dates(a_venir[0][1])} if a_venir else None


# ---------------------------------------------------------------------------
# Classements, parties et parcours des joueurs du club
# ---------------------------------------------------------------------------
def demande(rep: dict, div: dict, t: dict, action: str = "classement") -> Tuple[str, Dict[str, str]]:
    return SCRIPT, {"action": action, "epr": rep["epreuve"], "res_division": div["id"], "cx_tableau": t["tableau"]}


def joues(rep: dict, jour: date) -> List[Tuple[dict, dict]]:
    """(division, tableau) des tours joués (date passée ou du jour)."""
    return [(div, t) for div in rep["divisions"] for t in div["tours"] if t["date"] and t["date"] <= jour.isoformat()]


def tableau(rep: dict, ident: str) -> Optional[Tuple[dict, dict]]:
    return next(((div, t) for div in rep["divisions"] for t in div["tours"] if t["tableau"] == ident), None)


def classement(rep: dict, div: dict, t: dict) -> Tuple[List[dict], str]:
    script, params = demande(rep, div, t)
    recs, recu = smartping.lire(script, **params)
    return _lignes(recs), recu


def generaux(rep: dict, jour: date) -> List[Tuple[dict, List[dict], str]]:
    """(division, lignes, réception) du classement général de chaque division du club où la FFTT le publie : à ce jour les
    divisions nationales, les autres sont vides."""
    divs = list({div["id"]: div for div, _ in joues(rep, jour)}.values())
    if not divs:
        return []
    lus = smartping.lire_lot([("xml_res_cla", {"res_division": d["id"]}) for d in divs])
    trouves = [(d, lus.get(smartping.cle("xml_res_cla", res_division=d["id"]))) for d in divs]
    return [(d, [general_de(r) for r in lu[0]], lu[1]) for d, lu in trouves if lu and lu[0]]


def du_club(rep: dict, ligne: dict) -> bool:
    return bool(rep.get("club")) and cle(ligne["club"]) == cle(rep["club"])


def parcours(rep: dict, classements: Dict[str, List[dict]]) -> List[dict]:
    """Joueurs du club, tour par tour, d'après les classements des tableaux (tableau -> lignes) ; les plus haut placés
    d'abord (niveau, puis place, de leur dernier tour)."""
    joueurs: Dict[str, dict] = {}
    for div in rep["divisions"]:
        for t in div["tours"]:
            for x in classements.get(t["tableau"], []):
                if not du_club(rep, x):
                    continue
                j = joueurs.setdefault(cle(x["nom"] + x["prenom"]), {"nom": x["nom"], "prenom": x["prenom"], "tours": []})
                j["tours"].append({"tour": t["tour"], "date": t["date"], "tableau": t["tableau"], "groupe": t["groupe"],
                                   "division": div["libelle"], "niveau": NIVEAUX[div["niveau"]], "rang": x["rang"],
                                   "points": x["points"]})
    for j in joueurs.values():
        j["tours"].sort(key=lambda x: x["tour"])
    rang_niveau = {v: ORDRE[k] for k, v in NIVEAUX.items()}
    return sorted(joueurs.values(), key=lambda j: (-j["tours"][-1]["tour"], rang_niveau[j["tours"][-1]["niveau"]],
                                                   j["tours"][-1]["rang"] or 999, j["nom"], j["prenom"]))


def classements_lus(rep: dict, jour: date, lire: Callable[[dict, dict], List[dict]]
                    ) -> Tuple[Dict[str, List[dict]], Optional[str]]:
    """Classements des tableaux joués : (tableau -> lignes, message de la première lecture impossible ou None)."""
    res: Dict[str, List[dict]] = {}
    erreur = None
    for div, t in joues(rep, jour):
        try:
            res[t["tableau"]] = lire(div, t)
        except smartping.Indisponible as e:
            erreur = erreur or str(e)
    return res, erreur


def en_cache(cursor, rep: dict, jour: date) -> Dict[str, List[dict]]:
    """Classements des tableaux joués déjà en cache, sans aucun appel (accueil)."""
    demandes = {t["tableau"]: demande(rep, div, t) for div, t in joues(rep, jour)}
    trouves = smartping.en_cache(cursor, list(demandes.values()))
    return {k: _lignes(trouves[smartping.cle(s, **p)]) for k, (s, p) in demandes.items() if smartping.cle(s, **p) in trouves}


def du_joueur(rep: dict, classements: Dict[str, List[dict]], nom: str, prenom: str) -> List[dict]:
    """Tours d'un licencié du club (fiche FFTT), rapproché par son nom."""
    k = cle(nom + prenom)
    return next((j["tours"] for j in parcours(rep, classements) if cle(j["nom"] + j["prenom"]) == k), [])


def accueil(cursor) -> Optional[dict]:
    """Carte de l'accueil, d'après le cache seul : prochain tour et places du club au dernier tour joué."""
    jour = ent.aujourdhui()
    rep = reperes(cursor)
    if not rep or rep.get("saison") != ent.saison(jour) or not rep.get("epreuve"):
        return None
    joueurs = parcours(rep, en_cache(cursor, rep, jour))
    dernier = max((t["tour"] for j in joueurs for t in j["tours"]), default=None)
    places = [{"nom": push.nom_court(j["prenom"], j["nom"]), "division": t["division"], "rang": t["rang"]}
              for j in joueurs for t in j["tours"] if t["tour"] == dernier]
    suivant = prochain(rep, jour)
    if not (suivant or places):
        return None
    return {"prochain": suivant, "dernier": {"tour": dernier, "joueurs": places} if places else None}


# ---------------------------------------------------------------------------
# Agenda, rappel de la veille, résultats ; tâche quotidienne
# ---------------------------------------------------------------------------
def _precisions(par_niveau: Dict[str, str]) -> str:
    dates = " ; ".join(f"{x['niveau']} : {push.quand(date.fromisoformat(x['date']))}" for x in _dates(par_niveau))
    return f"{dates}. Lieu et horaire : sur la convocation. Parcours des joueurs du club : Critérium fédéral."


def agenda(cursor, club_id: int, rep: dict, jour: date) -> int:
    """Un événement par tour à venir, créé une fois (supprimé par le bureau, il ne revient pas) ; sa date et ses
    précisions suivent la FFTT tant qu'il est à venir ; heure et lieu, que le bureau peut compléter, jamais touchés.
    Renvoie le nombre d'événements créés."""
    debut, fin = ent.bornes(rep["saison"])
    crees = 0
    for tour, par_niveau in sorted(calendrier(rep).items()):
        d, texte, titre = min(par_niveau.values()), _precisions(par_niveau), EVENEMENT.format(tour)
        cursor.execute("SELECT id, date, description FROM evenements WHERE club_id = ? AND type = 'criterium' AND titre = ? "
                       "AND date >= ? AND date <= ?", (club_id, titre, debut.isoformat(), fin.isoformat()))
        e = one(cursor)
        if e is None:
            if d >= jour.isoformat() and champ._marquer(cursor, f"crit-evt:{rep['epreuve']}:{tour}"):
                insert(cursor, "INSERT INTO evenements (club_id, titre, date, heure, type, lieu, description, reponse, maj_le) "
                               "VALUES (?, ?, ?, '', 'criterium', 'Selon convocation', ?, 0, ?)",
                       (club_id, titre, d, texte, push.horodatage()))
                crees += 1
        elif e["date"] >= jour.isoformat() and d >= jour.isoformat() and (e["date"], e["description"]) != (d, texte):
            cursor.execute("UPDATE evenements SET date = ?, description = ?, maj_le = ? WHERE id = ?",
                           (d, texte, push.horodatage(), e["id"]))
    return crees


def _place(rang: int, sexe: Optional[str]) -> str:
    return f"{rang}{('re' if sexe == 'F' else 'er') if rang == 1 else 'e'}"


def annonces(cursor, club_id: int, rep: dict, classements: Dict[str, List[dict]], jour: date
             ) -> List[Tuple[Optional[List[int]], str, str, str, str]]:
    """Notifications du jour, marquées pour ne partir qu'une fois : (comptes ou None pour le club, titre, corps, lien,
    tag). La veille du premier jour d'un tour, rappel aux joueurs du club de la saison (et à leurs parents) ; après un
    tour, places des joueurs du club quand tous ses groupes sont saisis (ou ATTENTE jours après), jamais au-delà de
    PERIME jours."""
    res: List[Tuple[Optional[List[int]], str, str, str, str]] = []
    joueurs = parcours(rep, classements)
    try:
        licences, _ = smartping.licencies(cursor, club_id)
    except smartping.Indisponible:
        licences = []
    sexes = {cle(o["nom"] + o["prenom"]): o["sexe"] for o in licences}
    cal = calendrier(rep)
    lien = "/public/criterium"
    demain = (jour + timedelta(days=1)).isoformat()
    for tour, par_niveau in cal.items():
        if min(par_niveau.values()) != demain or not joueurs:
            continue
        noms = ef.index_noms(cursor, club_id, licences)
        comptes = champ.comptes_de(cursor, [noms[k] for k in (cle(j["nom"] + j["prenom"]) for j in joueurs) if k in noms])
        if comptes and champ._marquer(cursor, f"crit-veille:{rep['epreuve']}:{tour}"):
            dates = ", ".join(f"{push.quand(date.fromisoformat(x['date']))} ({x['niveau'].lower()})" for x in _dates(par_niveau))
            res.append((comptes, f"Critérium fédéral, tour {tour}", f"{dates[:1].upper()}{dates[1:]}. Lieu et horaire : "
                        "ta convocation.", lien, f"crit-{tour}"))
    tours_joues = sorted({t["tour"] for _, t in joues(rep, jour)})
    if tours_joues:
        n = tours_joues[-1]
        tableaux = [t for div in rep["divisions"] for t in div["tours"] if t["tour"] == n and t["date"]]
        derniere = max(t["date"] for t in tableaux)
        ecart = (jour - date.fromisoformat(derniere)).days
        saisis = all(classements.get(t["tableau"]) for t in tableaux if t["date"] <= jour.isoformat())
        places = [(j, t) for j in joueurs for t in j["tours"] if t["tour"] == n and t["rang"]]
        if places and ecart <= PERIME and (saisis and derniere <= jour.isoformat() or ecart >= ATTENTE) \
                and champ._marquer(cursor, f"crit-resultats:{rep['epreuve']}:{n}"):
            corps = ", ".join(f"{push.nom_court(j['prenom'], j['nom'])} {_place(t['rang'], sexes.get(cle(j['nom'] + j['prenom'])))}"
                              f" ({t['division']})" for j, t in places)
            res.append((None, f"Critérium fédéral : résultats du tour {n}", corps, lien, f"crit-res-{n}"))
    return res


def quotidien(club_id: int = 1, jour: Optional[date] = None) -> dict:
    """Repères (parcours des divisions au besoin), événements de l'agenda, classements des tours joués mis en cache
    pour la journée, rappel de la veille et résultats. Une FFTT indisponible ne fait pas échouer les autres tâches. `jour` : le
    soir des rappels, hier si la tâche a du retard."""
    if smartping.identifiants() is None:
        return {}
    rappel, jour = jour or ent.aujourdhui(), ent.aujourdhui()
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        rep = reperes(cursor)
        if a_parcourir(rep, jour):
            try:
                rep = parcourir(cursor, club_id, jour)
            except smartping.Indisponible:
                if not rep or rep.get("saison") != ent.saison(jour):
                    return {"fftt_criterium": "indisponible"}
            else:
                _garder(cursor, rep)
                conn.commit()
        if not rep or not rep.get("epreuve"):
            return {"fftt_criterium": {"divisions": 0, "evenements": 0, "notifications": 0}}
        crees = agenda(cursor, club_id, rep, jour)
        conn.commit()
        classements, erreur = classements_lus(rep, jour, lambda div, t: classement(rep, div, t)[0])
        envois = [] if erreur else annonces(cursor, club_id, rep, classements, rappel)
        conn.commit()
    finally:
        conn.close()
    for comptes, titre, corps, lien, tag in envois:
        push.diffuser(club_id, "championnat", titre, corps, lien, comptes, (), tag)
    return {"fftt_criterium": {"divisions": len(rep["divisions"]), "evenements": crees, "notifications": len(envois)}}
