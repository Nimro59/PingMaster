"""Canaux de discussion (lot 7) : canaux fixes, un canal par équipe de la phase, membres, droits, non-lus ; messages privés
(lot 14) ; discussions d'un match et d'une journée (lot 15) ; groupes créés par les membres (lot 16, salons.py).

Décisions de Gabriel (12/11/2026) : chacun écrit dans les canaux qu'il voit ; épingler : encadrement, et le capitaine
dans le canal de son équipe. Sans choix de sa part, un compte est notifié des canaux qui le concernent : ceux de ses équipes,
et ceux de ses rôles tant qu'il ne les a pas coupés (lot 16, qualites.py) ; jamais de Général. Le bureau lit les canaux de
toutes les équipes sans en être notifié.

Un message privé ne s'échange qu'entre deux adultes : un jeune écrit dans les canaux, et on joint ses parents. Personne
d'autre ne lit la conversation, pas même un admin ; elle disparaît avec l'un des deux comptes.

Chaque rencontre a sa discussion, ouverte à l'équipe et aux convoqués venus d'ailleurs ; chaque journée aussi, pour toutes les
équipes (« qui peut dépanner samedi ? »). Le bureau les lit toutes, mais n'est prévenu que de celles qui le concernent.
"""
from collections import defaultdict
from datetime import date, timedelta
from typing import Dict, List, Optional, Sequence, Set, Tuple

import championnat as champ
import entrainements as ent
import equipes_fftt as ef
import images
import prevision
import qualites
from database import rows
from fftt import est_mineur
from securite import RANG, a_le_role

FIXES = (("general", "Général"), ("parents", "Parents des jeunes"), ("entraineurs", "Entraîneurs"), ("bureau", "Bureau"))
ORDRE = {"general": 0, "equipe": 1, "parents": 2, "entraineurs": 3, "bureau": 4}
MATCHS = ("match", "journee")
ENTRE_NOUS = ("prive", "salon")  # conversations que seuls leurs membres voient
AVANT, APRES = timedelta(days=14), timedelta(days=7)  # autour de sa date, une discussion de match est dans la liste


def type_de(code: str) -> str:
    return code.split(":", 1)[0]


def code_equipe(e: dict) -> str:
    """Même code d'une phase à l'autre (championnat et numéro) : le canal d'« Ouroux 1 » garde ses messages."""
    return f"equipe:{e['championnat']}:{e['numero']}"


def _equipes(cursor, club_id: int, saison: str, phase: int) -> List[dict]:
    cursor.execute("SELECT * FROM equipes WHERE club_id = ? AND saison = ? AND phase = ? ORDER BY championnat DESC, numero",
                   (club_id, saison, phase))
    return rows(cursor)


def equipes_courantes(cursor, club_id: int) -> List[dict]:
    """Équipes de la phase en cours ; sans équipe (été, phase pas encore saisie) : celles de la dernière phase saisie."""
    equipes = _equipes(cursor, club_id, *champ.phase_courante())
    if equipes:
        return equipes
    cursor.execute("SELECT saison, phase FROM equipes WHERE club_id = ? ORDER BY saison DESC, phase DESC LIMIT 1", (club_id,))
    r = cursor.fetchone()
    return _equipes(cursor, club_id, r[0], r[1]) if r else []


def _rang(c: dict):
    e = c["equipe"]
    return ORDRE[c["type"]], (e["championnat"] != "masculin", e["numero"]) if e else (False, 0)


