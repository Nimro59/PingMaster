"""Championnat par équipes d'après la FFTT (lot 11) : équipes du club, poules (calendrier, résultats, classement),
feuilles de rencontre et salles des adversaires ; synchronisation des équipes et du calendrier de l'app ; résultats et
joueurs officiels des rencontres, pour l'affichage et les contrôles des compositions ; bilans individuels d'après les
feuilles et fiche du prochain adversaire (lot 13).

Seul ce qui organise le club est gardé en base : équipes de la phase et calendrier (journée, date, heure, adversaire,
domicile). Scores, classements et feuilles restent dans le cache de 24 h (smartping.py). Une équipe de l'app est celle
de la FFTT de même phase, même championnat et même numéro ; une rencontre, celle de même équipe et même journée.
Les écrans des membres et les contrôles lisent le cache seul (aucune attente) ; la tâche quotidienne le remplit, les
pages publiques et la synchronisation appellent l'API au besoin. Tant qu'un résultat du club est attendu (3 jours après la
rencontre au plus), sa poule est relue après 3 h.
"""
import math
import re
from collections import Counter, defaultdict
from datetime import date, timedelta
from typing import Dict, Iterable, List, NamedTuple, Optional, Sequence, Tuple
from urllib.parse import parse_qsl

import championnat as champ
import entrainements as ent
import push
import qualites
import smartping
from database import get_db_connection, insert, one, rows
from fftt import cle, clt, date_fr, entier, epreuve_de, phases, prenom_nom
from import_licencies import cle_licence

FEUILLE = ("renc_id", "is_retour", "phase", "res_1", "res_2", "equip_1", "equip_2", "equip_id1", "equip_id2",
           "clubnum_1", "clubnum_2")
POULE = ("rang", "equipe", "joue", "pts", "vic", "nul", "def", "pf", "pg", "pp", "ga")
ATTENDU, JOURS_ATTENTE = timedelta(hours=3), 3
DEPLACEES = 3  # rencontres déplacées d'un coup, chacune avec sa notification
ABREGES = {"nationale": "N", "prenationale": "PN", "regionale": "R", "preregionale": "PR", "departementale": "D"}


# ---------------------------------------------------------------------------
# Lecture des flux : textes bruts de la FFTT vers les valeurs de PingMaster
# ---------------------------------------------------------------------------
def _lien(texte: Optional[str]) -> Dict[str, str]:
    return dict(parse_qsl(texte or "", keep_blank_values=True))


def championnat_de(libepr: Optional[str]) -> Optional[str]:
    """masculin, feminin ; None pour une autre épreuve (coupe des vétérans, Grand Prix jeunes…)."""
    c = cle(libepr or "")
    if "championnatdefranceparequipes" not in c:
        return None
    return "feminin" if "feminin" in c else "masculin"


def division_de(libdivision: Optional[str]) -> Tuple[str, Optional[str]]:
    """« L02_REGIONALE 3 1ère phase Poule 7 » -> (« R3 », « 7 ») ; « D71_D2 Phase 1 Poule 1 » -> (« D2 », « 1 »)."""
    t = re.sub(r"^[A-Za-z]{1,5}\d{0,3}_", "", " ".join((libdivision or "").split()))
    m = re.search(r"\s+Poule\s+(\S+)$", t, re.I)
    poule = m.group(1)[:20] if m else None
    t = t[:m.start()] if m else t
    t = re.sub(r"\s+(?:\d\s*(?:ère|ere|re|er|e|ème|eme)\s+)?phase(?:\s*\d)?", "", t, flags=re.I).strip()
    m = re.fullmatch(r"(.+?)\s*(\d{1,2})", t)
    if m and cle(m.group(1)) in ABREGES:
        t = ABREGES[cle(m.group(1))] + m.group(2)
    return t[:60], poule


def equipe_de(r: dict) -> Optional[dict]:
    """Une équipe de xml_equipe. cle : identifiant public (équipe et poule : une équipe de la coupe des vétérans joue
    dans deux poules)."""
    lien = _lien(r.get("liendivision"))
    d1, poule_id, ident = lien.get("D1", ""), lien.get("cx_poule", ""), (r.get("idequipe") or "").strip()
    if not (re.fullmatch(r"\d{1,9}", d1) and re.fullmatch(r"\d{1,9}", poule_id)):
        return None
    ident = ident if re.fullmatch(r"\d{1,9}", ident) else ""
    m = re.fullmatch(r"(.*?)\s*-\s*Phase\s*(\d)", " ".join((r.get("libequipe") or "").split()), re.I)
    libelle = m.group(1) if m else " ".join((r.get("libequipe") or "").split())
    n = re.search(r"(\d{1,2})(?:\s+[A-Z])?$", libelle)
    division, poule = division_de(r.get("libdivision"))
    return {"cle": f"{ident or 0}-{poule_id}", "idequipe": ident, "libelle": libelle[:80],
            "numero": int(n.group(1)) if n else None, "phase": int(m.group(2)) if m else None,
            "epreuve": epreuve_de(r.get("libepr")), "championnat": championnat_de(r.get("libepr")),
            "division": division, "poule": poule, "D1": d1, "cx_poule": poule_id}


def _heure(v: Optional[str]) -> Optional[str]:
    m = re.fullmatch(r"(\d{1,2})\s*[:hH]\s*(\d{2})", (v or "").strip())
    return f"{int(m.group(1)):02}:{m.group(2)}" if m and int(m.group(1)) < 24 and int(m.group(2)) < 60 else None


def _score(v: Optional[str]) -> Optional[int]:
    t = (v or "").strip()
    return int(t) if re.fullmatch(r"\d{1,3}", t) else None


