"""Qui fait quoi (lot 17) : ce qu'il y a à faire un jour de rencontres à domicile, ou pour un événement, et qui s'en charge.

Toutes les équipes qui reçoivent le même jour partagent la salle : une seule liste par jour, ouverte à tout le club. Elle reprend
la liste habituelle du club (modèle) sans que personne ait à la créer ; une ligne n'est enregistrée pour un jour que lorsque
quelqu'un s'y inscrit, ou qu'elle est changée ce jour-là. Un modèle vide éteint la fonction pour les rencontres.

Clé d'une tâche : « t12 », enregistrée ; « m3 », tâche 3 du modèle, pas encore reprise pour ce jour."""
from collections import defaultdict
from datetime import date, timedelta
from typing import Dict, Iterable, List, NamedTuple, Optional, Tuple

import entrainements as ent
import push
from championnat import _marquer, comptes_de
from comptes import joueurs_rattaches
from database import get_db_connection, insert, one, rows

A_VENIR = timedelta(weeks=8)
MAX_TACHES = 20


class Cible(NamedTuple):
    """Un jour à domicile ou un événement."""
    jour: Optional[str] = None
    evenement_id: Optional[int] = None


def a_domicile(cursor, club_id: int, du: str, au: str) -> Dict[str, List[dict]]:
    """{jour : rencontres du club à domicile}, dans l'ordre des heures."""
    cursor.execute("""SELECT r.id, r.date, r.heure, r.adversaire, r.equipe_id, e.nom AS equipe, e.capitaine_id FROM rencontres r
        JOIN equipes e ON e.id = r.equipe_id WHERE r.club_id = ? AND r.domicile = 1 AND r.date >= ? AND r.date <= ?
        AND COALESCE(r.issue, '') <> 'exempt' ORDER BY r.date, r.heure, e.numero""", (club_id, du, au))
    res: Dict[str, List[dict]] = defaultdict(list)
    for r in rows(cursor):
        res[r["date"]].append(r)
    return dict(res)


def modele(cursor, club_id: int) -> List[dict]:
    cursor.execute("SELECT id, libelle, places, ordre FROM entraide_taches WHERE club_id = ? AND jour IS NULL "
                   "AND evenement_id IS NULL ORDER BY ordre, id", (club_id,))
    return rows(cursor)


def _inscrits(cursor, taches: Iterable[int]) -> Dict[int, List[dict]]:
    ids = tuple(taches)
    res: Dict[int, List[dict]] = defaultdict(list)
    if ids:
        cursor.execute(f"""SELECT i.id, i.tache_id, i.joueur_id, i.utilisateur_id, i.mot, COALESCE(j.prenom, u.prenom) AS prenom,
                COALESCE(j.nom, u.nom) AS nom
            FROM entraide_inscrits i LEFT JOIN joueurs j ON j.id = i.joueur_id LEFT JOIN utilisateurs u ON u.id = i.utilisateur_id
            WHERE i.tache_id IN ({', '.join('?' * len(ids))}) ORDER BY i.id""", ids)
        for i in rows(cursor):
            res[i["tache_id"]].append(i)
    return res


def taches(cursor, club_id: int, cibles: Iterable[Cible]) -> Dict[Cible, List[dict]]:
    """Tâches de chaque cible, avec leurs inscrits ; cle, id (None : pas encore reprise du modèle)."""
    cibles = list(cibles)
    jours, evts = [c.jour for c in cibles if c.jour], [c.evenement_id for c in cibles if c.evenement_id]
    lues: List[dict] = []
    for colonne, valeurs in (("jour", jours), ("evenement_id", evts)):
        if valeurs:
            cursor.execute(f"SELECT * FROM entraide_taches WHERE club_id = ? AND {colonne} IN ({', '.join('?' * len(valeurs))})",
                           (club_id, *valeurs))
            lues += rows(cursor)
    par: Dict[Cible, List[dict]] = {c: [] for c in cibles}
    reprises, noms = defaultdict(set), defaultdict(set)
    for t in lues:
        c = Cible(t["jour"], t["evenement_id"])
        reprises[c].add(t["modele_id"])
        noms[c].add(t["libelle"].casefold())
        if not t["retiree"]:
            par[c].append({"cle": f"t{t['id']}", **{k: t[k] for k in ("id", "libelle", "places", "ordre")}})
    if jours:
        for m in modele(cursor, club_id):
            for c in cibles:
                # Même nom : le bureau a refait la liste habituelle depuis que quelqu'un s'y est inscrit
                if c.jour and m["id"] not in reprises[c] and m["libelle"].casefold() not in noms[c]:
                    par[c].append({"cle": f"m{m['id']}", **m, "id": None})
    inscrits = _inscrits(cursor, [t["id"] for ts in par.values() for t in ts if t["id"]])
    for ts in par.values():
        ts.sort(key=lambda t: (t["ordre"], t["id"] or 0))
        for t in ts:
            t["inscrits"] = inscrits.get(t["id"], [])
    return par


