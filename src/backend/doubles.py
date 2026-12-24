"""Doubles du championnat par équipes (lot 16) : bilan des paires d'après les feuilles officielles, et paires conseillées aux
capitaines.

Une équipe de quatre joue deux doubles, et un joueur n'en dispute qu'un (règlements sportifs de la FFTT, I.203.3) : quatre
joueurs ne donnent que trois façons de former les paires. Elles sont classées par le nombre de doubles qu'elles devraient
gagner :
- la force d'une paire est la moyenne des points de ses deux joueurs. Sur les 59 doubles et 464 simples du club à la phase 1
  de 2026-2027, la même courbe convient aux deux et désigne le vainqueur de trois doubles sur quatre ;
- s'y ajoute l'accord de leurs mains et de leurs styles, quand ils les ont indiqués (ACCORDS) : des repères d'entraîneurs, que
  si peu de doubles ne permettent pas de mesurer ;
- les manches gagnées ensemble, au-delà ou en deçà de ce qu'annonçaient les points, corrigent le tout (entente). Un peu
  seulement : sur ces mêmes doubles, une correction plus forte ne prévoit pas mieux ;
- les adversaires sont les paires déjà rencontrées dans la division ; sans elles, une équipe du même niveau.
Entre quatre joueurs de niveaux proches, l'écart est souvent faible : on garde alors les paires qui ont l'habitude de jouer
ensemble. Rien n'est enregistré : tout se recalcule des feuilles du cache.
"""
import itertools
import math
from collections import defaultdict
from typing import Callable, Dict, FrozenSet, Iterable, List, NamedTuple, Optional, Sequence, Tuple

import equipes_fftt as ef
from fftt import cle

PENTE, PENTE_MANCHE = 0.9, 0.485  # logit d'une partie, d'une manche, pour 100 points d'écart
ENTENTE = 60.0  # points : écart type de l'entente d'une paire avant d'avoir vu ses résultats
SERRE = 0.05  # doubles gagnés : en dessous, deux choix se valent
HABITUDE, HABITUDE_MAX = 0.005, 6  # doubles gagnés, par double déjà joué ensemble : ne départage que des choix voisins
CONNUES = 2  # doubles joués ensemble de plus, pour dire que ces paires ont l'habitude
SANS_POINTS = 500.0
# Points que vaut l'accord de deux partenaires avant leur premier double. Un gaucher et un droitier dégagent la table sans se
# croiser : à peu près un double déjà gagné ensemble. Les styles, moitié moins : un bloqueur prépare la balle de l'attaquant,
# deux défenseurs jouent au même rythme ; un défenseur laisse venir l'attaque adverse, que l'attaquant doit alors subir.
MAINS = "mains"
ACCORDS = {MAINS: 20.0, "attaque_bloc": 10.0, "defense_defense": 10.0, "attaque_defense": -10.0}


class Joueur(NamedTuple):
    points: Optional[float]
    main: Optional[str] = None
    style: Optional[str] = None


def joueurs(fiches: Dict[int, dict], ids: Iterable[int]) -> Dict[int, Joueur]:
    return {j: Joueur(*(fiches[j][k] for k in Joueur._fields)) for j in ids}


def accords(a: Joueur, b: Joueur) -> List[str]:
    """Ce qui rapproche, ou éloigne, le jeu de deux partenaires (clés d'ACCORDS) ; rien tant qu'ils ne l'ont pas indiqué."""
    res = [MAINS] if a.main and b.main and a.main != b.main else []
    styles = "_".join(sorted((a.style, b.style))) if a.style and b.style else ""
    return res + [styles] if styles in ACCORDS else res


def reperes(a: Joueur, b: Joueur) -> List[str]:
    """Ceux des accords que l'application montre : ce qui va bien ensemble."""
    return [x for x in accords(a, b) if ACCORDS[x] > 0]


def _sigmoide(x: float) -> float:
    return 1 / (1 + math.exp(-x))


def chance(points: float, face: float) -> float:
    """Chance de gagner un double, d'après les points moyens des deux paires."""
    return _sigmoide(PENTE * (points - face) / 100)


def attendues(p: ef.Partie, accord: float = 0.0) -> float:
    """Manches qu'annonçaient les points des joueurs, et leur accord ; celles qui ont été gagnées s'il manque des points sur la
    feuille."""
    if p.points is None or p.points_face is None:
        return p.manches[0]
    return sum(p.manches) * _sigmoide(PENTE_MANCHE * (p.points + accord - p.points_face) / 100)