def rencontre_de(r: dict) -> Optional[dict]:
    """Une rencontre d'une poule (xml_result_equ) ; jouée quand les deux scores sont donnés."""
    tour = re.search(r"tour\s*n\D{0,2}\s*(\d{1,2})", r.get("libelle") or "", re.I)
    if not tour:
        return None
    lien = {k: v for k, v in _lien(r.get("lien")).items() if k in FEUILLE}
    a, b = _score(r.get("scorea")), _score(r.get("scoreb"))
    renc = lien.get("renc_id") or ""
    return {"id": renc if re.fullmatch(r"\d{1,12}", renc) else None, "journee": int(tour.group(1)),
            "date": date_fr(r.get("datereelle")) or date_fr(r.get("dateprevue")), "heure": _heure(r.get("heurereelle")),
            "a": " ".join((r.get("equa") or "").split()), "b": " ".join((r.get("equb") or "").split()),
            "score_a": a, "score_b": b, "jouee": a is not None and b is not None and a + b > 0,
            "equipe_a": lien.get("equip_id1"), "equipe_b": lien.get("equip_id2"),
            "club_a": lien.get("clubnum_1"), "club_b": lien.get("clubnum_2"), "lien": lien}


def cote(x: dict, e: dict) -> Optional[str]:
    """Côté (« a » ou « b ») de l'équipe e dans la rencontre x ; None si elle n'y joue pas."""
    if e["idequipe"] and x["equipe_a"] == e["idequipe"]:
        return "a"
    if e["idequipe"] and x["equipe_b"] == e["idequipe"]:
        return "b"
    c = cle(e["libelle"])
    return "a" if c and cle(x["a"]) == c else "b" if c and cle(x["b"]) == c else None


def classement_de(r: dict) -> dict:
    """Une équipe au classement de sa poule ; ga : goal-average, parties gagnées moins parties perdues."""
    n = {k: entier(r.get(k)) for k in ("joue", "pts", "vic", "nul", "def", "pf", "pg", "pp")}
    return {"rang": entier(r.get("clt")), "equipe": " ".join((r.get("equipe") or "").split()), **n,
            "ga": n["pg"] - n["pp"] if n["pg"] is not None and n["pp"] is not None else None,
            "idequipe": r.get("idequipe") or "", "numero": r.get("numero") or ""}


def _direct(ex: Sequence[dict], rencontres: Sequence[dict]) -> Optional[List[int]]:
    """Points-rencontre (3, 2, 1) de chaque équipe dans les seules rencontres entre elles ; None si aucune n'est jouée."""
    noms = [cle(c["equipe"]) for c in ex]
    entre = [x for x in rencontres if x["jouee"] and cle(x["a"]) in noms and cle(x["b"]) in noms]
    points = dict.fromkeys(noms, 0)
    for x in entre:
        for ici, sien, autre in ((x["a"], x["score_a"], x["score_b"]), (x["b"], x["score_b"], x["score_a"])):
            points[cle(ici)] += 3 if sien > autre else 2 if sien == autre else 1
    return [points[n] for n in noms] if entre else None


def egalites(classement_: Sequence[dict], rencontres: Sequence[dict]) -> List[dict]:
    """Équipes à égalité de points et règle qui les départage (règlements sportifs de la FFTT, I.202). « parties » : le
    quotient des parties gagnées et perdues dans toute la poule, si toutes les parties d'une rencontre sont jouées
    (I.202.2) ; « directe » : les rencontres entre elles, si une rencontre s'arrête au score acquis (I.202.1). L'ordre de
    la FFTT fait foi : None si aucune des deux règles ne le retrouve."""
    totaux = Counter(x["score_a"] + x["score_b"] for x in rencontres if x["jouee"])
    # Un forfait d'équipe peut fausser le total d'une rencontre : huit sur dix au moins doivent avoir le même
    toutes = any(t >= 9 and n >= 0.8 * sum(totaux.values()) for t, n in totaux.items())
    res = []
    for pts in sorted({c["pts"] for c in classement_ if c["pts"] and c["joue"]}, reverse=True):
        ex = [c for c in classement_ if c["pts"] == pts]
        if len(ex) < 2:
            continue
        quotients = [(c["pg"] or 0) / c["pp"] if c["pp"] else math.inf for c in ex]
        direct = _direct(ex, rencontres)
        regle = "parties" if toutes and _decroit(quotients) else "directe" if direct and _decroit(direct) else None
        res.append({"pts": pts, "equipes": [c["equipe"] for c in ex], "regle": regle})
    return res


def _decroit(v: Sequence[float]) -> bool:
    return all(a > b for a, b in zip(v, v[1:]))


def place_de(classement_: Sequence[dict], ligne: Optional[dict], egalites_: Sequence[dict]) -> dict:
    """Place d'une équipe dans sa poule ; egalite : autres équipes au même total de points, regle : ce qui les départage."""
    ex = next((x for x in egalites_ if ligne and ligne["equipe"] in x["equipes"]), None)
    return {**{k: ligne[k] if ligne else None for k in ("rang", "pts", "ga")},
            "egalite": len(ex["equipes"]) - 1 if ex else 0, "regle": ex["regle"] if ex else None, "equipes": len(classement_)}


def _points(v: Optional[str]) -> Optional[int]:
    m = re.search(r"(\d{1,4})\s*pts", v or "", re.I)
    return int(m.group(1)) if m else None


def manches(detail: Optional[str]) -> List[str]:
    """« -05 07 -10 » (écarts vus du joueur A) -> [« 5-11 », « 11-7 », « 10-12 »]."""
    res = []
    for m in re.findall(r"-?\d{1,2}", detail or ""):
        perdant = abs(int(m))
        gagnant = max(11, perdant + 2)
        res.append(f"{perdant}-{gagnant}" if m.startswith("-") else f"{gagnant}-{perdant}")
    return res


def feuille_de(recs: Sequence[dict]) -> dict:
    """Feuille de rencontre (xml_chp_renc) : équipes, score, joueurs face à face, parties."""
    res = next((x for x in recs if x.get("_") == "resultat"), {})

    def partie(x: dict) -> dict:
        va, vb = (x.get("scorea") or "").strip(), (x.get("scoreb") or "").strip()
        return {"a": x.get("ja") or "", "b": x.get("jb") or "", "vainqueur": "a" if va == "1" else "b" if vb == "1" else None,
                "manches": manches(x.get("detail"))}
    return {"a": " ".join((res.get("equa") or "").split()), "b": " ".join((res.get("equb") or "").split()),
            "score_a": _score(res.get("resa")), "score_b": _score(res.get("resb")),
            "joueurs": [{"a": x.get("xja") or "", "a_points": _points(x.get("xca")), "b": x.get("xjb") or "",
                         "b_points": _points(x.get("xcb"))} for x in recs if x.get("_") == "joueur"],
            "parties": [partie(x) for x in recs if x.get("_") == "partie"]}


