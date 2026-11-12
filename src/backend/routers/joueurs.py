"""Joueurs : liste, classement du club, fiche, matchs libres et statistiques individuelles.
Les champs renvoyés suivent comptes.Regard (licences, assiduité des mineurs, joueurs inactifs)."""
from collections import defaultdict
from typing import Dict, List, Literal, Optional, Tuple

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

import entrainements as ent
from comptes import horodatage, regard
from database import INTEGRITY_ERRORS, get_db_connection, one, rows, verrou_club
from fftt import Phase, arrondi, calculer_points_fftt, clt, est_classe, phase_de, points_par_phase, progression
from routers import licencies
from securite import exiger, utilisateur_courant

router = APIRouter(dependencies=[Depends(utilisateur_courant)])

CHAMPS = "id, licence, nom, prenom, points, club, sexe, categorie, type_licence, actif"
PAR_POINTS = "points IS NULL, points DESC"  # joueurs sans points en dernier, sur les deux moteurs
INTROUVABLE = "Joueur introuvable"
NON_CLASSE = "Joueur sans points (non classé) : match non enregistré."


class JoueurInput(BaseModel):
    licence: Optional[str] = None
    nom: str = Field(min_length=1)
    prenom: str = Field(min_length=1)
    points: float = 500.0
    club: Optional[str] = None
    sexe: Optional[str] = None
    categorie: Optional[str] = None
    type_licence: Optional[Literal["competition", "loisir", "non_licencie"]] = None


class MatchInput(BaseModel):
    nom_gagnant: str
    prenom_gagnant: str
    nom_perdant: str
    prenom_perdant: str


def _phase(p: Phase) -> dict:
    return {"saison": p.saison, "numero": p.numero, "debut": p.debut.isoformat(), "fin": p.fin.isoformat()}


def _historiques(cursor, club_id: int, joueur_id: Optional[int] = None) -> Dict[int, List[Tuple[str, float]]]:
    """[(date, points)] de chaque joueur, triés par date."""
    filtre, params = (" AND joueur_id = ?", (club_id, joueur_id)) if joueur_id is not None else ("", (club_id,))
    cursor.execute(f"SELECT joueur_id, date, points FROM points_historique WHERE club_id = ?{filtre} ORDER BY date, id",
                   params)
    res: Dict[int, List[Tuple[str, float]]] = defaultdict(list)
    for jid, jour, points in cursor.fetchall():
        res[jid].append((jour, round(points, 2)))
    return res


def _sportif(j: dict, historique: List[Tuple[str, float]], phase: Phase) -> dict:
    """Classement et progression de la phase, seulement pour un joueur classé (sinon vides)."""
    classe = est_classe(j)
    prog = progression(arrondi(j["points"]), historique, phase.debut) if classe else None
    return {"classe": classe, "clt": clt(arrondi(j["points"])) if classe else None,
            "progression": prog[0] if prog else None, "depuis": prog[1] if prog else None}


