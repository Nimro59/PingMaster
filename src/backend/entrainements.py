"""Entraînements (lot 4) : heure de Paris, saisons, génération des séances depuis les créneaux, fenêtre de pointage,
comptage des présences.

Règles de comptage (décisions du 11/11/2026) :
- une séance compte pour un joueur si elle est commencée, non annulée, de l'un de ses groupes, à partir de son entrée
  dans le groupe ; une séance sans groupe (ponctuelle « tout le club », reprise des anciens pointages) ne compte que
  pour les joueurs pointés ;
- une séance où personne n'a été pointé présent ou absent n'est pas comptée : l'appel n'a pas été fait ;
- taux = présences / (séances comptées − séances « blessé ») ; absent prévenu et sans réponse font baisser le taux.
"""
import re
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
from typing import Dict, Iterable, List, NamedTuple, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo

from database import get_db_connection, rows
from fftt import saison_de

PARIS = ZoneInfo("Europe/Paris")
AVANCE = timedelta(weeks=8)
OUVRE_AVANT = timedelta(minutes=30)
FERME_APRES = timedelta(hours=2)
STATUTS = ("present", "absent_prevenu", "absent", "blesse")
MOTIFS = ("blessure", "malade", "ecole_travail", "indisponible", "autre")
SANS_REPONSE = "sans_reponse"


def maintenant() -> datetime:
    """Heure de Paris de toutes les règles du lot ; remplacée dans les tests."""
    return datetime.now(PARIS)


def aujourdhui() -> date:
    return maintenant().date()


def saison(jour: date) -> str:
    """« 2026-2027 » : du 1er juillet au 30 juin."""
    a = saison_de(jour)
    return f"{a}-{a + 1}"


def bornes(nom: str) -> Tuple[date, date]:
    a = int(nom[:4])
    return date(a, 7, 1), date(a + 1, 6, 30)


def debut(s: dict) -> Optional[datetime]:
    """Début d'une séance, heure de Paris ; None sans heure (anciens pointages repris)."""
    if not s.get("heure_debut"):
        return None
    return datetime.combine(date.fromisoformat(s["date"]), time.fromisoformat(s["heure_debut"]), PARIS)


def fenetre(s: dict) -> Optional[Tuple[datetime, datetime]]:
    d = debut(s)
    return (d - OUVRE_AVANT, d + FERME_APRES) if d else None


def dit(jour: date) -> str:
    """Un rappel de la veille peut ne partir que le matin même."""
    return "Aujourd'hui" if jour <= aujourdhui() else "Demain"


def passe(jour: str, heure: Optional[str]) -> bool:
    """Vrai si ce rendez-vous d'aujourd'hui (« 17:00 ») a déjà commencé ; sans heure lisible, non."""
    t = maintenant()
    return jour == t.date().isoformat() and bool(re.fullmatch(r"\d{2}:\d{2}", heure or "")) and heure <= f"{t:%H:%M}"


def commencee(s: dict, t: datetime) -> bool:
    d = debut(s)
    return d <= t if d else s["date"] <= t.date().isoformat()


# ---------------------------------------------------------------------------
# Génération des séances
# ---------------------------------------------------------------------------
def fermeture_de(fermetures: Sequence[dict], groupe_id: int, jour: str) -> Optional[dict]:
    return next((f for f in fermetures if f["du"] <= jour <= f["au"] and f["groupe_id"] in (None, groupe_id)), None)