def cote_feuille(f: dict, libelle: str) -> Optional[str]:
    """Côté de l'équipe `libelle` sur la feuille : il peut différer de celui du calendrier."""
    c = cle(libelle)
    return "a" if cle(f["a"]) == c else "b" if cle(f["b"]) == c else None


def noms_du_cote(f: dict, libelle: str) -> List[str]:
    """Joueurs de la feuille du côté de l'équipe `libelle` (« NOM Prénom »)."""
    cote_ = cote_feuille(f, libelle)
    return [j[cote_] for j in f["joueurs"] if cote_ and j[cote_].strip()]


def forfait_de(f: dict, cote_: Optional[str]) -> Optional[str]:
    """Feuille sans aucun joueur d'un seul côté : ce côté a déclaré forfait (« forfait_pour » : l'adversaire,
    « forfait_contre » : l'équipe du côté cote_). La FFTT note alors la rencontre comme gagnée sans partie perdue."""
    if cote_ is None or not f["joueurs"]:
        return None
    ici, face = (any(cle(j[c]) and "absent" not in cle(j[c]) for j in f["joueurs"]) for c in (cote_, "b" if cote_ == "a" else "a"))
    return None if ici == face else "forfait_pour" if ici else "forfait_contre"


class Partie(NamedTuple):
    """Une partie vue de l'équipe du club. ici, face : clés des joueurs (cle), deux pour un double ; points et points_face :
    leur moyenne d'après la feuille, None s'il en manque ; manches : gagnées, perdues."""
    ici: Tuple[str, ...]
    face: Tuple[str, ...]
    points: Optional[float]
    points_face: Optional[float]
    gagnee: bool
    manches: Tuple[int, int]

    @property
    def double(self) -> bool:
        return len(self.ici) > 1


def _joueurs_du_cote(f: dict, c: str) -> Dict[str, dict]:
    """{clé du nom : {nom, points}} des joueurs d'un côté de la feuille."""
    return {cle(j[c]): {"nom": j[c], "points": j[f"{c}_points"]} for j in f["joueurs"] if j[c].strip()}


def _points_moyens(joueurs: Dict[str, dict], cles: Sequence[str]) -> Optional[float]:
    points = [joueurs[k]["points"] for k in cles]
    return None if None in points else sum(points) / len(points)


def parties(f: dict, libelle: str) -> List[Partie]:
    """Parties disputées par l'équipe `libelle`. Une partie contre un absent n'en est pas une, ni un double contre un joueur
    seul (la FFTT note 11-0 à chaque manche)."""
    s = cote_feuille(f, libelle)
    if s is None:
        return []
    autre = "b" if s == "a" else "a"
    siens, eux = _joueurs_du_cote(f, s), _joueurs_du_cote(f, autre)
    res = []
    for p in f["parties"]:
        # Un double : « NOM Prénom et NOM Prénom »
        ici, face = (tuple(cle(n) for n in re.split(r"\s+et\s+", p[c])) for c in (s, autre))
        if (p["vainqueur"] is None or len(ici) != len(face) or not all(k in siens for k in ici)
                or not all(k in eux for k in face)):
            continue
        a = sum(int(x) > int(y) for x, y in (m.split("-") for m in p["manches"]))
        b = len(p["manches"]) - a
        res.append(Partie(ici, face, _points_moyens(siens, ici), _points_moyens(eux, face), p["vainqueur"] == s,
                          (a, b) if s == "a" else (b, a)))
    return res


VIDE = {"rencontres": 0, "victoires": 0, "defaites": 0, "doubles_v": 0, "doubles_d": 0, "perfs": 0}


def bilans(feuilles: Iterable[Tuple[str, dict, str]]) -> List[dict]:
    """Bilan individuel d'après les feuilles, données par (équipe, feuille, libellé de l'équipe) : au total et par équipe,
    rencontres jouées, simples et doubles gagnés et perdus, performances (simple gagné contre un joueur mieux classé, d'après
    les points de la feuille)."""
    res: Dict[str, dict] = {}
    for equipe, f, libelle in feuilles:
        s = cote_feuille(f, libelle)
        if s is None:
            continue
        for k, j in _joueurs_du_cote(f, s).items():
            b = res.setdefault(k, {"nom": j["nom"], "total": dict(VIDE), "equipes": {}})
            for v in (b["total"], b["equipes"].setdefault(equipe, dict(VIDE))):
                v["rencontres"] += 1
        for p in parties(f, libelle):
            champs = [("doubles_v" if p.gagnee else "doubles_d") if p.double else "victoires" if p.gagnee else "defaites"]
            if p.gagnee and not p.double and (clt(p.points_face) or 0) > (clt(p.points) or 99):
                champs.append("perfs")
            for k in p.ici:
                for v in (res[k]["total"], res[k]["equipes"][equipe]):
                    for champ_ in champs:
                        v[champ_] += 1
    return sorted(res.values(), key=lambda b: (-b["total"]["victoires"], b["total"]["defaites"], -b["total"]["rencontres"], b["nom"]))


def match_de(x: dict, s: str) -> dict:
    """Une rencontre vue d'un de ses côtés."""
    autre = "b" if s == "a" else "a"
    return {"id": x["id"] if x["jouee"] else None, "journee": x["journee"], "date": x["date"], "heure": x["heure"],
            "domicile": s == "a", "adversaire": x[autre] or "Exempt",
            "score_pour": x[f"score_{s}"] if x["jouee"] else None, "score_contre": x[f"score_{autre}"] if x["jouee"] else None}


def index_noms(cursor, club_id: int, licences: Sequence[dict]) -> Dict[str, int]:
    """« NOM Prénom » d'une feuille -> joueur du registre : par la licence que lui donne la liste FFTT du club, sinon
    par le nom du registre ; les homonymes sont écartés."""
    cursor.execute("SELECT id, licence, nom, prenom FROM joueurs WHERE club_id = ?", (club_id,))
    js = rows(cursor)
    par_licence = {cle_licence(j["licence"]): j["id"] for j in js if j["licence"]}
    noms: Dict[str, set] = defaultdict(set)
    for o in licences:
        jid = par_licence.get(cle_licence(o.get("licence")))
        if jid:
            noms[cle(f"{o.get('nom') or ''}{o.get('prenom') or ''}")].add(jid)
    for j in js:
        noms[cle(f"{j['nom']}{j['prenom']}")].add(j["id"])
    return {k: next(iter(v)) for k, v in noms.items() if k and len(v) == 1}


