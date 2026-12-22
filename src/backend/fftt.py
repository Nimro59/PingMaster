"""Règles FFTT partagées par les routeurs : points, catégories, types de licence, phases, lecture des données de
l'API Smartping, analyse des parties d'un joueur (forme, bête noire, chances de gagner)."""
import re
import unicodedata
from collections import defaultdict
from datetime import date, timedelta
from typing import Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple, Union

IDENT = r"^\d{1,12}$"  # identifiant FFTT d'un licencié : le désigne à la place de son numéro de licence


def arrondi(points: Optional[float]) -> Optional[float]:
    """Points à 2 décimales (joueurs.points est en simple précision sous PostgreSQL : 612.37 y revient
    en 612.3699951171875)."""
    return None if points is None else round(float(points), 2)


def clt(points: Optional[float]) -> Optional[int]:
    """Classement affiché : centaines de points, 5 au minimum."""
    return None if points is None else max(5, int(points // 100))


def est_classe(j: dict) -> bool:
    """Joueur présent au classement par points : actif, licence compétition (ou type inconnu), points connus."""
    return (bool(j.get("actif")) and j.get("type_licence") not in ("non_licencie", "loisir")
            and j.get("points") is not None)


# ---------------------------------------------------------------------------
# Textes saisis à la main : comparaison sans accents, casse ni ponctuation
# ---------------------------------------------------------------------------
def plat(texte: str) -> str:
    t = unicodedata.normalize("NFKD", texte.lower().replace("œ", "oe").replace("æ", "ae"))
    return "".join(ch for ch in t if not unicodedata.combining(ch))


def cle(texte) -> str:
    return re.sub(r"[^a-z0-9]", "", plat(str(texte)))


def decoupe(texte: str) -> Tuple[str, str]:
    """(nom, prénom) d'un « NOM Prénom » de la FFTT : le nom va jusqu'au dernier mot en majuscules (« DE la TOUR Jean »).
    Prénom vide si rien ne les distingue."""
    mots = texte.split()
    n = max((i for i, m in enumerate(mots, 1) if len(m) > 1 and m.isupper()), default=0)
    return (" ".join(mots[:n]), " ".join(mots[n:])) if 0 < n < len(mots) else (" ".join(mots), "")


def prenom_nom(texte: str) -> str:
    """« DUPONT Jean » -> « Jean DUPONT », l'ordre de l'application ; de même pour les deux joueurs d'un double. À l'affichage
    seulement : les rapprochements par nom gardent l'ordre de la FFTT."""
    return " et ".join(" ".join(filter(None, reversed(decoupe(t)))) for t in re.split(r"\s+et\s+", texte))


# ---------------------------------------------------------------------------
# Catégories d'âge (codes courts stockés dans joueurs.categorie)
# ---------------------------------------------------------------------------
JEUNES = ("B1", "B2", "M1", "M2", "C1", "C2", "J1", "J2", "J3", "J4")
CATEGORIES: Dict[str, str] = {
    "P": "Poussin", "B1": "Benjamin 1", "B2": "Benjamin 2", "M1": "Minime 1", "M2": "Minime 2",
    "C1": "Cadet 1", "C2": "Cadet 2", "J1": "Junior 1", "J2": "Junior 2", "J3": "Junior 3",
    "J4": "Junior 4", "S": "Senior",
    **{f"V{a}": f"Vétéran {a}" for a in range(40, 95, 5)},
}
_CATEGORIES: Dict[str, str] = {}
for _code, _libelle in CATEGORIES.items():
    _mot, _, _num = _libelle.partition(" ")
    for _forme in (_code, _libelle, f"{_mot}s {_num}"):
        _CATEGORIES[cle(_forme)] = _code


def normaliser_categorie(valeur) -> Optional[str]:
    """Code (P, B1… J3, S, V40… V90) d'un code ou d'un libellé long ; None si inconnu."""
    return None if valeur is None else _CATEGORIES.get(cle(valeur))


def categorie_age(age: int) -> Optional[str]:
    """Catégorie d'après l'âge atteint dans l'année de début de la saison."""
    if not 4 <= age <= 110:
        return None
    if age < 9:
        return "P"
    if age < 19:
        return JEUNES[age - 9]
    return "S" if age < 40 else f"V{min(90, age // 5 * 5)}"


def est_mineur(categorie: Optional[str]) -> bool:
    """Jeune (poussin à junior 4) ou catégorie inconnue, par prudence : un J4 n'a ses 18 ans
    qu'au cours de l'année où commence la saison."""
    code = normaliser_categorie(categorie)
    return code is None or code[0] in "PBMCJ"


# ---------------------------------------------------------------------------
# Sexe et type de licence
# ---------------------------------------------------------------------------
_SEXES = {
    **dict.fromkeys(("h", "m", "homme", "masculin", "g", "garcon", "monsieur", "mr"), "M"),
    **dict.fromkeys(("f", "femme", "feminin", "fille", "mme", "mlle", "madame", "mademoiselle"), "F"),
}


def normaliser_sexe(valeur) -> Optional[str]:
    return None if valeur is None else _SEXES.get(cle(valeur))


TYPES_LICENCE = ("competition", "loisir", "non_licencie")
_TYPES = {
    **dict.fromkeys(("competition", "traditionnelle", "t"), "competition"),
    **dict.fromkeys(("loisir", "promotionnelle", "p"), "loisir"),
}


def normaliser_type(valeur) -> Optional[str]:
    """Type de licence lu dans un fichier ; non_licencie ne s'importe jamais (ajout à la main)."""
    return None if valeur is None else _TYPES.get(cle(valeur))


# ---------------------------------------------------------------------------
# Saison et phases : (mois, jour) de début, à ajuster ici si le calendrier change
# ---------------------------------------------------------------------------
DEBUT_SAISON = (7, 1)
DEBUT_PHASES = ((7, 1), (1, 1))


class Phase(NamedTuple):
    saison: int  # année de début (2026 pour 2026/2027)
    numero: int
    debut: date
    fin: date


def _jour(j: Union[date, str]) -> date:
    return date.fromisoformat(j[:10]) if isinstance(j, str) else j


def saison_de(jour: Union[date, str]) -> int:
    j = _jour(jour)
    return j.year if (j.month, j.day) >= DEBUT_SAISON else j.year - 1


def phases(saison: int) -> List[Phase]:
    debuts = sorted(date(saison if md >= DEBUT_SAISON else saison + 1, *md) for md in DEBUT_PHASES)
    fins = [d - timedelta(days=1) for d in debuts[1:]] + [date(saison + 1, *DEBUT_SAISON) - timedelta(days=1)]
    return [Phase(saison, i + 1, d, f) for i, (d, f) in enumerate(zip(debuts, fins))]


def phase_de(jour: Union[date, str]) -> Phase:
    j = _jour(jour)
    return next(p for p in phases(saison_de(j)) if p.debut <= j <= p.fin)


# ---------------------------------------------------------------------------
# Données de l'API Smartping (smartping.py) : textes bruts de la FFTT vers les valeurs de PingMaster
# ---------------------------------------------------------------------------
# Traditionnelle, promotionnelle. « A » (licence Dirigeant) permet la compétition : gardée comme type inconnu, classée
TYPES_FFTT = {"T": "competition", "P": "loisir"}


def nombre(v) -> Optional[float]:
    """« 704.75 », « 706. », « 1081 » ; None si vide ou illisible."""
    t = str(v or "").strip().replace(",", ".").rstrip(".")
    return round(float(t), 2) if re.fullmatch(r"-?[0-9]+(\.[0-9]+)?", t) else None


def entier(v) -> Optional[int]:
    x = nombre(v)
    return int(x) if x is not None else None


def date_fr(v) -> Optional[str]:
    """JJ/MM/AAAA vers AAAA-MM-JJ."""
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", str(v or "").strip())
    if not m:
        return None
    try:
        return date(int(m[3]), int(m[2]), int(m[1])).isoformat()
    except ValueError:
        return None


def ecart(a: Optional[float], b: Optional[float]) -> Optional[float]:
    return None if a is None or b is None else round(a - b, 2)


def saison_mutation(v) -> Optional[str]:
    """Saison (« 2026-2027 ») pour laquelle un joueur muté le JJ/MM/AAAA compte comme muté : la période normale de
    mutation (mai-juin) prépare la saison suivante, une mutation exceptionnelle vaut pour la saison en cours."""
    jour = date_fr(v)
    if jour is None:
        return None
    a = int(jour[:4]) - (1 if int(jour[5:7]) < 5 else 0)
    return f"{a}-{a + 1}"


def licencie(r: dict) -> dict:
    """Un licencié de xml_licence_b. points : situation mensuelle (à défaut, points officiels) ; officiels : points de
    la phase ; écarts de la situation mensuelle : progression (depuis le début de la phase), mois (depuis la situation
    précédente), saison. actif : licence validée cette saison. Avec les usages internes (FFTT_INTERNE=1, jamais publiés) :
    étranger au sens de RG II.609 (nationalité E : hors Union européenne), saison de mutation, grades d'arbitre et de
    juge-arbitre."""
    officiels, mensuels, initiaux = nombre(r.get("point")), nombre(r.get("pointm")), nombre(r.get("initm"))
    points = mensuels if mensuels is not None else officiels
    o = {"id": r.get("idlicence") or "", "licence": r.get("licence") or "", "nom": r.get("nom") or "",
         "prenom": r.get("prenom") or "", "sexe": normaliser_sexe(r.get("sexe")),
         "categorie": normaliser_categorie(r.get("cat")), "type_licence": TYPES_FFTT.get(r.get("type") or ""),
         "actif": bool(r.get("validation")), "points": points, "officiels": officiels, "initiaux": initiaux,
         # 0 point avant ou au départ : licence plus récente, pas une progression
         "progression": ecart(mensuels, officiels), "mois": ecart(mensuels, nombre(r.get("apointm")) or None),
         "saison": ecart(points, initiaux or None)}
    o["classe"] = est_classe(o)
    o["clt"] = clt(officiels if officiels is not None else points) if o["classe"] else None
    if "natio" in r:
        o["interne"] = {"etranger": (r.get("natio") or "").strip().upper() == "E",
                        "mute_saison": saison_mutation(r.get("mutation")),
                        "grades": [g for g in ((r.get("arb") or "").strip().upper(), (r.get("ja") or "").strip().upper())
                                   if re.fullmatch(r"[A-Z0-9]{2,5}", g)]}
    return o


def _phases_fftt(histo: Sequence[dict]) -> List[dict]:
    """xml_histo_classement : points de chaque phase (« Saison 2018 / 2019 », phase 2) et écart avec la précédente."""
    par_phase: Dict[Tuple[int, int], float] = {}
    for h in histo:
        saison, numero, points = re.search(r"\d{4}", h.get("saison") or ""), entier(h.get("phase")), nombre(h.get("point"))
        if saison and numero in (1, 2) and points is not None:
            par_phase[(int(saison.group()), numero)] = points
    res: List[dict] = []
    avant: Optional[float] = None
    for (saison, numero), points in sorted(par_phase.items()):
        res.append({"saison": saison, "numero": numero, "points": points, "delta": ecart(points, avant)})
        avant = points
    return res


def _clt_adverse(*valeurs: Optional[str]) -> Optional[int]:
    """Classement de l'adversaire : celui de la base classement (« 13 »), à défaut les centaines de ses points
    (« 1348 », « N183 - 2598 »)."""
    for v in valeurs:
        m = re.fullmatch(r"(?:N\d+\s*-\s*)?(\d{1,4})", (v or "").strip())
        n = int(m.group(1)) if m else 0
        if n:
            return n if n < 100 else clt(n)
    return None


def _niveau(p: dict, sien: Optional[int]) -> Optional[str]:
    """Adversaire mieux classé (« mieux »), de même classement (« egal ») ou moins bien classé (« moins ») que soi à cette
    phase."""
    if p["forfait"] or sien is None or p["clt"] is None:
        return None
    return "egal" if p["clt"] == sien else "mieux" if p["clt"] > sien else "moins"


def _perf(p: dict) -> Optional[str]:
    """Performance : victoire sur un joueur mieux classé ; contre-performance : l'inverse."""
    if p["niveau"] == ("mieux" if p["victoire"] else "moins"):
        return "perf" if p["victoire"] else "contre"
    return None


def epreuve_de(libelle: Optional[str]) -> str:
    """« FED_Championnat de France par Equipes Masculin » -> « Championnat par équipes masculin »."""
    t = re.sub(r"^[A-Z]{2,5}_", "", " ".join((libelle or "").split()))
    m = re.fullmatch(r"championnat de france par [ée]quipes ?(.*)", t, re.I)
    if m:
        return f"Championnat par équipes {m[1].lower()}".strip()
    return t[:1] + t[1:].lower() if t.isupper() else t


def _parties(valides: Sequence[dict], spid: Sequence[dict], sien: Callable[[Optional[str]], Optional[int]]) -> List[dict]:
    """Parties de la saison, les plus récentes d'abord : celles de SPID (épreuve, forfait) complétées par la base
    classement (points gagnés ou perdus, une fois la partie validée). sien : classement du joueur à une date."""
    par_id = {p.get("idpartie"): p for p in valides if p.get("idpartie")}
    vues = set()
    res = []
    for p in spid:
        v = par_id.get(p.get("idpartie"))
        vues.add(p.get("idpartie"))
        res.append({"date": date_fr(p.get("date")), "adversaire": p.get("nom") or "",
                    "classement": p.get("classement") or "", "clt": _clt_adverse((v or {}).get("advclaof"), p.get("classement")),
                    "epreuve": epreuve_de(p.get("epreuve")),
                    "victoire": (p.get("victoire") or "").upper() == "V",
                    "forfait": (p.get("forfait") or "0") not in ("", "0"), "validee": v is not None,
                    "points": nombre(v.get("pointres")) if v else None, "coefficient": nombre(p.get("coefchamp"))})
    for v in valides:
        if v.get("idpartie") not in vues:
            res.append({"date": date_fr(v.get("date")), "adversaire": v.get("advnompre") or "",
                        "classement": v.get("advclaof") or "", "clt": _clt_adverse(v.get("advclaof")), "epreuve": "",
                        "victoire": (v.get("vd") or "").upper() == "V", "forfait": False, "validee": True,
                        "points": nombre(v.get("pointres")), "coefficient": nombre(v.get("coefchamp"))})
    for p in res:
        p["niveau"] = _niveau(p, sien(p["date"]))
        p["perf"] = _perf(p)
    return sorted(res, key=lambda p: p["date"] or "", reverse=True)


def vd(parties: Sequence[dict]) -> dict:
    gagnees = sum(p["victoire"] for p in parties)
    return {"victoires": gagnees, "defaites": len(parties) - gagnees}


def _par(parties: Sequence[dict], cle_de: Callable[[dict], str]) -> Dict[str, List[dict]]:
    res: Dict[str, List[dict]] = defaultdict(list)
    for p in parties:
        res[cle_de(p)].append(p)
    return res


# Barème officiel des points d'une partie, par écart de points entre les joueurs : (de, à, victoire du mieux classé, sa
# défaite). Le favori ne gagne ni ne perd de points en moyenne quand il l'emporte dans défaite / (victoire + défaite) des
# cas : c'est la chance de gagner que ce barème lui prête, au milieu de chaque tranche.
BAREME = ((25, 50, 5.5, 6), (50, 100, 5, 7), (100, 150, 4, 8), (150, 200, 3, 10), (200, 300, 2, 12.5), (300, 400, 1, 16),
          (400, 500, 0.5, 20))
REPERES = ((0.0, 0.5), *(((de + a) / 2, perdu / (gagne + perdu)) for de, a, gagne, perdu in BAREME), (600.0, 0.99))
FORME = 10  # dernières parties


def chances(ecart_: float) -> float:
    """Chances de gagner une partie avec `ecart_` points de plus que l'adversaire (négatif : de moins), entre 1 et 99 %."""
    e = min(abs(ecart_), REPERES[-1][0])
    (x0, p0), (x1, p1) = next((a, b) for a, b in zip(REPERES, REPERES[1:]) if e <= b[0])
    p = p0 + (p1 - p0) * (e - x0) / (x1 - x0)
    return p if ecart_ >= 0 else 1 - p


def _valeur(p: dict) -> Optional[float]:
    """Points de l'adversaire : ceux de la partie, à défaut le milieu de son classement."""
    m = re.fullmatch(r"(?:N\d+\s*-\s*)?(\d{3,4})", p["classement"].strip())
    return int(m.group(1)) if m else p["clt"] * 100 + 50 if p["clt"] else None


def _forme(jouees: Sequence[dict], points: Optional[float]) -> Optional[dict]:
    """Forme du moment, d'après les dernières parties (de la plus ancienne à la plus récente) : série en cours, et écart
    entre les victoires et celles attendues au vu des points. « hausse » : une de plus qu'attendu au moins ; « baisse » :
    une de moins. None avant 3 parties."""
    dernieres = list(jouees[:FORME])
    if len(dernieres) < 3:
        return None
    suite = next((i for i, p in enumerate(dernieres) if p["victoire"] != dernieres[0]["victoire"]), len(dernieres))
    attendues = [(p["victoire"], chances(points - v)) for p in dernieres for v in [_valeur(p)] if v and points is not None]
    e = round(sum(gagnee - prevue for gagnee, prevue in attendues), 1)
    return {"parties": [p["victoire"] for p in reversed(dernieres)], **vd(dernieres),
            "suite": {"victoires": dernieres[0]["victoire"], "nombre": suite}, "ecart": e,
            "niveau": "hausse" if e >= 1 else "baisse" if e <= -1 else "stable"}


def _bete(adversaires: Sequence[dict], perdu: str, gagne: str) -> Optional[dict]:
    """Adversaire qui a le plus souvent pris le dessus : battu par lui 2 fois au moins, et plus souvent que l'inverse. À
    égalité, le moins bien classé. (Champs échangés : l'adversaire qui réussit le mieux au joueur, le mieux classé.)"""
    signe = -1 if perdu == "defaites" else 1
    return max((a for a in adversaires if a[perdu] >= 2 and a[perdu] > a[gagne]),
               key=lambda a: (a[perdu] - a[gagne], a[perdu], signe * (a["clt"] or 0)), default=None)


def _analyse(jouees: Sequence[dict], a_jour: bool, points: Optional[float]) -> dict:
    """Saison en chiffres, d'après les parties jouées (hors forfaits) : performances, plus belle victoire (l'adversaire
    le mieux classé), forme du moment, bilan selon le classement de l'adversaire, adversaires rencontrés plusieurs fois
    (dont la bête noire et l'adversaire préféré), bilan par épreuve et par mois (points des parties validées), parties en
    attente de la prochaine situation mensuelle (None si les parties validées sont indisponibles)."""
    gagnees = [p for p in jouees if p["victoire"] and p["clt"]]
    belle = max(gagnees, key=lambda p: (p["clt"], entier(p["classement"]) or 0, p["date"] or ""), default=None)
    attente = [p for p in jouees if not p["validee"]]
    adversaires = [{"nom": prenom_nom(ps[0]["adversaire"]), "clt": ps[0]["clt"], **vd(ps)}
                   for k, ps in _par(jouees, lambda p: cle(p["adversaire"])).items() if k and len(ps) > 1]
    epreuves = [{"epreuve": k, **vd(ps)} for k, ps in _par(jouees, lambda p: p["epreuve"]).items() if k]
    mois = [{"mois": k, **vd(ps), "points": round(sum(p["points"] or 0 for p in ps), 2) if any(p["validee"] for p in ps) else None}
            for k, ps in sorted(_par(jouees, lambda p: (p["date"] or "")[:7]).items()) if k]
    return {"perfs": sum(p["perf"] == "perf" for p in jouees), "contres": sum(p["perf"] == "contre" for p in jouees),
            "belle": {**{k: belle[k] for k in ("date", "clt", "epreuve")}, "adversaire": prenom_nom(belle["adversaire"])}
            if belle else None,
            "attente": {"parties": len(attente), **vd(attente)} if a_jour else None,
            "forme": _forme(jouees, points), "bete": _bete(adversaires, "defaites", "victoires"),
            "favori": _bete(adversaires, "victoires", "defaites"),
            "niveaux": [{"niveau": k, **vd(ps)} for k in ("mieux", "egal", "moins")
                        for ps in [[p for p in jouees if p["niveau"] == k]] if ps],
            "adversaires": sorted(adversaires, key=lambda a: (-a["victoires"] - a["defaites"], a["nom"])),
            "epreuves": sorted(epreuves, key=lambda e: (-e["victoires"] - e["defaites"], e["epreuve"])), "mois": mois}


def fiche(o: dict, joueur: Optional[dict], histo: Sequence[dict], valides: Optional[Sequence[dict]],
          spid: Sequence[dict]) -> dict:
    """Fiche FFTT d'un licencié (licencie()) : sans numéro de licence, ni identifiant d'adversaire. valides : None si la
    base classement est indisponible. propose : classement que la FFTT proposerait d'après la situation mensuelle."""
    phases_ = _phases_fftt(histo)
    clts = {(p["saison"], p["numero"]): clt(p["points"]) for p in phases_}

    def sien(jour: Optional[str]) -> Optional[int]:
        p = phase_de(jour) if jour else None
        return clts.get((p.saison, p.numero), o["clt"]) if p else o["clt"]
    parties = _parties(valides or [], spid, sien)
    jouees = [p for p in parties if not p["forfait"]]
    rangs = None
    if joueur:
        # aclglob, clglob : rang mondial de la base classement le mois précédent, et maintenant
        avant, rang = entier(joueur.get("aclglob")), entier(joueur.get("clglob"))
        rangs = {"departement": entier(joueur.get("rangdep")), "region": entier(joueur.get("rangreg")),
                 "national": entier(joueur.get("clnat")), "mois": avant - rang if avant and rang else None}
    return {**{k: o[k] for k in ("id", "nom", "prenom", "sexe", "categorie", "type_licence", "points", "officiels",
                                 "initiaux", "progression", "mois", "saison", "classe", "clt")},
            "propose": entier(joueur.get("clpro")) if joueur and o["classe"] else None, "rangs": rangs, "phases": phases_,
            "parties": parties, "bilan": vd(jouees), "analyse": _analyse(jouees, valides is not None, o["points"])}


FORME_PTS, DIRECT_PTS, EFFET_MAX = 20, 30, 60


def duel(a: dict, b: Optional[dict], points: Optional[int] = None) -> dict:
    """Face-à-face d'un licencié du club (fiche()) et d'un autre, ou d'un adversaire dont on donne les points : parties entre
    eux cette saison, adversaires rencontrés par les deux, chances de gagner du premier. L'écart de points est corrigé de la
    forme (20 points par victoire de plus qu'attendu) et des parties entre eux (30 points par victoire d'écart), 60 points au
    plus pour chacune. Estimation du jour, calculée à l'affichage : jamais enregistrée."""
    face = b["points"] if b else points

    def forme(f: Optional[dict]) -> float:
        return ((f or {}).get("analyse", {}).get("forme") or {}).get("ecart", 0)

    def par_nom(f: Optional[dict]) -> Dict[str, List[dict]]:
        return _par([p for p in f["parties"] if not p["forfait"]] if f else [], lambda p: cle(p["adversaire"]))

    def effet(v: float) -> int:
        return max(-EFFET_MAX, min(EFFET_MAX, round(v)))
    siennes, autres = par_nom(a), par_nom(b)
    directs = siennes.get(cle(b["nom"] + b["prenom"]), []) if b else []
    v = vd(directs)
    facteurs = {"points": round(a["points"] - face) if a["points"] is not None and face is not None else None,
                "forme": effet((forme(a) - forme(b)) * FORME_PTS), "directs": effet((v["victoires"] - v["defaites"]) * DIRECT_PTS)}
    communs = [{"nom": prenom_nom(siennes[k][0]["adversaire"]), "clt": siennes[k][0]["clt"], "a": vd(siennes[k]),
                "b": vd(autres[k])} for k in siennes if k and k in autres]
    return {"chances": None if facteurs["points"] is None else round(chances(sum(facteurs.values())) * 100),
            "facteurs": facteurs, "directs": [{k: p[k] for k in ("date", "epreuve", "victoire")} for p in directs],
            "communs": sorted(communs, key=lambda c: (-(c["clt"] or 0), c["nom"]))}


JEUNES_FFTT = (("P", "Poussins"), ("B", "Benjamins"), ("M", "Minimes"), ("C", "Cadets"), ("J", "Juniors"))


def chiffres(licencies_: Sequence[dict], n: int = 5) -> dict:
    """« Le club en chiffres », d'après les licenciés de la saison (licencie(), actifs) : effectif par type de licence,
    sexe et catégorie d'âge, joueurs classés par classement, plus fortes progressions du mois, de la phase, de la
    saison."""
    classes = [o for o in licencies_ if o["classe"] and o["clt"]]
    points = sorted(o["points"] for o in classes)
    k = len(points)
    groupes = [(lib, sum((o["categorie"] or "").startswith(c) for o in licencies_)) for c, lib in JEUNES_FFTT]
    groupes += [("Seniors", sum(o["categorie"] == "S" for o in licencies_)),
                ("Vétérans", sum((o["categorie"] or "").startswith("V") for o in licencies_))]

    def meilleures(champ: str) -> List[dict]:
        ps = sorted((o for o in classes if (o[champ] or 0) > 0), key=lambda o: (-o[champ], o["nom"], o["prenom"]))
        return [{"id": o["id"], "prenom": o["prenom"], "nom": o["nom"], "ecart": o[champ]} for o in ps[:n]]
    clts = [o["clt"] for o in classes]
    return {"licencies": len(licencies_), "competition": sum(o["type_licence"] != "loisir" for o in licencies_),
            "loisir": sum(o["type_licence"] == "loisir" for o in licencies_),
            "hommes": sum(o["sexe"] == "M" for o in licencies_), "femmes": sum(o["sexe"] == "F" for o in licencies_),
            "categories": [{"libelle": lib, "joueurs": x} for lib, x in groupes],
            "classements": [{"clt": c, "joueurs": clts.count(c)} for c in range(min(clts), max(clts) + 1)] if clts else [],
            "moyenne": round(sum(points) / k) if k else None,
            "mediane": round((points[(k - 1) // 2] + points[k // 2]) / 2) if k else None,
            "progressions": {c: meilleures(c) for c in ("mois", "progression", "saison")}}