def entente(ps: Iterable[ef.Partie], accord: float = 0.0) -> float:
    """Points à ajouter à une paire d'après son accord, puis ses doubles : maximum a posteriori de son écart au niveau de ses
    joueurs, un pas de Newton depuis l'accord."""
    k = PENTE_MANCHE / 100
    ecart = information = 0.0
    for p in ps:
        n, a = sum(p.manches), attendues(p, accord)
        ecart += p.manches[0] - a
        information += a * (n - a) / n if n else 0.0
    return accord + k * ecart / (k * k * information + 1 / ENTENTE ** 2)


# ---------------------------------------------------------------------------
# Bilan (page publique)
# ---------------------------------------------------------------------------
VIDE = {"victoires": 0, "defaites": 0, "manches_g": 0, "manches_p": 0, "attendues": 0.0}


def _compter(v: dict, p: ef.Partie):
    v["victoires" if p.gagnee else "defaites"] += 1
    v["manches_g"] += p.manches[0]
    v["manches_p"] += p.manches[1]
    v["attendues"] += attendues(p)


def _arrondir(v: dict) -> dict:
    return {**v, "attendues": round(v["attendues"], 2)}


def compte(ps: Iterable[ef.Partie]) -> dict:
    """Doubles gagnés et perdus, manches, et manches qu'annonçaient les points."""
    v = dict(VIDE)
    for p in ps:
        _compter(v, p)
    return _arrondir(v)


def _signe(x: int) -> int:
    return (x > 0) - (x < 0)


def serree(ecart: int, gagnes: int, perdus: int) -> bool:
    """Un double de plus, ou de moins, aurait changé l'issue de la rencontre."""
    return bool(perdus and _signe(ecart + 2) != _signe(ecart)) or bool(gagnes and _signe(ecart - 2) != _signe(ecart))


def bilan(jouees: Iterable[ef.Jouee]) -> Tuple[Dict[str, dict], List[dict]]:
    """Par équipe (clé FFTT) : doubles et simples gagnés et perdus, rencontres jouées à un double près (avec leurs doubles gagnés
    et perdus). Par paire : noms de ses joueurs, et ses doubles dans chaque équipe ; les plus victorieuses d'abord."""
    equipes: Dict[str, dict] = defaultdict(lambda: {"doubles_v": 0, "doubles_d": 0, "simples_v": 0, "simples_d": 0, "serrees": []})
    paires: Dict[FrozenSet[str], dict] = {}
    for j in jouees:
        e = equipes[j.equipe["cle"]]
        if j.feuille is None:
            continue
        noms = {cle(n): n for n in ef.noms_du_cote(j.feuille, j.libelle)}
        n = {True: 0, False: 0}
        for p in ef.parties(j.feuille, j.libelle):
            e[f"{'doubles' if p.double else 'simples'}_{'v' if p.gagnee else 'd'}"] += 1
            if p.double:
                n[p.gagnee] += 1
                x = paires.setdefault(frozenset(p.ici), {"joueurs": {k: noms[k] for k in sorted(p.ici)}, "equipes": {}})
                _compter(x["equipes"].setdefault(j.equipe["cle"], dict(VIDE)), p)
        m = ef.match_de(j.rencontre, ef.cote(j.rencontre, j.equipe) or "a")
        if serree(m["score_pour"] - m["score_contre"], n[True], n[False]):
            e["serrees"].append({**{k: m[k] for k in ("journee", "adversaire", "score_pour", "score_contre")},
                                 "gagnes": n[True], "perdus": n[False]})

    def rang(x: dict) -> tuple:
        v, d = (sum(e[k] for e in x["equipes"].values()) for k in ("victoires", "defaites"))
        return -v, d, *x["joueurs"].values()
    return equipes, [{**x, "equipes": {k: _arrondir(v) for k, v in x["equipes"].items()}}
                     for x in sorted(paires.values(), key=rang)]


# ---------------------------------------------------------------------------
# Paires conseillées
# ---------------------------------------------------------------------------
class Doubles(NamedTuple):
    """Doubles du club depuis le début de la saison, pour les joueurs du registre."""
    paires: Dict[FrozenSet[int], List[ef.Partie]]
    joueurs: Dict[int, List[ef.Partie]]
    adverses: Dict[Tuple[str, str], List[float]]  # points moyens des paires rencontrées, par championnat et division
    jouees: int = 0
    lues: int = 0