# ---------------------------------------------------------------------------
# Appels (ou cache) : équipes du club, poules, feuilles, salles
# ---------------------------------------------------------------------------
def _numero(cursor, club_id: int) -> str:
    numero = smartping.numero_club(cursor, club_id)
    if numero is None:
        raise smartping.Indisponible(smartping.SANS_NUMERO)
    return numero


def equipes_club(cursor, club_id: int) -> Tuple[List[dict], str]:
    """Équipes du club selon la FFTT (toutes épreuves) et date de réception."""
    recs, recu = smartping.lire("xml_equipe", numclu=_numero(cursor, club_id))
    return [e for e in map(equipe_de, recs) if e], recu


def demande(e: dict, action: Optional[str] = None) -> Tuple[str, Dict[str, str]]:
    """Rencontres (action None) ou classement d'une poule."""
    return "xml_result_equ", {"auto": "1", "D1": e["D1"], "cx_poule": e["cx_poule"], **({"action": action} if action else {})}


def _cle(d: Tuple[str, Dict[str, str]]) -> str:
    return smartping.cle(d[0], **d[1])


def _rencontres(recs: Sequence[dict]) -> List[dict]:
    return [x for x in map(rencontre_de, recs) if x]


def _classement(recs: Sequence[dict]) -> List[dict]:
    return sorted(map(classement_de, recs), key=lambda c: (c["rang"] or 99, c["equipe"]))


def _attendue(e: dict, rencontres: Sequence[dict]) -> bool:
    """Une rencontre récente de l'équipe n'a pas encore son résultat."""
    jour = ent.aujourdhui()
    return any(x["date"] and not x["jouee"] and 0 <= (jour - date.fromisoformat(x["date"])).days <= JOURS_ATTENTE and cote(x, e)
               for x in rencontres)


def poule(e: dict) -> Tuple[List[dict], str]:
    """Rencontres de la poule de l'équipe et date de réception."""
    script, params = demande(e)
    recs, recu = smartping.lire(script, **params)
    if _attendue(e, _rencontres(recs)):
        recs, recu = smartping.lire(script, ATTENDU, **params)
    return _rencontres(recs), recu


def classement(e: dict, recu: str) -> List[dict]:
    """Classement de la poule, pas plus ancien que ses rencontres (reçues à `recu`)."""
    script, params = demande(e, "classement")
    return _classement(smartping.lire(script, smartping.depuis(recu), **params)[0])


def poules(eqs: Sequence[dict]) -> Dict[str, Tuple[List[dict], List[dict], str]]:
    """(rencontres, classement, réception) de la poule de chaque équipe, par clé d'équipe, en une seule lecture du cache ;
    une poule indisponible est absente."""
    lus = smartping.lire_lot([d for e in eqs for d in (demande(e), demande(e, "classement"))])
    res = {}
    for e in eqs:
        if _cle(demande(e)) not in lus:
            continue
        recs, recu = lus[_cle(demande(e))]
        rencontres = _rencontres(recs)
        if _attendue(e, rencontres):
            rencontres, recu = poule(e)
            res[e["cle"]] = rencontres, classement(e, recu), recu
        else:
            res[e["cle"]] = rencontres, _classement(lus.get(_cle(demande(e, "classement")), ([], ""))[0]), recu
    return res


def feuilles(liens: Sequence[Dict[str, str]], budget: float) -> List[Optional[dict]]:
    """Feuilles de plusieurs rencontres, dans l'ordre ; None pour celles pas encore lues (budget en secondes)."""
    lus = smartping.lire_lot([("xml_chp_renc", lien) for lien in liens], budget)
    recs = [lus.get(smartping.cle("xml_chp_renc", **lien)) for lien in liens]
    return [feuille_de(r[0]) if r else None for r in recs]


class Jouee(NamedTuple):
    """Rencontre jouée du club au championnat : équipe selon la FFTT, rencontre de sa poule, feuille (None : pas encore lue)."""
    equipe: dict
    rencontre: dict
    feuille: Optional[dict]

    @property
    def libelle(self) -> str:
        return self.rencontre[cote(self.rencontre, self.equipe) or "a"]


def _jouees(e: dict, rencontres: Sequence[dict]) -> List[Tuple[dict, dict]]:
    """Celles de l'équipe dans la saison en cours : en début de saison, la FFTT donne encore des équipes de la précédente."""
    debut = phases(int(ent.saison(ent.aujourdhui())[:4]))[0].debut.isoformat()
    return [(e, x) for x in rencontres if x["jouee"] and x["id"] and (x["date"] or debut) >= debut and cote(x, e)]


def jouees(eqs: Sequence[dict], budget: float) -> List[Jouee]:
    """Rencontres jouées des équipes eqs ; budget : secondes de lecture des feuilles qui manquent au cache."""
    lues = poules(eqs) if eqs else {}
    paires = [p for e in eqs if e["cle"] in lues for p in _jouees(e, lues[e["cle"]][0])]
    fs = feuilles([x["lien"] for _, x in paires], budget) if paires else []
    return [Jouee(e, x, f) for (e, x), f in zip(paires, fs)]


def lisible(x: dict, e: dict) -> bool:
    """Feuille consultable : rencontres du club ; toute la poule avec FFTT_ADVERSAIRES=1."""
    return bool(cote(x, e)) or smartping.adversaires()


