"""Championnat par équipes (lot 5) : règles de qualification, points-rencontre, annonce des résultats d'une journée,
lecture d'un calendrier, rappels de la tâche quotidienne.

Règles validées par Gabriel (JA1) le 12/11/2026, d'après les règlements FFTT édition 2025 (RS : règlements sportifs,
RG : règlements généraux). Ce ne sont que des avertissements au capitaine, jamais un blocage ; leurs valeurs viennent
de la table regles (défauts : REGLES).
- R1 brûlage (RS II.112.1) : sur la feuille de n rencontres de la phase (n = 2), un joueur ne joue plus dans une
  équipe de numéro supérieur à la n-ième plus petite où il a joué (J1 en équipe 1 et J2 en équipe 3 : brûlé en 3) ;
- R2 une seule rencontre par journée (RS II.112.1), quelle que soit la date ; le même jour : avertissement aussi ;
- R3 2e journée (RS II.112.1) : au plus 1 joueur (équipe de 4 ou moins) ou 2 ayant joué la 1re journée dans une
  équipe de numéro inférieur ;
- R4 deux équipes du club dans la même poule : un joueur qui a joué pour l'une ne joue pas pour l'autre ;
- R5 forfaits (RS II.112.2) : forfait de l'équipe en J1, alors en J2 personne qui a joué la J1 ailleurs ; forfait à
  une autre journée, alors ses joueurs de la journée précédente ne descendent pas ; exempt ou victoire par forfait :
  la feuille saisie compte, sans feuille au bout de 8 jours ce sont les joueurs de la journée précédente ;
- R6 étrangers (RG II.609) ; R7 mutés (RG II.610 : sans limite depuis 2025 ; RG II.608.1 : mutation exceptionnelle,
  pas dans une poule où joue le club quitté) ; R8 licence (Loisir à requalifier, sans licence) ; R9 équipe
  incomplète ; R10 points minimum ou maximum d'une division (CD71 : 550 au plus en D4) ; R11 disponibilité ;
  R12 féminines (RS II.112.3 : brûlage séparé ; une même journée dans les deux championnats seulement par
  dérogation, à des dates différentes).
La qualification s'apprécie à la date initiale de la rencontre (RS II.110) : seules comptent les journées de numéro
inférieur, jouées ou à venir avec une composition publiée ; une rencontre reportée ne compte qu'une fois jouée.
"""
import re
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from typing import Dict, Iterable, List, NamedTuple, Optional, Sequence, Tuple

import entrainements as ent
import push
from database import get_db_connection, rows
from fftt import cle, phase_de
from import_licencies import LIGNES_ENTETE, FichierInvalide, _texte, grille_fichier

CHAMPIONNATS = ("masculin", "feminin")
LIBELLE_CHAMPIONNAT = {"masculin": "masculin", "feminin": "féminin"}
DISPOS = ("dispo", "incertain", "indispo")
RANG_DISPO = {"dispo": 0, "incertain": 1, None: 2, "indispo": 3}
ISSUES = ("exempt", "forfait_pour", "forfait_contre", "penalite")
POINTS = {"victoire": 3, "nul": 2, "defaite": 1, "penalite": 0, "forfait_contre": 0, "forfait_pour": 3}
LIBELLE_ISSUE = {"victoire": "victoire", "nul": "nul", "defaite": "défaite", "forfait_pour": "victoire par forfait",
                 "forfait_contre": "forfait", "penalite": "défaite par pénalité"}
SANS_FEUILLE = timedelta(days=8)
GARDE_RAPPELS = timedelta(days=400)


class Regle(NamedTuple):
    code: str
    libelle: str
    defaut: Optional[int]
    nombre: bool  # sinon interrupteur : 1 actif, 0 coupé
    article: str
    par_division: bool = False


REGLES = (
    Regle("brulage", "Brûlé après ce nombre de rencontres", 2, True, "RS II.112.1"),
    Regle("une_par_journee", "Une seule rencontre par journée", 1, False, "RS II.112.1"),
    Regle("j2_max_4", "2e journée : venus d'une équipe de numéro inférieur (4 joueurs ou moins)", 1, True, "RS II.112.1"),
    Regle("j2_max_6", "2e journée : venus d'une équipe de numéro inférieur (plus de 4 joueurs)", 2, True, "RS II.112.1"),
    Regle("meme_poule", "Deux équipes du club dans la même poule", 1, False, "RS II.112.1"),
    Regle("forfaits", "Forfaits et exempts", 1, False, "RS II.112.2"),
    Regle("etrangers_max_4", "Étrangers par rencontre (4 joueurs ou moins)", 1, True, "RG II.609"),
    Regle("etrangers_max_6", "Étrangers par rencontre (plus de 4 joueurs)", 2, True, "RG II.609"),
    Regle("mutes_max", "Mutés par rencontre (vide : sans limite)", None, True, "RG II.610"),
    Regle("mutation_exceptionnelle", "Mutation exceptionnelle : club quitté dans la poule", 1, False, "RG II.608.1"),
    Regle("licence", "Licence compétition", 1, False, "RS II.110"),
    Regle("incomplete", "Équipe incomplète", 1, False, "RS II.603"),
    Regle("dispo", "Disponibilité des convoqués", 1, False, ""),
    Regle("feminines_derogation", "Joueuse alignée dans les deux championnats la même journée (dates différentes)",
          0, False, "RS II.112.3"),
    Regle("points_min", "Points minimum", None, True, "RS II.112.4", True),
    Regle("points_max", "Points maximum", None, True, "RS II.112.4", True),
)
PAR_CODE = {r.code: r for r in REGLES}


