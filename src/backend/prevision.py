"""Prévision des équipes (lot 15) : une composition pour chaque rencontre à venir de la phase, toutes équipes ensemble.

Une journée est un problème d'affectation : une place par joueur, un joueur par place, au coût total le plus bas
(algorithme hongrois). Le coût d'un joueur dans une équipe compte :
- sa place habituelle : son équipe d'abord ; monter ou descendre coûte à chaque équipe d'écart. Pour un absent de la première,
  mieux vaut décaler un joueur de chaque équipe que d'y envoyer un joueur de la dernière ;
- son niveau : les points comptent plus dans la première équipe que dans la dernière (surtout en mode « niveau ») ;
- sa disponibilité : « dispo », sans réponse, « incertain » puis « en réserve » (après un joueur de trop dans une autre équipe,
  avant une place vide) ; jamais un indisponible. Sans réponse, les plus réguliers de l'équipe d'abord (mode « equilibre ») ;
  un joueur sans équipe qui n'a rien répondu ne sert que faute de mieux ;
- le brûlage à venir : une rencontre qui l'écarterait de son équipe coûte d'autant plus qu'il reste de journées ;
- son temps de jeu : dans une équipe trop nombreuse, celui qui a le moins joué passe devant (mode « equilibre »).
Une place vide coûte plus que n'importe quel joueur, et davantage dans la première équipe : s'il manque du monde, la
dernière équipe est incomplète. Les journées sont prises dans l'ordre, chacune compte pour le brûlage des suivantes.

Sont interdits : ce que refuse championnat.refus (licence, brûlage, même poule, points de la division, mutation), un créneau
où le joueur n'est pas libre, deux rencontres la même journée ou le même jour, la limite de la 2e journée et celles des
étrangers et des mutés. Rien n'est enregistré : les avertissements restent ceux de championnat.controler().
"""
import copy
from collections import Counter, defaultdict
from datetime import date
from typing import Dict, Iterable, List, NamedTuple, Optional, Sequence, Set, Tuple

import championnat as champ
import equipes_fftt as ef

MODES = ("equilibre", "niveau")
INTERDIT = 1e6
VIDE = 4000.0  # place sans joueur dans la dernière équipe ; VIDE_RANG de plus par équipe au-dessus
VIDE_RANG = 400.0
DISPO = {"dispo": 0.0, None: 14.0, "incertain": 75.0, "reserve": 120.0}
INCONNU = 1000.0  # sans équipe, et sans réponse pour la journée


class Poids(NamedTuple):
    """Coûts d'un mode. Un point du joueur vaut `points` dans la dernière équipe, et `par_rang` de plus à chaque équipe
    au-dessus."""
    monter: float  # par équipe d'écart
    descendre: float
    saut: float  # en plus, par équipe d'écart après la première
    libre: float  # joueur sans équipe qui a répondu
    remplacant: float
    points: float
    par_rang: float
    dispo: float  # multiplie DISPO
    habitude: float  # sans réponse : joueur qui n'a jamais joué, à côté du plus régulier de son équipe
    temps: float  # par rencontre jouée de plus que ses coéquipiers
    premiere: float  # première rencontre au-dessus de son équipe : il n'est pas encore brûlé
    brule: float  # rencontre qui l'écarte de son équipe, pour toute une phase restante


POIDS = {
    "equilibre": Poids(monter=100, descendre=130, saut=25, libre=70, remplacant=90, points=0.08, par_rang=0.02, dispo=1,
                       habitude=70, temps=26, premiere=8, brule=170),
    "niveau": Poids(monter=5, descendre=8, saut=2, libre=6, remplacant=2, points=0.3, par_rang=0.25, dispo=3, habitude=0,
                    temps=0, premiere=2, brule=25),
}


class Prevue(NamedTuple):
    rencontre_id: int
    joueurs: List[int]
    gardee: Optional[str]  # « publiee » ou « brouillon » : composition du capitaine, laissée telle quelle
    remplacants: List[int] = []  # à appeler si quelqu'un se désiste, dans l'ordre : libres pour la journée


class Prevision(NamedTuple):
    ctx: champ.Contexte  # la phase, avec les compositions proposées comme si elles étaient publiées
    prevues: List[Prevue]
    base: Dict[str, Dict[int, int]]  # championnat -> joueur -> numéro de son équipe habituelle