def adversaire(e: dict, rencontres: Sequence[dict], classement_: Sequence[dict], journee: int, budget: float) -> Optional[dict]:
    """Adversaire d'une rencontre à venir de l'équipe : sa place et ses résultats dans la poule (déjà lus) et, avec
    FFTT_ADVERSAIRES=1, les joueurs de ses feuilles précédentes. None si la rencontre n'est pas à venir."""
    x = next((x for x in rencontres if x["journee"] == journee and not x["jouee"] and cote(x, e)), None)
    if x is None:
        return None
    m = match_de(x, cote(x, e) or "a")
    if cle(m["adversaire"]) == "exempt":
        return None
    autre = {"libelle": m["adversaire"], "idequipe": x["equipe_b" if m["domicile"] else "equipe_a"] or ""}
    ligne = next((c for c in classement_ if (autre["idequipe"] and c["idequipe"] == autre["idequipe"])
                  or cle(c["equipe"]) == cle(autre["libelle"])), None)
    joues = sorted((y for y in rencontres if y["jouee"] and cote(y, autre)), key=lambda y: y["journee"])
    resultats = [match_de(y, cote(y, autre) or "a") for y in joues]
    for y, r in zip(joues, resultats):
        r["id"] = r["id"] if lisible(y, e) else None
    res = {**m, "rang": ligne, "resultats": resultats, "joueurs": None, "incomplet": False}
    if smartping.adversaires():
        lues = feuilles([y["lien"] for y in joues if y["id"]], budget)
        joueurs: Dict[str, dict] = {}
        for f in filter(None, lues):
            s = cote_feuille(f, autre["libelle"])
            for j in f["joueurs"] if s else []:
                if j[s].strip():
                    vu = joueurs.setdefault(cle(j[s]), {"nom": prenom_nom(j[s]), "points": None, "rencontres": 0})
                    vu.update(points=j[f"{s}_points"], rencontres=vu["rencontres"] + 1)
        res.update(joueurs=sorted(joueurs.values(), key=lambda j: (-j["rencontres"], -(j["points"] or 0), j["nom"])),
                   incomplet=None in lues)
    return res


def _position(c: dict) -> Optional[Tuple[float, float]]:
    """Coordonnées GPS d'une salle ; None si elles manquent ou sortent de France métropolitaine (saisie fausse)."""
    try:
        lat, lon = float(c.get("latitude") or ""), float(c.get("longitude") or "")
    except ValueError:
        return None
    return (lat, lon) if 41 <= lat <= 51.5 and -5.5 <= lon <= 10 else None