def generer(cursor, club_id: int, jour: Optional[date] = None) -> int:
    """Séances manquantes des créneaux actifs, de `jour` à 8 semaines, dans la saison du créneau. Une date fermée
    naît annulée. Idempotente (unicité créneau + date) ; renvoie le nombre de séances écrites."""
    jour = jour or aujourdhui()
    cursor.execute("SELECT * FROM creneaux WHERE club_id = ? AND actif = 1", (club_id,))
    creneaux = rows(cursor)
    if not creneaux:
        return 0
    cursor.execute("SELECT id, groupe_id, du, au, motif FROM fermetures WHERE club_id = ? AND au >= ?",
                   (club_id, jour.isoformat()))
    fermetures = rows(cursor)
    cursor.execute("SELECT creneau_id, date FROM seances WHERE club_id = ? AND creneau_id IS NOT NULL AND date >= ?",
                   (club_id, jour.isoformat()))
    deja = {(r[0], r[1]) for r in cursor.fetchall()}
    nouvelles = []
    for c in creneaux:
        premier, dernier = bornes(c["saison"])
        d = max(jour, premier)
        d += timedelta(days=(c["jour_semaine"] - d.weekday()) % 7)
        while d <= min(jour + AVANCE, dernier):
            j = d.isoformat()
            if (c["id"], j) not in deja:
                f = fermeture_de(fermetures, c["groupe_id"], j)
                nouvelles.append((club_id, c["id"], c["groupe_id"], j, c["heure_debut"], c["heure_fin"], c["lieu"],
                                  "annulee" if f else "prevue", f and f["motif"], f and f["id"]))
            d += timedelta(days=7)
    cursor.executemany(
        "INSERT INTO seances (club_id, creneau_id, groupe_id, date, heure_debut, heure_fin, lieu, statut, "
        "motif_annulation, fermeture_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT DO NOTHING", nouvelles)
    return len(nouvelles)


_genere: Dict[int, date] = {}


def assurer(conn, club_id: int):
    """Génération au plus une fois par jour et par club à la lecture : la tâche quotidienne peut manquer un jour."""
    jour = aujourdhui()
    if _genere.get(club_id) == jour:
        return
    generer(conn.cursor(), club_id, jour)
    conn.commit()
    _genere[club_id] = jour


def replanifier(cursor, creneau: dict, avant: dict, jour: date):
    """Après la modification d'un créneau : les séances à venir (après aujourd'hui) jamais retouchées suivent le
    créneau. Même jour de la semaine : mises à jour sur place (les absences déjà prévenues restent) ; autre jour ou
    créneau désactivé : effacées avec leurs pointages, puis régénérées."""
    apres = jour.isoformat()
    filtre = "creneau_id = ? AND date > ? AND maj_le IS NULL"
    if creneau["actif"] and creneau["jour_semaine"] == avant["jour_semaine"] and creneau["saison"] == avant["saison"]:
        cursor.execute(f"UPDATE seances SET groupe_id = ?, heure_debut = ?, heure_fin = ?, lieu = ? WHERE {filtre}",
                       (creneau["groupe_id"], creneau["heure_debut"], creneau["heure_fin"], creneau["lieu"],
                        creneau["id"], apres))
    else:
        for table in ("presences", "venues"):
            cursor.execute(f"DELETE FROM {table} WHERE seance_id IN (SELECT id FROM seances WHERE {filtre})",
                           (creneau["id"], apres))
        cursor.execute(f"DELETE FROM seances WHERE {filtre}", (creneau["id"], apres))
    generer(cursor, creneau["club_id"], jour)


def appliquer_fermetures(cursor, club_id: int, fermeture_id: Optional[int] = None):
    """Annule les séances prévues des créneaux (jamais une séance ponctuelle : un stage pendant les vacances reste)."""
    cursor.execute("SELECT id, groupe_id, du, au, motif FROM fermetures WHERE club_id = ?"
                   + (" AND id = ?" if fermeture_id else ""), (club_id, fermeture_id) if fermeture_id else (club_id,))
    for f in rows(cursor):
        groupe = " AND groupe_id = ?" if f["groupe_id"] else ""
        cursor.execute(
            "UPDATE seances SET statut = 'annulee', motif_annulation = ?, fermeture_id = ? WHERE club_id = ? "
            f"AND statut = 'prevue' AND creneau_id IS NOT NULL AND date >= ? AND date <= ?{groupe}",
            (f["motif"], f["id"], club_id, f["du"], f["au"], *((f["groupe_id"],) if f["groupe_id"] else ())))


