"""Tournois internes : inscriptions (simple ou double), poules, tableau final, consolante, tableaux à places,
appel des matchs sur les tables, classement final, annonce et palmarès."""
import itertools
import math
import string
from typing import Annotated, Dict, Iterable, List, Optional, Set, Tuple

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field, StringConstraints

import entrainements as ent
import push
import smartping
from championnat import comptes_de
from comptes import horodatage, joueurs_rattaches
from database import IS_PG, get_db_connection, insert, one, rows
from import_licencies import cle_licence
from securite import a_le_role, exiger, utilisateur_courant

router = APIRouter(dependencies=[Depends(utilisateur_courant)])

JOUR = r"^\d{4}-\d{2}-\d{2}$"
HEURE = r"^([01]\d|2[0-3]):[0-5]\d$"
CLOTURE = r"^\d{4}-\d{2}-\d{2}T([01]\d|2[0-3]):[0-5]\d$"
HANDICAP_MAX = 7
POINTS_INVITE = 5000


class ReglagesModel(BaseModel):
    nom: Optional[str] = Field(default=None, min_length=1, max_length=80)
    nb_tables: Optional[int] = Field(default=None, ge=1, le=40)
    jour: Optional[str] = Field(default=None, pattern=JOUR)
    heure: Optional[str] = Field(default=None, pattern=HEURE)
    cloture: Optional[str] = Field(default=None, pattern=CLOTURE)
    description: Optional[str] = Field(default=None, max_length=2000)
    double: Optional[bool] = None
    manches: Optional[int] = Field(default=None, ge=2, le=4)
    places: Optional[bool] = None
    consolante: Optional[bool] = None
    detail: Optional[bool] = None
    handicap_pas: Optional[int] = Field(default=None, ge=10, le=1000)
    handicap_max: Optional[int] = Field(default=None, ge=1, le=20)
    arbitrage: Optional[str] = Field(default=None, pattern="^(aucun|perdant|vainqueur)$")


class TournoiModel(ReglagesModel):
    nom: str = Field(min_length=1, max_length=80)
    nb_tables: int = Field(default=4, ge=1, le=40)


class InscriptionModel(BaseModel):
    tournoi_id: int
    joueur_id: Optional[int] = None
    nom_invite: Optional[str] = Field(default=None, max_length=80)
    points: int = 500  # invité seulement (0 à POINTS_INVITE) : un licencié a ceux de la FFTT
    partenaire_id: Optional[int] = None
    nom_invite2: Optional[str] = Field(default=None, max_length=80)
    points2: int = 500


class InviteModel(BaseModel):
    licence: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\d{4,10}$")]


class ScoreModel(BaseModel):
    match_id: int
    score1: int = Field(default=0, ge=0)
    score2: int = Field(default=0, ge=0)
    manches: Optional[List[List[int]]] = Field(default=None, max_length=7)
    forfait: int = Field(default=0, ge=0, le=2)  # 1 : joueur 1 forfait, 2 : joueur 2 forfait


class TableModel(BaseModel):
    table: Optional[int] = Field(default=None, ge=1, le=40)


TABLEAU = "Tableau"
CONSOLANTE = "Consolante"
TABLEAUX = (TABLEAU, CONSOLANTE)
BYE = "Exempté"
NOMS_TOURS = {1: "Finale", 2: "1/2", 4: "1/4", 8: "1/8", 16: "1/16", 32: "1/32", 64: "1/64"}
NON_NULS = {"nom", "nb_tables", "double", "manches", "places", "consolante", "detail", "arbitrage"}
REGLES_JEU = {"double", "manches", "detail"}  # avant le lancement seulement
REGLES_TABLEAU = {"places", "consolante"}  # jusqu'à la génération du tableau
APRES_FIN = {"nom", "description", "jour", "heure"}


def nom_tour(nb_matchs: int) -> str:
    """Nom d'un tour d'après son nombre de matchs (1 -> Finale, 2 -> 1/2, 4 -> 1/4...)."""
    return NOMS_TOURS.get(nb_matchs, f"1/{nb_matchs}")