class Regles:
    """Valeurs du club : ligne de la division (règles par division), puis toutes divisions, puis défaut FFTT."""

    def __init__(self, lignes: Iterable[Tuple[str, str, Optional[int]]]):
        self._v = {(code, cle(division or "")): valeur for code, division, valeur in lignes}

    def __call__(self, code: str, division: Optional[str] = "") -> Optional[int]:
        r = PAR_CODE[code]
        for d in ((cle(division or ""), "") if r.par_division else ("",)):
            if (code, d) in self._v:
                return self._v[(code, d)]
        return r.defaut

    def actif(self, code: str) -> bool:
        return bool(self(code))


def regles(cursor, club_id: int) -> Regles:
    cursor.execute("SELECT code, division, valeur FROM regles WHERE club_id = ?", (club_id,))
    return Regles((r[0], r[1], r[2]) for r in cursor.fetchall())


def phase_courante(jour: Optional[date] = None) -> Tuple[str, int]:
    """(« 2026-2027 », 1) : phase 1 de juillet à décembre, phase 2 de janvier à juin (fftt.py)."""
    jour = jour or ent.aujourdhui()
    return ent.saison(jour), phase_de(jour).numero


# ---------------------------------------------------------------------------
# Une phase du club : équipes, rencontres, compositions
# ---------------------------------------------------------------------------
class Contexte:
    """Équipes (tous championnats), rencontres, compositions et effectifs d'une phase du club."""

    def __init__(self, cursor, club_id: int, saison: str, phase: int):
        self.saison, self.phase = saison, phase
        cursor.execute("SELECT * FROM equipes WHERE club_id = ? AND saison = ? AND phase = ? ORDER BY championnat DESC, "
                       "numero", (club_id, saison, phase))
        self.equipes: Dict[int, dict] = {e["id"]: e for e in rows(cursor)}
        self.rencontres: Dict[int, dict] = {}
        self.compos: Dict[int, List[dict]] = defaultdict(list)
        self.membres: Dict[int, Dict[int, int]] = defaultdict(dict)
        if self.equipes:
            ids = tuple(self.equipes)
            marques = ", ".join("?" * len(ids))
            cursor.execute(f"SELECT * FROM rencontres WHERE equipe_id IN ({marques}) ORDER BY journee, date, id", ids)
            self.rencontres = {r["id"]: r for r in rows(cursor)}
            cursor.execute(f"SELECT c.* FROM compositions c JOIN rencontres r ON r.id = c.rencontre_id "
                           f"WHERE r.equipe_id IN ({marques}) ORDER BY c.rencontre_id, c.position", ids)
            for c in rows(cursor):
                self.compos[c["rencontre_id"]].append(c)
            cursor.execute(f"SELECT equipe_id, joueur_id, titulaire FROM equipe_joueurs WHERE equipe_id IN ({marques})", ids)
            for e_id, j_id, titulaire in cursor.fetchall():
                self.membres[e_id][j_id] = titulaire
        self.par_journee = {(r["equipe_id"], r["journee"]): r for r in self.rencontres.values()}

    def alignes(self, rencontre_id: int) -> List[int]:
        return [c["joueur_id"] for c in self.compos.get(rencontre_id, []) if c["statut"] != "decline"]

    def equipe_de(self, joueur_id: int, championnat: str) -> Optional[dict]:
        """Équipe du joueur dans ce championnat (celle où il est titulaire d'abord)."""
        siennes = [e for e in self.equipes.values() if e["championnat"] == championnat and joueur_id in self.membres[e["id"]]]
        siennes.sort(key=lambda e: (-self.membres[e["id"]][joueur_id], e["numero"]))
        return siennes[0] if siennes else None

    def journees(self) -> Dict[int, str]:
        """{journée : date de sa première rencontre} (hors exempts)."""
        res: Dict[int, str] = {}
        for r in self.rencontres.values():
            if r["issue"] != "exempt" and (r["journee"] not in res or r["date"] < res[r["journee"]]):
                res[r["journee"]] = r["date"]
        return dict(sorted(res.items()))