def assurer(cursor, club_id: int) -> List[dict]:
    """Canaux ouverts du club, dans l'ordre d'affichage : les fixes et un par équipe de la phase, créé à la première
    lecture et renommé avec l'équipe. Écrit seulement s'il manque un canal ou si une équipe a changé de nom."""
    equipes = {code_equipe(e): e for e in equipes_courantes(cursor, club_id)}
    noms = {**dict(FIXES), **{code: e["nom"] for code, e in equipes.items()}}
    lecture = "SELECT id, code, nom FROM canaux WHERE club_id = ? AND membre1_id IS NULL"
    cursor.execute(lecture, (club_id,))
    existants = {r["code"]: r for r in rows(cursor)}
    changes = False
    for code, nom in noms.items():
        if code not in existants:
            cursor.execute("INSERT INTO canaux (club_id, code, nom) VALUES (?, ?, ?) ON CONFLICT (club_id, code) DO NOTHING",
                           (club_id, code, nom))
            changes = True
        elif existants[code]["nom"] != nom:
            cursor.execute("UPDATE canaux SET nom = ? WHERE id = ?", (nom, existants[code]["id"]))
            changes = True
    if changes:
        cursor.execute(lecture, (club_id,))
        existants = {r["code"]: r for r in rows(cursor)}
    ouverts = [{**existants[code], "type": type_de(code), "equipe": equipes.get(code)} for code in noms if code in existants]
    return sorted(ouverts, key=_rang)


def _parents(cursor, club_id: int, utilisateur_id: Optional[int] = None) -> Set[int]:
    """Comptes rattachés (lien « enfant » validé) à un licencié actif mineur, ou de catégorie inconnue."""
    filtre = " AND uj.utilisateur_id = ?" if utilisateur_id is not None else ""
    cursor.execute(f"""SELECT uj.utilisateur_id, j.categorie FROM utilisateur_joueurs uj JOIN joueurs j ON j.id = uj.joueur_id
        WHERE j.club_id = ? AND j.actif = 1 AND uj.lien = 'enfant' AND uj.statut = 'valide'{filtre}""",
                   (club_id,) + ((utilisateur_id,) if utilisateur_id is not None else ()))
    return {uid for uid, categorie in cursor.fetchall() if est_mineur(categorie)}


def _effectifs(cursor, equipe_ids: Sequence[int]) -> Dict[int, Set[int]]:
    res: Dict[int, Set[int]] = defaultdict(set)
    if equipe_ids:
        cursor.execute(f"SELECT equipe_id, joueur_id FROM equipe_joueurs WHERE equipe_id IN ({', '.join('?' * len(equipe_ids))})",
                       tuple(equipe_ids))
        for e_id, j_id in cursor.fetchall():
            res[e_id].add(j_id)
    return res


class Acces:
    """Ce que voit et peut faire un compte dans les canaux ouverts."""

    def __init__(self, cursor, u: dict, canaux: Sequence[dict]):
        self.u = u
        cursor.execute("SELECT joueur_id FROM utilisateur_joueurs WHERE utilisateur_id = ? AND statut = 'valide'", (u["id"],))
        self.joueurs = {r[0] for r in cursor.fetchall()}
        self.parent = bool(_parents(cursor, u["club_id"], u["id"]))
        self.effectifs = _effectifs(cursor, [c["equipe"]["id"] for c in canaux if c["equipe"]])

    def _capitaine(self, c: dict) -> bool:
        return bool(c["equipe"]) and c["equipe"]["capitaine_id"] == self.u["id"]

    def voit(self, c: dict) -> bool:
        t, u = c["type"], self.u
        if t == "general":
            return True
        if t == "entraineurs":
            return a_le_role(u, "entraineur")
        if t == "bureau":
            return a_le_role(u, "bureau")
        if t == "parents":
            return a_le_role(u, "entraineur") or self.parent
        return t == "equipe" and (a_le_role(u, "bureau") or self._capitaine(c)
                                  or bool(self.joueurs & self.effectifs[c["equipe"]["id"]]))

    def epingle(self, c: dict) -> bool:
        return self.voit(c) and (a_le_role(self.u, "entraineur") or self._capitaine(c))

    def titres(self, c: dict) -> Set[str]:
        """Qualités auxquelles le canal le concernerait (à croiser avec les siennes : defauts)."""
        t = c["type"]
        if t == "equipe":
            joue = bool(self.joueurs & self.effectifs[c["equipe"]["id"]])
            return {q for q, oui in (("joueur", joue), ("capitaine", self._capitaine(c))) if oui}
        return {"parents": {"entraineur", *(("joueur",) if self.parent else ())}, "entraineurs": {"entraineur"},
                "bureau": {"bureau"}}.get(t, set())