def affecter(couts: Sequence[Sequence[float]]) -> List[int]:
    """Colonne de chaque ligne, au coût total le plus bas (algorithme hongrois ; pas plus de lignes que de colonnes)."""
    n, m = len(couts), len(couts[0]) if couts else 0
    u, v, p, avant = [0.0] * (n + 1), [0.0] * (m + 1), [0] * (m + 1), [0] * (m + 1)
    for i in range(1, n + 1):
        p[0], j0 = i, 0
        mini, vu = [float("inf")] * (m + 1), [False] * (m + 1)
        while True:
            vu[j0] = True
            i0, delta, j1 = p[j0], float("inf"), 0
            ligne = couts[i0 - 1]
            for j in range(1, m + 1):
                if vu[j]:
                    continue
                reduit = ligne[j - 1] - u[i0] - v[j]
                if reduit < mini[j]:
                    mini[j], avant[j] = reduit, j0
                if mini[j] < delta:
                    delta, j1 = mini[j], j
            for j in range(m + 1):
                if vu[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    mini[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while j0:
            j1 = avant[j0]
            p[j0], j0 = p[j1], j1
    res = [0] * n
    for j in range(1, m + 1):
        if p[j]:
            res[p[j] - 1] = j - 1
    return res


def a_prevoir(r: dict, jour: date) -> bool:
    return r["statut"] == "prevue" and r["date"] >= jour.isoformat() and r["issue"] is None


def _jouables(joueurs: Dict[int, dict], sexe: Optional[str] = None) -> List[int]:
    return [j for j, x in joueurs.items() if x["actif"] and x["type_licence"] not in ("loisir", "non_licencie")
            and (sexe is None or x.get("sexe") == sexe)]


def equipes_habituelles(ctx: champ.Contexte, championnat: str, ps: Iterable[champ.Participation],
                        avant: Iterable[champ.Participation] = ()) -> Dict[int, int]:
    """Numéro de l'équipe de chaque joueur : son effectif ; à défaut celle où il a le plus joué dans la phase (la dernière à
    égalité), sinon dans la phase précédente. Absent : aucune équipe connue."""
    numeros = {e["id"]: e["numero"] for e in ctx.equipes.values() if e["championnat"] == championnat}
    res: Dict[int, int] = {}
    for liste in (ps, avant):
        joues: Dict[int, List[champ.Participation]] = defaultdict(list)
        for p in liste:
            if p.championnat == championnat and p.numero in numeros.values():
                joues[p.joueur_id].append(p)
        for j, siennes in joues.items():
            if j not in res:
                fois = Counter(p.numero for p in siennes)
                res[j] = max(siennes, key=lambda p: (fois[p.numero], p.journee)).numero
    for j in {j for e_id in numeros for j in ctx.membres[e_id]}:
        res[j] = ctx.equipe_de(j, championnat)["numero"]
    return res


def regularite(ctx: champ.Contexte, championnat: str, base: Dict[int, int],
               ps: Iterable[champ.Participation]) -> Dict[int, float]:
    """De 0 à 1 : rencontres jouées par chacun, comparées à celles du plus présent de son équipe habituelle ; 1 pour un
    titulaire choisi par le bureau."""
    joues = Counter(p.joueur_id for p in ps if p.championnat == championnat and p.origine in ("feuille", "forfait"))
    maxi: Dict[int, int] = defaultdict(int)
    for j, n in base.items():
        maxi[n] = max(maxi[n], joues[j])
    res = {j: joues[j] / maxi[n] if maxi[n] else 1.0 for j, n in base.items()}
    for e in ctx.equipes.values():
        if e["championnat"] == championnat:
            res.update({j: 1.0 for j, titulaire in ctx.membres[e["id"]].items() if titulaire})
    return res


def concernes(ctx: champ.Contexte, jour: date, avant: Iterable[champ.Participation] = ()) -> Set[int]:
    """Joueurs dont on attend les disponibilités : ceux des effectifs, et ceux qui ont joué dans la phase (ou dans la
    précédente, avant)."""
    ps = champ.participations(ctx, jour)
    return {j for c in {e["championnat"] for e in ctx.equipes.values()} for j in equipes_habituelles(ctx, c, ps, avant)}


def effectifs(ctx: champ.Contexte, jour: date, avant: Iterable[champ.Participation]) -> Dict[int, Set[int]]:
    """Joueurs de chaque équipe : son effectif ou, tant que le bureau ne l'a pas choisi, ceux dont c'est l'équipe habituelle."""
    res = {e_id: set(ctx.membres[e_id]) for e_id in ctx.equipes}
    ps = champ.participations(ctx, jour)
    for c in {e["championnat"] for e_id, e in ctx.equipes.items() if not res[e_id]}:
        base = equipes_habituelles(ctx, c, ps, avant)
        for e_id, e in ctx.equipes.items():
            if e["championnat"] == c and not ctx.membres[e_id]:
                res[e_id] = {j for j, n in base.items() if n == e["numero"]}
    return res


def equipes_de(ctx: champ.Contexte, jour: date, avant: Iterable[champ.Participation], ids: Set[int]) -> Dict[int, Set[int]]:
    """{équipe : ceux des joueurs ids qui en font partie}, d'après son effectif ou, à défaut, leur équipe habituelle."""
    res = {e_id: ids & set(ctx.membres[e_id]) for e_id in ctx.equipes}
    ps = champ.participations(ctx, jour)
    for c in {e["championnat"] for e in ctx.equipes.values()}:
        base = equipes_habituelles(ctx, c, ps, avant)
        for e_id, e in ctx.equipes.items():
            if e["championnat"] == c:
                res[e_id] |= {j for j in ids if base.get(j) == e["numero"]}
    return {e_id: js for e_id, js in res.items() if js}


def sans_reponse(cursor, club_id: int, saison: str, phase: int, journee: int, jour: date, budget: float) -> Set[int]:
    """Joueurs licenciés dont on attend encore la disponibilité pour une journée. budget : secondes pour lire les feuilles
    qui manquent (jamais pendant une écriture non validée : le cache s'écrit à part)."""
    ctx, _ = ef.contexte(cursor, club_id, saison, phase, budget)
    ids = concernes(ctx, jour, ef.phase_precedente(cursor, club_id, saison, phase, budget))
    cursor.execute("SELECT id FROM joueurs WHERE club_id = ? AND actif = 1 AND COALESCE(type_licence, '') NOT IN "
                   "('loisir', 'non_licencie') AND NOT EXISTS (SELECT 1 FROM disponibilites d WHERE d.joueur_id = joueurs.id "
                   "AND d.saison = ? AND d.phase = ? AND d.journee = ?)", (club_id, saison, phase, journee))
    return ids & {r[0] for r in cursor.fetchall()}


def _niveaux(numeros: Sequence[int], base: Dict[int, int], joueurs: Dict[int, dict]) -> Dict[int, float]:
    """Points moyens des joueurs de chaque équipe, pour situer un joueur sans équipe."""
    pts: Dict[int, List[float]] = defaultdict(list)
    for j, n in base.items():
        if joueurs.get(j, {}).get("points"):
            pts[n].append(joueurs[j]["points"])
    return {n: sum(v) / len(v) for n, v in pts.items() if n in numeros}


class _Journee:
    """Affectation d'une journée d'un championnat."""

    def __init__(self, sim: champ.Contexte, championnat: str, rencontres: List[dict], candidats: Sequence[int],
                 joueurs: Dict[int, dict], vals: champ.Regles, dispos: Dict[Tuple[int, int], dict], jour: date,
                 base: Dict[int, int], mode: str, restantes: Dict[int, int], reguliers: Dict[int, float]):
        self.sim, self.rencontres, self.joueurs, self.vals = sim, rencontres, joueurs, vals
        self.dispos, self.base, self.poids, self.restantes = dispos, base, POIDS[mode], restantes
        self.reguliers = reguliers
        self.k = rencontres[0]["journee"]
        self.parts: Dict[int, List[champ.Participation]] = defaultdict(list)
        self.temps: Counter = Counter()
        for p in champ.participations(sim, jour):
            if p.championnat == championnat:
                self.temps[p.joueur_id] += p.origine == "feuille"
                if p.journee < self.k:
                    self.parts[p.joueur_id].append(p)
        self.candidats = list(candidats)
        self.couts: Dict[Tuple[int, int], float] = {}
        self.numeros = sorted(e["numero"] for e in sim.equipes.values() if e["championnat"] == championnat)
        self.niveaux = _niveaux(self.numeros, base, joueurs)
        self.moyenne = {n: self._moyenne(n) for n in self.numeros}

    def _moyenne(self, n: int) -> float:
        siens = [self.temps[j] for j, b in self.base.items() if b == n]
        return sum(siens) / len(siens) if siens else 0.0

    def _proche(self, points: float) -> Optional[int]:
        """Équipe de niveau le plus proche, pour un joueur sans équipe."""
        return min(self.niveaux, key=lambda n: abs(self.niveaux[n] - points)) if self.niveaux else None

    def _ecart(self, a: int, b: int) -> int:
        """Équipes à monter (positif) ou à descendre (négatif) pour passer de la a à la b."""
        rang = {n: i for i, n in enumerate(self.numeros)}
        return rang.get(a, len(self.numeros)) - rang[b]

    def _equipe(self, j: int) -> Optional[int]:
        """Son équipe habituelle ; celle où il est brûlé s'il ne peut plus jouer dans la sienne."""
        b, brule = self.base.get(j), champ.brule_en([p.numero for p in self.parts[j]], self.vals("brulage"))
        return b if b is None or brule is None else min(b, brule)

    def cout(self, j: int, r: dict, e: dict) -> float:
        jj, n, w = self.joueurs[j], e["numero"], self.poids
        d = self.dispos.get((j, self.k))
        if not champ.libre(d, r) or champ.refus(self.sim, e, jj, self.parts[j], self.vals) or self._forfait(j, e):
            return INTERDIT
        points, b, statut = jj["points"] or 500, self._equipe(j), (d or {}).get("statut")
        au_dessus = len(self.numeros) - 1 - self.numeros.index(n)
        c = w.dispo * DISPO[statut] - points * (w.points + w.par_rang * au_dessus)
        depuis = b if b is not None else self._proche(points)
        ecart = self._ecart(depuis, n) if depuis is not None else 0
        c += (w.monter if ecart > 0 else w.descendre) * abs(ecart) + w.saut * max(0, abs(ecart) - 1)
        if b is None:
            return c + (w.libre if statut else INCONNU)
        if statut is None:
            c += w.habitude * (1 - self.reguliers.get(j, 0.0))
        if b == n and self.sim.membres[e["id"]].get(j) == 0:
            c += w.remplacant
        return c + w.temps * (self.temps[j] - self.moyenne.get(b, 0.0)) + self._brulage(j, n, b)

    def _brulage(self, j: int, n: int, b: int) -> float:
        """Ce que coûte à son équipe b une rencontre de plus dans l'équipe n, de numéro inférieur."""
        restantes = self.restantes.get(b, 0)
        if n >= b or not restantes:
            return 0.0
        apres = champ.brule_en([p.numero for p in self.parts[j]] + [n], self.vals("brulage"))
        if apres is None:
            return self.poids.premiere
        return 0.0 if apres >= b else self.poids.brule * restantes / (restantes + 2)

    def _forfait(self, j: int, e: dict) -> bool:
        """R5 : l'équipe a déclaré forfait en J1, personne ayant joué la J1 ailleurs ne joue la J2 avec elle."""
        f1 = self.sim.par_journee.get((e["id"], 1)) if self.k == 2 and self.vals.actif("forfaits") else None
        return bool(f1 and f1["issue"] == "forfait_contre" and any(p.journee == 1 for p in self.parts[j]))

    def _de_trop(self, e: dict, choisis: Sequence[int]) -> List[int]:
        """Joueurs au-delà d'une limite qui porte sur toute l'équipe (2e journée, étrangers, mutés) : les moins utiles."""
        petite = e["nb_joueurs"] <= 4
        limites = [("etrangers_max_4" if petite else "etrangers_max_6", lambda j: self.joueurs[j].get("etranger")),
                   ("mutes_max", lambda j: self.joueurs[j].get("mute_saison") == self.sim.saison)]
        if self.k == 2:
            limites.append(("j2_max_4" if petite else "j2_max_6",
                            lambda j: any(p.journee == 1 and p.numero < e["numero"] for p in self.parts[j])))
        for code, concerne in limites:
            maxi, siens = self.vals(code), [j for j in choisis if concerne(j)]
            if maxi is not None and len(siens) > maxi:
                return siens[maxi:]
        return []

    def resoudre(self) -> Dict[int, List[int]]:
        """Joueurs de chaque rencontre, par points."""
        places = [(r, self.sim.equipes[r["equipe_id"]]) for r in self.rencontres]
        lignes = [(r, e) for r, e in places for _ in range(e["nb_joueurs"])]
        couts = {(j, r["id"]): self.cout(j, r, e) for r, e in places for j in self.candidats}
        dernier = len(self.numeros) - 1
        while True:
            matrice = [[couts[(j, r["id"])] for j in self.candidats]
                       + [VIDE + VIDE_RANG * (dernier - self.numeros.index(e["numero"]))] * len(lignes) for r, e in lignes]
            choisis: Dict[int, List[int]] = {r["id"]: [] for r, _ in places}
            for (r, _), c in zip(lignes, affecter(matrice)):
                if c < len(self.candidats) and couts[(self.candidats[c], r["id"])] < INTERDIT:
                    choisis[r["id"]].append(self.candidats[c])
            de_trop = [(j, r["id"]) for r, e in places
                       for j in self._de_trop(e, sorted(choisis[r["id"]], key=lambda j: couts[(j, r["id"])]))]
            if not de_trop:
                break
            for x in de_trop:
                couts[x] = INTERDIT
        places_prises = {j for js in choisis.values() for j in js}
        self.couts = {x: c for x, c in couts.items() if c < INTERDIT and x[0] not in places_prises}
        return {rid: sorted(js, key=lambda j: (-(self.joueurs[j]["points"] or 0), j)) for rid, js in choisis.items()}

    def remplacants(self, rid: int, nombre: int = 3) -> List[int]:
        """À appeler si quelqu'un se désiste, dans l'ordre : les joueurs restés libres, les moins coûteux d'abord."""
        libres = sorted((c, j) for (j, r), c in self.couts.items() if r == rid)
        return [j for _, j in libres[:nombre]]


def _simulation(ctx: champ.Contexte) -> champ.Contexte:
    sim = copy.copy(ctx)
    sim.rencontres = {i: dict(r) for i, r in ctx.rencontres.items()}
    sim.compos = defaultdict(list, {i: list(c) for i, c in ctx.compos.items()})
    sim.par_journee = {(r["equipe_id"], r["journee"]): r for r in sim.rencontres.values()}
    return sim


def _poser(sim: champ.Contexte, rid: int, joueurs: Sequence[int]):
    sim.compos[rid] = [{"rencontre_id": rid, "joueur_id": j, "position": i + 1, "statut": "convoque"}
                       for i, j in enumerate(joueurs)]
    sim.rencontres[rid]["compo_publiee_le"] = sim.rencontres[rid]["compo_publiee_le"] or "prevue"


def prevoir(ctx: champ.Contexte, joueurs: Dict[int, dict], vals: champ.Regles, dispos: Dict[Tuple[int, int], dict],
            jour: date, mode: str = "equilibre", garder: bool = True, avant: Sequence[champ.Participation] = (),
            journees: Optional[Set[int]] = None, refaire: Optional[int] = None) -> Prevision:
    """Composition de chaque rencontre à venir. Une composition publiée est gardée ; un brouillon aussi si `garder`. avant :
    participations de la phase précédente (équipe habituelle d'un joueur) ; journees : celles à prévoir (toutes sans elle) ;
    refaire : rencontre dont la composition est ignorée, même publiée."""
    sim, prevues = _simulation(ctx), []
    faites = champ.participations(ctx, jour)
    base: Dict[str, Dict[int, int]] = {}
    reguliers: Dict[str, Dict[int, float]] = {}
    par_jour: Dict[Tuple[str, int], List[dict]] = defaultdict(list)
    for r in sim.rencontres.values():
        demandee = r["id"] == refaire and r["statut"] != "jouee" and r["issue"] is None
        if not demandee and (not a_prevoir(r, jour) or (journees is not None and r["journee"] not in journees)):
            continue
        publiee, brouillon = bool(r["compo_publiee_le"]), bool(ctx.alignes(r["id"]))
        if r["id"] != refaire and brouillon and (publiee or garder):
            prevues.append(Prevue(r["id"], ctx.alignes(r["id"]), "publiee" if publiee else "brouillon"))
            _poser(sim, r["id"], ctx.alignes(r["id"]))
            continue
        sim.compos[r["id"]] = []
        par_jour[(ctx.equipes[r["equipe_id"]]["championnat"], r["journee"])].append(r)
    for (championnat, k), rencontres in sorted(par_jour.items(), key=lambda x: (x[0][1], x[0][0] != "masculin")):
        if championnat not in base:
            base[championnat] = equipes_habituelles(ctx, championnat, faites, avant)
            reguliers[championnat] = regularite(ctx, championnat, base[championnat], (*avant, *faites))
        rencontres.sort(key=lambda r: sim.equipes[r["equipe_id"]]["numero"])
        suivantes = [sim.equipes[r["equipe_id"]] for r in sim.rencontres.values() if a_prevoir(r, jour) and r["journee"] > k]
        restantes = Counter(e["numero"] for e in suivantes if e["championnat"] == championnat)
        pris = _pris(sim, championnat, k, {r["date"] for r in rencontres}, vals)
        candidats = [j for j in _jouables(joueurs, "F" if championnat == "feminin" else None) if j not in pris]
        jr = _Journee(sim, championnat, rencontres, candidats, joueurs, vals, dispos, jour, base[championnat], mode,
                      restantes, reguliers[championnat])
        for rid, choisis in jr.resoudre().items():
            prevues.append(Prevue(rid, choisis, None, jr.remplacants(rid)))
            _poser(sim, rid, choisis)
    for championnat in {e["championnat"] for e in ctx.equipes.values()} - set(base):
        base[championnat] = equipes_habituelles(ctx, championnat, faites, avant)
    return Prevision(sim, prevues, base)


def _pris(sim: champ.Contexte, championnat: str, k: int, dates: Set[str], vals: champ.Regles) -> Set[int]:
    """Joueurs déjà alignés la même journée ou le même jour ; une joueuse de l'autre championnat est libre à une autre date
    si le club a une dérogation (R12)."""
    pris: Set[int] = set()
    for x in sim.rencontres.values():
        if x["issue"] == "forfait_contre":
            continue
        autre = sim.equipes[x["equipe_id"]]["championnat"] != championnat
        meme_journee = x["journee"] == k and not (autre and vals.actif("feminines_derogation") and x["date"] not in dates)
        if meme_journee or x["date"] in dates:
            pris.update(sim.alignes(x["id"]))
    return pris


def equipes_types(ctx: champ.Contexte, championnat: str, joueurs: Dict[int, dict], vals: champ.Regles, jour: date,
                  mode: str = "equilibre", avant: Sequence[champ.Participation] = ()) -> List[dict]:
    """Sans calendrier : les joueurs de chaque équipe et leurs remplaçants, d'après leurs équipes habituelles, leurs points et
    les bornes de chaque division. {equipe_id, titulaires, remplacants}, par numéro."""
    equipes = sorted((e for e in ctx.equipes.values() if e["championnat"] == championnat), key=lambda e: e["numero"])
    if not equipes:
        return []
    sim = _simulation(ctx)
    sim.rencontres = {-e["id"]: {"id": -e["id"], "equipe_id": e["id"], "journee": 1, "date": jour.isoformat(), "heure": None,
                                 "statut": "prevue", "issue": None, "compo_publiee_le": None, "adversaire": ""} for e in equipes}
    sim.compos, sim.par_journee = defaultdict(list), {}
    faites = champ.participations(ctx, jour)
    base = equipes_habituelles(ctx, championnat, faites, avant)
    reguliers = regularite(ctx, championnat, base, (*avant, *faites))
    candidats = _jouables(joueurs, "F" if championnat == "feminin" else None)
    jr = _Journee(sim, championnat, list(sim.rencontres.values()), candidats, joueurs, vals, {}, jour, base, mode, {},
                  reguliers)
    choisis = jr.resoudre()
    places = {j for js in choisis.values() for j in js}
    autour: Dict[int, List[int]] = defaultdict(list)
    for j in candidats:
        if j in places or (j not in base and not joueurs[j]["points"]):
            continue
        n = base.get(j) or jr._proche(joueurs[j]["points"] or 500)
        permis = [e for e in equipes if not champ.refus(ctx, e, joueurs[j], [], vals)]
        if permis and n is not None:
            autour[min(permis, key=lambda e: abs(e["numero"] - n))["id"]].append(j)
    habitues = reguliers if mode == "equilibre" else {}
    return [{"equipe_id": e["id"], "titulaires": choisis[-e["id"]],
             "remplacants": sorted(autour[e["id"]], key=lambda j: (-habitues.get(j, 0.0), -(joueurs[j]["points"] or 0), j))}
            for e in equipes]


def proposer(ctx: champ.Contexte, r: dict, joueurs: Dict[int, dict], vals: champ.Regles, dispos: Dict[Tuple[int, int], dict],
             jour: date, avant: Sequence[champ.Participation] = ()) -> List[int]:
    """Composition proposée pour une rencontre, avec celles des autres équipes de la journée (gardées si elles sont faites)."""
    p = prevoir(ctx, joueurs, vals, dispos, jour, avant=avant, journees={r["journee"]}, refaire=r["id"])
    return next((x.joueurs for x in p.prevues if x.rencontre_id == r["id"]), [])