class Participation(NamedTuple):
    joueur_id: int
    rencontre_id: int
    equipe_id: int
    numero: int
    championnat: str
    journee: int


def _compte(r: dict) -> bool:
    return r["statut"] != "reportee" and r["issue"] != "forfait_contre"


def participations(ctx: Contexte, jour: date) -> List[Participation]:
    """Joueurs sur la feuille de chaque rencontre de la phase : jouée, ou à venir avec une composition publiée."""
    limite = (jour - SANS_FEUILLE).isoformat()
    res = []
    for r in ctx.rencontres.values():
        if not _compte(r):
            continue
        joueurs = ctx.alignes(r["id"])
        if joueurs:
            if not (r["statut"] == "jouee" or r["compo_publiee_le"] or r["issue"] == "exempt"):
                continue
        elif r["issue"] in ("exempt", "forfait_pour") and r["date"] <= limite:
            prec = ctx.par_journee.get((r["equipe_id"], r["journee"] - 1))
            if prec and _compte(prec) and (prec["statut"] == "jouee" or prec["compo_publiee_le"]):
                joueurs = ctx.alignes(prec["id"])
        e = ctx.equipes[r["equipe_id"]]
        res.extend(Participation(j, r["id"], e["id"], e["numero"], e["championnat"], r["journee"]) for j in joueurs)
    return res


def brule_en(numeros: Sequence[int], n: Optional[int]) -> Optional[int]:
    """Équipe où le joueur est brûlé : la n-ième plus petite où il a joué ; None s'il ne l'est pas."""
    if not n or len(numeros) < n:
        return None
    return sorted(numeros)[n - 1]


def anterieures(ctx: Contexte, r: dict, jour: date) -> Dict[int, List[Participation]]:
    """Participations de chaque joueur, dans le championnat de la rencontre, aux journées de numéro inférieur."""
    e = ctx.equipes[r["equipe_id"]]
    res: Dict[int, List[Participation]] = defaultdict(list)
    for p in participations(ctx, jour):
        if p.championnat == e["championnat"] and p.journee < r["journee"] and p.rencontre_id != r["id"]:
            res[p.joueur_id].append(p)
    return res


def deja_alignes(ctx: Contexte, r: dict) -> Dict[int, List[dict]]:
    """Autres rencontres (même journée ou même jour) où chaque joueur figure dans la composition."""
    res: Dict[int, List[dict]] = defaultdict(list)
    for x in ctx.rencontres.values():
        if x["id"] == r["id"] or x["issue"] == "forfait_contre" or not (x["journee"] == r["journee"] or x["date"] == r["date"]):
            continue
        for j in ctx.alignes(x["id"]):
            res[j].append(x)
    return res


def _pts(v: float) -> str:
    return str(round(v))