def concernes(cursor, club_id: int, c: dict) -> Dict[int, Set[str]]:
    """{compte actif : qualités auxquelles le canal le concerne}. Personne pour Général, qui est à tout le monde."""
    t = c["type"]
    res: Dict[int, Set[str]] = defaultdict(set)
    if t == "equipe" or t in MATCHS:
        joueurs = _effectifs(cursor, [c["equipe"]["id"]])[c["equipe"]["id"]] if t == "equipe" else c["joueurs"]
        capitaines = {c["equipe"]["capitaine_id"]} if t == "equipe" else c["capitaines"]
        titres = {"joueur": champ.comptes_de(cursor, joueurs), "capitaine": capitaines}
    else:
        titres = {"joueur": _parents(cursor, club_id)} if t == "parents" else {}
    siennes = qualites.du_club(cursor, club_id)
    for q, uids in titres.items():
        for uid in uids:
            if uid in siennes:
                res[uid].add(q)
    role = {"parents": "entraineur", "entraineurs": "entraineur", "bureau": "bureau"}.get(t)
    for uid, qs in siennes.items():
        if role in qs:
            res[uid].add(role)
    return res


def membres(cursor, club_id: int, c: dict) -> List[dict]:
    """Comptes actifs qui voient le canal (prénom et nom), pour les mentions et les notifications."""
    cursor.execute("SELECT id, prenom, nom, role FROM utilisateurs WHERE club_id = ? AND actif = 1 "
                   "ORDER BY LOWER(prenom), LOWER(nom), id", (club_id,))
    comptes = rows(cursor)
    t = c["type"]
    garde = set(c["membres"]) if t in ENTRE_NOUS else set(concernes(cursor, club_id, c))
    seuil = {"entraineurs": "entraineur", "bureau": "bureau", "parents": "entraineur", "equipe": "bureau", "match": "bureau",
             "journee": "bureau"}.get(t)
    return [{"id": x["id"], "prenom": x["prenom"], "nom": x["nom"]} for x in comptes
            if t == "general" or x["id"] in garde or (seuil and RANG.get(x["role"], 0) >= RANG[seuil])]


def abonnes(cursor, club_id: int, c: dict, comptes: Sequence[int]) -> List[int]:
    """Comptes qui suivent le canal : leur choix, sinon les canaux qui les concernent à un titre qu'ils n'ont pas coupé, et
    toujours les conversations privées et les groupes."""
    cursor.execute("SELECT utilisateur_id, suivi FROM canal_etats WHERE canal_id = ? AND suivi IS NOT NULL", (c["id"],))
    choix = {r[0]: bool(r[1]) for r in cursor.fetchall()}
    if c["type"] in ENTRE_NOUS:
        return [uid for uid in comptes if choix.get(uid, True)]
    titres, coupees = concernes(cursor, club_id, c), qualites.coupees(cursor, comptes)
    return [uid for uid in comptes if choix.get(uid, bool(titres.get(uid, set()) - coupees.get(uid, set())))]


def suivis(cursor, u: dict, canaux: Sequence[dict]) -> Dict[int, bool]:
    """{canal : le compte en est notifié}, même règle qu'abonnes."""
    cursor.execute("SELECT canal_id, suivi FROM canal_etats WHERE utilisateur_id = ? AND suivi IS NOT NULL", (u["id"],))
    choix = {r[0]: bool(r[1]) for r in cursor.fetchall()}
    siennes = qualites.du_club(cursor, u["club_id"]).get(u["id"], set())
    gardees = siennes - qualites.coupees(cursor, [u["id"]]).get(u["id"], set())
    return {c["id"]: choix.get(c["id"], c["type"] in ENTRE_NOUS or bool(c["titres"] & gardees)) for c in canaux}