def manque(ts: List[dict]) -> int:
    return sum(max(0, t["places"] - len(t["inscrits"])) for t in ts)


def resumes(cursor, club_id: int, evenement_ids: Iterable[int]) -> Dict[int, dict]:
    """{événement : nombre de tâches, personnes qui manquent} de ceux qui ont une liste."""
    listes = taches(cursor, club_id, [Cible(evenement_id=i) for i in evenement_ids])
    return {c.evenement_id: {"taches": len(ts), "manque": manque(ts)} for c, ts in listes.items() if ts}


def reprendre(cursor, club_id: int, jour: str, modele_id: int) -> Optional[int]:
    """Enregistre pour ce jour une tâche du modèle (une seule fois) ; None si le modèle ne la contient plus."""
    m = next((x for x in modele(cursor, club_id) if x["id"] == modele_id), None)
    if m is None:
        return None
    cursor.execute("INSERT INTO entraide_taches (club_id, jour, modele_id, libelle, places, ordre, cree_le) "
                   "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (club_id, jour, modele_id) DO NOTHING",
                   (club_id, jour, modele_id, m["libelle"], m["places"], m["ordre"], push.horodatage()))
    cursor.execute("SELECT id FROM entraide_taches WHERE club_id = ? AND jour = ? AND modele_id = ? AND retiree = 0",
                   (club_id, jour, modele_id))
    r = cursor.fetchone()
    return r[0] if r else None


def ajouter(cursor, club_id: int, c: Cible, libelle: str, places: int) -> int:
    """À la suite des autres : après la liste habituelle, un jour à domicile."""
    cursor.execute("SELECT COALESCE(MAX(ordre), 0) FROM entraide_taches WHERE club_id = ? AND (jour = ? OR evenement_id = ?)",
                   (club_id, c.jour, c.evenement_id))
    ordre = max(cursor.fetchone()[0], MAX_TACHES if c.jour else 0) + 1
    return insert(cursor, "INSERT INTO entraide_taches (club_id, jour, evenement_id, libelle, places, ordre, cree_le) "
                          "VALUES (?, ?, ?, ?, ?, ?, ?)",
                  (club_id, c.jour, c.evenement_id, libelle, places, ordre, push.horodatage()))


def effacer(cursor, tache_ids: Iterable[int], retirer: bool = False):
    """retirer : une tâche du modèle inutile ce jour-là garde sa ligne, sinon elle reviendrait aussitôt."""
    action = "UPDATE entraide_taches SET retiree = 1" if retirer else "DELETE FROM entraide_taches"
    for i in tache_ids:
        cursor.execute("DELETE FROM entraide_inscrits WHERE tache_id = ?", (i,))
        cursor.execute(f"{action} WHERE id = ?", (i,))


def effacer_evenement(cursor, evenement_id: int):
    cursor.execute("SELECT id FROM entraide_taches WHERE evenement_id = ?", (evenement_id,))
    effacer(cursor, [r[0] for r in cursor.fetchall()])


def moi_de(cursor, u: dict) -> Tuple[Optional[int], Optional[int]]:
    """Sous quel nom le compte s'inscrit : (sa fiche de licencié, rien) ou (rien, son compte) pour un parent."""
    cursor.execute("""SELECT j.id FROM utilisateur_joueurs uj JOIN joueurs j ON j.id = uj.joueur_id
        WHERE uj.utilisateur_id = ? AND uj.lien = 'moi' AND uj.statut = 'valide' AND j.actif = 1
        ORDER BY uj.id LIMIT 1""", (u["id"],))
    r = cursor.fetchone()
    return (r[0], None) if r else (None, u["id"])


def evenements_a_venir(cursor, club_id: int, du: str) -> List[dict]:
    """Événements à venir qui ont une liste."""
    cursor.execute("""SELECT id, titre, date, heure, lieu, auteur_id, reponse FROM evenements e WHERE club_id = ? AND date >= ?
        AND COALESCE(statut, 'prevu') <> 'annule' AND EXISTS (SELECT 1 FROM entraide_taches t WHERE t.evenement_id = e.id)
        ORDER BY date, heure, id""", (club_id, du))
    return rows(cursor)


def _utilisee(cursor, club_id: int, jour: date) -> bool:
    """Quelqu'un s'est déjà inscrit cette saison : sinon, le club s'organise autrement et personne n'est relancé."""
    cursor.execute("""SELECT 1 FROM entraide_inscrits i JOIN entraide_taches t ON t.id = i.tache_id
        WHERE t.club_id = ? AND t.jour >= ? LIMIT 1""", (club_id, ent.bornes(ent.saison(jour))[0].isoformat()))
    return cursor.fetchone() is not None