@router.get("/joueurs")
def get_tous_les_joueurs(u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        vue = regard(cursor, u)
        cursor.execute(
            f"SELECT {CHAMPS} FROM joueurs WHERE club_id = ? AND actif = 1 ORDER BY {PAR_POINTS}, nom ASC",
            (u["club_id"],),
        )
        return [vue.filtrer(licencies.fiche(j)) for j in rows(cursor)]
    finally:
        conn.close()


@router.get("/joueur/{nom}")
def get_joueur_par_nom(nom: str, u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            f"SELECT {CHAMPS} FROM joueurs WHERE club_id = ? AND actif = 1 AND LOWER(nom) LIKE LOWER(?) ORDER BY id",
            (u["club_id"], f"%{nom}%"),
        )
        joueur = one(cursor)
        if joueur is None:
            raise HTTPException(status_code=404, detail=INTROUVABLE)
        return regard(cursor, u).filtrer(licencies.fiche(joueur))
    finally:
        conn.close()


@router.get("/classement")
def get_classement(u: dict = Depends(utilisateur_courant)):
    """Joueurs actifs du club par points (sans points en dernier), avec la progression de la phase en cours.
    classe = false : non-licencié, licence loisir ou points inconnus (hors classement par points)."""
    phase = phase_de(licencies.aujourdhui())
    club_id = u["club_id"]
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        vue = regard(cursor, u)
        cursor.execute(
            "SELECT id, nom, prenom, points, categorie, sexe, type_licence, actif FROM joueurs "
            f"WHERE club_id = ? AND actif = 1 ORDER BY {PAR_POINTS}, LOWER(nom), LOWER(prenom), id",
            (club_id,),
        )
        joueurs = rows(cursor)
        historiques = _historiques(cursor, club_id)
        stats = ent.assiduites(cursor, club_id)
        cursor.execute("SELECT date FROM imports WHERE club_id = ? ORDER BY id DESC LIMIT 1", (club_id,))
        maj = cursor.fetchone()
    finally:
        conn.close()
    return {
        "phase": _phase(phase),
        "maj": maj[0] if maj else None,
        "joueurs": [vue.filtrer({
            "id": j["id"], "nom": j["nom"], "prenom": j["prenom"], "points": arrondi(j["points"]),
            "categorie": j["categorie"], "sexe": j["sexe"], **_sportif(j, historiques.get(j["id"], []), phase),
            "assiduite": stats.get(j["id"]),
        }) for j in joueurs],
    }


@router.get("/joueurs/{joueur_id}")
def get_fiche(joueur_id: int, u: dict = Depends(utilisateur_courant)):
    """Fiche d'un joueur : points, classement, rang parmi les classés, progression, une valeur par phase,
    historique des points, assiduité, tournois joués, équipes de la saison (rencontres jouées dans chacune)."""
    phase = phase_de(licencies.aujourdhui())
    club_id = u["club_id"]
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(f"SELECT {CHAMPS} FROM joueurs WHERE id = ? AND club_id = ?", (joueur_id, club_id))
        j = one(cursor)
        vue = regard(cursor, u)
        if not j or not vue.voit_fiche(j):
            raise HTTPException(status_code=404, detail=INTROUVABLE)
        historique = _historiques(cursor, club_id, joueur_id)[joueur_id]
        cursor.execute("SELECT points, type_licence, actif FROM joueurs WHERE club_id = ? AND actif = 1", (club_id,))
        classes = [arrondi(r["points"]) for r in rows(cursor) if est_classe(r)]
        cursor.execute("""
            SELECT t.id, t.nom, t.date, t.status, pt.place
            FROM participants_tournoi pt JOIN tournois t ON t.id = pt.tournoi_id
            WHERE (pt.joueur_id = ? OR pt.joueur2_id = ?) AND t.club_id = ?
            ORDER BY t.date DESC, t.id DESC
        """, (joueur_id, joueur_id, club_id))
        tournois = [{**t, "date": horodatage(t["date"])} for t in rows(cursor)]
        assiduite = ent.assiduites(cursor, club_id, joueur_id).get(joueur_id)
        equipes = _equipes(cursor, club_id, joueur_id)
    finally:
        conn.close()
    sportif = _sportif(j, historique, phase)
    points = arrondi(j["points"])
    return vue.filtrer({
        **licencies.fiche(j), **sportif,
        "rang": 1 + sum(p > points for p in classes) if sportif["classe"] else None,
        "phase": _phase(phase),
        "phases": points_par_phase(historique),
        "historique": [{"date": d, "points": p} for d, p in historique],
        "assiduite": assiduite,
        "tournois": tournois,
        "equipes": equipes,
    })


def _equipes(cursor, club_id: int, joueur_id: int) -> List[dict]:
    """Équipes de la saison en cours : celles de son effectif et celles où il a joué (remplacement)."""
    saison = ent.saison(ent.aujourdhui())
    cursor.execute("""
        SELECT e.id, e.nom, e.phase, e.division, e.numero, e.championnat, MAX(ej.titulaire) AS titulaire,
               COUNT(DISTINCT CASE WHEN r.statut = 'jouee' AND c.statut <> 'decline' THEN r.id END) AS rencontres
        FROM equipes e
        LEFT JOIN equipe_joueurs ej ON ej.equipe_id = e.id AND ej.joueur_id = ?
        LEFT JOIN rencontres r ON r.equipe_id = e.id
        LEFT JOIN compositions c ON c.rencontre_id = r.id AND c.joueur_id = ?
        WHERE e.club_id = ? AND e.saison = ? AND (ej.joueur_id IS NOT NULL OR c.joueur_id IS NOT NULL)
        GROUP BY e.id, e.nom, e.phase, e.division, e.numero, e.championnat
        ORDER BY e.phase, e.championnat DESC, e.numero
    """, (joueur_id, joueur_id, club_id, saison))
    return [{"id": e["id"], "nom": e["nom"], "phase": e["phase"], "division": e["division"],
             "titulaire": None if e["titulaire"] is None else bool(e["titulaire"]), "rencontres": e["rencontres"]}
            for e in rows(cursor)]


@router.post("/joueur/ajouter")
def ajouter_joueur(joueur: JoueurInput, u: dict = Depends(exiger("bureau"))):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        verrou_club(cursor, u["club_id"])
        nouvel_id = licencies.creer_joueur(cursor, u["club_id"], joueur.nom, joueur.prenom, licence=joueur.licence,
                                           points=joueur.points, club=joueur.club, sexe=joueur.sexe,
                                           categorie=joueur.categorie, type_licence=joueur.type_licence)
        conn.commit()
    except INTEGRITY_ERRORS:
        conn.rollback()
        raise HTTPException(status_code=400, detail="Cette licence existe déjà.")
    finally:
        conn.close()
    return {"message": "Joueur ajouté !", "id": nouvel_id, "nom": joueur.nom}


def _trouver_joueur(cursor, club_id: int, nom: str, prenom: str):
    cursor.execute(
        "SELECT * FROM joueurs WHERE club_id = ? AND actif = 1 AND LOWER(nom) = LOWER(?) AND LOWER(prenom) = LOWER(?) "
        "ORDER BY id",
        (club_id, nom.strip(), prenom.strip()),
    )
    return one(cursor)


@router.post("/match")
def jouer_match(match: MatchInput, u: dict = Depends(exiger("entraineur"))):
    """Enregistre un match libre et met à jour le classement interne selon le barème FFTT."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        verrou_club(cursor, u["club_id"])
        gagnant = _trouver_joueur(cursor, u["club_id"], match.nom_gagnant, match.prenom_gagnant)
        perdant = _trouver_joueur(cursor, u["club_id"], match.nom_perdant, match.prenom_perdant)
        if not gagnant or not perdant:
            manquant = (f"{match.prenom_gagnant} {match.nom_gagnant}" if not gagnant
                        else f"{match.prenom_perdant} {match.nom_perdant}")
            raise HTTPException(status_code=404, detail=f"Joueur introuvable : {manquant}")
        if gagnant["id"] == perdant["id"]:
            raise HTTPException(status_code=400, detail="Un joueur ne peut pas jouer contre lui-même.")
        if gagnant["points"] is None or perdant["points"] is None:
            raise HTTPException(status_code=409, detail=NON_CLASSE)

        pts_g, pts_p = arrondi(gagnant["points"]), arrondi(perdant["points"])
        gain, perte = calculer_points_fftt(pts_g, pts_p)
        new_g, new_p = round(pts_g + gain, 2), round(pts_p - perte, 2)

        cursor.execute("UPDATE joueurs SET points = ? WHERE id = ?", (new_g, gagnant["id"]))
        cursor.execute("UPDATE joueurs SET points = ? WHERE id = ?", (new_p, perdant["id"]))
        cursor.execute(
            "INSERT INTO matchs (club_id, gagnant_id, perdant_id, points_echanges, points_perdus) VALUES (?, ?, ?, ?, ?)",
            (u["club_id"], gagnant["id"], perdant["id"], gain, perte),
        )
        conn.commit()
    finally:
        conn.close()
    return {
        "message": "Match enregistré avec succès !",
        "details": {
            "gagnant": f"{gagnant['prenom']} {gagnant['nom']} ({pts_g} -> {new_g})",
            "perdant": f"{perdant['prenom']} {perdant['nom']} ({pts_p} -> {new_p})",
            "points_echanges": gain,
            "points_perdus": perte,
        },
    }


@router.get("/joueur/{id_joueur}/historique")
def get_historique_joueur(id_joueur: int, u: dict = Depends(utilisateur_courant)):
    """Statistiques « Moneyball » d'un joueur à partir de ses matchs libres enregistrés."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM joueurs WHERE id = ? AND club_id = ?", (id_joueur, u["club_id"]))
    joueur = one(cursor)
    if not joueur or not regard(cursor, u).voit_fiche(joueur):
        conn.close()
        raise HTTPException(status_code=404, detail="Joueur inconnu")
    cursor.execute(
        "SELECT * FROM matchs WHERE gagnant_id = ? OR perdant_id = ? ORDER BY date DESC, id DESC",
        (id_joueur, id_joueur),
    )
    matchs = rows(cursor)
    conn.close()

    points_actuels = joueur["points"] or 0
    victoires, best_perf, worst_contre = 0, 0.0, 0.0
    courbe = [{"match": "Actuel", "points": points_actuels}]
    pts_temp = points_actuels
    # On remonte le temps : avant une victoire le joueur avait moins de points, avant une défaite il en avait plus
    for m in matchs:
        if m["gagnant_id"] == id_joueur:
            victoires += 1
            gain = m["points_echanges"] or 0
            best_perf = max(best_perf, gain)
            pts_temp -= gain
            resultat = "Victoire"
        else:
            perte = m["points_perdus"] if m.get("points_perdus") is not None else (m["points_echanges"] or 0)
            worst_contre = max(worst_contre, perte)
            pts_temp += perte
            resultat = "Défaite"
        courbe.append({"match": resultat, "points": round(pts_temp, 2)})

    total = len(matchs)
    return {
        "stats": {
            "total_matchs": total,
            "victoires": victoires,
            "defaites": total - victoires,
            "ratio": round(victoires / total * 100) if total else 0,
            "best_perf": round(best_perf, 1),
            "worst_contre": round(worst_contre, 1),
        },
        "courbe": courbe[::-1],  # ordre chronologique
    }