def non_lus(cursor, u: dict, canal_ids: Sequence[int]) -> Dict[int, int]:
    """Messages des autres, après le dernier lu ; sans lecture enregistrée, ceux d'après la création du compte
    (même seconde comprise : SQLite date à la seconde)."""
    if not canal_ids:
        return {}
    cursor.execute(f"""SELECT m.canal_id, COUNT(*) FROM messages m
        LEFT JOIN canal_etats ce ON ce.canal_id = m.canal_id AND ce.utilisateur_id = ?
        WHERE m.canal_id IN ({', '.join('?' * len(canal_ids))}) AND (m.auteur_id IS NULL OR m.auteur_id <> ?)
          AND (m.id > ce.dernier_lu OR (ce.dernier_lu IS NULL AND m.date >= ?))
        GROUP BY m.canal_id""", (u["id"], *canal_ids, u["id"], u["cree_le"]))
    return {r[0]: r[1] for r in cursor.fetchall()}


def marquer_lu(cursor, utilisateur_id: int, canal_id: int, dernier: int):
    """Jamais en arrière : une page plus ancienne relue ne rend pas « non lus » les messages suivants."""
    cursor.execute("""INSERT INTO canal_etats (utilisateur_id, canal_id, dernier_lu) VALUES (?, ?, ?)
        ON CONFLICT (utilisateur_id, canal_id) DO UPDATE SET dernier_lu = CASE
            WHEN canal_etats.dernier_lu IS NULL OR canal_etats.dernier_lu < excluded.dernier_lu THEN excluded.dernier_lu
            ELSE canal_etats.dernier_lu END""", (utilisateur_id, canal_id, dernier))


def marquer_recus(cursor, u: dict):
    """L'application du compte vient de recevoir les nouveautés (accueil, liste des canaux) : tout message existant lui est
    parvenu. Une écriture seulement s'il y a du nouveau."""
    cursor.execute("SELECT MAX(id) FROM messages WHERE club_id = ?", (u["club_id"],))
    dernier = cursor.fetchone()[0] or 0
    if dernier > (u["messages_recus"] or 0):
        cursor.execute("UPDATE utilisateurs SET messages_recus = ? WHERE id = ? AND COALESCE(messages_recus, 0) < ?",
                       (dernier, u["id"], dernier))


def lecteurs(cursor, u: dict, c: dict) -> List[dict]:
    """Destinataires du canal, sauf le compte : derniers messages reçus par leur application (recu) et lus (lu), pour dire à un
    auteur où en sont les siens. Seulement ceux que le canal concerne : le bureau, qui peut tout lire, n'est pas attendu. Sans
    confirmations de lecture d'un côté ou de l'autre, un message lu ne se voit que reçu."""
    ids = set(c["membres"]) if c["type"] in ENTRE_NOUS else set(concernes(cursor, u["club_id"], c))
    filtre = "" if c["type"] == "general" else f" AND u.id IN ({', '.join('?' * len(ids))})"
    if filtre and not ids:
        return []
    cursor.execute(f"""SELECT u.id, u.prenom, u.nom, u.cree_le, u.messages_recus, u.lecture, ce.dernier_lu FROM utilisateurs u
        LEFT JOIN canal_etats ce ON ce.utilisateur_id = u.id AND ce.canal_id = ?
        WHERE u.club_id = ? AND u.actif = 1 AND u.id <> ?{filtre} ORDER BY LOWER(u.prenom), LOWER(u.nom), u.id""",
                   (c["id"], u["club_id"], u["id"], *(sorted(ids) if filtre else ())))
    res = []
    for x in rows(cursor):
        lu = x["dernier_lu"] or 0
        res.append({"id": x["id"], "prenom": x["prenom"], "nom": x["nom"], "depuis": str(x["cree_le"])[:19],
                    "recu": max(x["messages_recus"] or 0, lu), "lu": lu if x["lecture"] and u["lecture"] else 0})
    return res


def etat(lecteurs: Sequence[dict], m: dict) -> Dict[str, List[dict]]:
    """Destinataires d'un message qui l'ont lu (lus), reçu sans l'ouvrir (recus), ni l'un ni l'autre (envoyes). Un compte créé
    après lui n'en est pas un."""
    res: Dict[str, List[dict]] = {"lus": [], "recus": [], "envoyes": []}
    for x in lecteurs:
        if x["depuis"] <= str(m["date"])[:19]:
            ou = "lus" if x["lu"] >= m["id"] else "recus" if x["recu"] >= m["id"] else "envoyes"
            res[ou].append({k: x[k] for k in ("id", "prenom", "nom")})
    return res


