"""Règles FFTT partagées par les routeurs : points, catégories, types de licence, phases, lecture des données de
l'API Smartping."""
import re
import unicodedata
from datetime import date, timedelta
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple, Union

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
    la phase ; progression de la phase : mensuels moins officiels. actif : licence validée cette saison. Avec les usages
    internes (FFTT_INTERNE=1, jamais publiés) : étranger au sens de RG II.609 (nationalité E : hors Union européenne),
    saison de mutation, grades d'arbitre et de juge-arbitre."""
    officiels, mensuels = nombre(r.get("point")), nombre(r.get("pointm"))
    points = mensuels if mensuels is not None else officiels
    o = {"id": r.get("idlicence") or "", "licence": r.get("licence") or "", "nom": r.get("nom") or "",
         "prenom": r.get("prenom") or "", "sexe": normaliser_sexe(r.get("sexe")),
         "categorie": normaliser_categorie(r.get("cat")), "type_licence": TYPES_FFTT.get(r.get("type") or ""),
         "actif": bool(r.get("validation")), "points": points, "officiels": officiels,
         "initiaux": nombre(r.get("initm")),
         "progression": round(mensuels - officiels, 2) if mensuels is not None and officiels is not None else None}
    o["classe"] = est_classe(o)
    o["clt"] = clt(officiels if officiels is not None else points) if o["classe"] else None
    if "natio" in r:
        o["interne"] = {"etranger": (r.get("natio") or "").strip().upper() == "E",
                        "mute_saison": saison_mutation(r.get("mutation")),
                        "grades": [g for g in ((r.get("arb") or "").strip().upper(), (r.get("ja") or "").strip().upper())
                                   if re.fullmatch(r"[A-Z0-9]{2,5}", g)]}
    return o


def _phases_fftt(histo: Sequence[dict], n: int = 8) -> List[dict]:
    """xml_histo_classement : points de chaque phase (« Saison 2018 / 2019 », phase 2) et écart avec la précédente."""
    par_phase: Dict[Tuple[int, int], float] = {}
    for h in histo:
        saison, numero, points = re.search(r"\d{4}", h.get("saison") or ""), entier(h.get("phase")), nombre(h.get("point"))
        if saison and numero in (1, 2) and points is not None:
            par_phase[(int(saison.group()), numero)] = points
    res: List[dict] = []
    avant: Optional[float] = None
    for (saison, numero), points in sorted(par_phase.items()):
        res.append({"saison": saison, "numero": numero, "points": points,
                    "delta": None if avant is None else round(points - avant, 2)})
        avant = points
    return res[-n:]


def _parties(valides: Sequence[dict], spid: Sequence[dict]) -> List[dict]:
    """Parties de la saison, les plus récentes d'abord : celles de SPID (épreuve, forfait) complétées par la base
    classement (points gagnés ou perdus, une fois la partie validée)."""
    par_id = {p.get("idpartie"): p for p in valides if p.get("idpartie")}
    vues = set()
    res = []
    for p in spid:
        v = par_id.get(p.get("idpartie"))
        vues.add(p.get("idpartie"))
        res.append({"date": date_fr(p.get("date")), "adversaire": p.get("nom") or "",
                    "classement": p.get("classement") or "",
                    "epreuve": re.sub(r"^[A-Z]{2,4}_", "", p.get("epreuve") or ""),  # « FED_Championnat… »
                    "victoire": (p.get("victoire") or "").upper() == "V",
                    "forfait": (p.get("forfait") or "0") not in ("", "0"),
                    "points": nombre(v.get("pointres")) if v else None, "coefficient": nombre(p.get("coefchamp"))})
    for v in valides:
        if v.get("idpartie") not in vues:
            res.append({"date": date_fr(v.get("date")), "adversaire": v.get("advnompre") or "",
                        "classement": v.get("advclaof") or "", "epreuve": "",
                        "victoire": (v.get("vd") or "").upper() == "V", "forfait": False,
                        "points": nombre(v.get("pointres")), "coefficient": nombre(v.get("coefchamp"))})
    return sorted(res, key=lambda p: p["date"] or "", reverse=True)


def fiche(o: dict, joueur: Optional[dict], histo: Sequence[dict], valides: Sequence[dict], spid: Sequence[dict]) -> dict:
    """Fiche FFTT d'un licencié (licencie()) : sans numéro de licence, ni identifiant d'adversaire."""
    parties = _parties(valides, spid)
    jouees = [p for p in parties if not p["forfait"]]
    rangs = None
    if joueur:
        rangs = {"departement": entier(joueur.get("rangdep")), "region": entier(joueur.get("rangreg")),
                 "national": entier(joueur.get("clnat"))}
    saison = (round(o["points"] - o["initiaux"], 2)
              if o["points"] is not None and o["initiaux"] is not None else None)
    return {**{k: o[k] for k in ("id", "nom", "prenom", "sexe", "categorie", "type_licence", "points", "officiels",
                                 "initiaux", "progression", "classe", "clt")},
            "saison": saison, "rangs": rangs, "phases": _phases_fftt(histo), "parties": parties,
            "bilan": {"victoires": sum(p["victoire"] for p in jouees),
                      "defaites": sum(not p["victoire"] for p in jouees)}}