def controler(ctx: Contexte, r: dict, alignes: Sequence[int], joueurs: Dict[int, dict], vals: Regles,
              dispos: Dict[Tuple[int, int], dict], jour: date) -> List[dict]:
    """Avertissements pour la composition `alignes` de la rencontre r : d'abord les alertes, puis les informations."""
    e = ctx.equipes[r["equipe_id"]]
    n, k, champ, nb = e["numero"], r["journee"], e["championnat"], e["nb_joueurs"]
    alertes: List[dict] = []
    infos: List[dict] = []

    def nom(j: int) -> str:
        return push.nom_court(joueurs[j]["prenom"], joueurs[j]["nom"]) if j in joueurs else "?"

    def noter(liste: List[dict], code: str, message: str, j: Optional[int] = None):
        liste.append({"code": code, "niveau": "alerte" if liste is alertes else "info", "joueur_id": j, "message": message})

    avant = anterieures(ctx, r, jour)
    ailleurs = deja_alignes(ctx, r)
    n_brulage = vals("brulage")
    poule, division = cle(e["poule"] or ""), cle(e["division"] or "")
    soeurs = {x["id"] for x in ctx.equipes.values() if x["id"] != e["id"] and x["championnat"] == champ and poule
              and cle(x["poule"] or "") == poule and cle(x["division"] or "") == division}
    pmin, pmax = vals("points_min", e["division"]), vals("points_max", e["division"])
    for j in alignes:
        jj = joueurs.get(j)
        if jj is None:
            continue
        ps = sorted(avant.get(j, []), key=lambda p: (p.journee, p.numero))
        numeros = [p.numero for p in ps]
        b = brule_en(numeros, n_brulage)
        if b is not None and n > b:
            detail = ", ".join(f"J{p.journee} en {p.numero}" for p in ps)
            noter(alertes, "brulage", f"{nom(j)} est brûlé en équipe {b} ({detail}) : il ne peut plus jouer en équipe {n}.", j)
        else:
            apres, sienne = brule_en(numeros + [n], n_brulage), ctx.equipe_de(j, champ)
            if apres is not None and sienne and sienne["numero"] > apres and (b is None or sienne["numero"] <= b):
                noter(infos, "brulage", f"Après cette rencontre, {nom(j)} sera brûlé en équipe {apres} : il ne pourra "
                                        f"plus jouer en équipe {sienne['numero']}.", j)
        for x in ailleurs.get(j, []):
            ex = ctx.equipes[x["equipe_id"]]
            brouillon = "" if x["compo_publiee_le"] or x["statut"] == "jouee" else " (brouillon)"
            if x["journee"] == k and ex["championnat"] == champ:
                if vals.actif("une_par_journee"):
                    noter(alertes, "journee", f"{nom(j)} est déjà aligné en {ex['nom']} pour la J{k}{brouillon}.", j)
            elif x["journee"] == k:
                if not (vals.actif("feminines_derogation") and x["date"] != r["date"]):
                    noter(alertes, "feminines", f"{nom(j)} est aussi alignée la J{k} du championnat "
                                                f"{LIBELLE_CHAMPIONNAT[ex['championnat']]} ({ex['nom']}{brouillon}).", j)
            elif vals.actif("une_par_journee"):
                noter(alertes, "meme_jour", f"{nom(j)} joue déjà ce jour-là en {ex['nom']}{brouillon}.", j)
        if vals.actif("meme_poule"):
            autre = next((p for p in ps if p.equipe_id in soeurs), None)
            if autre:
                noter(alertes, "meme_poule", f"{nom(j)} a joué en {ctx.equipes[autre.equipe_id]['nom']}, dans la même "
                                             f"poule : il ne peut pas jouer en {e['nom']}.", j)
        if vals.actif("forfaits") and k >= 2:
            f1 = ctx.par_journee.get((e["id"], 1))
            if k == 2 and f1 and f1["issue"] == "forfait_contre" and any(p.journee == 1 for p in ps):
                noter(alertes, "forfait", f"{e['nom']} a déclaré forfait en J1 : {nom(j)}, qui a joué la J1 dans une "
                                          f"autre équipe, ne peut pas jouer la J2 avec elle.", j)
            for p in ps:
                fx = ctx.par_journee.get((p.equipe_id, k))
                if p.journee == k - 1 and p.numero < n and fx and fx["issue"] == "forfait_contre":
                    noter(alertes, "forfait", f"{ctx.equipes[p.equipe_id]['nom']} déclare forfait en J{k} : {nom(j)}, "
                                              f"aligné avec elle en J{k - 1}, ne peut pas jouer en équipe {n}.", j)
        if (vals.actif("mutation_exceptionnelle") and jj.get("mutation_exceptionnelle")
                and jj.get("mute_saison") == ctx.saison and cle(jj.get("club_quitte") or "")):
            ancien = cle(jj["club_quitte"])
            if any(ancien in cle(x["adversaire"]) for x in ctx.rencontres.values() if x["equipe_id"] == e["id"]):
                noter(alertes, "mutation", f"{nom(j)} (mutation exceptionnelle) : son ancien club, {jj['club_quitte']}, "
                                           f"est dans la poule de {e['nom']}.", j)
        if vals.actif("licence"):
            if not jj["actif"] or jj["type_licence"] == "non_licencie":
                noter(alertes, "licence", f"{nom(j)} n'a pas de licence pour la saison.", j)
            elif jj["type_licence"] == "loisir":
                noter(alertes, "licence", f"{nom(j)} a une licence Loisir : à requalifier en Compétition avant la "
                                          f"rencontre.", j)
        if jj["points"] is not None:
            if pmax is not None and jj["points"] > pmax:
                noter(alertes, "points", f"{nom(j)} a {_pts(jj['points'])} points : {pmax} au plus en {e['division']}.", j)
            if pmin is not None and jj["points"] < pmin:
                noter(alertes, "points", f"{nom(j)} a {_pts(jj['points'])} points : {pmin} au moins en {e['division']}.", j)
        if vals.actif("dispo"):
            d = dispos.get((j, k))
            if d is None:
                noter(infos, "dispo", f"{nom(j)} n'a pas donné sa dispo pour la J{k}.", j)
            elif d["statut"] == "indispo":
                noter(alertes, "dispo", f"{nom(j)} s'est dit indisponible pour la J{k}.", j)
            elif d["statut"] == "incertain":
                noter(infos, "dispo", f"{nom(j)} est incertain pour la J{k}.", j)

    if k == 2:
        venus = [j for j in alignes if any(p.journee == 1 and p.numero < n for p in avant.get(j, []))]
        maxi = vals("j2_max_4" if nb <= 4 else "j2_max_6")
        if maxi is not None and len(venus) > maxi:
            noter(alertes, "j2", f"J2 : {len(venus)} joueurs ont joué la J1 dans une équipe de numéro inférieur "
                                 f"({', '.join(nom(j) for j in venus)}) ; {maxi} au plus.")
    etrangers = [j for j in alignes if joueurs.get(j, {}).get("etranger")]
    maxi = vals("etrangers_max_4" if nb <= 4 else "etrangers_max_6")
    if maxi is not None and len(etrangers) > maxi:
        noter(alertes, "etrangers", f"{len(etrangers)} joueurs comptent comme étrangers "
                                    f"({', '.join(nom(j) for j in etrangers)}) : {maxi} au plus.")
    mutes = [j for j in alignes if joueurs.get(j, {}).get("mute_saison") == ctx.saison]
    maxi = vals("mutes_max")
    if maxi is not None and len(mutes) > maxi:
        noter(alertes, "mutes", f"{len(mutes)} joueurs mutés ({', '.join(nom(j) for j in mutes)}) : {maxi} au plus.")
    if vals.actif("incomplete") and len(alignes) < nb:
        noter(alertes, "incomplete", f"Équipe incomplète : {len(alignes)} joueur{'s' if len(alignes) > 1 else ''} "
                                     f"sur {nb}.")
    return alertes + infos