def visibles(cursor, u: dict) -> List[dict]:
    """Canaux ouverts que voit le compte, puis ses conversations privées et ses groupes (à valider par l'appelant : assurer()
    peut avoir écrit). Les discussions de match sont à part : du_moment(), par_id()."""
    ouverts = assurer(cursor, u["club_id"])
    acces = Acces(cursor, u, ouverts)
    return [{**c, "epingler": acces.epingle(c), "titres": acces.titres(c)} for c in ouverts
            if acces.voit(c)] + _conversations(cursor, u) + _salons(cursor, u)


# ---------------------------------------------------------------------------
# Discussions d'un match et d'une journée
# ---------------------------------------------------------------------------
Journee = Tuple[str, int, int]  # saison, phase, journée


def _journee(cursor, club_id: int, j: Journee) -> List[dict]:
    """Discussions d'une journée, puis de chacune de ses rencontres : code, nom, date, joueurs concernés (prevision.effectifs,
    convoqués ; pour la journée, aussi ceux qui se sont dits disponibles), capitaines."""
    saison, phase, k = j
    cursor.execute("""SELECT r.id, r.date, r.heure, r.adversaire, r.domicile, r.issue, r.compo_publiee_le, r.equipe_id,
        e.nom AS equipe, e.capitaine_id FROM rencontres r JOIN equipes e ON e.id = r.equipe_id
        WHERE e.club_id = ? AND e.saison = ? AND e.phase = ? AND r.journee = ? ORDER BY e.championnat DESC, e.numero""",
                   (club_id, saison, phase, k))
    rs = [r for r in rows(cursor) if r["issue"] != "exempt"]
    if not rs:
        return []
    effectifs = _effectifs(cursor, [e["id"] for e in _equipes(cursor, club_id, saison, phase)])
    if any(not effectifs[r["equipe_id"]] for r in rs):
        ctx, _ = ef.contexte(cursor, club_id, saison, phase)
        effectifs = prevision.effectifs(ctx, ent.aujourdhui(), ef.phase_precedente(cursor, club_id, saison, phase))
    convoques: Dict[int, Set[int]] = defaultdict(set)
    publiees = [r["id"] for r in rs if r["compo_publiee_le"]]
    if publiees:
        cursor.execute(f"SELECT rencontre_id, joueur_id FROM compositions WHERE rencontre_id IN "
                       f"({', '.join('?' * len(publiees))})", tuple(publiees))
        for rid, jid in cursor.fetchall():
            convoques[rid].add(jid)
    cursor.execute("SELECT joueur_id FROM disponibilites WHERE club_id = ? AND saison = ? AND phase = ? AND journee = ? "
                   "AND statut <> 'indispo'", (club_id, saison, phase, k))
    presents = {r[0] for r in cursor.fetchall()}
    tous = {"code": f"journee:{saison}:{phase}:{k}", "type": "journee", "nom": f"Journée {k}, toutes les équipes",
            "joueurs": presents.union(*effectifs.values(), *convoques.values()),
            "match": {"rencontre_id": None, "journee": k, "date": min(r["date"] for r in rs), "heure": None},
            "fin": max(r["date"] for r in rs)}
    return [{**c, "equipe": None, "capitaines": {r["capitaine_id"] for r in rs if c["type"] == "journee" or
                                                 r["id"] == c["match"]["rencontre_id"]} - {None}}
            for c in [tous, *({"code": f"match:{r['id']}", "type": "match", "nom": f"{r['equipe']} – {r['adversaire']}",
                               "joueurs": effectifs[r["equipe_id"]] | convoques[r["id"]],
                               "match": {"rencontre_id": r["id"], "journee": k, "date": r["date"], "heure": r["heure"]},
                               "fin": r["date"]} for r in rs)]]