def tour_suivant(tour: str) -> str:
    nb = {v: k for k, v in NOMS_TOURS.items()}.get(tour, 2)
    return nom_tour(max(1, nb // 2))


def libelle(place: int, taille: int, debut: int) -> str:
    """Tour d'un sous-tableau : 1/4, 1/2, Finale sur la ligne du vainqueur, « Places 5-8 » ailleurs."""
    return nom_tour(taille // 2) if place == debut else f"Places {place}-{place + taille - 1}"


def nombre_de_poules(nb_joueurs: int) -> int:
    """Poules de 3 ou 4 joueurs (une seule poule en dessous de 6 inscrits)."""
    return max(1, min(nb_joueurs // 3, len(string.ascii_uppercase)))


def ordre_tableau(taille: int) -> List[int]:
    """Numéros de têtes de série par emplacement d'un tableau standard.

    Ex. pour 8 places : [1, 8, 4, 5, 2, 7, 3, 6] -> 1 contre 8, 4 contre 5, etc.
    Les têtes de série 1 et 2 ne peuvent se rencontrer qu'en finale.
    """
    ordre = [1]
    while len(ordre) < taille:
        n = len(ordre) * 2
        ordre = [x for s in ordre for x in (s, n + 1 - s)]
    return ordre


def lire_manches(texte: Optional[str]) -> List[Tuple[int, int]]:
    """« 11-8 9-11 11-5 » -> [(11, 8), (9, 11), (11, 5)]."""
    return [tuple(int(x) for x in m.split("-")) for m in (texte or "").split()]


def verifier_manches(manches: List[Tuple[int, int]], n: int) -> Tuple[int, int]:
    """Score en manches d'un détail saisi. Une manche se gagne à 11 avec 2 points d'écart (12-10, 13-11... après
    10-10) ; la partie s'arrête dès qu'un joueur a ses n manches."""
    g1 = g2 = 0
    for i, (a, b) in enumerate(manches, start=1):
        if n in (g1, g2):
            raise HTTPException(status_code=400, detail="Manche en trop : la partie était déjà gagnée.")
        haut, bas = max(a, b), min(a, b)
        if haut < 11 or haut - bas < 2 or (haut > 11 and haut - bas != 2):
            raise HTTPException(status_code=400, detail=f"Manche {i} impossible : {a}-{b}.")
        g1, g2 = g1 + (a > b), g2 + (b > a)
    if n not in (g1, g2):
        raise HTTPException(status_code=400, detail=f"Partie inachevée : elle se joue en {n} manches gagnantes.")
    return g1, g2


def points_jeu(m: dict, n: int) -> Tuple[Optional[int], Optional[int]]:
    """Points de jeu d'une partie (None sans détail). Forfait : comptée n manches à 0, 11-0 chacune."""
    if m.get("forfait"):
        return (0, 11 * n) if m["forfait"] == 1 else (11 * n, 0)
    manches = lire_manches(m.get("manches"))
    if not manches:
        return None, None
    return sum(a for a, _ in manches), sum(b for _, b in manches)


def classer_poule(ids: List[int], points_depart: Dict[int, int], matchs: List[tuple]) -> List[int]:
    """Classement d'une poule selon les règles FFTT.

    Parties : (j1, j2, s1, s2[, forfait, points de jeu 1, points de jeu 2]).
    1. points-parties : victoire 2, défaite 1, défaite par forfait 0 (avec toutes les parties jouées et sans
       forfait, c'est l'ordre du nombre de victoires) ;
    2. en cas d'égalité : mini-classement sur les seules parties entre joueurs à égalité : points-parties, puis
       quotient manches gagnées / manches perdues, puis quotient points de jeu gagnés / perdus (si le détail des
       manches est saisi pour toutes ces parties). Dès qu'un critère sépare une partie des joueurs, le mini-classement
       reprend du début pour chaque groupe encore à égalité, sur les seules parties qui les opposent ;
    3. en dernier recours : points de départ (classement) les plus élevés.
    """
    parties = [tuple(m) + (0, None, None)[len(m) - 4:] for m in matchs]

    def bilan(groupe):
        b = {p: [0, 0, 0, 0, 0] for p in groupe}  # points-parties, manches gagnées, perdues, points gagnés, perdus
        detail = True
        for j1, j2, s1, s2, forfait, q1, q2 in parties:
            if j1 in b and j2 in b:
                gagnant, perdant = (j1, j2) if s1 > s2 else (j2, j1)
                b[gagnant][0] += 2
                b[perdant][0] += 0 if forfait else 1
                for j, mg, mp, pg, pp in ((j1, s1, s2, q1, q2), (j2, s2, s1, q2, q1)):
                    b[j][1] += mg
                    b[j][2] += mp
                    if pg is None:
                        detail = False
                    else:
                        b[j][3] += pg
                        b[j][4] += pp
        return b, detail

    def quotient(g, p):
        return g / p if p else (math.inf if g else 0)

    def departager(groupe):
        if len(groupe) < 2:
            return groupe
        b, detail = bilan(groupe)
        criteres = [lambda p: b[p][0], lambda p: quotient(b[p][1], b[p][2])]
        if detail:
            criteres.append(lambda p: quotient(b[p][3], b[p][4]))
        for critere in criteres:
            valeurs = {p: critere(p) for p in groupe}
            if len(set(valeurs.values())) > 1:
                ordre = sorted(groupe, key=lambda p: -valeurs[p])
                return [x for _, g in itertools.groupby(ordre, key=lambda p: valeurs[p]) for x in departager(list(g))]
        return sorted(groupe, key=lambda p: (-points_depart.get(p, 0), p))

    general, _ = bilan(ids)
    ordre = sorted(ids, key=lambda p: -general[p][0])
    return [x for _, g in itertools.groupby(ordre, key=lambda p: general[p][0]) for x in departager(list(g))]


def _parties_poules(cursor, tournoi_id: int) -> Dict[str, List[tuple]]:
    cursor.execute("SELECT manches FROM tournois WHERE id = ?", (tournoi_id,))
    n = cursor.fetchone()[0] or 3
    cursor.execute(
        "SELECT poule, joueur1_id, joueur2_id, score1, score2, forfait, manches FROM matchs_tournoi "
        "WHERE tournoi_id = ? AND poule NOT IN (?, ?) AND termine = ?",
        (tournoi_id, TABLEAU, CONSOLANTE, True),
    )
    parties: Dict[str, List[tuple]] = {}
    for m in rows(cursor):
        parties.setdefault(m["poule"], []).append(
            (m["joueur1_id"], m["joueur2_id"], m["score1"], m["score2"], m["forfait"] or 0, *points_jeu(m, n)))
    return parties


def _classements_poules(cursor, tournoi_id: int) -> Dict[str, List[int]]:
    cursor.execute(
        "SELECT id, poule, points_depart FROM participants_tournoi WHERE tournoi_id = ? AND poule IS NOT NULL",
        (tournoi_id,),
    )
    joueurs: Dict[str, List[int]] = {}
    points: Dict[int, int] = {}
    for p_id, poule, pts in cursor.fetchall():
        joueurs.setdefault(poule, []).append(p_id)
        points[p_id] = pts or 0
    parties = _parties_poules(cursor, tournoi_id)
    return {l: classer_poule(ids, points, parties.get(l, [])) for l, ids in joueurs.items()}


def _vainqueur(m: dict) -> Optional[int]:
    if m["joueur1_id"] is None:
        return m["joueur2_id"]
    if m["joueur2_id"] is None:
        return m["joueur1_id"]
    return m["joueur1_id"] if m["score1"] > m["score2"] else m["joueur2_id"]


def _perdant(m: dict) -> Optional[int]:
    if m["joueur1_id"] is None or m["joueur2_id"] is None:
        return None
    return m["joueur2_id"] if m["score1"] > m["score2"] else m["joueur1_id"]


def _matchs_tableau(cursor, tournoi_id: int) -> Dict[Tuple[str, int, int], Dict[int, dict]]:
    """Matchs des tableaux par sous-tableau (tableau, place, taille), puis par numéro d'ordre."""
    cursor.execute(
        "SELECT * FROM matchs_tournoi WHERE tournoi_id = ? AND poule IN (?, ?)",
        (tournoi_id, TABLEAU, CONSOLANTE),
    )
    par_tour: Dict[Tuple[str, int, int], Dict[int, dict]] = {}
    for m in rows(cursor):
        par_tour.setdefault((m["poule"], m["place"], m["taille"]), {})[m["ordre"]] = m
    return par_tour


def _creer(cursor, tournoi_id: int, cle: str, place: int, taille: int, ordre: int, j1, j2, n: int, debut: int):
    exempt = j1 is None or j2 is None  # le joueur présent est qualifié d'office (n-0)
    insert(
        cursor,
        "INSERT INTO matchs_tournoi (tournoi_id, poule, joueur1_id, joueur2_id, tour, ordre, place, taille, score1, "
        "score2, termine) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (tournoi_id, cle, j1, j2, libelle(place, taille, debut), ordre, place, taille,
         n if exempt and j1 is not None else 0, n if exempt and j2 is not None else 0, exempt),
    )


def avancer_tableau(cursor, tournoi_id: int):
    """Qualifie automatiquement les vainqueurs pour le tour suivant.

    Le match n°k d'un tour est alimenté par les matchs 2k et 2k+1 du tour précédent. Chaque tour est un sous-tableau
    (place, taille) : ses vainqueurs forment le sous-tableau (place, taille / 2) et, en « tous classés », ses perdants
    celui des places du bas (place + taille / 2, taille / 2), jusqu'aux matchs de 2 qui donnent deux places.
    Un match avec exempt (NULL) est terminé d'office, ce qui peut en créer d'autres en cascade.
    Quand tous les matchs des tableaux sont joués, le tournoi passe au statut « termine » (places et annonce).
    """
    cursor.execute("SELECT * FROM tournois WHERE id = ?", (tournoi_id,))
    t = one(cursor)
    while True:
        par_tour = _matchs_tableau(cursor, tournoi_id)
        if not par_tour:
            return
        debut: Dict[str, int] = {}
        for cle, place, _ in par_tour:
            debut[cle] = min(debut.get(cle, place), place)
        cree = False
        for (cle, place, taille), tour in par_tour.items():
            moitie = taille // 2
            for k in range(taille // 4):
                a, b = tour.get(2 * k), tour.get(2 * k + 1)
                if not (a and b and a["termine"] and b["termine"]):
                    continue
                suivants = [(place, _vainqueur(a), _vainqueur(b))]
                if t["places"]:
                    suivants.append((place + moitie, _perdant(a), _perdant(b)))
                for p, j1, j2 in suivants:
                    if k not in par_tour.get((cle, p, moitie), {}):
                        _creer(cursor, tournoi_id, cle, p, moitie, k, j1, j2, t["manches"], debut[cle])
                        cree = True
        if not cree:
            break
    if all(m["termine"] for tour in par_tour.values() for m in tour.values()):
        cursor.execute("UPDATE tournois SET status = 'termine' WHERE id = ?", (tournoi_id,))
        _terminer(cursor, {**t, "status": "termine"})


def _enfants(m: dict, places: bool) -> List[Tuple[tuple, str, bool]]:
    """Matchs alimentés par m : (clé du match, colonne, vainqueur ?)."""
    if (m["taille"] or 0) < 4:
        return []
    moitie, k = m["taille"] // 2, m["ordre"] // 2
    colonne = "joueur1_id" if m["ordre"] % 2 == 0 else "joueur2_id"
    res = [((m["poule"], m["place"], moitie, k), colonne, True)]
    if places:
        res.append(((m["poule"], m["place"] + moitie, moitie, k), colonne, False))
    return res


def _bloque(index: dict, m: dict, places: bool) -> bool:
    """Vrai si changer le résultat de m modifie un match réellement joué (un match d'exempt suit son joueur)."""
    for cle, _, _ in _enfants(m, places):
        e = index.get(cle)
        if e and e["termine"] and (e["joueur1_id"] is None or e["joueur2_id"] is None):
            if _bloque(index, e, places):
                return True
        elif e and e["termine"]:
            return True
    return False


def _remplacer(cursor, index: dict, m: dict, places: bool):
    """Correction d'un score : le nouveau qualifié (et le nouveau perdant en « tous classés ») remplace l'ancien."""
    for cle, colonne, gagnant in _enfants(m, places):
        e = index.get(cle)
        if e is None:
            continue
        e[colonne] = _vainqueur(m) if gagnant else _perdant(m)
        cursor.execute(f"UPDATE matchs_tournoi SET {colonne} = ? WHERE id = ?", (e[colonne], e["id"]))
        if e["termine"]:
            _remplacer(cursor, index, e, places)


def _placer(premiers: List[Tuple[int, str]], seconds: List[Tuple[int, str]]) -> List[Optional[int]]:
    """Emplacements d'un tableau à partir de (inscrit, poule) : premiers = têtes de série dans l'ordre (A1 = n°1,
    B1 = n°2...), exempts face aux meilleures têtes de série, seconds dans la moitié opposée au premier de leur
    poule et jamais contre lui au premier tour."""
    nb = len(premiers) + len(seconds)
    taille = max(2, 2 ** math.ceil(math.log2(nb)))
    place_de = {seed: slot for slot, seed in enumerate(ordre_tableau(taille))}
    places: List[Optional[int]] = [None] * taille
    prises = [False] * taille
    place_poule = {}
    for rang, (p, poule) in enumerate(premiers, start=1):
        places[place_de[rang]] = p
        prises[place_de[rang]] = True
        place_poule[poule] = place_de[rang]
    for seed in range(nb + 1, taille + 1):
        prises[place_de[seed]] = True
    libres = [s for s in range(taille) if not prises[s]]
    moitie = taille // 2
    for p, poule in seconds:
        place_premier = place_poule.get(poule)
        if place_premier is not None:
            libres.sort(key=lambda s: ((s < moitie) == (place_premier < moitie), s))
        choix = next((s for s in libres if s ^ 1 != place_premier), libres[0])
        places[choix] = p
        libres.remove(choix)
    return places


def _poser_tableau(cursor, t: dict, cle: str, debut: int, premiers, seconds) -> int:
    """Premier tour d'un tableau (places debut à debut + taille - 1) ; renvoie sa taille."""
    places = _placer(premiers, seconds)
    taille = len(places)
    for k in range(taille // 2):
        _creer(cursor, t["id"], cle, debut, taille, k, places[2 * k], places[2 * k + 1], t["manches"], debut)
    return taille


def places_finales(cursor, t: dict) -> Dict[int, int]:
    """Places acquises : matchs de 2 joués (vainqueur, puis perdant) ; sans « tous classés », le perdant d'un tour
    plus grand est classé ex aequo juste après la moitié haute (demi-finalistes 3es, quarts de finalistes 5es...)."""
    cursor.execute(
        "SELECT * FROM matchs_tournoi WHERE tournoi_id = ? AND poule IN (?, ?) AND termine = ?",
        (t["id"], TABLEAU, CONSOLANTE, True),
    )
    res: Dict[int, int] = {}
    for m in rows(cursor):
        g, p = _vainqueur(m), _perdant(m)
        if m["taille"] == 2:
            if g is not None:
                res[g] = m["place"]
            if p is not None:
                res[p] = m["place"] + 1
        elif not t["places"] and p is not None:
            res[p] = m["place"] + m["taille"] // 2
    return res


def _terminer(cursor, t: dict):
    """Places enregistrées sur les inscrits ; annonce « Résultats » publiée, ou mise à jour après une correction."""
    places = places_finales(cursor, t)
    cursor.execute("UPDATE participants_tournoi SET place = NULL WHERE tournoi_id = ?", (t["id"],))
    cursor.executemany("UPDATE participants_tournoi SET place = ? WHERE id = ?", [(v, k) for k, v in places.items()])
    noms = {p["id"]: p["nom"] for p in _inscrits(cursor, t["id"])}
    cursor.execute("SELECT MIN(place) FROM matchs_tournoi WHERE tournoi_id = ? AND poule = ?", (t["id"], CONSOLANTE))
    consolante = cursor.fetchone()[0]

    def lignes(classes):
        return [f"{place}. {', '.join(noms[i] for i in sorted(ids, key=noms.get))}"
                for place, ids in itertools.groupby(sorted(classes, key=places.get), key=places.get)]

    if consolante and not t["places"]:
        haut = [p for p in places if places[p] < consolante]
        contenu = "\n".join(lignes(haut) + ["", "Consolante"] + lignes([p for p in places if p not in haut]))
    else:
        contenu = "\n".join(lignes(list(places)))
    cursor.execute("SELECT nom FROM club WHERE id = ?", (t["club_id"],))
    club = cursor.fetchone()
    cursor.execute("INSERT INTO posts (club_id, auteur, titre, contenu, type, important, cle) VALUES (?, ?, ?, ?, "
                   "'tournoi', 0, ?) ON CONFLICT (cle) DO UPDATE SET titre = excluded.titre, contenu = excluded.contenu",
                   (t["club_id"], (club[0] if club else "") or "Tournoi", f"Résultats · {t['nom']}", contenu,
                    _cle_annonce(t)))


def _cle_annonce(t: dict) -> str:
    return f"tournoi:{t['club_id']}:{t['id']}"


def handicap(t: dict, p1: Optional[int], p2: Optional[int]) -> Optional[dict]:
    """Points d'avance à chaque manche du moins classé : 1 par tranche de « pas » points d'écart, plafonnés.
    En double, écart des moyennes de la paire (points d'une paire = somme des deux)."""
    if not t["handicap_pas"] or p1 is None or p2 is None:
        return None
    ecart = abs(p1 - p2) / (2 if t["double"] else 1)
    n = min(t["handicap_max"] or HANDICAP_MAX, int(ecart // t["handicap_pas"]))
    return {"joueur": 1 if p1 < p2 else 2, "points": n} if n else None


def _tournoi(cursor, tournoi_id: int, club_id: int, verrou: bool = False) -> dict:
    """verrou (PostgreSQL) : les autres écritures sur ce tournoi attendent la fin de la transaction. Deux scores saisis
    au même instant ne manquent pas la création du match suivant ; deux appels ne prennent pas la même table."""
    fin = " FOR UPDATE" if verrou and IS_PG else ""
    cursor.execute(f"SELECT * FROM tournois WHERE id = ? AND club_id = ?{fin}", (tournoi_id, club_id))
    t = one(cursor)
    if not t:
        raise HTTPException(status_code=404, detail="Tournoi introuvable")
    return t


def _clos(t: dict) -> bool:
    """Inscriptions des membres closes : poules lancées, ou date de clôture passée (heure de Paris)."""
    return t["status"] != "inscription" or bool(t["cloture"] and ent.maintenant().strftime("%Y-%m-%dT%H:%M")
                                                >= t["cloture"])


def _avec_noms(cursor, condition: str, params: tuple) -> List[dict]:
    """Inscrits du plus fort au plus faible ; nom affiché « Prénom Nom » ou, en double, « A / B »."""
    cursor.execute(f"""
        SELECT pt.id, pt.tournoi_id, pt.joueur_id, pt.joueur2_id, pt.nom_invite, pt.nom_invite2, pt.points_depart,
               pt.poule, pt.place, j.nom AS nom1, j.prenom AS prenom1, k.nom AS nom2, k.prenom AS prenom2
        FROM participants_tournoi pt
        LEFT JOIN joueurs j ON pt.joueur_id = j.id
        LEFT JOIN joueurs k ON pt.joueur2_id = k.id
        WHERE {condition}
        ORDER BY pt.points_depart DESC, pt.id ASC
    """, params)
    res = []
    for r in rows(cursor):
        a = f"{r['prenom1']} {r['nom1']}" if r["nom1"] else r["nom_invite"]
        b = f"{r['prenom2']} {r['nom2']}" if r["nom2"] else r["nom_invite2"]
        res.append({**r, "nom": f"{a} / {b}" if b else a})
    return res


def _inscrits(cursor, tournoi_id: int) -> List[dict]:
    return _avec_noms(cursor, "pt.tournoi_id = ?", (tournoi_id,))


def _podiums(cursor, club_id: int) -> Dict[int, List[dict]]:
    """Trois premières places (ex aequo compris) des tournois terminés du club."""
    res: Dict[int, List[dict]] = {}
    liste = _avec_noms(cursor, "pt.place <= 3 AND pt.tournoi_id IN (SELECT id FROM tournois WHERE club_id = ? "
                               "AND status = 'termine')", (club_id,))
    for p in sorted(liste, key=lambda p: (p["place"], p["nom"])):
        res.setdefault(p["tournoi_id"], []).append({"place": p["place"], "nom": p["nom"]})
    return res


def _tous_matchs(cursor, tournoi_id: int) -> List[dict]:
    cursor.execute("SELECT * FROM matchs_tournoi WHERE tournoi_id = ? ORDER BY id", (tournoi_id,))
    return rows(cursor)


# ---------------------------------------------------------------------------
# Tables : file des matchs prêts, appel, arbitre proposé
# ---------------------------------------------------------------------------
def _en_jeu(m: dict) -> bool:
    return bool(m["table_num"]) and not m["termine"]


def _occupes(matchs: List[dict]) -> Set[int]:
    """Inscrits sur une table : en jeu ou à l'arbitrage."""
    return {x for m in matchs if _en_jeu(m) for x in (m["joueur1_id"], m["joueur2_id"], m["arbitre_id"]) if x}


def _file(t: dict, matchs: List[dict], exclure: Iterable[int] = ()) -> List[dict]:
    """Matchs à appeler, dans l'ordre : en poule, tour par tour en alternant les poules ; en tableau, tour par tour
    (le tableau principal d'abord), de la place la plus haute à la plus basse."""
    if t["status"] not in ("poules", "tableau"):
        return []
    en_tableau = t["status"] == "tableau"
    racine = {}
    for m in matchs:
        if m["poule"] in TABLEAUX:
            racine[m["poule"]] = max(racine.get(m["poule"], 0), m["taille"] or 0)

    def priorite(m):
        if m["poule"] not in TABLEAUX:
            return (int(m["tour"] or 0), m["poule"], 0, 0, m["id"])
        return (int(math.log2(racine[m["poule"]] // m["taille"])), "", m["poule"] != TABLEAU, m["place"], m["ordre"])

    exclus = set(exclure)
    return sorted((m for m in matchs if (m["poule"] in TABLEAUX) == en_tableau and not m["termine"]
                   and not m["table_num"] and m["joueur1_id"] and m["joueur2_id"] and m["id"] not in exclus),
                  key=priorite)


def _arbitre(t: dict, matchs: List[dict], m: dict, table: int, occupes: Set[int]) -> Optional[int]:
    """Usage du club : perdant (ou vainqueur) du match précédent sur la table ; à défaut, en poule, un joueur libre
    de la même poule qui n'a pas lui-même un match prêt à jouer (il ne le retarde pas)."""
    if t["arbitrage"] not in ("perdant", "vainqueur"):
        return None
    joueurs = {m["joueur1_id"], m["joueur2_id"]}

    def libre(p):
        return p is not None and p not in occupes and p not in joueurs

    avant = [x for x in matchs if x["table_num"] == table and x["termine"] and x["fini_le"]]
    if avant:
        dernier = max(avant, key=lambda x: (x["fini_le"], x["id"]))
        p = _perdant(dernier) if t["arbitrage"] == "perdant" else _vainqueur(dernier)
        if libre(p):
            return p
    if m["poule"] not in TABLEAUX:
        pris = occupes | joueurs
        prets = {x for f in _file(t, matchs) if f["id"] != m["id"] and not {f["joueur1_id"], f["joueur2_id"]} & pris
                 for x in (f["joueur1_id"], f["joueur2_id"])}
        poule = sorted({x for y in matchs if y["poule"] == m["poule"] for x in (y["joueur1_id"], y["joueur2_id"])})
        return next((p for p in poule if libre(p) and p not in prets), None)
    return None


def attribuer(cursor, t: dict, exclure: Iterable[int] = ()) -> List[dict]:
    """Chaque table libre reçoit le premier match de la file dont les deux joueurs sont libres. Renvoie les appels."""
    if t["status"] not in ("poules", "tableau"):
        return []
    matchs = _tous_matchs(cursor, t["id"])
    prises = {m["table_num"] for m in matchs if _en_jeu(m)}
    occupes = _occupes(matchs)
    file = _file(t, matchs, exclure)
    appeles = []
    for n in range(1, t["nb_tables"] + 1):
        if n in prises:
            continue
        m = next((x for x in file if x["joueur1_id"] not in occupes and x["joueur2_id"] not in occupes), None)
        if m is None:
            break
        file.remove(m)
        _appeler(cursor, t, matchs, m, n, occupes)
        appeles.append(m)
    return appeles


def _appeler(cursor, t: dict, matchs: List[dict], m: dict, table: int, occupes: Set[int]):
    arbitre = _arbitre(t, matchs, m, table, occupes)
    m.update(table_num=table, arbitre_id=arbitre, appele_le=push.horodatage())
    occupes |= {m["joueur1_id"], m["joueur2_id"]} | ({arbitre} if arbitre else set())
    cursor.execute("UPDATE matchs_tournoi SET table_num = ?, appele_le = ?, arbitre_id = ? WHERE id = ?",
                   (table, m["appele_le"], arbitre, m["id"]))


def _contexte(m: dict) -> str:
    if m["poule"] not in TABLEAUX:
        return f"poule {m['poule']}"
    return m["tour"] if m["poule"] == TABLEAU else f"consolante · {m['tour']}"


def _court(p: dict) -> str:
    """Nom d'un inscrit dans une notification : « Prénom N. » (en double « A / B »), invités compris."""
    def un(prenom, nom, invite):
        return push.nom_court(prenom, nom) if nom else push.nom_court(*(invite.split(maxsplit=1) + [""])[:2])

    a, b = un(p["prenom1"], p["nom1"], p["nom_invite"] or ""), None
    if p["nom2"] or p["nom_invite2"]:
        b = un(p["prenom2"], p["nom2"], p["nom_invite2"] or "")
    return f"{a} / {b}" if b else a


def _prevenir(taches: BackgroundTasks, cursor, t: dict, appeles: List[dict]):
    """« Table 3 · Léa M. » aux comptes des joueurs appelés (eux-mêmes, leurs parents) et de l'arbitre."""
    if not appeles:
        return
    inscrits = {p["id"]: {**p, "nom": _court(p)} for p in _inscrits(cursor, t["id"])}

    def comptes(pid):
        p = inscrits.get(pid)
        return comptes_de(cursor, [j for j in (p["joueur_id"], p["joueur2_id"]) if j]) if p else []

    lien, tag = f"/tournoi/{t['id']}", f"tournoi-{t['id']}"
    for m in appeles:
        n, j1, j2 = m["table_num"], m["joueur1_id"], m["joueur2_id"]
        for moi, adv in ((j1, j2), (j2, j1)):
            if comptes(moi):
                push.notifier(taches, t["club_id"], "tournois", f"Table {n} · {inscrits[moi]['nom']}",
                              f"Contre {inscrits[adv]['nom']} ({_contexte(m)}).", lien, comptes=comptes(moi), tag=tag)
        if m["arbitre_id"] and comptes(m["arbitre_id"]):
            push.notifier(taches, t["club_id"], "tournois", f"Table {n} · arbitrage",
                          f"{inscrits[j1]['nom']} contre {inscrits[j2]['nom']} ({_contexte(m)}).", lien,
                          comptes=comptes(m["arbitre_id"]), tag=tag)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
def _reglages(champs: dict, t: Optional[dict] = None) -> dict:
    """Valeurs à enregistrer ; t : tournoi existant (modification), dont le statut limite ce qui change encore."""
    for k in NON_NULS & set(champs):
        if champs[k] is None:
            raise HTTPException(status_code=400, detail=f"Valeur obligatoire : {k}.")
    if t:
        statut = t["status"]
        if statut == "termine" and set(champs) - APRES_FIN:
            raise HTTPException(status_code=409, detail="Tournoi terminé : seuls le nom, la date et la description changent.")
        if statut != "inscription" and REGLES_JEU & set(champs):
            raise HTTPException(status_code=409, detail="Poules lancées : format et manches ne changent plus.")
        if statut not in ("inscription", "poules") and REGLES_TABLEAU & set(champs):
            raise HTTPException(status_code=409, detail="Tableau généré : « tous classés » et consolante ne changent plus.")
    for k in ("double", "places", "consolante", "detail"):
        if k in champs:
            champs[k] = int(champs[k])
    for k in ("nom", "description"):
        if champs.get(k) is not None:
            champs[k] = champs[k].strip() or None
    if "nom" in champs and not champs["nom"]:
        raise HTTPException(status_code=400, detail="Valeur obligatoire : nom.")
    if champs.get("handicap_pas") is not None and champs.get("handicap_max") is None and not (t or {}).get("handicap_max"):
        champs["handicap_max"] = HANDICAP_MAX
    return champs


@router.post("/tournois")
def creer_tournoi(t: TournoiModel, u: dict = Depends(exiger("entraineur"))):
    champs = {"nb_tables": t.nb_tables, "manches": 3, "arbitrage": "aucun", **_reglages(t.model_dump(exclude_unset=True))}
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        noms = ["club_id", *champs]
        tournoi_id = insert(cursor, f"INSERT INTO tournois ({', '.join(noms)}) VALUES ({', '.join('?' * len(noms))})",
                            (u["club_id"], *champs.values()))
        conn.commit()
    finally:
        conn.close()
    return {"id": tournoi_id, "message": "Tournoi créé"}


@router.patch("/tournois/{id}")
def modifier_tournoi(id: int, data: ReglagesModel, taches: BackgroundTasks, u: dict = Depends(exiger("entraineur"))):
    """Réglages du tournoi ; le format (simple ou double) seulement sans inscrit. Plus ou moins de tables, autre
    usage d'arbitrage : les tables libres prennent aussitôt les matchs prêts."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        t = _tournoi(cursor, id, u["club_id"], verrou=True)
        champs = _reglages(data.model_dump(exclude_unset=True), t)
        if "double" in champs and champs["double"] != t["double"]:
            cursor.execute("SELECT COUNT(*) FROM participants_tournoi WHERE tournoi_id = ?", (id,))
            if cursor.fetchone()[0]:
                raise HTTPException(status_code=409, detail="Des joueurs sont inscrits : simple ou double ne change plus.")
        if champs:
            cursor.execute(f"UPDATE tournois SET {', '.join(f'{k} = ?' for k in champs)} WHERE id = ?",
                           (*champs.values(), id))
        appeles = attribuer(cursor, {**t, **champs})
        conn.commit()
        _prevenir(taches, cursor, t, appeles)
    finally:
        conn.close()
    return {"status": "Tournoi modifié"}


@router.delete("/tournois/{id}")
def supprimer_tournoi(id: int, u: dict = Depends(exiger("entraineur"))):
    """L'encadrement efface un tournoi (essai, annulation) ; un tournoi terminé (palmarès) : bureau et admin."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        t = _tournoi(cursor, id, u["club_id"])
        if t["status"] == "termine" and not a_le_role(u, "bureau"):
            raise HTTPException(status_code=403, detail="Tournoi terminé : suppression réservée au bureau.")
        for table in ("matchs_tournoi", "participants_tournoi"):
            cursor.execute(f"DELETE FROM {table} WHERE tournoi_id = ?", (id,))
        cursor.execute("DELETE FROM tournois WHERE id = ?", (id,))
        cursor.execute("DELETE FROM posts WHERE cle = ?", (_cle_annonce(t),))
        conn.commit()
    finally:
        conn.close()
    return {"status": "Tournoi supprimé"}


@router.get("/tournois")
def get_tournois(u: dict = Depends(utilisateur_courant)):
    """Tournois du club : nombre d'inscrits, inscriptions ouvertes aux membres, ses joueurs inscrits, podium."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT * FROM tournois WHERE club_id = ? ORDER BY date DESC, id DESC", (u["club_id"],))
        res = rows(cursor)
        mes = joueurs_rattaches(cursor, u["id"])
        cursor.execute("""SELECT pt.tournoi_id, pt.id, pt.joueur_id, pt.joueur2_id, pt.place FROM participants_tournoi pt
            JOIN tournois t ON t.id = pt.tournoi_id WHERE t.club_id = ?""", (u["club_id"],))
        inscrits = rows(cursor)
        podiums = _podiums(cursor, u["club_id"])
    finally:
        conn.close()
    for t in res:
        siens = [p for p in inscrits if p["tournoi_id"] == t["id"]]
        t.update(nb_inscrits=len(siens), ouvert=not _clos(t), podium=podiums.get(t["id"], []),
                 inscrit=any({p["joueur_id"], p["joueur2_id"]} & mes for p in siens))
        for k in ("double", "places", "consolante", "detail"):
            t[k] = bool(t[k])
    return res


@router.get("/tournois/palmares")
def get_palmares(u: dict = Depends(utilisateur_courant)):
    """Tournois terminés et leur podium ; par licencié encore au club : titres, finales, podiums (doubles compris)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT id, nom, jour, date, double FROM tournois WHERE club_id = ? AND status = 'termine' "
                       "ORDER BY date DESC, id DESC", (u["club_id"],))
        tournois = rows(cursor)
        podiums = _podiums(cursor, u["club_id"])
        for t in tournois:
            t.update(double=bool(t["double"]), date=horodatage(t["date"]), podium=podiums.get(t["id"], []))
        cursor.execute("""
            SELECT j.id, j.prenom, j.nom, pt.place FROM participants_tournoi pt
            JOIN tournois t ON t.id = pt.tournoi_id
            JOIN joueurs j ON j.id = pt.joueur_id OR j.id = pt.joueur2_id
            WHERE t.club_id = ? AND t.status = 'termine' AND pt.place <= 3 AND j.actif = 1
        """, (u["club_id"],))
        bilan: Dict[int, dict] = {}
        for r in rows(cursor):
            b = bilan.setdefault(r["id"], {"joueur_id": r["id"], "nom": f"{r['prenom']} {r['nom']}", "titres": 0,
                                           "finales": 0, "podiums": 0})
            b["titres"] += r["place"] == 1
            b["finales"] += r["place"] == 2
            b["podiums"] += 1
    finally:
        conn.close()
    joueurs = sorted(bilan.values(), key=lambda b: (-b["titres"], -b["finales"], -b["podiums"], b["nom"]))
    return {"tournois": tournois, "joueurs": joueurs}


@router.post("/tournois/invite")
def chercher_invite(data: InviteModel, u: dict = Depends(exiger("entraineur"))):
    """Nom, club et points FFTT d'un invité d'après son numéro de licence, pour remplir son inscription (chacun reste
    modifiable). Le numéro est envoyé dans le corps, jamais dans l'adresse (les journaux la gardent) ; rien n'est
    enregistré."""
    try:
        j = smartping.invite(data.licence)
    except smartping.Indisponible as e:
        raise HTTPException(status_code=503, detail=str(e)) from None
    except LookupError:
        raise HTTPException(status_code=404, detail="Licence inconnue de la FFTT : saisis le nom et les points.") from None
    points = None if j["points"] is None else min(POINTS_INVITE, max(0, math.floor(j["points"] + 0.5)))
    return {"nom": f"{j['prenom']} {j['nom']}".strip()[:80], "club": j["club"], "points": points, "source": "FFTT"}


@router.post("/tournois/inscription")
def inscrire_joueur(i: InscriptionModel, u: dict = Depends(utilisateur_courant)):
    """Un membre inscrit lui-même ou ses enfants rattachés (en double, avec un partenaire du club) jusqu'à la
    clôture ; l'encadrement inscrit aussi des invités, jusqu'au lancement des poules."""
    invite1, invite2 = (i.nom_invite or "").strip(), (i.nom_invite2 or "").strip()
    if i.joueur_id is None and not invite1:
        raise HTTPException(status_code=400, detail="Indiquer un membre du club ou le nom d'un invité.")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        orga = a_le_role(u, "entraineur")
        if not orga and (invite1 or invite2 or not ({i.joueur_id, i.partenaire_id} & joueurs_rattaches(cursor, u["id"]))):
            raise HTTPException(status_code=403, detail="Tu ne peux inscrire que toi ou tes enfants rattachés.")
        officiels, _ = smartping.officiels(cursor, u["club_id"])  # avant le verrou : peut appeler la FFTT
        t = _tournoi(cursor, i.tournoi_id, u["club_id"], verrou=True)
        if t["status"] != "inscription" or (not orga and _clos(t)):
            raise HTTPException(status_code=409, detail="Les inscriptions de ce tournoi sont closes.")
        if t["double"] and i.partenaire_id is None and not invite2:
            raise HTTPException(status_code=400, detail="En double, indiquer le partenaire (membre du club ou invité).")
        if not t["double"] and (i.partenaire_id is not None or invite2):
            raise HTTPException(status_code=400, detail="Tournoi en simple : pas de partenaire.")
        if i.joueur_id is not None and i.joueur_id == i.partenaire_id:
            raise HTTPException(status_code=400, detail="Une paire réunit deux joueurs différents.")
        points, joueurs = 0, []
        for jid, invite, pts in ((i.joueur_id, invite1, i.points), (i.partenaire_id, invite2, i.points2))[:1 + t["double"]]:
            if jid is None:
                if not 0 <= pts <= POINTS_INVITE:
                    raise HTTPException(status_code=400, detail=f"Points d'un invité : de 0 à {POINTS_INVITE}.")
                points += pts
                joueurs.append((None, invite))
                continue
            cursor.execute("SELECT licence FROM joueurs WHERE id = ? AND club_id = ?", (jid, u["club_id"]))
            fiche = cursor.fetchone()
            if not fiche:
                raise HTTPException(status_code=404, detail="Licencié introuvable.")
            o = officiels.get(cle_licence(fiche[0])) if fiche[0] else None
            points += math.floor(((o or {}).get("points") or 0) + 0.5)  # points FFTT, jamais ceux envoyés
            cursor.execute("SELECT id FROM participants_tournoi WHERE tournoi_id = ? AND (joueur_id = ? OR joueur2_id = ?)",
                           (i.tournoi_id, jid, jid))
            if cursor.fetchone():
                raise HTTPException(status_code=409, detail="Ce joueur est déjà inscrit.")
            joueurs.append((jid, None))
        (j1, inv1), (j2, inv2) = joueurs[0], (joueurs[1] if len(joueurs) > 1 else (None, None))
        cursor.execute(
            "INSERT INTO participants_tournoi (tournoi_id, joueur_id, nom_invite, joueur2_id, nom_invite2, points_depart) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (i.tournoi_id, j1, inv1 or None, j2, inv2 or None, points),
        )
        conn.commit()
    finally:
        conn.close()
    return {"status": "Inscrit"}


@router.delete("/tournois/{id}/participants/{pid}")
def desinscrire(id: int, pid: int, u: dict = Depends(utilisateur_courant)):
    """Avant le lancement des poules : l'encadrement retire n'importe quel inscrit ; un membre se retire (ou retire
    son enfant, sa paire) jusqu'à la clôture."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        t = _tournoi(cursor, id, u["club_id"], verrou=True)
        cursor.execute("SELECT * FROM participants_tournoi WHERE id = ? AND tournoi_id = ?", (pid, id))
        p = one(cursor)
        if not p:
            raise HTTPException(status_code=404, detail="Inscrit introuvable.")
        if not a_le_role(u, "entraineur"):
            if not ({p["joueur_id"], p["joueur2_id"]} & joueurs_rattaches(cursor, u["id"])):
                raise HTTPException(status_code=403, detail="Tu ne peux retirer que toi ou tes enfants rattachés.")
            if _clos(t) and t["status"] == "inscription":
                raise HTTPException(status_code=409, detail="Inscriptions closes : demande à l'organisateur.")
        if t["status"] != "inscription":
            raise HTTPException(status_code=409, detail="Les poules sont lancées : désinscription impossible.")
        cursor.execute("DELETE FROM participants_tournoi WHERE id = ?", (pid,))
        conn.commit()
    finally:
        conn.close()
    return {"status": "Désinscrit"}


@router.get("/tournois/{id}/participants")
def get_participants(id: int, u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        _tournoi(cursor, id, u["club_id"])
        res = _inscrits(cursor, id)
    finally:
        conn.close()
    return [{"id": p["id"], "joueur_id": p["joueur_id"], "nom": p["nom"], "points": p["points_depart"]} for p in res]


@router.post("/tournois/{id}/generation")
def generer_poules(id: int, taches: BackgroundTasks, u: dict = Depends(exiger("entraineur"))):
    """Répartit les inscrits en poules (serpentin), génère les rencontres (round-robin) et appelle les premiers
    matchs sur les tables."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        t = _tournoi(cursor, id, u["club_id"], verrou=True)
        if t["status"] != "inscription":
            raise HTTPException(status_code=409, detail="Les poules de ce tournoi ont déjà été générées.")
        cursor.execute(
            "SELECT id FROM participants_tournoi WHERE tournoi_id = ? ORDER BY points_depart DESC, id ASC",
            (id,),
        )
        participants = [r[0] for r in cursor.fetchall()]
        if len(participants) < 2:
            raise HTTPException(status_code=400, detail="Il faut au moins 2 inscrits pour lancer le tournoi.")

        nb_poules = nombre_de_poules(len(participants))
        lettres = string.ascii_uppercase[:nb_poules]
        groupes: Dict[str, List[int]] = {l: [] for l in lettres}
        cursor.execute("DELETE FROM matchs_tournoi WHERE tournoi_id = ?", (id,))

        # Serpentin : A -> dernière poule, puis dernière poule -> A, etc.
        for rang, p_id in enumerate(participants):
            chapeau, pos = divmod(rang, nb_poules)
            lettre = lettres[pos if chapeau % 2 == 0 else nb_poules - 1 - pos]
            groupes[lettre].append(p_id)
            cursor.execute("UPDATE participants_tournoi SET poule = ? WHERE id = ?", (lettre, p_id))

        # Round-robin (méthode du cercle) : chaque joueur rencontre tous les autres une fois
        for lettre, ids in groupes.items():
            if len(ids) < 2:
                continue
            cercle = ids + ([None] if len(ids) % 2 else [])  # None = exempt du tour
            n = len(cercle)
            for tour in range(n - 1):
                for i in range(n // 2):
                    p1, p2 = cercle[i], cercle[n - 1 - i]
                    if p1 is not None and p2 is not None:
                        cursor.execute(
                            "INSERT INTO matchs_tournoi (tournoi_id, poule, joueur1_id, joueur2_id, tour, termine) "
                            "VALUES (?, ?, ?, ?, ?, ?)",
                            (id, lettre, p1, p2, str(tour + 1), False),
                        )
                cercle.insert(1, cercle.pop())

        cursor.execute("UPDATE tournois SET status = 'poules' WHERE id = ?", (id,))
        t["status"] = "poules"
        appeles = attribuer(cursor, t)
        conn.commit()
        _prevenir(taches, cursor, t, appeles)
    finally:
        conn.close()
    return {"status": "Poules générées", "nb_poules": nb_poules}


@router.post("/tournois/{id}/cloture-poules")
def cloturer_poules(id: int, taches: BackgroundTasks, u: dict = Depends(exiger("entraineur"))):
    """Clôt la phase de poules : 2 qualifiés par poule pour le tableau final ; consolante (ou, en « tous classés »,
    tableau des places suivantes) pour les autres, 3es de poule en têtes de série."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        t = _tournoi(cursor, id, u["club_id"], verrou=True)
        if t["status"] != "poules":
            raise HTTPException(status_code=409, detail="Le tournoi n'est pas en phase de poules.")
        cursor.execute(
            "SELECT COUNT(*) FROM matchs_tournoi WHERE tournoi_id = ? AND poule NOT IN (?, ?) AND termine = ?",
            (id, TABLEAU, CONSOLANTE, False),
        )
        restants = cursor.fetchone()[0]
        if restants:
            raise HTTPException(status_code=400, detail=f"{restants} match(s) de poule reste(nt) à jouer.")

        classements = _classements_poules(cursor, id)
        lettres = sorted(classements)
        premiers = [(classements[l][0], l) for l in lettres if classements[l]]
        seconds = [(classements[l][1], l) for l in lettres if len(classements[l]) >= 2]
        nb_qualifies = len(premiers) + len(seconds)
        if nb_qualifies < 2:
            raise HTTPException(status_code=400, detail="Pas assez de qualifiés pour former un tableau.")

        # Taille du tableau : puissance de 2 immédiatement supérieure ; places restantes = exempts
        cursor.execute("DELETE FROM matchs_tournoi WHERE tournoi_id = ? AND poule IN (?, ?)", (id, TABLEAU, CONSOLANTE))
        taille = _poser_tableau(cursor, t, TABLEAU, 1, premiers, seconds)
        troisiemes = [(classements[l][2], l) for l in lettres if len(classements[l]) >= 3]
        if troisiemes and (t["places"] or t["consolante"]):
            autres = [(p, l) for l in lettres for p in classements[l][3:]]
            _poser_tableau(cursor, t, CONSOLANTE, nb_qualifies + 1, troisiemes, autres)
        cursor.execute("UPDATE tournois SET status = 'tableau' WHERE id = ?", (id,))
        t["status"] = "tableau"
        avancer_tableau(cursor, id)
        appeles = attribuer(cursor, _tournoi(cursor, id, u["club_id"]))
        conn.commit()
        _prevenir(taches, cursor, t, appeles)
    finally:
        conn.close()
    return {"status": "Tableau généré", "qualifies": nb_qualifies, "taille": taille, "exempts": taille - nb_qualifies}


def _match_json(m: dict, t: dict, inscrits: Dict[int, dict], mes: Set[int]) -> dict:
    p1, p2 = inscrits.get(m["joueur1_id"]), inscrits.get(m["joueur2_id"])
    return {
        "id": m["id"], "poule": m["poule"], "tour": m["tour"], "ordre": m["ordre"], "place": m["place"],
        "taille": m["taille"], "j1": p1["nom"] if p1 else BYE, "j2": p2["nom"] if p2 else BYE,
        "j1_id": m["joueur1_id"], "j2_id": m["joueur2_id"], "s1": m["score1"], "s2": m["score2"],
        "termine": bool(m["termine"]), "forfait": m["forfait"] or 0,
        "manches": [list(x) for x in lire_manches(m["manches"])] or None,
        "table": m["table_num"] if _en_jeu(m) else None, "appele_le": m["appele_le"] if _en_jeu(m) else None,
        "arbitre": inscrits[m["arbitre_id"]]["nom"] if _en_jeu(m) and m["arbitre_id"] in inscrits else None,
        "handicap": handicap(t, p1["points_depart"], p2["points_depart"]) if p1 and p2 else None,
        "moi": bool({m["joueur1_id"], m["joueur2_id"]} & mes),
    }


@router.get("/tournois/{id}")
def get_tournoi(id: int, u: dict = Depends(utilisateur_courant)):
    """Tout le tournoi en un appel : réglages, inscrits, poules classées, tableaux, tables, file d'appel, classement.
    « moi » : les inscrits (et leurs matchs) qui sont le compte ou ses enfants rattachés."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        t = _tournoi(cursor, id, u["club_id"])
        mes_joueurs = joueurs_rattaches(cursor, u["id"])
        liste = _inscrits(cursor, id)
        matchs = _tous_matchs(cursor, id)
        classements = _classements_poules(cursor, id)
        parties = _parties_poules(cursor, id)
        places = places_finales(cursor, t) if t["status"] in ("tableau", "termine") else {}
    finally:
        conn.close()
    inscrits = {p["id"]: p for p in liste}
    mes = {p["id"] for p in liste if {p["joueur_id"], p["joueur2_id"]} & mes_joueurs}
    js = [_match_json(m, t, inscrits, mes) for m in matchs]
    par_id = {m["id"]: m for m in js}

    poules = []
    for lettre in sorted(classements):
        stats = {p: {"joues": 0, "victoires": 0, "pp": 0, "mg": 0, "mp": 0} for p in classements[lettre]}
        for j1, j2, s1, s2, forfait, *_ in parties.get(lettre, []):
            for moi, mg, mp in ((j1, s1, s2), (j2, s2, s1)):
                st = stats[moi]
                st["joues"] += 1
                st["victoires"] += mg > mp
                st["pp"] += 2 if mg > mp else (0 if forfait else 1)
                st["mg"] += mg
                st["mp"] += mp
        poules.append({
            "lettre": lettre,
            "joueurs": [{"id": p, "nom": inscrits[p]["nom"], "points": inscrits[p]["points_depart"], "rang": rang,
                         "moi": p in mes, **stats[p]} for rang, p in enumerate(classements[lettre], start=1)],
            "matchs": [j for j in js if j["poule"] == lettre],
        })
    tableaux = []
    for cle in TABLEAUX:
        des = [j for j in js if j["poule"] == cle]
        if des:
            debut, taille = min(j["place"] for j in des), max(j["taille"] for j in des)
            entrants = {x for j in des if j["taille"] == taille for x in (j["j1_id"], j["j2_id"]) if x}
            tableaux.append({"cle": cle, "debut": debut, "fin": debut + len(entrants) - 1, "taille": taille,
                             "matchs": sorted(des, key=lambda j: (j["place"], -j["taille"], j["ordre"]))})
    file = _file(t, matchs)
    occupes = _occupes(matchs)
    prets = [m for m in file if m["joueur1_id"] not in occupes and m["joueur2_id"] not in occupes]
    n_tables = max([t["nb_tables"], *(m["table_num"] for m in matchs if _en_jeu(m))])
    en_table = {m["table_num"]: par_id[m["id"]] for m in matchs if _en_jeu(m)}
    ordre_places = sorted(places, key=lambda p: (places[p], inscrits[p]["nom"]))
    return {
        "tournoi": {**t, **{k: bool(t[k]) for k in ("double", "places", "consolante", "detail")},
                    "ouvert": not _clos(t), "nb_inscrits": len(liste)},
        "inscrits": [{"id": p["id"], "joueur_id": p["joueur_id"], "joueur2_id": p["joueur2_id"], "nom": p["nom"],
                      "points": p["points_depart"], "poule": p["poule"], "place": places.get(p["id"]),
                      "moi": p["id"] in mes} for p in liste],
        "poules": poules,
        "tableaux": tableaux,
        "tables": [{"num": n, "match": en_table.get(n)} for n in range(1, n_tables + 1)],
        "file": [par_id[m["id"]] for m in prets],
        "attente": len(file) - len(prets),
        "classement": [{"place": places[p], "id": p, "nom": inscrits[p]["nom"], "moi": p in mes} for p in ordre_places],
    }


@router.get("/tournois/{id}/poules")
def get_poules_display(id: int, u: dict = Depends(utilisateur_courant)):
    """Poules (joueurs classés + matchs) et tableaux, regroupés par clé (« A », « B »..., « Tableau », « Consolante »)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        _tournoi(cursor, id, u["club_id"])
        inscrits = {p["id"]: p for p in _inscrits(cursor, id)}
        classements = _classements_poules(cursor, id)
        cursor.execute("SELECT * FROM matchs_tournoi WHERE tournoi_id = ? ORDER BY ordre, id", (id,))
        matchs = rows(cursor)
    finally:
        conn.close()

    def nom(pid):
        return inscrits[pid]["nom"] if pid in inscrits else BYE

    resultat: Dict[str, dict] = {}
    for lettre in sorted(classements):
        resultat[lettre] = {"joueurs": [{"id": p, "nom": nom(p), "points": inscrits[p]["points_depart"], "rang": rang}
                                        for rang, p in enumerate(classements[lettre], start=1)], "matchs": []}
    for m in matchs:
        resultat.setdefault(m["poule"], {"joueurs": [], "matchs": []})["matchs"].append({
            "id": m["id"], "j1": nom(m["joueur1_id"]), "j2": nom(m["joueur2_id"]), "s1": m["score1"], "s2": m["score2"],
            "termine": bool(m["termine"]), "tour": m["tour"],
        })
    return resultat


@router.post("/tournois/match")
def update_match_score(data: ScoreModel, taches: BackgroundTasks, u: dict = Depends(exiger("entraineur"))):
    """Score d'un match de poule ou de tableau : en manches (n manches gagnantes), avec le détail des manches
    (11-8, 9-11…) quand le tournoi le demande, ou par forfait. La table est libérée, les qualifiés passent au tour
    suivant et les tables libres appellent les matchs prêts."""
    if not data.forfait and not data.manches and data.score1 == data.score2:
        raise HTTPException(status_code=400, detail="Un match ne peut pas se terminer sur une égalité.")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT * FROM matchs_tournoi WHERE id = ?", (data.match_id,))
        m = one(cursor)
        if not m:
            raise HTTPException(status_code=404, detail="Match introuvable")
        t = _tournoi(cursor, m["tournoi_id"], u["club_id"], verrou=True)
        cursor.execute("SELECT * FROM matchs_tournoi WHERE id = ?", (data.match_id,))
        m = one(cursor)
        if m["joueur1_id"] is None or m["joueur2_id"] is None:
            raise HTTPException(status_code=400, detail="Un match avec exempt ne se saisit pas.")
        en_tableau = m["poule"] in TABLEAUX
        if (en_tableau and t["status"] not in ("tableau", "termine")) or (not en_tableau and t["status"] != "poules"):
            raise HTTPException(status_code=409, detail="Ce match ne peut plus être modifié.")
        n, manches = t["manches"], None
        if data.forfait:
            s1, s2 = (0, n) if data.forfait == 1 else (n, 0)
        elif data.manches:
            if any(len(x) != 2 or not all(0 <= v <= 99 for v in x) for x in data.manches):
                raise HTTPException(status_code=400, detail="Une manche s'écrit avec deux scores (ex. 11-8).")
            s1, s2 = verifier_manches([tuple(x) for x in data.manches], n)
            manches = " ".join(f"{a}-{b}" for a, b in data.manches)
        elif t["detail"]:
            raise HTTPException(status_code=400, detail="Ce tournoi demande le détail des manches (ex. 11-8).")
        else:
            s1, s2 = data.score1, data.score2
            if max(s1, s2) != n:
                raise HTTPException(status_code=400, detail=f"Score impossible : la partie se joue en {n} manches gagnantes.")

        index = {}
        if en_tableau and m["termine"]:
            index = {(x["poule"], x["place"], x["taille"], x["ordre"]): x
                     for x in _tous_matchs(cursor, m["tournoi_id"]) if x["poule"] in TABLEAUX}
            nouveau = {**m, "score1": s1, "score2": s2}
            if _vainqueur(nouveau) != _vainqueur(m) and _bloque(index, m, bool(t["places"])):
                raise HTTPException(status_code=409, detail="Le match suivant a déjà été joué : correction impossible.")

        cursor.execute(
            "UPDATE matchs_tournoi SET score1 = ?, score2 = ?, forfait = ?, manches = ?, termine = ?, fini_le = ? "
            "WHERE id = ?",
            (s1, s2, data.forfait, manches, True, m["fini_le"] or push.horodatage(), data.match_id),
        )
        if en_tableau:
            if index:  # correction d'un score : le qualifié est remplacé dans les matchs suivants
                _remplacer(cursor, index, {**m, "score1": s1, "score2": s2}, bool(t["places"]))
            avancer_tableau(cursor, m["tournoi_id"])
        appeles = attribuer(cursor, _tournoi(cursor, m["tournoi_id"], u["club_id"]))
        conn.commit()
        _prevenir(taches, cursor, t, appeles)
    finally:
        conn.close()
    return {"status": "Score enregistré"}


@router.post("/tournois/matchs/{mid}/table")
def placer_match(mid: int, data: TableModel, taches: BackgroundTasks, u: dict = Depends(exiger("entraineur"))):
    """Appel manuel d'un match sur une table libre (un joueur à l'arbitrage ailleurs en est déchargé), ou remise en
    attente (table vide) : la table libérée prend le match suivant de la file."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT * FROM matchs_tournoi WHERE id = ?", (mid,))
        m = one(cursor)
        if not m:
            raise HTTPException(status_code=404, detail="Match introuvable")
        t = _tournoi(cursor, m["tournoi_id"], u["club_id"], verrou=True)
        cursor.execute("SELECT * FROM matchs_tournoi WHERE id = ?", (mid,))
        m = one(cursor)
        if t["status"] not in ("poules", "tableau") or (m["poule"] in TABLEAUX) != (t["status"] == "tableau"):
            raise HTTPException(status_code=409, detail="Ce match ne se joue pas en ce moment.")
        if m["termine"] or m["joueur1_id"] is None or m["joueur2_id"] is None:
            raise HTTPException(status_code=409, detail="Ce match est déjà joué.")
        matchs = [x for x in _tous_matchs(cursor, t["id"]) if x["id"] != mid]
        if data.table is None:
            cursor.execute("UPDATE matchs_tournoi SET table_num = NULL, appele_le = NULL, arbitre_id = NULL WHERE id = ?",
                           (mid,))
            appeles = attribuer(cursor, t, exclure={mid})
        else:
            if data.table > t["nb_tables"]:
                raise HTTPException(status_code=400, detail=f"Le tournoi compte {t['nb_tables']} tables.")
            if any(_en_jeu(x) and x["table_num"] == data.table for x in matchs):
                raise HTTPException(status_code=409, detail=f"La table {data.table} est occupée.")
            joueurs = {m["joueur1_id"], m["joueur2_id"]}
            if any(_en_jeu(x) and joueurs & {x["joueur1_id"], x["joueur2_id"]} for x in matchs):
                raise HTTPException(status_code=409, detail="Un des joueurs est en train de jouer sur une autre table.")
            for x in matchs:
                if _en_jeu(x) and x["arbitre_id"] in joueurs:
                    x["arbitre_id"] = None
                    cursor.execute("UPDATE matchs_tournoi SET arbitre_id = NULL WHERE id = ?", (x["id"],))
            _appeler(cursor, t, matchs, m, data.table, _occupes(matchs))
            appeles = [m] + attribuer(cursor, t)
        conn.commit()
        _prevenir(taches, cursor, t, appeles)
    finally:
        conn.close()
    return {"status": "Table mise à jour"}
