"""Joueurs, matchs libres et statistiques individuelles."""
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from database import INTEGRITY_ERRORS, get_db_connection, insert, one, rows
from fftt import calculer_points_fftt
from securite import exiger, utilisateur_courant

router = APIRouter(dependencies=[Depends(utilisateur_courant)])

CHAMPS = "id, licence, nom, prenom, points, club, sexe, categorie, type_licence, actif"


class JoueurInput(BaseModel):
    licence: Optional[str] = None
    nom: str = Field(min_length=1)
    prenom: str = Field(min_length=1)
    points: float = 500.0
    club: Optional[str] = None
    sexe: Optional[str] = None
    categorie: Optional[str] = None
    type_licence: Optional[Literal["traditionnelle", "promotionnelle", "loisir"]] = None


class MatchInput(BaseModel):
    nom_gagnant: str
    prenom_gagnant: str
    nom_perdant: str
    prenom_perdant: str


def _fiche(j: dict) -> dict:
    j["actif"] = bool(j["actif"])
    return j


@router.get("/joueurs")
def get_tous_les_joueurs(u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        f"SELECT {CHAMPS} FROM joueurs WHERE club_id = ? AND actif = 1 ORDER BY points DESC, nom ASC",
        (u["club_id"],),
    )
    joueurs = [_fiche(j) for j in rows(cursor)]
    conn.close()
    return joueurs


@router.get("/joueur/{nom}")
def get_joueur_par_nom(nom: str, u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        f"SELECT {CHAMPS} FROM joueurs WHERE club_id = ? AND actif = 1 AND LOWER(nom) LIKE LOWER(?) ORDER BY id",
        (u["club_id"], f"%{nom}%"),
    )
    joueur = one(cursor)
    conn.close()
    if joueur is None:
        raise HTTPException(status_code=404, detail="Joueur introuvable")
    return _fiche(joueur)


@router.post("/joueur/ajouter")
def ajouter_joueur(joueur: JoueurInput, u: dict = Depends(exiger("bureau"))):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        club = joueur.club
        if not club:
            cursor.execute("SELECT nom FROM club WHERE id = ?", (u["club_id"],))
            club = cursor.fetchone()[0]
        nouvel_id = insert(
            cursor,
            "INSERT INTO joueurs (club_id, licence, nom, prenom, points, club, sexe, categorie, type_licence) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (u["club_id"], joueur.licence, joueur.nom, joueur.prenom, joueur.points, club,
             joueur.sexe, joueur.categorie, joueur.type_licence),
        )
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
    gagnant = _trouver_joueur(cursor, u["club_id"], match.nom_gagnant, match.prenom_gagnant)
    perdant = _trouver_joueur(cursor, u["club_id"], match.nom_perdant, match.prenom_perdant)
    if not gagnant or not perdant:
        conn.close()
        manquant = f"{match.prenom_gagnant} {match.nom_gagnant}" if not gagnant else f"{match.prenom_perdant} {match.nom_perdant}"
        raise HTTPException(status_code=404, detail=f"Joueur introuvable : {manquant}")
    if gagnant["id"] == perdant["id"]:
        conn.close()
        raise HTTPException(status_code=400, detail="Un joueur ne peut pas jouer contre lui-même.")

    pts_g, pts_p = gagnant["points"] or 0, perdant["points"] or 0
    gain, perte = calculer_points_fftt(pts_g, pts_p)
    new_g, new_p = round(pts_g + gain, 2), round(pts_p - perte, 2)

    cursor.execute("UPDATE joueurs SET points = ? WHERE id = ?", (new_g, gagnant["id"]))
    cursor.execute("UPDATE joueurs SET points = ? WHERE id = ?", (new_p, perdant["id"]))
    cursor.execute(
        "INSERT INTO matchs (club_id, gagnant_id, perdant_id, points_echanges, points_perdus) VALUES (?, ?, ?, ?, ?)",
        (u["club_id"], gagnant["id"], perdant["id"], gain, perte),
    )
    conn.commit()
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
    if not joueur:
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