# ---------------------------------------------------------------------------
# Effectif d'une séance et comptes à prévenir
# ---------------------------------------------------------------------------
def membres(cursor, club_id: int) -> Dict[int, Dict[int, str]]:
    """{groupe_id: {joueur_id: depuis}} des joueurs actifs."""
    cursor.execute("""SELECT jg.groupe_id, jg.joueur_id, jg.depuis FROM joueur_groupes jg
        JOIN joueurs j ON j.id = jg.joueur_id WHERE j.club_id = ? AND j.actif = 1""", (club_id,))
    res: Dict[int, Dict[int, str]] = defaultdict(dict)
    for g, j, depuis in cursor.fetchall():
        res[g][j] = depuis
    return res


def attendus(s: dict, groupes: Dict[int, Dict[int, str]]) -> set:
    """Joueurs du groupe de la séance à sa date (vide pour une séance sans groupe)."""
    return {j for j, depuis in groupes.get(s["groupe_id"], {}).items() if depuis <= s["date"]} if s["groupe_id"] else set()


def viennent(cursor, club_id: int, du: str, au: str) -> Dict[int, Dict[int, dict]]:
    """{séance : {joueur : son nom}} de ceux qui ont dit « je viens », tant qu'ils ne sont pas pointés."""
    cursor.execute("""SELECT v.seance_id, v.joueur_id, j.prenom, j.nom FROM venues v JOIN seances s ON s.id = v.seance_id
        JOIN joueurs j ON j.id = v.joueur_id
        WHERE s.club_id = ? AND s.date >= ? AND s.date <= ? AND s.statut = 'prevue' AND j.actif = 1 AND NOT EXISTS (
            SELECT 1 FROM presences p WHERE p.seance_id = v.seance_id AND p.joueur_id = v.joueur_id)""", (club_id, du, au))
    res: Dict[int, Dict[int, dict]] = defaultdict(dict)
    for r in rows(cursor):
        res[r["seance_id"]][r["joueur_id"]] = r
    return res


def nb_viennent(cursor, club_id: int) -> int:
    """Joueurs qui ont dit venir aujourd'hui, toutes séances confondues : pour le porteur de clé."""
    jour = aujourdhui().isoformat()
    return len({j for joueurs in viennent(cursor, club_id, jour, jour).values() for j in joueurs})


def comptes_a_prevenir(cursor, club_id: int, groupe_ids: Optional[Iterable[int]]) -> Optional[List[int]]:
    """Comptes rattachés (validés) aux joueurs des groupes, et entraîneurs de leurs créneaux de la saison ; None = tout le club
    (séance sans groupe)."""
    if groupe_ids is None:
        return None
    ids = list(groupe_ids)
    if not ids:
        return []
    marques = ", ".join("?" * len(ids))
    cursor.execute(f"""SELECT uj.utilisateur_id FROM utilisateur_joueurs uj
        JOIN joueur_groupes jg ON jg.joueur_id = uj.joueur_id
        JOIN joueurs j ON j.id = uj.joueur_id
        WHERE uj.statut = 'valide' AND j.club_id = ? AND j.actif = 1 AND jg.groupe_id IN ({marques})
        UNION SELECT entraineur_id FROM creneaux WHERE entraineur_id IS NOT NULL AND actif = 1 AND saison = ?
        AND groupe_id IN ({marques})""", (club_id, *ids, saison(aujourdhui()), *ids))
    return [r[0] for r in cursor.fetchall()]


# ---------------------------------------------------------------------------
# Comptage
# ---------------------------------------------------------------------------
class Pointage(NamedTuple):
    joueur_id: int
    seance_id: int
    groupe_id: Optional[int]
    date: str
    statut: str
    motif: Optional[str]