def _ouvrir(cursor, u: dict, canaux: Sequence[dict], creer: bool) -> List[dict]:
    """Parmi ces discussions, celles que voit le compte (direct : elle le concerne, lui ou ses enfants), avec leur identifiant.
    creer : les ouvre au besoin ; sinon, seulement celles qui le concernent."""
    cursor.execute("SELECT joueur_id FROM utilisateur_joueurs WHERE utilisateur_id = ? AND statut = 'valide'", (u["id"],))
    miens = {r[0] for r in cursor.fetchall()}
    vus = [{**c, "titres": {q for q, oui in (("joueur", bool(miens & c["joueurs"])), ("capitaine", u["id"] in c["capitaines"]))
                            if oui}} for c in canaux]
    vus = [{**c, "direct": bool(c["titres"])} for c in vus]
    vus = [{**c, "epingler": a_le_role(u, "entraineur") or u["id"] in c["capitaines"]} for c in vus
           if c["direct"] or a_le_role(u, "bureau")]
    if not vus:
        return []
    lecture = f"SELECT code, id FROM canaux WHERE club_id = ? AND code IN ({', '.join('?' * len(vus))})"
    codes = (u["club_id"], *(c["code"] for c in vus))
    cursor.execute(lecture, codes)
    ids = dict(tuple(r) for r in cursor.fetchall())
    absents = [c for c in vus if c["code"] not in ids and (creer or c["direct"])]
    for c in absents:
        cursor.execute("INSERT INTO canaux (club_id, code, nom) VALUES (?, ?, ?) ON CONFLICT (club_id, code) DO NOTHING",
                       (u["club_id"], c["code"], c["nom"]))
    if absents:
        cursor.execute(lecture, codes)
        ids = dict(tuple(r) for r in cursor.fetchall())
    return [{**c, "id": ids[c["code"]]} for c in vus if c["code"] in ids]


def du_moment(cursor, u: dict) -> List[dict]:
    """Discussions des rencontres proches (de J-14 à J+7) et, plus tôt s'il le faut, de la prochaine journée ; la plus proche à
    venir d'abord, à valider par l'appelant (elles s'ouvrent à la première lecture). Le bureau voit aussi celles, déjà
    ouvertes, des équipes où il ne joue pas."""
    jour = ent.aujourdhui()
    debut, auj, fin = (jour - APRES).isoformat(), jour.isoformat(), (jour + AVANT).isoformat()
    cursor.execute("""SELECT e.saison, e.phase, r.journee, MIN(r.date), MAX(r.date) FROM rencontres r
        JOIN equipes e ON e.id = r.equipe_id WHERE e.club_id = ? AND r.date >= ? AND COALESCE(r.issue, '') <> 'exempt'
        GROUP BY e.saison, e.phase, r.journee ORDER BY MIN(r.date), r.journee""", (u["club_id"], debut))
    a_venir = [tuple(r) for r in cursor.fetchall()]
    proches = [j for j in a_venir if j[3] <= fin]
    if not any(j[4] >= auj for j in proches):
        proches += a_venir[len(proches):len(proches) + 1]
    canaux = [c for *j, premiere, _ in proches for c in _journee(cursor, u["club_id"], tuple(j))
              if c["fin"] >= debut and (premiere > fin or c["match"]["date"] <= fin)]
    canaux.sort(key=lambda c: (c["fin"] < auj, abs((date.fromisoformat(c["match"]["date"]) - jour).days), c["type"] == "match"))
    return _ouvrir(cursor, u, canaux, False)


def de_la_rencontre(cursor, u: dict, rencontre_id: int) -> List[dict]:
    """Discussions d'une rencontre et de sa journée que voit le compte, à toute date."""
    cursor.execute("SELECT e.saison, e.phase, r.journee FROM rencontres r JOIN equipes e ON e.id = r.equipe_id "
                   "WHERE r.id = ? AND e.club_id = ?", (rencontre_id, u["club_id"]))
    j = cursor.fetchone()
    canaux = _journee(cursor, u["club_id"], tuple(j)) if j else []
    return _ouvrir(cursor, u, [c for c in canaux if c["match"]["rencontre_id"] in (None, rencontre_id)][::-1], True)