def _km(a: Tuple[float, float], b: Tuple[float, float]) -> int:
    """Distance à vol d'oiseau (haversine)."""
    (la1, lo1), (la2, lo2) = (tuple(map(math.radians, p)) for p in (a, b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return round(2 * 6371 * math.asin(math.sqrt(h)))


def _club(club: Optional[str], equipe: Optional[str] = None) -> dict:
    """xml_club_detail ; vide si le club est inconnu ou la FFTT indisponible."""
    if not (club and re.fullmatch(r"\d{8}", club)):
        return {}
    params = {"club": club, **({"idequipe": equipe} if equipe and re.fullmatch(r"\d{1,9}", equipe) else {})}
    try:
        recs, _ = smartping.lire("xml_club_detail", **params)
    except smartping.Indisponible:
        return {}
    return recs[0] if recs else {}


def salle(club: Optional[str], equipe: Optional[str], depart: Optional[str]) -> Optional[dict]:
    """Salle d'une équipe adverse : nom, adresse, coordonnées GPS et distance à vol d'oiseau depuis la salle du club
    `depart` ; None si inconnue ou indisponible."""
    c = _club(club, equipe)
    rue = ", ".join(x for x in (c.get("adressesalle1"), c.get("adressesalle2"), c.get("adressesalle3")) if x)
    ville = " ".join(x for x in (c.get("codepsalle"), c.get("villesalle")) if x)
    adresse = ", ".join(x for x in (rue, ville) if x)
    if not (c.get("nomsalle") or adresse):
        return None
    ici = _position(c)
    base = _position(_club(depart)) if ici else None
    return {"nom": c.get("nomsalle") or None, "adresse": adresse or None, "lat": ici[0] if ici else None,
            "lon": ici[1] if ici else None, "km": _km(base, ici) if ici and base else None}


# ---------------------------------------------------------------------------
# D'après le cache seul : équipes de la saison, feuilles, résultats et joueurs officiels d'une phase de l'app
# ---------------------------------------------------------------------------
def _equipes_lues(cursor, club_id: int) -> Tuple[List[dict], List[dict]]:
    """Équipes du club au championnat, et ses licenciés (bruts), selon la FFTT ; vides si rien n'est en cache."""
    numero = smartping.numero_club(cursor, club_id)
    if numero is None:
        return [], []
    demandes = [("xml_equipe", {"numclu": numero}), ("xml_licence_b", {"club": numero})]
    lus = smartping.en_cache(cursor, demandes)
    recs, licencies = (lus.get(_cle(d), []) for d in demandes)
    return [e for e in map(equipe_de, recs) if e and e["championnat"]], licencies


def _feuilles_lues(cursor, liens: Sequence[Dict[str, str]], budget: float) -> List[Optional[dict]]:
    """Feuilles dans l'ordre des liens, None pour celles qui manquent ; budget : secondes pour les lire à la FFTT."""
    demandes = [("xml_chp_renc", lien) for lien in liens]
    lus = smartping.en_cache(cursor, demandes)
    if budget and len(lus) < len(demandes):
        try:
            lus.update({k: recs for k, (recs, _) in smartping.lire_lot(demandes, budget).items()})
        except smartping.Indisponible:
            pass
    recs = [lus.get(_cle(d)) for d in demandes]
    return [feuille_de(r) if r else None for r in recs]


def jouees_lues(cursor, club_id: int, budget: float = 0.0) -> Tuple[List[Jouee], Dict[str, int]]:
    """Rencontres jouées du club au championnat depuis le début de la saison, et joueurs du registre par nom (index_noms)."""
    eqs, licencies = _equipes_lues(cursor, club_id)
    lus = smartping.en_cache(cursor, [demande(e) for e in eqs])
    paires = [p for e in eqs for p in _jouees(e, _rencontres(lus.get(_cle(demande(e)), [])))]
    if not paires:
        return [], {}
    fs = _feuilles_lues(cursor, [x["lien"] for _, x in paires], budget)
    return [Jouee(e, x, f) for (e, x), f in zip(paires, fs)], index_noms(cursor, club_id, licencies)


class Officiel(NamedTuple):
    rencontres: Dict[int, dict]  # rencontre de l'app -> résultat officiel, joueurs de la feuille
    equipes: Dict[int, dict]  # équipe de l'app -> équipe FFTT (cle) et classement de sa poule
    jouees: int = 0  # rencontres jouées du club
    lues: int = 0  # dont la feuille est connue

    @property
    def complet(self) -> bool:
        """Toutes les feuilles sont connues : le brûlage est sûr."""
        return self.lues >= self.jouees


def officiel(cursor, club_id: int, ctx, budget: float = 0.0) -> Officiel:
    """Pour un championnat.Contexte de la saison en cours, d'après le cache seul : rien n'est appelé. budget : secondes
    pour lire à la FFTT les feuilles qui manquent (écrans du brûlage : une feuille absente fausserait le compte)."""
    vide = Officiel({}, {})
    if not ctx.equipes or ctx.saison != ent.saison(ent.aujourdhui()):
        return vide
    lues, licencies = _equipes_lues(cursor, club_id)
    liens: Dict[int, dict] = {}
    for e in (x for x in lues if x["phase"] == ctx.phase):
        app = next((x for x in ctx.equipes.values() if (x["championnat"], x["numero"]) == (e["championnat"], e["numero"])),
                   None)
        if app and app["id"] not in liens:
            liens[app["id"]] = e
    if not liens:
        return vide
    c2 = smartping.en_cache(cursor, [demande(e) for e in liens.values()] + [demande(e, "classement") for e in liens.values()])
    rs: Dict[int, dict] = {}
    eqs: Dict[int, dict] = {}
    a_lire: Dict[int, Dict[str, str]] = {}
    for app_id, e in liens.items():
        clas = c2.get(_cle(demande(e, "classement")))
        toutes = _rencontres(c2.get(_cle(demande(e)), []))
        lignes = None if clas is None else _classement(clas)
        eqs[app_id] = {"cle": e["cle"], "classement": lignes, "idequipe": e["idequipe"],
                       "egalites": egalites(lignes or [], toutes), "parties": _parties(toutes)}
        for x in toutes:
            s = cote(x, e)
            r = ctx.par_journee.get((app_id, x["journee"])) if s else None
            if r is None:
                continue
            autre = "b" if s == "a" else "a"
            rs[r["id"]] = {"renc": x["id"], "equipe": e["cle"], "libelle": x[s], "feuille": False, "joueurs": None, "issue": None,
                           "score_pour": x[f"score_{s}"] if x["jouee"] else None,
                           "score_contre": x[f"score_{autre}"] if x["jouee"] else None,
                           "adversaire": {"club": x[f"club_{autre}"], "equipe": x[f"equipe_{autre}"]}}
            if x["jouee"] and x["id"] and x["lien"]:
                a_lire[r["id"]] = x["lien"]
    connues = 0
    if a_lire:
        noms = index_noms(cursor, club_id, licencies)
        for rid, f in zip(a_lire, _feuilles_lues(cursor, list(a_lire.values()), budget)):
            if f:
                ids = [noms.get(cle(n)) for n in noms_du_cote(f, rs[rid]["libelle"])]
                rs[rid].update(feuille=True, joueurs=list(dict.fromkeys(j for j in ids if j)) or None,
                               issue=forfait_de(f, cote_feuille(f, rs[rid]["libelle"])))
                connues += 1
    return Officiel(rs, eqs, len(a_lire), connues)


def resultat(r: dict, o: dict) -> dict:
    """Champs d'une rencontre remplacés par le résultat officiel. Un forfait se lit sur la feuille ; tant qu'elle manque, celui
    qu'a saisi le capitaine reste s'il va avec le score."""
    if o["score_pour"] is None:
        return {}
    issue = o["issue"] if o["feuille"] else None
    if not o["feuille"] and r["issue"] in ("forfait_pour", "forfait_contre", "penalite"):
        issue = r["issue"] if (r["issue"] == "forfait_pour") == (o["score_pour"] > o["score_contre"]) else None
    return {"statut": "jouee", "score_pour": o["score_pour"], "score_contre": o["score_contre"],
            "issue": "exempt" if r["issue"] == "exempt" else issue}


def appliquer(ctx, off: Officiel):
    """Résultat officiel prioritaire sur celui du capitaine ; joueurs de la feuille officielle à la place de la
    composition (brûlage, 2e journée, même poule…)."""
    for rid, o in off.rencontres.items():
        r = ctx.rencontres.get(rid)
        if r is None:
            continue
        r.update(resultat(r, o))
        r["officiel"] = o["score_pour"] is not None
        if o["joueurs"]:
            ctx.compos[rid] = [{"rencontre_id": rid, "joueur_id": j, "position": i + 1, "statut": "confirme"}
                               for i, j in enumerate(o["joueurs"])]


def contexte(cursor, club_id: int, saison: str, phase: int, budget: float = 0.0) -> Tuple[champ.Contexte, Officiel]:
    """Une phase du championnat avec les données officielles : résultats, joueurs des feuilles (voir officiel())."""
    ctx = champ.Contexte(cursor, club_id, saison, phase)
    off = officiel(cursor, club_id, ctx, budget)
    appliquer(ctx, off)
    return ctx, off


def phase_precedente(cursor, club_id: int, saison: str, phase: int, budget: float = 0.0) -> List[champ.Participation]:
    """Pour la phase 2, participations de la première : l'équipe de chacun tant qu'il n'a pas rejoué. Vide pour la phase 1
    (les équipes et les niveaux ont changé pendant l'été)."""
    if phase != 2:
        return []
    return champ.participations(contexte(cursor, club_id, saison, 1, budget)[0], ent.aujourdhui())


# ---------------------------------------------------------------------------
# Synchronisation des équipes et du calendrier de l'app
# ---------------------------------------------------------------------------
def _parties(rencontres: Sequence[dict]) -> Optional[int]:
    """Nombre de parties le plus courant des rencontres jouées ; None tant qu'aucune ne l'est."""
    totaux = Counter(x["score_a"] + x["score_b"] for x in rencontres if x["jouee"])
    return totaux.most_common(1)[0][0] if totaux else None


def _nb_joueurs(rencontres: Sequence[dict]) -> Optional[int]:
    """Joueurs par équipe d'après le nombre de parties d'une rencontre (règlements sportifs, I.203) : 10 au plus
    (3 joueurs), 14 ou 18 (4), 20 (6)."""
    t = _parties(rencontres)
    return None if t is None else 3 if t <= 10 else 4 if t <= 18 else 6


def synchroniser(cursor, club_id: int, appliquer_: bool) -> dict:
    """Équipes du championnat (masculin, féminin) et calendrier de la saison en cours d'après la FFTT : une équipe
    absente est créée (capitaine et effectif de la phase précédente), division et poule suivent la FFTT ; une
    rencontre absente est créée, une rencontre non jouée suit la FFTT (date, heure, adversaire, domicile ; un report
    redevient « prévue » avec sa nouvelle date). Rien d'autre n'est touché (lieu, compositions, résultats saisis).
    Les équipes d'une autre saison (calendrier hors de la phase) sont écartées. Lève smartping.Indisponible.
    Tout est lu avant la première écriture : le cache s'écrit sur une autre connexion (SQLite verrouillerait)."""
    jour = ent.aujourdhui()
    saison = ent.saison(jour)
    debut = int(saison[:4])
    eqs, _ = equipes_club(cursor, club_id)
    poules = {e["cle"]: poule(e)[0] for e in eqs if e["championnat"] and e["numero"] and e["phase"] in (1, 2)}
    cursor.execute("SELECT nom FROM club WHERE id = ?", (club_id,))
    club = (cursor.fetchone() or [""])[0] or "Équipe"
    res = {"saison": saison, "equipes": [], "nouvelles": [], "modifiees": [], "inchangees": 0, "autres": [],
           "ecartees": []}
    changees: List[int] = []
    deplacees: List[int] = []
    maj = push.horodatage()
    vues = set()
    for e in eqs:
        if not e["championnat"] or not e["numero"] or e["phase"] not in (1, 2):
            res["autres"].append(f"{e['libelle']} ({e['epreuve']})")
            continue
        cle_eq = (e["championnat"], e["numero"], e["phase"])
        if cle_eq in vues:
            continue
        toutes = poules[e["cle"]]
        siennes = sorted((x for x in toutes if cote(x, e) and x["date"]), key=lambda x: (x["journee"], x["date"]))
        ph = next(p for p in phases(debut) if p.numero == e["phase"])
        if not siennes or not ph.debut.isoformat() <= siennes[0]["date"] <= ph.fin.isoformat():
            res["ecartees"].append(e["libelle"])
            continue
        vues.add(cle_eq)
        cursor.execute("SELECT * FROM equipes WHERE club_id = ? AND saison = ? AND phase = ? AND championnat = ? "
                       "AND numero = ?", (club_id, saison, e["phase"], e["championnat"], e["numero"]))
        app = one(cursor)
        nom = app["nom"] if app else f"{club} {e['numero']}" + (" F" if e["championnat"] == "feminin" else "")
        nb = _nb_joueurs(toutes)
        # Une équipe de 4 qui joue 18 parties était créée avec 6 joueurs avant le lot 14
        joueurs = 4 if app and app["nb_joueurs"] == 6 and nb == 4 else app["nb_joueurs"] if app else None
        change = bool(app and (app["division"], app["poule"], app["nb_joueurs"]) != (e["division"], e["poule"], joueurs))
        res["equipes"].append({"equipe": nom, "phase": e["phase"], "championnat": e["championnat"],
                               "division": e["division"], "poule": e["poule"], "nouvelle": app is None, "modifiee": change})
        existantes: Dict[int, dict] = {}
        if app:
            cursor.execute("SELECT * FROM rencontres WHERE equipe_id = ?", (app["id"],))
            existantes = {r["journee"]: r for r in rows(cursor)}
        if appliquer_:
            if app is None:
                app = {"id": _creer_equipe(cursor, club_id, saison, e, nom, nb, maj)}
            elif change:
                cursor.execute("UPDATE equipes SET division = ?, poule = ?, nb_joueurs = ?, maj_le = ? WHERE id = ?",
                               (e["division"], e["poule"], joueurs, maj, app["id"]))
        for x in siennes:
            dom = cote(x, e) == "a"
            adversaire = (x["b"] if dom else x["a"])[:80] or "Exempt"
            v = {"date": x["date"], "domicile": int(dom), "adversaire": adversaire,
                 **({"heure": x["heure"]} if x["heure"] else {})}
            item = {"equipe": nom, "journee": x["journee"], "date": x["date"], "heure": x["heure"], "domicile": dom,
                    "adversaire": adversaire}
            old = existantes.get(x["journee"])
            if old is None:
                res["nouvelles"].append(item)
                if appliquer_:
                    cursor.execute("INSERT INTO rencontres (club_id, equipe_id, journee, date, heure, domicile, "
                                   "adversaire, issue, maj_le) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                   (club_id, app["id"], x["journee"], x["date"], x["heure"], int(dom), adversaire,
                                    "exempt" if cle(adversaire) == "exempt" else None, maj))
                continue
            diff = {k: val for k, val in v.items() if old[k] != val}
            if old["statut"] == "jouee" or not diff:
                res["inchangees"] += 1
                continue
            if old["statut"] == "reportee" and "date" in diff:
                diff["statut"] = "prevue"
            res["modifiees"].append(item)
            if appliquer_:
                cursor.execute(f"UPDATE rencontres SET {', '.join(f'{k} = ?' for k in diff)}, maj_le = ? WHERE id = ?",
                               (*diff.values(), maj, old["id"]))
                if {"date", "heure"} & set(diff) and max(old["date"], x["date"]) >= jour.isoformat():
                    deplacees.append(old["id"])
                    if old["compo_publiee_le"]:
                        changees.append(old["id"])
    res["changees"], res["deplacees"] = changees, deplacees
    return res


def _creer_equipe(cursor, club_id: int, saison: str, e: dict, nom: str, nb: Optional[int], maj: str) -> int:
    """Capitaine et effectif (joueurs actifs) de l'équipe de même numéro à la phase précédente ; son nombre de joueurs
    aussi, tant qu'aucune rencontre jouée ne le donne."""
    a = int(saison[:4])
    source = (saison, 1) if e["phase"] == 2 else (f"{a - 1}-{a}", 2)
    cursor.execute("SELECT id, capitaine_id, nb_joueurs FROM equipes WHERE club_id = ? AND saison = ? AND phase = ? "
                   "AND championnat = ? AND numero = ?", (club_id, *source, e["championnat"], e["numero"]))
    prec = one(cursor)
    eid = insert(cursor, "INSERT INTO equipes (club_id, saison, phase, championnat, numero, nom, division, poule, "
                         "nb_joueurs, capitaine_id, maj_le) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                 (club_id, saison, e["phase"], e["championnat"], e["numero"], nom, e["division"], e["poule"],
                  nb or (prec["nb_joueurs"] if prec else None) or 4, prec["capitaine_id"] if prec else None, maj))
    if prec:
        cursor.execute("INSERT INTO equipe_joueurs (equipe_id, joueur_id, titulaire) SELECT ?, ej.joueur_id, ej.titulaire "
                       "FROM equipe_joueurs ej JOIN joueurs j ON j.id = ej.joueur_id WHERE ej.equipe_id = ? AND j.actif = 1",
                       (eid, prec["id"]))
    return eid


