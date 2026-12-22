"""Joueurs : liste, classement du club, fiche et statistiques individuelles.
Les champs renvoyés suivent comptes.Regard (licences, assiduité des mineurs, joueurs inactifs). Points, classement et
progression viennent de la FFTT (smartping.py), d'après le numéro de licence ; fftt_id ouvre la fiche FFTT publique."""
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

import entrainements as ent
import smartping
from comptes import horodatage, regard
from database import INTEGRITY_ERRORS, get_db_connection, one, rows, verrou_club
from fftt import IDENT, Phase, clt, est_classe, phase_de
from import_licencies import cle_licence
from routers import licencies
from securite import exiger, utilisateur_courant

router = APIRouter(dependencies=[Depends(utilisateur_courant)])

CHAMPS = "id, licence, nom, prenom, club, sexe, categorie, type_licence, actif"
INTROUVABLE = "Joueur introuvable"


class JoueurInput(BaseModel):
    licence: Optional[str] = Field(None, max_length=20)
    nom: str = Field(min_length=1, max_length=100)
    prenom: str = Field(min_length=1, max_length=100)
    club: Optional[str] = Field(None, max_length=100)
    sexe: Optional[str] = Field(None, max_length=40)
    categorie: Optional[str] = Field(None, max_length=40)
    type_licence: Optional[Literal["competition", "loisir", "non_licencie"]] = None



def phase_json(p: Phase) -> dict:
    return {"saison": p.saison, "numero": p.numero, "debut": p.debut.isoformat(), "fin": p.fin.isoformat()}


def par_points(j: dict):
    """Joueurs sans points en dernier."""
    return (j["points"] is None, -(j["points"] or 0))


def _sportif(cursor, club_id: int, joueurs: List[dict]) -> Optional[str]:
    """Données FFTT de chaque joueur : points, classé ou non, classement (points officiels de la phase), progression
    depuis le début de la phase, sur le mois et sur la saison, identifiant de la fiche FFTT (licence validée cette saison).
    Renvoie la date de réception, None si les données sont indisponibles."""
    par_licence, recu = smartping.officiels(cursor, club_id)
    for j in joueurs:
        o = par_licence.get(cle_licence(j["licence"])) if j["licence"] else None
        j["points"] = o["points"] if o else None
        classe = est_classe(j)
        j.update(classe=classe, clt=o["clt"] if o and classe else (clt(j["points"]) if classe else None),
                 **{k: o[k] if o and classe else None for k in ("progression", "mois", "saison")},
                 fftt_id=o["id"] if o and o["actif"] else None)
    return recu