def derniers(ctx: Contexte, e: dict, journee: int) -> List[int]:
    """Joueurs de la dernière rencontre de l'équipe avant cette journée (feuille officielle si elle est connue)."""
    for r in sorted((x for x in ctx.rencontres.values() if x["equipe_id"] == e["id"] and x["journee"] < journee
                     and _compte(x) and (x["statut"] == "jouee" or x["compo_publiee_le"])),
                    key=lambda x: x["journee"], reverse=True):
        if ctx.alignes(r["id"]):
            return ctx.alignes(r["id"])
    return []


def suggerer(ctx: Contexte, r: dict, joueurs: Dict[int, dict], vals: Regles, dispos: Dict[Tuple[int, int], dict],
             jour: date) -> List[int]:
    """Composition proposée pour r. Les équipes de la journée (même championnat) sont servies par numéro croissant ;
    une composition déjà faite (de cette journée, ou du même jour dans l'autre championnat) est gardée. Pour chaque
    équipe : ses joueurs de la dernière rencontre, puis ses titulaires, ses remplaçants, les joueurs des équipes de
    numéro supérieur (les meilleurs d'abord), les joueurs sans équipe, enfin ceux des équipes de numéro inférieur ;
    jamais un joueur indisponible, brûlé pour l'équipe, déjà retenu, sans licence compétition, hors des points de la
    division, ni plus de venus d'une équipe inférieure qu'en autorise la 2e journée. Les avertissements restent ceux de
    controler()."""
    e0 = ctx.equipes[r["equipe_id"]]
    k, champ = r["journee"], e0["championnat"]
    pris = set()
    for x in ctx.rencontres.values():
        if x["id"] != r["id"] and x["issue"] != "forfait_contre" and (x["journee"] == k or x["date"] == r["date"]):
            pris.update(ctx.alignes(x["id"]))
    journee = sorted((x for x in ctx.rencontres.values() if x["journee"] == k and x["issue"] not in ("exempt", "forfait_contre")
                      and ctx.equipes[x["equipe_id"]]["championnat"] == champ
                      and (x["id"] == r["id"] or not ctx.alignes(x["id"]))),
                     key=lambda x: ctx.equipes[x["equipe_id"]]["numero"])
    for x in journee:
        e = ctx.equipes[x["equipe_id"]]
        n = e["numero"]
        avant = anterieures(ctx, x, jour)
        habituels = set(derniers(ctx, e, k))
        membres = ctx.membres[e["id"]]
        pmin, pmax = vals("points_min", e["division"]), vals("points_max", e["division"])
        maxi_j2 = vals("j2_max_4" if e["nb_joueurs"] <= 4 else "j2_max_6") if k == 2 else None

        def groupe(j: int) -> int:
            if j in habituels:
                return 0
            if j in membres:
                return 1 if membres[j] else 2
            sienne = ctx.equipe_de(j, champ)
            return 3 if sienne and sienne["numero"] > n else 4 if sienne is None else 5

        def possible(j: int) -> bool:
            jj = joueurs[j]
            if j in pris or not jj["actif"] or jj["type_licence"] in ("loisir", "non_licencie"):
                return False
            if (dispos.get((j, k)) or {}).get("statut") == "indispo":
                return False
            b = brule_en([p.numero for p in avant.get(j, [])], vals("brulage"))
            if b is not None and n > b:
                return False
            pts = jj["points"]
            return pts is None or not ((pmax is not None and pts > pmax) or (pmin is not None and pts < pmin))

        candidats = sorted((j for j in joueurs if possible(j)),
                           key=lambda j: (groupe(j), RANG_DISPO[(dispos.get((j, k)) or {}).get("statut")],
                                          -(joueurs[j]["points"] or 0), joueurs[j]["nom"].lower(), j))
        choisis: List[int] = []
        venus = 0
        for j in candidats:
            if len(choisis) == e["nb_joueurs"]:
                break
            if maxi_j2 is not None and any(p.journee == 1 and p.numero < n for p in avant.get(j, [])):
                if venus >= maxi_j2:
                    continue
                venus += 1
            choisis.append(j)
        choisis.sort(key=lambda j: (-(joueurs[j]["points"] or 0), j))
        pris.update(choisis)
        if x["id"] == r["id"]:
            return choisis
    return []