# ---------------------------------------------------------------------------
# Accueil
# ---------------------------------------------------------------------------
def accueil(cursor, u: dict, equipes: Iterable[int]) -> Optional[dict]:
    """Dans les 7 jours, où il manque quelqu'un : jour à domicile d'une de ses équipes, ou événement où il vient, tant qu'il n'y a
    rien pris. Le plus proche seulement."""
    jour = ent.aujourdhui()
    du, au = jour.isoformat(), (jour + timedelta(days=7)).isoformat()
    equipes = set(equipes)
    quoi: Dict[Cible, dict] = {}
    for j, rs in a_domicile(cursor, u["club_id"], du, au).items():
        if equipes & {r["equipe_id"] for r in rs}:
            quoi[Cible(jour=j)] = {"jour": j, "rencontre_id": next(r["id"] for r in rs if r["equipe_id"] in equipes)}
    cursor.execute("SELECT evenement_id FROM reponses_evenement WHERE utilisateur_id = ? AND statut = 'oui'", (u["id"],))
    vient = {r[0] for r in cursor.fetchall()}
    for e in evenements_a_venir(cursor, u["club_id"], du):
        if e["date"] <= au and e["id"] in vient:
            quoi[Cible(evenement_id=e["id"])] = {"jour": e["date"], "evenement_id": e["id"], "titre": e["titre"]}
    proches = joueurs_rattaches(cursor, u["id"]) if quoi else set()
    listes = taches(cursor, u["club_id"], quoi)
    for c, q in sorted(quoi.items(), key=lambda x: x[1]["jour"]):
        ts = listes[c]
        if manque(ts) and not any(i["utilisateur_id"] == u["id"] or i["joueur_id"] in proches for t in ts for i in t["inscrits"]):
            return {**q, "manque": manque(ts)}
    return None


# ---------------------------------------------------------------------------
# Rappels du soir
# ---------------------------------------------------------------------------
def rappels(jour: Optional[date] = None) -> int:
    """La veille, à chacun ce dont il se charge (catégorie « agenda ») ; l'avant-veille d'un jour à domicile, aux capitaines qui
    reçoivent, ce qui n'a personne (« organisation »). `jour` : le soir concerné, hier si la tâche a du retard."""
    jour = jour or ent.aujourdhui()
    demain, apres = ((jour + timedelta(days=n)).isoformat() for n in (1, 2))
    envois = []
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT DISTINCT club_id FROM entraide_taches")
        for club_id in [r[0] for r in cursor.fetchall()]:
            jours = a_domicile(cursor, club_id, demain, apres)
            evts = [e for e in evenements_a_venir(cursor, club_id, demain) if e["date"] == demain]
            listes = taches(cursor, club_id, [*(Cible(jour=j) for j in jours), *(Cible(evenement_id=e["id"]) for e in evts)])
            veilles = []
            if demain in jours:
                r = jours[demain][0]
                veilles.append((Cible(jour=demain), "rencontres à domicile", r["heure"], f"/rencontre/{r['id']}"))
            veilles += [(Cible(evenement_id=e["id"]), e["titre"], e["heure"], f"/?tab=agenda&evt={e['id']}") for e in evts]
            for c, quoi, heure, lien in veilles:
                if ent.passe(demain, heure):
                    continue
                par: Dict[Tuple[Optional[int], Optional[int]], List[str]] = defaultdict(list)
                for t in listes[c]:
                    for i in t["inscrits"]:
                        par[(i["joueur_id"], i["utilisateur_id"])].append(t["libelle"])
                for (jid, uid), noms in par.items():
                    comptes = comptes_de(cursor, [jid]) if jid else [uid]
                    if comptes and _marquer(cursor, f"entraide:{c.jour or c.evenement_id}:{jid or 0}:{uid or 0}"):
                        corps = f"Tu t'en occupes : {', '.join(noms)}." + (f" Début à {heure}." if heure else "")
                        envois.append((club_id, "agenda", f"{ent.dit(jour + timedelta(days=1))} : {quoi}", corps, lien, comptes,
                                       f"entraide-{c.jour or c.evenement_id}"))
            if apres in jours and _utilisee(cursor, club_id, jour):
                libres = [t for t in listes[Cible(jour=apres)] if len(t["inscrits"]) < t["places"]]
                capitaines = sorted({r["capitaine_id"] for r in jours[apres] if r["capitaine_id"]})
                if libres and capitaines and _marquer(cursor, f"entraide-manque:{club_id}:{apres}"):
                    titre = f"{push.quand(date.fromisoformat(apres)).capitalize()} à domicile : il manque du monde"
                    manque = ", ".join(f"{t['libelle']} ({t['places'] - len(t['inscrits'])})" for t in libres)
                    envois.append((club_id, "organisation", titre, f"Personne pour : {manque}.",
                                   f"/rencontre/{jours[apres][0]['id']}", capitaines, f"entraide-{apres}"))
        conn.commit()
    finally:
        conn.close()
    for club_id, categorie, titre, corps, lien, comptes, tag in envois:
        push.diffuser(club_id, categorie, titre, corps, lien, comptes, (), tag)
    return len(envois)