@router.get("/joueurs")
def get_tous_les_joueurs(u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        vue = regard(cursor, u)
        cursor.execute(f"SELECT {CHAMPS} FROM joueurs WHERE club_id = ? AND actif = 1 ORDER BY nom ASC", (u["club_id"],))
        joueurs = [licencies.fiche(j) for j in rows(cursor)]
        smartping.avec_points(cursor, u["club_id"], joueurs)
        return [vue.filtrer(j) for j in sorted(joueurs, key=par_points)]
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
        res = licencies.fiche(joueur)
        smartping.avec_points(cursor, u["club_id"], [res])
        return regard(cursor, u).filtrer(res)
    finally:
        conn.close()


@router.get("/classement")
def get_classement(u: dict = Depends(utilisateur_courant)):
    """Joueurs actifs du club par points (sans points en dernier), avec la progression de la phase en cours.
    classe = false : non-licencié, licence loisir ou points inconnus (hors classement par points). maj : réception
    des données FFTT (None : indisponibles)."""
    phase = phase_de(licencies.aujourdhui())
    club_id = u["club_id"]
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        vue = regard(cursor, u)
        cursor.execute("SELECT id, licence, nom, prenom, categorie, sexe, type_licence, actif FROM joueurs "
                       "WHERE club_id = ? AND actif = 1 ORDER BY LOWER(nom), LOWER(prenom), id", (club_id,))
        joueurs = rows(cursor)
        maj = _sportif(cursor, club_id, joueurs)
        stats = ent.assiduites(cursor, club_id)
    finally:
        conn.close()
    return {
        "phase": phase_json(phase),
        "maj": maj,
        "joueurs": [vue.filtrer({
            **{k: j[k] for k in ("id", "nom", "prenom", "points", "categorie", "sexe", "classe", "clt", "progression",
                                 "mois", "saison", "fftt_id")},
            "assiduite": stats.get(j["id"]),
        }) for j in sorted(joueurs, key=par_points)],
    }


@router.get("/joueurs/{joueur_id}")
def get_fiche(joueur_id: int, u: dict = Depends(utilisateur_courant)):
    """Fiche d'un joueur : points, classement, rang parmi les classés, progression (FFTT), assiduité, tournois joués,
    équipes de la saison (rencontres jouées dans chacune). Historique et parties : fiche FFTT (fftt_id)."""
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
        cursor.execute("SELECT id, licence, type_licence, actif FROM joueurs WHERE club_id = ? AND actif = 1", (club_id,))
        actifs = rows(cursor)
        maj = _sportif(cursor, club_id, actifs + [j])
        classes = [r["points"] for r in actifs if r["classe"]]
        cursor.execute("""
            SELECT t.id, t.nom, t.date, t.status, pt.place
            FROM participants_tournoi pt JOIN tournois t ON t.id = pt.tournoi_id
            WHERE (pt.joueur_id = ? OR pt.joueur2_id = ?) AND t.club_id = ?
            ORDER BY t.date DESC, t.id DESC
        """, (joueur_id, joueur_id, club_id))
        tournois = [{**t, "date": horodatage(t["date"])} for t in rows(cursor)]
        assiduite, presences = ent.assiduite_de(cursor, club_id, joueur_id)
        equipes = _equipes(cursor, club_id, joueur_id)
    finally:
        conn.close()
    return vue.filtrer({
        **licencies.fiche(j),
        "rang": 1 + sum(p > j["points"] for p in classes) if j["classe"] else None,
        "phase": phase_json(phase),
        "maj": maj,
        "assiduite": assiduite,
        "presences": presences,
        "tournois": tournois,
        "equipes": equipes,
    })


@router.get("/face-a-face")
def parties_internes(a: str = Query(pattern=IDENT), b: str = Query(pattern=IDENT), u: dict = Depends(utilisateur_courant)):
    """Parties de deux joueurs du club l'un contre l'autre dans ses tournois internes (simples, hors forfaits), vues du
    premier : complément, réservé aux membres, de la page publique /public/duel (mêmes identifiants FFTT)."""
    club_id = u["club_id"]
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        par_licence, _ = smartping.officiels(cursor, club_id)
        licences = {o["id"]: k for k, o in par_licence.items() if o["id"] in (a, b)}
        cursor.execute("SELECT id, licence FROM joueurs WHERE club_id = ? AND actif = 1 AND licence IS NOT NULL", (club_id,))
        joueurs = {cle_licence(r[1]): r[0] for r in cursor.fetchall()}
        ja, jb = (joueurs.get(licences.get(x)) for x in (a, b))
        if ja is None or jb is None or ja == jb:
            return {"parties": []}
        cursor.execute("""SELECT t.nom, t.jour, t.date, m.score1, m.score2, p1.joueur_id FROM matchs_tournoi m
            JOIN tournois t ON t.id = m.tournoi_id JOIN participants_tournoi p1 ON p1.id = m.joueur1_id
            JOIN participants_tournoi p2 ON p2.id = m.joueur2_id
            WHERE t.club_id = ? AND COALESCE(t.double, 0) = 0 AND m.termine = ? AND COALESCE(m.forfait, 0) = 0
              AND ((p1.joueur_id = ? AND p2.joueur_id = ?) OR (p1.joueur_id = ? AND p2.joueur_id = ?))
            ORDER BY t.date DESC, m.id DESC""", (club_id, True, ja, jb, jb, ja))
        parties = rows(cursor)
    finally:
        conn.close()

    def vue(m: dict) -> dict:
        score = [m["score1"], m["score2"]] if m["joueur_id"] == ja else [m["score2"], m["score1"]]
        return {"tournoi": m["nom"], "date": m["jour"] or horodatage(m["date"])[:10], "score": score,
                "victoire": score[0] > score[1]}
    return {"parties": [vue(m) for m in parties]}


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
                                           club=joueur.club, sexe=joueur.sexe,
                                           categorie=joueur.categorie, type_licence=joueur.type_licence)
        conn.commit()
    except INTEGRITY_ERRORS:
        conn.rollback()
        raise HTTPException(status_code=400, detail="Cette licence existe déjà.")
    finally:
        conn.close()
    return {"message": "Joueur ajouté !", "id": nouvel_id, "nom": joueur.nom}


RETIRE = "Les matchs libres ne sont plus enregistrés : les points des joueurs viennent de la FFTT."


@router.post("/match", status_code=410)
def jouer_match():
    """Retirée au lot 7 (le calculateur de points prévu est abandonné) : un match libre modifiait les points sans
    valeur officielle. La table matchs garde les anciens matchs."""
    raise HTTPException(status_code=410, detail=RETIRE)


@router.get("/joueur/{id_joueur}/historique", status_code=410)
def get_historique_joueur(id_joueur: int):
    """Statistiques des matchs libres, retirées avec eux au lot 7."""
    raise HTTPException(status_code=410, detail=RETIRE)