# ---------------------------------------------------------------------------
# Résultats
# ---------------------------------------------------------------------------
def issue_de(r: dict) -> Optional[str]:
    """victoire, nul, defaite, forfait_pour, forfait_contre, penalite ; None : pas de résultat (ou exempt)."""
    if r["statut"] != "jouee" or r["issue"] == "exempt":
        return None
    if r["issue"]:
        return r["issue"]
    if r["score_pour"] is None or r["score_contre"] is None:
        return None
    return "victoire" if r["score_pour"] > r["score_contre"] else "nul" if r["score_pour"] == r["score_contre"] else "defaite"


def bilan(rencontres: Iterable[dict]) -> dict:
    """Points-rencontre (RS I.201 : victoire 3, nul 2, défaite 1, pénalité ou forfait 0)."""
    res = {"joues": 0, "points": 0, "victoires": 0, "nuls": 0, "defaites": 0}
    for r in rencontres:
        i = issue_de(r)
        if i is None:
            continue
        res["joues"] += 1
        res["points"] += POINTS[i]
        res["victoires" if i in ("victoire", "forfait_pour") else "nuls" if i == "nul" else "defaites"] += 1
    return res


def ligne_resultat(r: dict) -> str:
    """« Ouroux 1 (R3) – Mâcon 2 : 8-6, victoire »."""
    i = issue_de(r)
    score = f"{r['score_pour']}-{r['score_contre']}, " if r["score_pour"] is not None and r["score_contre"] is not None else ""
    division = f" ({r['division']})" if r.get("division") else ""
    return f"{r['equipe']}{division} – {r['adversaire']} : {score}{LIBELLE_ISSUE.get(i, '')}"


def annoncer_resultats(cursor, club_id: int, saison: str, phase: int, journee: int) -> Optional[int]:
    """Annonce « Résultats du week-end » dès que toutes les rencontres de la journée (hors reportées et exempts) ont
    leur résultat, mise à jour si un résultat change ensuite ; sans notification. Renvoie son id (None : en attente)."""
    cursor.execute("""SELECT r.*, e.nom AS equipe, e.division FROM rencontres r JOIN equipes e ON e.id = r.equipe_id
        WHERE e.club_id = ? AND e.saison = ? AND e.phase = ? AND r.journee = ? ORDER BY e.championnat DESC, e.numero""",
                   (club_id, saison, phase, journee))
    liste = [r for r in rows(cursor) if r["statut"] != "reportee" and r["issue"] != "exempt"]
    if not liste or any(issue_de(r) is None for r in liste):
        return None
    contenu = "\n".join(ligne_resultat(r) for r in liste)
    comptes_rendus = [f"{r['equipe']} : {r['compte_rendu']}" for r in liste if r["compte_rendu"]]
    if comptes_rendus:
        contenu += "\n\n" + "\n\n".join(comptes_rendus)
    cursor.execute("SELECT nom FROM club WHERE id = ?", (club_id,))
    club = cursor.fetchone()
    cle_post = f"resultats:{club_id}:{saison}:{phase}:{journee}"
    cursor.execute("INSERT INTO posts (club_id, auteur, titre, contenu, type, important, cle) VALUES (?, ?, ?, ?, "
                   "'resultats', 0, ?) ON CONFLICT (cle) DO UPDATE SET titre = excluded.titre, contenu = excluded.contenu",
                   (club_id, (club[0] if club else "") or "Championnat", f"Résultats du week-end · J{journee}", contenu,
                    cle_post))
    cursor.execute("SELECT id FROM posts WHERE cle = ?", (cle_post,))
    return cursor.fetchone()[0]


# ---------------------------------------------------------------------------
# Comptes à prévenir et rappels de la tâche quotidienne
# ---------------------------------------------------------------------------
def comptes_de(cursor, joueur_ids: Iterable[int]) -> List[int]:
    """Comptes rattachés (validés) à ces joueurs : eux-mêmes et leurs parents."""
    ids = sorted(set(joueur_ids))
    if not ids:
        return []
    cursor.execute(f"SELECT DISTINCT utilisateur_id FROM utilisateur_joueurs WHERE statut = 'valide' "
                   f"AND joueur_id IN ({', '.join('?' * len(ids))})", tuple(ids))
    return sorted(r[0] for r in cursor.fetchall())


