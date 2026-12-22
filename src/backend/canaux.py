"""Canaux de discussion (lot 7) : canaux fixes, un canal par équipe de la phase, membres, droits, non-lus ; messages privés
(lot 14).

Décisions de Gabriel (12/11/2026) : chacun écrit dans les canaux qu'il voit ; épingler : encadrement, et le capitaine
dans le canal de son équipe ; notification par défaut pour les canaux suivis, c'est-à-dire tous sauf Général.

Un message privé ne s'échange qu'entre deux adultes : un jeune écrit dans les canaux, et on joint ses parents. Personne
d'autre ne lit la conversation, pas même un admin ; elle disparaît avec l'un des deux comptes.
"""
from collections import defaultdict
from typing import Dict, List, Optional, Sequence, Set

import championnat as champ
from database import rows
from fftt import est_mineur
from securite import RANG, a_le_role

FIXES = (("general", "Général"), ("parents", "Parents des jeunes"), ("entraineurs", "Entraîneurs"), ("bureau", "Bureau"))
ORDRE = {"general": 0, "equipe": 1, "parents": 2, "entraineurs": 3, "bureau": 4}


def type_de(code: str) -> str:
    return code.split(":", 1)[0]


def suivi_defaut(code: str) -> bool:
    return type_de(code) != "general"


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


def membres(cursor, club_id: int, c: dict) -> List[dict]:
    """Comptes actifs qui voient le canal (prénom et nom), pour les mentions et les notifications."""
    cursor.execute("SELECT id, prenom, nom, role FROM utilisateurs WHERE club_id = ? AND actif = 1 "
                   "ORDER BY LOWER(prenom), LOWER(nom), id", (club_id,))
    comptes = rows(cursor)
    t = c["type"]
    garde: Optional[Set[int]] = None
    if t == "parents":
        garde = _parents(cursor, club_id)
    elif t == "equipe":
        garde = set(champ.comptes_de(cursor, _effectifs(cursor, [c["equipe"]["id"]])[c["equipe"]["id"]]))
        garde.add(c["equipe"]["capitaine_id"])
    elif t == "prive":
        garde = set(c["membres"])
    seuil = {"entraineurs": "entraineur", "bureau": "bureau", "parents": "entraineur", "equipe": "bureau"}.get(t)
    return [{"id": x["id"], "prenom": x["prenom"], "nom": x["nom"]} for x in comptes
            if t == "general" or (seuil and RANG.get(x["role"], 0) >= RANG[seuil]) or (garde is not None and x["id"] in garde)]


def abonnes(cursor, c: dict, comptes: Sequence[int]) -> List[int]:
    """Comptes qui suivent le canal : leur choix, sinon le défaut du canal."""
    cursor.execute("SELECT utilisateur_id, suivi FROM canal_etats WHERE canal_id = ? AND suivi IS NOT NULL", (c["id"],))
    choix = {r[0]: bool(r[1]) for r in cursor.fetchall()}
    defaut = suivi_defaut(c["code"])
    return [uid for uid in comptes if choix.get(uid, defaut)]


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


def visibles(cursor, u: dict) -> List[dict]:
    """Canaux ouverts que voit le compte, puis ses conversations privées (à valider par l'appelant : assurer() peut avoir
    écrit)."""
    ouverts = assurer(cursor, u["club_id"])
    acces = Acces(cursor, u, ouverts)
    return [{**c, "epingler": acces.epingle(c)} for c in ouverts if acces.voit(c)] + _conversations(cursor, u)


# ---------------------------------------------------------------------------
# Messages privés
# ---------------------------------------------------------------------------
def _conversations(cursor, u: dict) -> List[dict]:
    cursor.execute("""SELECT c.id, c.code, a.id AS autre, a.prenom, a.nom FROM canaux c JOIN utilisateurs a
        ON a.id = CASE WHEN c.membre1_id = ? THEN c.membre2_id ELSE c.membre1_id END
        WHERE c.membre1_id = ? OR c.membre2_id = ? ORDER BY c.id""", (u["id"],) * 3)
    return [{"id": r["id"], "code": r["code"], "type": "prive", "nom": f"{r['prenom']} {r['nom']}", "equipe": None,
             "epingler": False, "autre": r["autre"], "membres": (u["id"], r["autre"])} for r in rows(cursor)]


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
    cursor.execute("SELECT id FROM canaux WHERE membre1_id = ? OR membre2_id = ?", (utilisateur_id,) * 2)
    ids = tuple(r[0] for r in cursor.fetchall())
    if ids:
        marques = ", ".join("?" * len(ids))
        for table, colonne in (("messages", "canal_id"), ("canal_etats", "canal_id"), ("canaux", "id")):
            cursor.execute(f"DELETE FROM {table} WHERE {colonne} IN ({marques})", ids)
    cursor.execute("DELETE FROM blocages WHERE utilisateur_id = ? OR bloque_id = ?", (utilisateur_id,) * 2)