def par_id(cursor, u: dict, canal_id: int) -> Optional[dict]:
    """Discussion de match ou de journée, à toute date, si le compte la voit."""
    cursor.execute("SELECT code FROM canaux WHERE id = ? AND club_id = ?", (canal_id, u["club_id"]))
    r = cursor.fetchone()
    code = r[0] if r else ""
    if type_de(code) == "match":
        trouves = de_la_rencontre(cursor, u, int(code.split(":")[1]))
    elif type_de(code) == "journee":
        _, saison, phase, k = code.split(":")
        trouves = _ouvrir(cursor, u, _journee(cursor, u["club_id"], (saison, int(phase), int(k)))[:1], False)
    else:
        trouves = []
    return next((c for c in trouves if c["id"] == canal_id), None)


def non_lus_matchs(cursor, u: dict) -> int:
    """Messages non lus des discussions proches qui concernent le compte (accueil)."""
    cursor.execute("SELECT id FROM canaux WHERE club_id = ? AND (code LIKE ? OR code LIKE ?)",
                   (u["club_id"], "match:%", "journee:%"))
    nouveaux = non_lus(cursor, u, [r[0] for r in cursor.fetchall()])
    return sum(nouveaux.get(c["id"], 0) for c in du_moment(cursor, u) if c["direct"]) if nouveaux else 0


def effacer_matchs(cursor, rencontre_ids: Sequence[int]):
    """Discussions de rencontres supprimées."""
    if rencontre_ids:
        effacer(cursor, f"code IN ({', '.join('?' * len(rencontre_ids))})", [f"match:{i}" for i in rencontre_ids])


def effacer(cursor, filtre: str, params: Sequence):
    """Canaux effacés avec tout ce qui en dépend."""
    cursor.execute(f"SELECT id FROM canaux WHERE {filtre}", tuple(params))
    ids = tuple(r[0] for r in cursor.fetchall())
    if ids:
        marques = ", ".join("?" * len(ids))
        effacer_messages(cursor, f"canal_id IN ({marques})", ids)
        for table, colonne in (("canal_etats", "canal_id"), ("salon_membres", "canal_id"), ("canaux", "id")):
            cursor.execute(f"DELETE FROM {table} WHERE {colonne} IN ({marques})", ids)


def effacer_messages(cursor, filtre: str, params: Sequence) -> int:
    """Messages effacés avec leurs réactions et leur photo ; renvoie leur nombre."""
    cursor.execute(f"SELECT id FROM messages WHERE {filtre}", tuple(params))
    ids = [r[0] for r in cursor.fetchall()]
    for i in range(0, len(ids), 500):
        lot = tuple(ids[i:i + 500])
        marques = ", ".join("?" * len(lot))
        images.effacer(cursor, "message", lot)
        cursor.execute(f"DELETE FROM reactions WHERE message_id IN ({marques})", lot)
        cursor.execute(f"DELETE FROM messages WHERE id IN ({marques})", lot)
    return len(ids)


# ---------------------------------------------------------------------------
# Messages privés
# ---------------------------------------------------------------------------
def _conversations(cursor, u: dict) -> List[dict]:
    cursor.execute("""SELECT c.id, c.code, a.id AS autre, a.prenom, a.nom FROM canaux c JOIN utilisateurs a
        ON a.id = CASE WHEN c.membre1_id = ? THEN c.membre2_id ELSE c.membre1_id END
        WHERE c.membre1_id = ? OR c.membre2_id = ? ORDER BY c.id""", (u["id"],) * 3)
    return [{"id": r["id"], "code": r["code"], "type": "prive", "nom": f"{r['prenom']} {r['nom']}", "equipe": None,
             "epingler": False, "titres": set(), "autre": r["autre"], "membres": (u["id"], r["autre"])} for r in rows(cursor)]