def prevenir(cursor, club_id: int, rencontre_ids: Sequence[int]) -> List[Tuple[List[int], str, str, int]]:
    """Notifications à envoyer aux convoqués (et à leurs parents) d'une rencontre dont la date ou l'heure a changé :
    (comptes, titre, corps, rencontre)."""
    res = []
    for rid in rencontre_ids:
        cursor.execute("SELECT r.*, e.nom AS equipe FROM rencontres r JOIN equipes e ON e.id = r.equipe_id WHERE r.id = ?",
                       (rid,))
        r = one(cursor)
        cursor.execute("SELECT joueur_id FROM compositions WHERE rencontre_id = ? AND statut <> 'decline'", (rid,))
        comptes = champ.comptes_de(cursor, [x[0] for x in cursor.fetchall()])
        if r and comptes:
            res.append((comptes, f"Rencontre modifiée : {r['equipe']}",
                        f"J{r['journee']} contre {r['adversaire']}, {push.quand(date.fromisoformat(r['date']), r['heure'])}"
                        + (f", {r['lieu']}" if r["lieu"] else "") + " (calendrier FFTT).", rid))
    return res


class Avis(NamedTuple):
    """Notification « organisation »."""
    comptes: List[int]
    titre: str
    corps: str
    lien: str
    tag: str