def _marquer(cursor, cle_rappel: str) -> bool:
    """Vrai la première fois seulement : un rappel ne part qu'une fois, même si la tâche est relancée."""
    cursor.execute("INSERT INTO rappels (cle, envoye_le) VALUES (?, ?) ON CONFLICT (cle) DO NOTHING",
                   (cle_rappel, push.horodatage()))
    return cursor.rowcount == 1


def rappels() -> dict:
    """Tâche quotidienne : dispos à donner à J-7 (puis J-3) aux joueurs des équipes qui n'ont pas répondu pour la
    journée ; la veille, rappel aux convoqués et au capitaine."""
    envoyes = {"rappels_dispos": 0, "rappels_veille": 0}
    jour = ent.aujourdhui()
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM rappels WHERE envoye_le < ?", (push.horodatage(push.maintenant() - GARDE_RAPPELS),))
        cursor.execute("""SELECT r.*, e.club_id AS club, e.saison, e.phase, e.nom AS equipe, e.capitaine_id
            FROM rencontres r JOIN equipes e ON e.id = r.equipe_id
            WHERE r.statut = 'prevue' AND r.date > ? AND r.date <= ? ORDER BY r.date, r.id""",
                       (jour.isoformat(), (jour + timedelta(days=7)).isoformat()))
        prochaines = rows(cursor)
        conn.commit()
        journees: Dict[Tuple[int, str, int, int], str] = {}
        for r in prochaines:
            k = (r["club"], r["saison"], r["phase"], r["journee"])
            if r["issue"] != "exempt" and (k not in journees or r["date"] < journees[k]):
                journees[k] = r["date"]
        for (club, saison, phase, journee), premiere in sorted(journees.items()):
            etape = 7 if (date.fromisoformat(premiere) - jour).days >= 4 else 3
            if not _marquer(cursor, f"dispos{etape}:{club}:{saison}:{phase}:{journee}"):
                continue
            cursor.execute("""SELECT DISTINCT ej.joueur_id FROM equipe_joueurs ej JOIN equipes e ON e.id = ej.equipe_id
                JOIN joueurs j ON j.id = ej.joueur_id
                WHERE e.club_id = ? AND e.saison = ? AND e.phase = ? AND j.actif = 1 AND NOT EXISTS (
                    SELECT 1 FROM disponibilites d WHERE d.joueur_id = ej.joueur_id AND d.saison = ? AND d.phase = ?
                    AND d.journee = ?)""", (club, saison, phase, saison, phase, journee))
            comptes = comptes_de(cursor, [x[0] for x in cursor.fetchall()])
            conn.commit()
            if comptes:
                push.diffuser(club, "championnat", "Disponibilités",
                              f"Donne tes dispos pour la J{journee} ({push.quand(date.fromisoformat(premiere))}).",
                              "/dispos", comptes, (), f"dispos-{journee}")
                envoyes["rappels_dispos"] += 1
        demain = (jour + timedelta(days=1)).isoformat()
        for r in prochaines:
            if r["date"] != demain or not r["compo_publiee_le"] or r["issue"] in ISSUES:
                continue
            if not _marquer(cursor, f"veille:{r['id']}"):
                continue
            cursor.execute("SELECT joueur_id FROM compositions WHERE rencontre_id = ? AND statut <> 'decline'", (r["id"],))
            comptes = set(comptes_de(cursor, [x[0] for x in cursor.fetchall()]))
            if r["capitaine_id"]:
                comptes.add(r["capitaine_id"])
            cursor.execute("SELECT COUNT(*) FROM covoiturages WHERE rencontre_id = ?", (r["id"],))
            covoit = cursor.fetchone()[0]
            conn.commit()
            if comptes:
                q = push.quand(date.fromisoformat(r["date"]), r["heure"], r["lieu"])
                push.diffuser(r["club"], "championnat", f"Demain · {r['equipe']}",
                              f"Contre {r['adversaire']}, {q}." + (" Covoiturage dans l'app." if covoit else ""),
                              f"/rencontre/{r['id']}", sorted(comptes), (), f"rencontre-{r['id']}")
                envoyes["rappels_veille"] += 1
        conn.commit()
    finally:
        conn.close()
    return envoyes