def _salons(cursor, u: dict) -> List[dict]:
    """Groupes dont le compte est membre (salons.py) ; il n'en voit que les messages d'après « depuis »."""
    cursor.execute("SELECT c.id, c.code, c.nom, s.gere, s.depuis FROM salon_membres s JOIN canaux c ON c.id = s.canal_id "
                   "WHERE s.utilisateur_id = ? ORDER BY c.id", (u["id"],))
    salons = rows(cursor)
    if not salons:
        return []
    membres: Dict[int, List[int]] = defaultdict(list)
    cursor.execute(f"SELECT canal_id, utilisateur_id FROM salon_membres WHERE canal_id IN ({', '.join('?' * len(salons))}) "
                   "ORDER BY le, utilisateur_id", tuple(s["id"] for s in salons))
    for canal_id, uid in cursor.fetchall():
        membres[canal_id].append(uid)
    return [{"id": s["id"], "code": s["code"], "type": "salon", "nom": s["nom"], "equipe": None, "epingler": bool(s["gere"]),
             "titres": set(), "gere": bool(s["gere"]), "depuis": s["depuis"], "membres": tuple(membres[s["id"]])} for s in salons]


def _adultes(cursor, club_id: int) -> Set[int]:
    """Comptes actifs dont la personne est majeure à coup sûr. Sa propre licence le dit ; à défaut, elle est le parent
    d'un licencié ou encadre le club."""
    cursor.execute("""SELECT u.id, u.role, uj.lien, j.categorie FROM utilisateurs u
        LEFT JOIN utilisateur_joueurs uj ON uj.utilisateur_id = u.id AND uj.statut = 'valide'
        LEFT JOIN joueurs j ON j.id = uj.joueur_id WHERE u.club_id = ? AND u.actif = 1""", (club_id,))
    par_licence: Dict[int, bool] = {}
    autrement = set()
    for uid, role, lien, categorie in cursor.fetchall():
        if lien == "moi":
            par_licence[uid] = not est_mineur(categorie)
        elif lien == "enfant" or RANG.get(role, 0) >= RANG["entraineur"]:
            autrement.add(uid)
    return {uid for uid in {*par_licence, *autrement} if par_licence.get(uid, True)}


class Prives:
    """À qui le compte peut écrire en privé."""

    def __init__(self, cursor, u: dict):
        self.moi = u["id"]
        adultes = _adultes(cursor, u["club_id"])
        cursor.execute("SELECT id, prenom, nom, role FROM utilisateurs WHERE club_id = ? AND actif = 1 AND prive = 1 "
                       "ORDER BY LOWER(prenom), LOWER(nom), id", (u["club_id"],))
        self.joignables = {x["id"]: x for x in rows(cursor) if x["id"] in adultes}
        cursor.execute("SELECT utilisateur_id, bloque_id FROM blocages WHERE utilisateur_id = ? OR bloque_id = ?", (self.moi,) * 2)
        paires = cursor.fetchall()
        self.bloques = {b for qui, b in paires if qui == self.moi}
        self.fermes = {self.moi, *self.bloques, *(qui for qui, b in paires if b == self.moi)}
        self.disponible = self.moi in adultes  # réservé aux adultes
        self.actif = bool(u["prive"])

    def ouvert(self, autre: int) -> bool:
        return self.disponible and self.actif and autre in self.joignables and autre not in self.fermes

    def contacts(self) -> List[dict]:
        return [x for uid, x in self.joignables.items() if self.ouvert(uid)]


def conversation(cursor, club_id: int, a: int, b: int) -> int:
    """Identifiant de la conversation de deux comptes, créée au premier appel."""
    m1, m2 = sorted((a, b))
    code = f"prive:{m1}-{m2}"
    cursor.execute("INSERT INTO canaux (club_id, code, nom, membre1_id, membre2_id) VALUES (?, ?, '', ?, ?) "
                   "ON CONFLICT (club_id, code) DO NOTHING", (club_id, code, m1, m2))
    cursor.execute("SELECT id FROM canaux WHERE club_id = ? AND code = ?", (club_id, code))
    return cursor.fetchone()[0]


def effacer_prives(cursor, utilisateur_id: int):
    """Conversations privées du compte (chez les deux membres) et blocages, avant sa suppression."""
    effacer(cursor, "membre1_id = ? OR membre2_id = ?", (utilisateur_id,) * 2)
    cursor.execute("DELETE FROM blocages WHERE utilisateur_id = ? OR bloque_id = ?", (utilisateur_id,) * 2)