def pointages(cursor, club_id: int, du: date, t: Optional[datetime] = None) -> List[Pointage]:
    """Une ligne par (joueur, séance comptée) depuis `du`, « sans_reponse » quand le joueur attendu n'est pas pointé."""
    t = t or maintenant()
    cursor.execute("SELECT id, groupe_id, date, heure_debut FROM seances WHERE club_id = ? AND statut = 'prevue' "
                   "AND date >= ? AND date <= ?", (club_id, du.isoformat(), t.date().isoformat()))
    seances = {s["id"]: s for s in rows(cursor) if commencee(s, t)}
    if not seances:
        return []
    cursor.execute("""SELECT p.seance_id, p.joueur_id, p.statut, p.motif FROM presences p
        JOIN seances s ON s.id = p.seance_id JOIN joueurs j ON j.id = p.joueur_id
        WHERE s.club_id = ? AND s.date >= ? AND j.club_id = ?""", (club_id, du.isoformat(), club_id))
    lignes: Dict[int, Dict[int, Tuple[str, Optional[str]]]] = defaultdict(dict)
    for sid, jid, statut, motif in cursor.fetchall():
        if sid in seances:
            lignes[sid][jid] = (statut, motif)
    groupes = membres(cursor, club_id)
    res = []
    for sid, s in seances.items():
        faites = lignes.get(sid, {})
        if not any(st in ("present", "absent") for st, _ in faites.values()):
            continue
        for jid in attendus(s, groupes) if s["groupe_id"] else set(faites):
            statut, motif = faites.get(jid, (SANS_REPONSE, None))
            res.append(Pointage(jid, sid, s["groupe_id"], s["date"], statut, motif))
    return res


def taux(lignes: Iterable[Pointage], blesses: bool = False) -> Optional[dict]:
    """{total, present, pourcentage} ; None sans séance comptée. Les blessures sont hors du taux, sauf avec `blesses`
    (export : comptées comme des absences prévenues)."""
    c = Counter(p.statut for p in lignes)
    total = sum(c.values()) - (0 if blesses else c["blesse"])
    if total <= 0:
        return None
    return {"total": total, "present": c["present"], "pourcentage": round(c["present"] / total * 100)}


def par_joueur(lignes: Iterable[Pointage]) -> Dict[int, List[Pointage]]:
    res: Dict[int, List[Pointage]] = defaultdict(list)
    for p in lignes:
        res[p.joueur_id].append(p)
    return res


def par_mois(lignes: Iterable[Pointage]) -> List[dict]:
    res: Dict[str, List[Pointage]] = defaultdict(list)
    for p in lignes:
        res[p.date[:7]].append(p)
    return [{"mois": m, "seances": len({p.seance_id for p in ps}), "pourcentage": (taux(ps) or {}).get("pourcentage")}
            for m, ps in sorted(res.items())]


def motifs(lignes: Iterable[Pointage]) -> Dict[str, int]:
    """Motifs des absences prévenues et des blessures."""
    return dict(Counter(p.motif for p in lignes if p.motif and p.statut in ("absent_prevenu", "blesse")))


def de_la_saison(cursor, club_id: int) -> Dict[int, List[Pointage]]:
    t = maintenant()
    return par_joueur(pointages(cursor, club_id, bornes(saison(t.date()))[0], t))


def assiduites(cursor, club_id: int) -> Dict[int, dict]:
    """{joueur_id: {total, present, pourcentage}} sur la saison en cours (classement)."""
    return {jid: v for jid, ps in de_la_saison(cursor, club_id).items() if (v := taux(ps))}


def assiduite_de(cursor, club_id: int, joueur_id: int) -> Tuple[Optional[dict], Optional[dict]]:
    """Fiche d'un joueur, sur la saison en cours : (taux, détail de ses présences par statut, par mois et par motif)."""
    ps = de_la_saison(cursor, club_id).get(joueur_id)
    if not ps:
        return None, None
    c = Counter(p.statut for p in ps)
    return taux(ps), {**{k: c[k] for k in (*STATUTS, SANS_REPONSE)}, "mois": par_mois(ps), "motifs": motifs(ps)}


def generer_clubs() -> int:
    """Tâche quotidienne : tous les clubs qui ont des créneaux. Un « je viens » ne se garde pas une fois la séance passée."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM venues WHERE seance_id IN (SELECT id FROM seances WHERE date < ?)",
                       (aujourdhui().isoformat(),))
        cursor.execute("SELECT DISTINCT club_id FROM creneaux WHERE actif = 1")
        n = sum(generer(cursor, club_id) for club_id in [r[0] for r in cursor.fetchall()])
        conn.commit()
    finally:
        conn.close()
    return n