def du_club(cursor, club_id: int, budget: float = 0.0) -> Doubles:
    """D'après le cache ; budget : secondes pour lire à la FFTT les feuilles qui manquent."""
    jouees, noms = ef.jouees_lues(cursor, club_id, budget)
    d = Doubles(defaultdict(list), defaultdict(list), defaultdict(list), len(jouees),
                sum(j.feuille is not None for j in jouees))
    for j in jouees:
        for p in ef.parties(j.feuille, j.libelle) if j.feuille else []:
            if not p.double:
                continue
            if p.points_face is not None:
                d.adverses[(j.equipe["championnat"], cle(j.equipe["division"]))].append(p.points_face)
            ids = [noms[k] for k in p.ici if k in noms]
            for i in ids:
                d.joueurs[i].append(p)
            if len(ids) == 2:
                d.paires[frozenset(ids)].append(p)
    return d


def adversaires(d: Doubles, e: dict) -> List[float]:
    """Points moyens des paires rencontrées cette saison dans la division de l'équipe ; vide si le club n'y a pas encore joué."""
    return d.adverses.get((e["championnat"], cle(e["division"] or "")), [])


Paire = Tuple[int, int]


class Choix(NamedTuple):
    paires: Tuple[Paire, ...]
    chances: Tuple[float, ...]

    @property
    def gagnes(self) -> float:
        """Doubles gagnés en moyenne."""
        return sum(self.chances)


def combinaisons(js: Sequence[int]) -> List[Tuple[Paire, ...]]:
    """Façons de former les doubles : deux paires à partir de quatre joueurs, une seule à deux ou trois."""
    paires = list(itertools.combinations(js, 2))
    if len(js) < 4:
        return [(p,) for p in paires]
    return [(p, q) for p, q in itertools.combinations(paires, 2) if not set(p) & set(q)]


def conseiller(qui: Dict[int, Joueur], d: Doubles, faces: Sequence[float] = (),
               maxi: int = 3) -> Tuple[List[Choix], Optional[str]]:
    """Façons de former les doubles de ces joueurs, la meilleure d'abord, et ce qui la distingue de la suivante : equilibre ou
    forte (les niveaux), jeu (les mains et les styles), entente (les résultats ensemble), habitude, serre (rien)."""
    force = {j: x.points or SANS_POINTS for j, x in qui.items()}
    js = sorted(force, key=lambda j: (-force[j], j))
    if len(js) < 2:
        return [], None
    faces = list(faces) or [sum(force.values()) / len(force)]

    def moyenne(p: Paire) -> float:
        return (force[p[0]] + force[p[1]]) / 2

    def accord(p: Paire) -> float:
        return sum(ACCORDS[x] for x in accords(qui[p[0]], qui[p[1]]))

    def accord_corrige(p: Paire) -> float:
        return entente(d.paires.get(frozenset(p), ()), accord(p))

    def chances(ps: Sequence[Paire], ajout: Callable[[Paire], float] = accord_corrige) -> Tuple[float, ...]:
        return tuple(sum(chance(moyenne(p) + ajout(p), x) for x in faces) / len(faces) for p in ps)

    def habitude(c: Choix) -> int:
        return sum(min(HABITUDE_MAX, len(d.paires.get(frozenset(p), ()))) for p in c.paires)

    choix = []
    for ps in combinaisons(js):
        cs = chances(ps)
        ordre = sorted(range(len(ps)), key=lambda i: -cs[i])
        choix.append(Choix(tuple(ps[i] for i in ordre), tuple(cs[i] for i in ordre)))
    choix.sort(key=lambda c: -(c.gagnes + HABITUDE * habitude(c)))
    choix = choix[:maxi]
    if len(choix) < 2:
        return choix, None
    a, b = choix[:2]
    # Écart entre les deux : d'après les points seuls, avec les mains et les styles, avec les résultats
    seuls, avec, ecart = (sum(chances(a.paires, x)) - sum(chances(b.paires, x)) for x in (lambda _: 0.0, accord, accord_corrige))
    if ecart < SERRE:
        if habitude(a) >= habitude(b) + CONNUES:
            return choix, "habitude"
        accordes = [sum(map(accord, c.paires)) for c in choix]
        return choix, "jeu" if accordes[0] == max(accordes) > min(accordes) else "serre"
    if seuls < ecart / 2:
        return choix, "jeu" if avec - seuls > ecart - avec else "entente"
    if len(a.paires) < 2:
        return choix, "forte"
    trous = [abs(moyenne(c.paires[0]) - moyenne(c.paires[1])) for c in (a, b)]
    return choix, "equilibre" if trous[0] < trous[1] else "forte"


def paires(qui: Dict[int, Joueur], d: Doubles, e: dict) -> List[List[int]]:
    """Paires conseillées seules, à afficher sous une composition ; vide à moins de deux joueurs."""
    choix, _ = conseiller(qui, d, adversaires(d, e))
    return [list(p) for p in choix[0].paires] if choix else []
