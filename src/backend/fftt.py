"""Règles FFTT partagées par les routeurs : points, catégories, types de licence, phases."""
import re
import unicodedata
from datetime import date, timedelta
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple, Union

# ---------------------------------------------------------------------------
# Barème officiel FFTT de calcul des points (coefficient 1)
# ---------------------------------------------------------------------------
# (écart minimum, gain victoire normale, perte défaite normale,
#  gain victoire anormale « perf », perte défaite anormale « contre »)
BAREME_FFTT = [
    (500, 0.0, 0.0, 40.0, 29.0),
    (400, 0.5, 0.0, 28.0, 20.0),
    (300, 1.0, 0.5, 22.0, 16.0),
    (200, 2.0, 1.0, 17.0, 12.5),
    (150, 3.0, 2.0, 13.0, 10.0),
    (100, 4.0, 3.0, 10.0, 8.0),
    (50, 5.0, 4.0, 8.0, 7.0),
    (25, 5.5, 4.5, 7.0, 6.0),
    (0, 6.0, 5.0, 6.0, 5.0),
]


def calculer_points_fftt(points_vainqueur: float, points_perdant: float):
    """Renvoie (points gagnés par le vainqueur, points perdus par le perdant).

    Victoire « normale » : le vainqueur avait autant ou plus de points que le perdant.
    Victoire « anormale » (perf / contre) : le vainqueur avait moins de points.
    """
    ecart = abs(points_vainqueur - points_perdant)
    anormale = points_vainqueur < points_perdant
    for minimum, gain_n, perte_n, gain_a, perte_a in BAREME_FFTT:
        if ecart >= minimum:
            return (gain_a, perte_a) if anormale else (gain_n, perte_n)
    return 0.0, 0.0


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


def progression(points: Optional[float], historique: Sequence[Tuple[str, float]],
                debut: date) -> Optional[Tuple[float, str]]:
    """(écart, date de référence) depuis le début de la phase ; None sans points ou sans historique.

    historique : [(date ISO, points)] trié par date. Référence : dernière valeur avant le début
    de la phase, sinon première valeur de la phase (premier import en cours de phase).
    """
    if points is None:
        return None
    d = debut.isoformat()
    avant = [h for h in historique if h[0] < d]
    ref = avant[-1] if avant else next((h for h in historique if h[0] >= d), None)
    return None if ref is None else (round(points - ref[1], 2), ref[0])


def points_par_phase(historique: Sequence[Tuple[str, float]], n: int = 8) -> List[dict]:
    """Dernière valeur de chaque phase (les n plus récentes) et écart avec la phase précédente.

    historique : [(date ISO, points)] trié par date ; l'écart de la plus ancienne phase affichée
    se calcule encore sur la phase qui la précède quand celle-ci est coupée par la limite n.
    """
    fins: Dict[Tuple[int, int], float] = {}
    for jour, points in historique:
        p = phase_de(jour)
        fins[(p.saison, p.numero)] = points
    res: List[dict] = []
    avant: Optional[float] = None
    for (saison, numero), points in sorted(fins.items()):
        res.append({"saison": saison, "numero": numero, "points": points,
                    "delta": None if avant is None else round(points - avant, 2)})
        avant = points
    return res[-n:]
