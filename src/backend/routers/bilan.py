"""Bilan de saison (lot 17), pour l'assemblée générale : le club en chiffres sur une page. Des totaux, jamais un classement ni un
nom de personne. Licenciés et championnat viennent de la FFTT : affichés avec leur source, hors du texte que l'app fait copier."""
import datetime as dt
from collections import defaultdict
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

import championnat as champ
import entrainements as ent
import equipes_fftt as ef
import smartping
from comptes import club_public
from database import get_db_connection, rows
from fftt import est_mineur
from routers.championnat import _apercu
from securite import exiger

router = APIRouter()


def _nombres(cursor, requete: str, *params) -> List[int]:
    cursor.execute(requete, params)
    return [int(v or 0) for v in cursor.fetchone()]


def _licencies(cursor, club_id: int) -> dict:
    cursor.execute("SELECT categorie, type_licence, sexe FROM joueurs WHERE club_id = ? AND actif = 1 "
                   "AND COALESCE(type_licence, '') <> 'non_licencie'", (club_id,))
    js = rows(cursor)
    return {"total": len(js), "competition": sum(j["type_licence"] == "competition" for j in js),
            "loisir": sum(j["type_licence"] == "loisir" for j in js), "jeunes": sum(est_mineur(j["categorie"]) for j in js),
            "hommes": sum(j["sexe"] == "M" for j in js), "femmes": sum(j["sexe"] == "F" for j in js)}


def _entrainements(cursor, club_id: int, du: dt.date, t: dt.datetime) -> dict:
    """Séances pointées seulement (entrainements.pointages) : une séance sans aucune présence notée ne compte pas."""
    lignes = ent.pointages(cursor, club_id, du, t)
    cursor.execute("SELECT id, nom FROM groupes WHERE club_id = ? ORDER BY LOWER(nom), id", (club_id,))
    noms = {g["id"]: g["nom"] for g in rows(cursor)}

    def vue(ps) -> dict:
        n, presents = len({p.seance_id for p in ps}), sum(p.statut == "present" for p in ps)
        return {"seances": n, "presences": presents, "moyenne": round(presents / n) if n else None}
    par_groupe = defaultdict(list)
    for p in lignes:
        par_groupe[p.groupe_id].append(p)
    return {**vue(lignes), "joueurs": len({p.joueur_id for p in lignes if p.statut == "present"}),
            "pourcentage": (ent.taux(lignes) or {}).get("pourcentage"), "mois": ent.par_mois(lignes),
            "groupes": [{"nom": noms[g], **vue(par_groupe[g])} for g in noms if par_groupe[g]]}


def _championnat(cursor, club_id: int, saison: str) -> List[dict]:
    """Équipes de chaque phase : résultats, et place dans la poule quand la FFTT la donne (saison en cours, d'après le cache)."""
    phases = []
    for phase in (1, 2):
        ctx, off = ef.contexte(cursor, club_id, saison, phase)
        equipes = [{"id": e["id"], "nom": e["nom"], "division": e["division"], **champ.bilan(rs), "fftt": vue["fftt"]}
                   for e, rs, vue in _apercu(ctx, off, {})]
        if any(e["joues"] for e in equipes):
            phases.append({"phase": phase, "equipes": equipes})
    return phases


def _vie_du_club(cursor, club_id: int, du: str, au: str) -> dict:
    tournois, participants = _nombres(cursor, """SELECT COUNT(DISTINCT t.id), COUNT(p.id) FROM tournois t
        LEFT JOIN participants_tournoi p ON p.tournoi_id = t.id
        WHERE t.club_id = ? AND t.status = 'termine' AND t.jour BETWEEN ? AND ?""", club_id, du, au)
    evenements, = _nombres(cursor, "SELECT COUNT(*) FROM evenements WHERE club_id = ? AND type <> 'criterium' "
                                   "AND COALESCE(statut, 'prevu') <> 'annule' AND date BETWEEN ? AND ?", club_id, du, au)
    venus, = _nombres(cursor, """SELECT SUM(1 + r.accompagnants) FROM reponses_evenement r
        JOIN evenements e ON e.id = r.evenement_id
        WHERE e.club_id = ? AND e.type <> 'criterium' AND COALESCE(e.statut, 'prevu') <> 'annule' AND e.date BETWEEN ? AND ?
        AND r.statut = 'oui'""", club_id, du, au)
    mains, = _nombres(cursor, """SELECT COUNT(*) FROM entraide_inscrits i JOIN entraide_taches t ON t.id = i.tache_id
        LEFT JOIN evenements e ON e.id = t.evenement_id WHERE t.club_id = ? AND COALESCE(t.jour, e.date) BETWEEN ? AND ?""",
                      club_id, du, au)
    trajets, passagers = _nombres(cursor, """SELECT COUNT(DISTINCT c.id), COUNT(p.joueur_id) FROM covoiturages c
        JOIN rencontres r ON r.id = c.rencontre_id LEFT JOIN passagers p ON p.covoiturage_id = c.id
        WHERE r.club_id = ? AND r.date BETWEEN ? AND ?""", club_id, du, au)
    visiteurs, = _nombres(cursor, "SELECT COUNT(*) FROM essais WHERE club_id = ? AND statut = 'venu' AND date BETWEEN ? AND ?",
                          club_id, du, au)
    return {"tournois": tournois, "participants": participants, "evenements": evenements, "venus": venus, "coups_de_main": mains,
            "trajets": trajets, "passagers": passagers, "visiteurs": visiteurs}


def _connue(cursor, club_id: int, saison: str) -> bool:
    bornes = [d.isoformat() for d in ent.bornes(saison)]
    return any(_nombres(cursor, f"SELECT COUNT(*) FROM {table} WHERE club_id = ? AND date BETWEEN ? AND ?", club_id, *bornes)[0]
               for table in ("seances", "rencontres", "evenements"))


@router.get("/admin/bilan")
def bilan_de_saison(saison: Optional[str] = Query(None, pattern=r"^\d{4}-\d{4}$"), u: dict = Depends(exiger("bureau"))):
    """Saison en cours (jusqu'à aujourd'hui) ou précédente, si l'app la connaît : l'assemblée peut avoir lieu en septembre."""
    t = ent.maintenant()
    courante = ent.saison(t.date())
    a = int(courante[:4])
    saison = saison or courante
    du, fin = ent.bornes(saison)
    if saison != courante:
        t = dt.datetime.combine(fin, dt.time(23, 59), ent.PARIS)
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        choix = [courante, *(s for s in (f"{a - 1}-{a}",) if _connue(cursor, u["club_id"], s))]
        if saison not in choix:
            raise HTTPException(status_code=404, detail="Bilan de la saison en cours ou de la précédente seulement.")
        phases = _championnat(cursor, u["club_id"], saison)
        return {"saison": saison, "saisons": choix, "club": club_public(cursor, u["club_id"])["nom"],
                "au": t.date().isoformat(), "maj": smartping.etat(cursor)["dernier_succes"],
                "licencies": _licencies(cursor, u["club_id"]) if saison == courante else None,
                "entrainements": _entrainements(cursor, u["club_id"], du, t), "championnat": phases,
                "vie": _vie_du_club(cursor, u["club_id"], du.isoformat(), t.date().isoformat())}
    finally:
        conn.close()