# ---------------------------------------------------------------------------
# Calendrier importé (CSV ou Excel) : une ligne par rencontre
# ---------------------------------------------------------------------------
COLONNES = {
    "equipe": ("equipe", "eq", "numeroequipe", "nequipe", "noequipe", "team"),
    "journee": ("journee", "j", "tour", "njournee", "nojournee"),
    "date": ("date", "jour"),
    "heure": ("heure", "horaire", "h"),
    "domicile": ("domicile", "domext", "de", "dome", "lieu", "recoit", "recevant", "receveur"),
    "adversaire": ("adversaire", "adversaires", "adv", "contre", "equipeadverse", "opposant"),
    "salle": ("salle", "gymnase"),
    "adresse": ("adresse",),
    "championnat": ("championnat", "chpt", "chp"),
}
OBLIGATOIRES = ("equipe", "journee", "date", "domicile", "adversaire")
_COLONNE = {s: champ for champ, synonymes in COLONNES.items() for s in synonymes}
DOMICILE = {"d", "dom", "domicile", "o", "oui", "1", "x", "r", "recoit", "recevant", "home"}
EXTERIEUR = {"e", "ext", "exterieur", "n", "non", "0", "v", "visiteur", "deplacement", "away"}
FEMININ = {"f", "feminin", "dames", "dame", "d", "femmes"}
MASCULIN = {"m", "masculin", "messieurs", "h", "hommes", "mixte"}


class LigneCalendrier(NamedTuple):
    ligne: int
    equipe: int
    championnat: Optional[str]
    journee: int
    date: str
    heure: Optional[str]
    domicile: bool
    adversaire: str
    lieu: Optional[str]
    adresse: Optional[str]


def _score_entete(cellules: list) -> int:
    return len({_COLONNE.get(cle(c)) for c in cellules if c is not None} - {None})


def _date(v) -> Optional[str]:
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    t = " ".join(str(v or "").split())
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", t) or re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})", t)
    if not m:
        return None
    a, b, c = (int(x) for x in m.groups())
    try:
        return (date(a, b, c) if a > 31 else date(c + 2000 if c < 100 else c, b, a)).isoformat()
    except ValueError:
        return None


def _heure(v) -> Tuple[bool, Optional[str]]:
    """(lisible, « HH:MM » ou None si vide)."""
    if isinstance(v, (datetime, time)):
        return True, f"{v.hour:02}:{v.minute:02}"
    t = " ".join(str(v or "").split()).lower()
    if not t:
        return True, None
    m = re.fullmatch(r"(\d{1,2})\s*[h:.]\s*(\d{2})?", t)
    if not m or int(m.group(1)) > 23 or int(m.group(2) or 0) > 59:
        return False, None
    return True, f"{int(m.group(1)):02}:{int(m.group(2) or 0):02}"


def lire_calendrier(grille: List[Tuple[int, list]]) -> Tuple[List[LigneCalendrier], List[dict]]:
    """Lignes du calendrier et erreurs ({ligne, motif}) ; FichierInvalide si l'en-tête manque."""
    n_entete, entete = max(((n, c) for n, c in grille if n <= LIGNES_ENTETE), key=lambda t: _score_entete(t[1]),
                           default=(0, []))
    colonnes: Dict[str, int] = {}
    for i, c in enumerate(entete):
        champ = _COLONNE.get(cle(c)) if c is not None else None
        if champ and champ not in colonnes:
            colonnes[champ] = i
    manquantes = [c for c in OBLIGATOIRES if c not in colonnes]
    if manquantes:
        raise FichierInvalide("Colonnes introuvables : " + ", ".join(manquantes) + ". Il faut au moins équipe, "
                              "journée, date, domicile (D ou E) et adversaire.")
    lignes, erreurs = [], []
    for n, cellules in grille:
        if n <= n_entete:
            continue

        def val(champ: str):
            i = colonnes.get(champ)
            return cellules[i] if i is not None and i < len(cellules) else None

        def texte(champ: str, longueur: int) -> Optional[str]:
            return _texte(val(champ))[:longueur] or None

        nombres = re.findall(r"\d{1,6}", _texte(val("equipe")))
        journee = re.findall(r"\d{1,6}", _texte(val("journee")))
        jour, (heure_ok, heure) = _date(val("date")), _heure(val("heure"))
        lieu, champ = cle(_texte(val("domicile"))), cle(_texte(val("championnat")))
        adversaire = texte("adversaire", 80)
        motif = ("équipe illisible" if not nombres else "journée illisible" if not journee or not 1 <= int(journee[0]) <= 30
                 else "date illisible" if not jour else "heure illisible" if not heure_ok
                 else "domicile ou extérieur ?" if lieu not in DOMICILE | EXTERIEUR
                 else "adversaire manquant" if not adversaire
                 else "championnat illisible" if champ and champ not in FEMININ | MASCULIN else None)
        if motif:
            erreurs.append({"ligne": n, "motif": motif})
            continue
        lignes.append(LigneCalendrier(n, int(nombres[-1]), None if not champ else "feminin" if champ in FEMININ
                                      else "masculin", int(journee[0]), jour, heure, lieu in DOMICILE, adversaire,
                                      texte("salle", 120), texte("adresse", 200)))
    return lignes, erreurs


def lire_fichier(contenu: bytes) -> Tuple[List[LigneCalendrier], List[dict]]:
    """Fichier .xlsx ou CSV du calendrier ; FichierInvalide s'il est refusé en entier."""
    return lire_calendrier(grille_fichier(contenu, _score_entete))