def avis_calendrier(cursor, club_id: int, res: dict) -> List[Avis]:
    """Après une synchronisation : rencontres ajoutées (tous les capitaines de la saison et le bureau) ou déplacées (capitaine de
    l'équipe et bureau ; au-delà de DEPLACEES, un seul avis). Les convoqués, eux, sont prévenus par prevenir()."""
    jour = ent.aujourdhui().isoformat()
    a_venir = sorted(x["date"] for x in res["nouvelles"] if x["date"] >= jour)
    bureau = qualites.comptes(cursor, club_id, "bureau")
    tous = qualites.comptes(cursor, club_id, "capitaine", "bureau")
    avis = []
    if a_venir:
        n = len(a_venir)
        avis.append(Avis(tous, "Calendrier du championnat", f"{n} rencontre{'s' if n > 1 else ''} à venir, à partir du "
                         f"{push.quand(date.fromisoformat(a_venir[0]))} : prépare les équipes.", "/equipes", "calendrier"))
    if len(res["deplacees"]) > DEPLACEES:
        avis.append(Avis(tous, "Calendrier modifié", f"La FFTT a déplacé {len(res['deplacees'])} rencontres.", "/equipes",
                         "calendrier"))
        return avis
    for rid in res["deplacees"]:
        cursor.execute("SELECT r.*, e.nom AS equipe, e.capitaine_id FROM rencontres r JOIN equipes e ON e.id = r.equipe_id "
                       "WHERE r.id = ?", (rid,))
        r = one(cursor)
        cursor.execute("SELECT joueur_id FROM compositions WHERE rencontre_id = ? AND statut <> 'decline'", (rid,))
        convoques = champ.comptes_de(cursor, [x[0] for x in cursor.fetchall()]) if rid in res["changees"] else []
        comptes = {*bureau, r["capitaine_id"]} - {None, *convoques}
        avis.append(Avis(sorted(comptes), f"Calendrier modifié : {r['equipe']}",
                         f"J{r['journee']} contre {r['adversaire']} : {push.quand(date.fromisoformat(r['date']), r['heure'])}.",
                         f"/rencontre/{rid}", f"rencontre-{rid}"))
    return avis


# ---------------------------------------------------------------------------
# Tâche quotidienne
# ---------------------------------------------------------------------------
def quotidien(club_id: int = 1) -> dict:
    """Synchronisation (avec notification des convoqués), puis cache rempli pour la journée : classements et
    calendriers de toutes les équipes du club, feuilles des rencontres jouées du championnat depuis le début de la saison, la
    dernière phase d'abord (brûlage, contrôles et prévision des compositions, doubles). Une FFTT indisponible ne fait pas
    échouer les autres tâches."""
    if smartping.identifiants() is None:
        return {}
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        try:
            res = synchroniser(cursor, club_id, True)
            conn.commit()
            avis, organisation = prevenir(cursor, club_id, res["changees"]), avis_calendrier(cursor, club_id, res)
            conn.commit()
            eqs, _ = equipes_club(cursor, club_id)
        except smartping.Indisponible:
            conn.rollback()
            return {"fftt_championnat": "indisponible"}
    finally:
        conn.close()
    for comptes, titre, corps, rid in avis:
        push.diffuser(club_id, "championnat", titre, corps, f"/rencontre/{rid}", comptes, (), f"rencontre-{rid}")
    for a in organisation:
        push.diffuser(club_id, "organisation", a.titre, a.corps, a.lien, a.comptes, (), a.tag)
    feuilles = 0
    try:
        a_lire = []
        for e in sorted(eqs, key=lambda e: -(e["phase"] or 0)):
            rs, recu = poule(e)
            classement(e, recu)
            a_lire += [x["lien"] for _, x in _jouees(e, rs) if e["championnat"]]
        for lien in a_lire:
            smartping.lire("xml_chp_renc", **lien)
            feuilles += 1
    except smartping.Indisponible:
        pass
    return {"fftt_championnat": {"equipes": len(res["equipes"]), "rencontres": len(res["nouvelles"]) + len(res["modifiees"]),
                                 "prevenus": len(avis), "feuilles": feuilles}}
