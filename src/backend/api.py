"""API REST de PingMaster (FastAPI).

Documentation interactive générée automatiquement : /docs (Swagger UI) et /redoc.
Référence détaillée des routes : docs/api_endpoints.md.
"""
import itertools
import math
import os
import re
import string
from contextlib import asynccontextmanager
from typing import Dict, List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from database import INTEGRITY_ERRORS, IS_PG, get_db_connection, initialiser_db, insert


@asynccontextmanager
async def lifespan(_app: FastAPI):
    print("Démarrage du serveur : vérification de la base de données...")
    initialiser_db()
    yield


app = FastAPI(title="PingMaster API", version="1.1.0", lifespan=lifespan)

# Autorise l'application mobile et la version web (Expo) à appeler l'API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def rows(cursor) -> List[dict]:
    """Convertit le résultat d'une requête en liste de dictionnaires (identique SQLite / PostgreSQL)."""
    return [dict(r) for r in cursor.fetchall()]


def one(cursor) -> Optional[dict]:
    r = cursor.fetchone()
    return dict(r) if r else None


# ---------------------------------------------------------------------------
# Barème officiel FFTT de calcul des points (coefficient 1)
# ---------------------------------------------------------------------------
# (écart minimum, gain victoire normale, perte défaite normale,
#  gain victoire anormale « perf », perte défaite anormale « contre »)
BAREME_FFTT = [
    (500, 0.0, 0.0, 40.0, 29.0),
    (400, 0.5, 0.0, 28.0, 20.0),
    (300, 1.0, 0.5, 22.0, 16.0),
    (200, 2.0, 1.0, 17.0, 12.5),
    (150, 3.0, 2.0, 13.0, 10.0),
    (100, 4.0, 3.0, 10.0, 8.0),
    (50, 5.0, 4.0, 8.0, 7.0),
    (25, 5.5, 4.5, 7.0, 6.0),
    (0, 6.0, 5.0, 6.0, 5.0),
]


def calculer_points_fftt(points_vainqueur: float, points_perdant: float):
    """Renvoie (points gagnés par le vainqueur, points perdus par le perdant).

    Victoire « normale » : le vainqueur avait autant ou plus de points que le perdant.
    Victoire « anormale » (perf / contre) : le vainqueur avait moins de points.
    """
    ecart = abs(points_vainqueur - points_perdant)
    anormale = points_vainqueur < points_perdant
    for minimum, gain_n, perte_n, gain_a, perte_a in BAREME_FFTT:
        if ecart >= minimum:
            return (gain_a, perte_a) if anormale else (gain_n, perte_n)
    return 0.0, 0.0


# ---------------------------------------------------------------------------
# Joueurs, matchs libres et statistiques
# ---------------------------------------------------------------------------
class JoueurInput(BaseModel):
    licence: Optional[str] = None
    nom: str = Field(min_length=1)
    prenom: str = Field(min_length=1)
    points: float = 500.0
    club: str = "Mon Club"


class MatchInput(BaseModel):
    nom_gagnant: str
    prenom_gagnant: str
    nom_perdant: str
    prenom_perdant: str


class PresenceModel(BaseModel):
    joueur_id: int
    date: str
    statut: str = "present"


@app.get("/")
def home():
    return {"status": "online", "version": app.version, "base": "PostgreSQL" if IS_PG else "SQLite"}


@app.get("/joueurs")
def get_tous_les_joueurs():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM joueurs ORDER BY points DESC, nom ASC")
    joueurs = rows(cursor)
    conn.close()
    return joueurs


@app.get("/joueur/{nom}")
def get_joueur_par_nom(nom: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM joueurs WHERE LOWER(nom) LIKE LOWER(?)", (f"%{nom}%",))
    joueur = one(cursor)
    conn.close()
    if joueur is None:
        raise HTTPException(status_code=404, detail="Joueur introuvable")
    return joueur


@app.post("/joueur/ajouter")
def ajouter_joueur(joueur: JoueurInput):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        nouvel_id = insert(
            cursor,
            "INSERT INTO joueurs (licence, nom, prenom, points, club) VALUES (?, ?, ?, ?, ?)",
            (joueur.licence, joueur.nom, joueur.prenom, joueur.points, joueur.club),
        )
        conn.commit()
    except INTEGRITY_ERRORS:
        conn.rollback()
        raise HTTPException(status_code=400, detail="Cette licence existe déjà.")
    finally:
        conn.close()
    return {"message": "Joueur ajouté !", "id": nouvel_id, "nom": joueur.nom}


def _trouver_joueur(cursor, nom: str, prenom: str):
    cursor.execute(
        "SELECT * FROM joueurs WHERE LOWER(nom) = LOWER(?) AND LOWER(prenom) = LOWER(?) ORDER BY id",
        (nom.strip(), prenom.strip()),
    )
    return one(cursor)


@app.post("/match")
def jouer_match(match: MatchInput):
    """Enregistre un match libre et met à jour le classement interne selon le barème FFTT."""
    conn = get_db_connection()
    cursor = conn.cursor()
    gagnant = _trouver_joueur(cursor, match.nom_gagnant, match.prenom_gagnant)
    perdant = _trouver_joueur(cursor, match.nom_perdant, match.prenom_perdant)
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
        "INSERT INTO matchs (gagnant_id, perdant_id, points_echanges, points_perdus) VALUES (?, ?, ?, ?)",
        (gagnant["id"], perdant["id"], gain, perte),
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


@app.get("/joueur/{id_joueur}/historique")
def get_historique_joueur(id_joueur: int):
    """Statistiques « Moneyball » d'un joueur à partir de ses matchs libres enregistrés."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM joueurs WHERE id = ?", (id_joueur,))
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


@app.post("/presences")
def noter_presence(data: PresenceModel):
    conn = get_db_connection()
    cursor = conn.cursor()
    # Un seul pointage par joueur et par jour : on met à jour s'il existe déjà
    cursor.execute("SELECT id FROM presences WHERE joueur_id = ? AND date = ?", (data.joueur_id, data.date))
    existe = cursor.fetchone()
    if existe:
        cursor.execute("UPDATE presences SET statut = ? WHERE id = ?", (data.statut, existe[0]))
    else:
        cursor.execute(
            "INSERT INTO presences (joueur_id, date, statut) VALUES (?, ?, ?)",
            (data.joueur_id, data.date, data.statut),
        )
    conn.commit()
    conn.close()
    return {"status": "noté"}


@app.get("/stats/assiduite")
def get_assiduite():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT j.id, j.nom, j.prenom,
               COUNT(p.id) AS total_seances,
               SUM(CASE WHEN p.statut = 'present' THEN 1 ELSE 0 END) AS presences_reelles
        FROM presences p
        JOIN joueurs j ON p.joueur_id = j.id
        GROUP BY j.id, j.nom, j.prenom
        ORDER BY presences_reelles DESC
    """)
    stats = cursor.fetchall()
    conn.close()
    resultat = []
    for joueur_id, nom, prenom, total, present in stats:
        present = int(present or 0)
        resultat.append({
            "joueur_id": joueur_id,
            "nom": f"{prenom} {nom}",
            "total": total,
            "present": present,
            "pourcentage": round(present / total * 100) if total else 0,
        })
    return resultat


# ---------------------------------------------------------------------------
# Vie du club : vestiaire (annonces) et événements
# ---------------------------------------------------------------------------
class PostModel(BaseModel):
    auteur: str = Field(min_length=1)
    titre: str = Field(min_length=1)
    contenu: str = Field(min_length=1)
    type: str = "info"


class EventModel(BaseModel):
    titre: str = Field(min_length=1)
    date: str
    heure: str = ""
    type: str = "entrainement"
    lieu: str = "Salle du Club"
    description: str = ""


def date_iso(valeur: str) -> str:
    """Normalise une date « JJ-MM-AAAA » (ou JJ/MM/AAAA) en « AAAA-MM-JJ » pour un tri correct."""
    m = re.match(r"^\s*(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})\s*$", valeur)
    return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}" if m else valeur.strip()


@app.post("/vestiaire")
def ajouter_post(post: PostModel):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO posts (auteur, titre, contenu, type) VALUES (?, ?, ?, ?)",
        (post.auteur, post.titre, post.contenu, post.type),
    )
    conn.commit()
    conn.close()
    return {"message": "Post publié !"}


@app.get("/vestiaire")
def lire_vestiaire():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM posts ORDER BY date DESC, id DESC")
    posts = rows(cursor)
    conn.close()
    return posts


@app.post("/evenements")
def ajouter_evenement(evt: EventModel):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO evenements (titre, date, heure, type, lieu, description) VALUES (?, ?, ?, ?, ?, ?)",
        (evt.titre, date_iso(evt.date), evt.heure, evt.type, evt.lieu, evt.description),
    )
    conn.commit()
    conn.close()
    return {"message": "Évènement ajouté !"}


@app.get("/evenements")
def lire_evenements():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM evenements ORDER BY date ASC, heure ASC")
    events = rows(cursor)
    conn.close()
    return events


# ---------------------------------------------------------------------------
# Tournois internes
# ---------------------------------------------------------------------------
class TournoiModel(BaseModel):
    nom: str = Field(min_length=1)
    nb_tables: int = Field(default=4, ge=1)


class InscriptionModel(BaseModel):
    tournoi_id: int
    joueur_id: Optional[int] = None
    nom_invite: Optional[str] = None
    points: int = 500


class ScoreModel(BaseModel):
    match_id: int
    score1: int = Field(ge=0)
    score2: int = Field(ge=0)


TABLEAU = "Tableau"
NOMS_TOURS = {1: "Finale", 2: "1/2", 4: "1/4", 8: "1/8", 16: "1/16", 32: "1/32", 64: "1/64"}


def nom_tour(nb_matchs: int) -> str:
    """Nom d'un tour d'après son nombre de matchs (1 -> Finale, 2 -> 1/2, 4 -> 1/4...)."""
    return NOMS_TOURS.get(nb_matchs, f"1/{nb_matchs}")


def tour_suivant(tour: str) -> str:
    nb = {v: k for k, v in NOMS_TOURS.items()}.get(tour, 2)
    return nom_tour(max(1, nb // 2))


def nombre_de_poules(nb_joueurs: int) -> int:
    """Poules de 3 ou 4 joueurs (une seule poule en dessous de 6 inscrits)."""
    return max(1, min(nb_joueurs // 3, len(string.ascii_uppercase)))


def ordre_tableau(taille: int) -> List[int]:
    """Numéros de têtes de série par emplacement d'un tableau standard.

    Ex. pour 8 places : [1, 8, 4, 5, 2, 7, 3, 6] -> 1 contre 8, 4 contre 5, etc.
    Les têtes de série 1 et 2 ne peuvent se rencontrer qu'en finale.
    """
    ordre = [1]
    while len(ordre) < taille:
        n = len(ordre) * 2
        ordre = [x for s in ordre for x in (s, n + 1 - s)]
    return ordre


def classer_poule(ids: List[int], points_depart: Dict[int, int], matchs: List[tuple]) -> List[int]:
    """Classement d'une poule selon les règles FFTT.

    1. nombre de victoires (équivalent aux points de partie FFTT quand toutes les parties sont jouées) ;
    2. en cas d'égalité : mini-classement sur les seules parties entre joueurs à égalité
       (victoires, puis quotient manches gagnées / manches perdues) ;
    3. en dernier recours : points de départ (classement) les plus élevés.
    """

    def bilan(groupe, parties):
        b = {p: [0, 0, 0] for p in groupe}  # victoires, manches gagnées, manches perdues
        for j1, j2, s1, s2 in parties:
            if j1 in b and j2 in b:
                b[j1][1] += s1
                b[j1][2] += s2
                b[j2][1] += s2
                b[j2][2] += s1
                b[j1 if s1 > s2 else j2][0] += 1
        return b

    def quotient(v):
        return v[1] / v[2] if v[2] else (math.inf if v[1] else 0)

    general = bilan(ids, matchs)
    ordre = sorted(ids, key=lambda p: -general[p][0])
    classement = []
    for _, groupe in itertools.groupby(ordre, key=lambda p: general[p][0]):
        groupe = list(groupe)
        if len(groupe) > 1:
            mini = bilan(groupe, matchs)
            groupe.sort(key=lambda p: (-mini[p][0], -quotient(mini[p]), -points_depart.get(p, 0), p))
        classement.extend(groupe)
    return classement


def _classements_poules(cursor, tournoi_id: int) -> Dict[str, List[int]]:
    cursor.execute(
        "SELECT id, poule, points_depart FROM participants_tournoi WHERE tournoi_id = ? AND poule IS NOT NULL",
        (tournoi_id,),
    )
    joueurs: Dict[str, List[int]] = {}
    points: Dict[int, int] = {}
    for p_id, poule, pts in cursor.fetchall():
        joueurs.setdefault(poule, []).append(p_id)
        points[p_id] = pts or 0
    cursor.execute(
        "SELECT poule, joueur1_id, joueur2_id, score1, score2 FROM matchs_tournoi "
        "WHERE tournoi_id = ? AND poule <> ? AND termine = ?",
        (tournoi_id, TABLEAU, True),
    )
    parties: Dict[str, List[tuple]] = {}
    for poule, j1, j2, s1, s2 in cursor.fetchall():
        parties.setdefault(poule, []).append((j1, j2, s1, s2))
    return {l: classer_poule(ids, points, parties.get(l, [])) for l, ids in joueurs.items()}


def _vainqueur(m: dict) -> Optional[int]:
    if m["joueur1_id"] is None:
        return m["joueur2_id"]
    if m["joueur2_id"] is None:
        return m["joueur1_id"]
    return m["joueur1_id"] if m["score1"] > m["score2"] else m["joueur2_id"]


def _matchs_tableau(cursor, tournoi_id: int) -> Dict[str, Dict[int, dict]]:
    cursor.execute(
        "SELECT * FROM matchs_tournoi WHERE tournoi_id = ? AND poule = ?",
        (tournoi_id, TABLEAU),
    )
    par_tour: Dict[str, Dict[int, dict]] = {}
    for m in rows(cursor):
        par_tour.setdefault(m["tour"], {})[m["ordre"]] = m
    return par_tour


def avancer_tableau(cursor, tournoi_id: int):
    """Qualifie automatiquement les vainqueurs pour le tour suivant.

    Le match n°k d'un tour est alimenté par les matchs 2k et 2k+1 du tour précédent.
    Quand la finale est jouée, le tournoi passe au statut « termine ».
    """
    par_tour = _matchs_tableau(cursor, tournoi_id)
    if not par_tour:
        return
    nb = max(len(m) for m in par_tour.values())
    nb = 2 ** math.ceil(math.log2(nb)) if nb > 1 else 1
    while nb > 1:
        tour, suivant = par_tour.get(nom_tour(nb), {}), nom_tour(nb // 2)
        for k in range(nb // 2):
            a, b = tour.get(2 * k), tour.get(2 * k + 1)
            if a and b and a["termine"] and b["termine"] and k not in par_tour.get(suivant, {}):
                insert(
                    cursor,
                    "INSERT INTO matchs_tournoi (tournoi_id, poule, joueur1_id, joueur2_id, tour, ordre, termine) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (tournoi_id, TABLEAU, _vainqueur(a), _vainqueur(b), suivant, k, False),
                )
        par_tour = _matchs_tableau(cursor, tournoi_id)
        nb //= 2
    finale = par_tour.get("Finale", {}).get(0)
    if finale and finale["termine"]:
        cursor.execute("UPDATE tournois SET status = 'termine' WHERE id = ?", (tournoi_id,))


def _tournoi(cursor, tournoi_id: int) -> dict:
    cursor.execute("SELECT * FROM tournois WHERE id = ?", (tournoi_id,))
    t = one(cursor)
    if not t:
        raise HTTPException(status_code=404, detail="Tournoi introuvable")
    return t


@app.post("/tournois")
def creer_tournoi(t: TournoiModel):
    conn = get_db_connection()
    cursor = conn.cursor()
    tournoi_id = insert(cursor, "INSERT INTO tournois (nom, nb_tables) VALUES (?, ?)", (t.nom, t.nb_tables))
    conn.commit()
    conn.close()
    return {"id": tournoi_id, "message": "Tournoi créé"}


@app.get("/tournois")
def get_tournois():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM tournois ORDER BY date DESC, id DESC")
    res = rows(cursor)
    conn.close()
    return res


@app.post("/tournois/inscription")
def inscrire_joueur(i: InscriptionModel):
    if i.joueur_id is None and not (i.nom_invite or "").strip():
        raise HTTPException(status_code=400, detail="Indiquer un membre du club ou le nom d'un invité.")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        if _tournoi(cursor, i.tournoi_id)["status"] != "inscription":
            raise HTTPException(status_code=409, detail="Les inscriptions de ce tournoi sont closes.")
        if i.joueur_id is not None:
            cursor.execute(
                "SELECT id FROM participants_tournoi WHERE tournoi_id = ? AND joueur_id = ?",
                (i.tournoi_id, i.joueur_id),
            )
            if cursor.fetchone():
                raise HTTPException(status_code=409, detail="Ce joueur est déjà inscrit.")
        cursor.execute(
            "INSERT INTO participants_tournoi (tournoi_id, joueur_id, nom_invite, points_depart) VALUES (?, ?, ?, ?)",
            (i.tournoi_id, i.joueur_id, (i.nom_invite or "").strip() or None, i.points),
        )
        conn.commit()
    finally:
        conn.close()
    return {"status": "Inscrit"}


@app.get("/tournois/{id}/participants")
def get_participants(id: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT pt.id, pt.nom_invite, j.nom, j.prenom, pt.points_depart
        FROM participants_tournoi pt
        LEFT JOIN joueurs j ON pt.joueur_id = j.id
        WHERE pt.tournoi_id = ?
        ORDER BY pt.points_depart DESC, pt.id ASC
    """, (id,))
    res = cursor.fetchall()
    conn.close()
    return [
        {"id": p_id, "nom": f"{prenom} {nom}" if nom else invite, "points": pts}
        for p_id, invite, nom, prenom, pts in res
    ]


@app.post("/tournois/{id}/generation")
def generer_poules(id: int):
    """Répartit les inscrits en poules (serpentin) et génère les rencontres (round-robin)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        if _tournoi(cursor, id)["status"] != "inscription":
            raise HTTPException(status_code=409, detail="Les poules de ce tournoi ont déjà été générées.")
        cursor.execute(
            "SELECT id FROM participants_tournoi WHERE tournoi_id = ? ORDER BY points_depart DESC, id ASC",
            (id,),
        )
        participants = [r[0] for r in cursor.fetchall()]
        if len(participants) < 2:
            raise HTTPException(status_code=400, detail="Il faut au moins 2 inscrits pour lancer le tournoi.")

        nb_poules = nombre_de_poules(len(participants))
        lettres = string.ascii_uppercase[:nb_poules]
        groupes: Dict[str, List[int]] = {l: [] for l in lettres}
        cursor.execute("DELETE FROM matchs_tournoi WHERE tournoi_id = ?", (id,))

        # Serpentin : A -> dernière poule, puis dernière poule -> A, etc.
        for rang, p_id in enumerate(participants):
            chapeau, pos = divmod(rang, nb_poules)
            lettre = lettres[pos if chapeau % 2 == 0 else nb_poules - 1 - pos]
            groupes[lettre].append(p_id)
            cursor.execute("UPDATE participants_tournoi SET poule = ? WHERE id = ?", (lettre, p_id))

        # Round-robin (méthode du cercle) : chaque joueur rencontre tous les autres une fois
        for lettre, ids in groupes.items():
            if len(ids) < 2:
                continue
            cercle = ids + ([None] if len(ids) % 2 else [])  # None = exempt du tour
            n = len(cercle)
            for tour in range(n - 1):
                for i in range(n // 2):
                    p1, p2 = cercle[i], cercle[n - 1 - i]
                    if p1 is not None and p2 is not None:
                        cursor.execute(
                            "INSERT INTO matchs_tournoi (tournoi_id, poule, joueur1_id, joueur2_id, tour, termine) "
                            "VALUES (?, ?, ?, ?, ?, ?)",
                            (id, lettre, p1, p2, str(tour + 1), False),
                        )
                cercle.insert(1, cercle.pop())

        cursor.execute("UPDATE tournois SET status = 'poules' WHERE id = ?", (id,))
        conn.commit()
    finally:
        conn.close()
    return {"status": "Poules générées", "nb_poules": nb_poules}


@app.post("/tournois/{id}/cloture-poules")
def cloturer_poules(id: int):
    """Clôt la phase de poules : 2 qualifiés par poule et génération du tableau final."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        if _tournoi(cursor, id)["status"] != "poules":
            raise HTTPException(status_code=409, detail="Le tournoi n'est pas en phase de poules.")
        cursor.execute(
            "SELECT COUNT(*) FROM matchs_tournoi WHERE tournoi_id = ? AND poule <> ? AND termine = ?",
            (id, TABLEAU, False),
        )
        restants = cursor.fetchone()[0]
        if restants:
            raise HTTPException(status_code=400, detail=f"{restants} match(s) de poule reste(nt) à jouer.")

        classements = _classements_poules(cursor, id)
        lettres = sorted(classements)
        premiers = [classements[l][0] for l in lettres if classements[l]]
        seconds = [classements[l][1] for l in lettres if len(classements[l]) >= 2]
        nb_qualifies = len(premiers) + len(seconds)
        if nb_qualifies < 2:
            raise HTTPException(status_code=400, detail="Pas assez de qualifiés pour former un tableau.")

        # Taille du tableau : puissance de 2 immédiatement supérieure ; places restantes = exempts
        taille = 2 ** math.ceil(math.log2(nb_qualifies))
        place_de = {seed: slot for slot, seed in enumerate(ordre_tableau(taille))}
        places: List[Optional[int]] = [None] * taille
        prises = [False] * taille

        # 1) Premiers de poule = têtes de série (A1 = n°1, B1 = n°2, ...)
        for rang, p in enumerate(premiers, start=1):
            places[place_de[rang]] = p
            prises[place_de[rang]] = True
        # 2) Exempts placés face aux meilleures têtes de série
        for seed in range(nb_qualifies + 1, taille + 1):
            prises[place_de[seed]] = True
        # 3) Deuxièmes de poule : dans la moitié de tableau opposée à leur premier de poule
        libres = [s for s in range(taille) if not prises[s]]
        moitie = taille // 2
        for rang, p in enumerate(seconds, start=1):
            place_premier = place_de[rang]
            libres.sort(key=lambda s: ((s < moitie) == (place_premier < moitie), s))
            choix = next((s for s in libres if s ^ 1 != place_premier), libres[0])
            places[choix] = p
            libres.remove(choix)

        cursor.execute("DELETE FROM matchs_tournoi WHERE tournoi_id = ? AND poule = ?", (id, TABLEAU))
        premier_tour = nom_tour(taille // 2)
        for k in range(taille // 2):
            j1, j2 = places[2 * k], places[2 * k + 1]
            exempt = j1 is None or j2 is None  # le joueur présent est qualifié d'office (3-0)
            cursor.execute(
                "INSERT INTO matchs_tournoi (tournoi_id, poule, joueur1_id, joueur2_id, tour, ordre, score1, score2, termine) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (id, TABLEAU, j1, j2, premier_tour, k, 3 if j2 is None else 0, 3 if j1 is None else 0, exempt),
            )
        cursor.execute("UPDATE tournois SET status = 'tableau' WHERE id = ?", (id,))
        avancer_tableau(cursor, id)
        conn.commit()
    finally:
        conn.close()
    return {"status": "Tableau généré", "qualifies": nb_qualifies, "taille": taille, "exempts": taille - nb_qualifies}


@app.get("/tournois/{id}/poules")
def get_poules_display(id: int):
    """Poules (joueurs classés + matchs) et tableau final, regroupés par clé (« A », « B »..., « Tableau »)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT pt.id, pt.poule, pt.nom_invite, j.nom, j.prenom, pt.points_depart
        FROM participants_tournoi pt
        LEFT JOIN joueurs j ON pt.joueur_id = j.id
        WHERE pt.tournoi_id = ? AND pt.poule IS NOT NULL
    """, (id,))
    joueurs = {r[0]: r for r in cursor.fetchall()}
    classements = _classements_poules(cursor, id)
    cursor.execute("""
        SELECT m.id, m.poule,
               p1.nom_invite, j1.nom, j1.prenom,
               p2.nom_invite, j2.nom, j2.prenom,
               m.score1, m.score2, m.termine, m.tour, m.joueur1_id, m.joueur2_id
        FROM matchs_tournoi m
        LEFT JOIN participants_tournoi p1 ON m.joueur1_id = p1.id
        LEFT JOIN joueurs j1 ON p1.joueur_id = j1.id
        LEFT JOIN participants_tournoi p2 ON m.joueur2_id = p2.id
        LEFT JOIN joueurs j2 ON p2.joueur_id = j2.id
        WHERE m.tournoi_id = ?
        ORDER BY m.ordre, m.id
    """, (id,))
    matchs = cursor.fetchall()
    conn.close()

    resultat: Dict[str, dict] = {}
    for lettre in sorted(classements):
        resultat[lettre] = {"joueurs": [], "matchs": []}
        for rang, p_id in enumerate(classements[lettre], start=1):
            _, _, invite, nom, prenom, pts = joueurs[p_id]
            resultat[lettre]["joueurs"].append(
                {"id": p_id, "nom": f"{prenom} {nom}" if nom else invite, "points": pts, "rang": rang}
            )
    for m_id, lettre, inv1, n1, p1, inv2, n2, p2, s1, s2, term, tour, j1_id, j2_id in matchs:
        resultat.setdefault(lettre, {"joueurs": [], "matchs": []})["matchs"].append({
            "id": m_id,
            "j1": "Exempté" if j1_id is None else (f"{p1} {n1}" if n1 else inv1),
            "j2": "Exempté" if j2_id is None else (f"{p2} {n2}" if n2 else inv2),
            "s1": s1,
            "s2": s2,
            "termine": bool(term),
            "tour": tour,
        })
    return resultat


@app.post("/tournois/match")
def update_match_score(data: ScoreModel):
    """Enregistre le score d'un match de poule ou de tableau (qualification automatique en tableau)."""
    if data.score1 == data.score2:
        raise HTTPException(status_code=400, detail="Un match ne peut pas se terminer sur une égalité.")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT * FROM matchs_tournoi WHERE id = ?", (data.match_id,))
        m = one(cursor)
        if not m:
            raise HTTPException(status_code=404, detail="Match introuvable")
        if m["joueur1_id"] is None or m["joueur2_id"] is None:
            raise HTTPException(status_code=400, detail="Un match avec exempt ne se saisit pas.")
        statut = _tournoi(cursor, m["tournoi_id"])["status"]
        en_tableau = m["poule"] == TABLEAU
        if (en_tableau and statut not in ("tableau", "termine")) or (not en_tableau and statut != "poules"):
            raise HTTPException(status_code=409, detail="Ce match ne peut plus être modifié.")

        suivant = None
        if en_tableau and m["tour"] != "Finale":
            cursor.execute(
                "SELECT * FROM matchs_tournoi WHERE tournoi_id = ? AND poule = ? AND tour = ? AND ordre = ?",
                (m["tournoi_id"], TABLEAU, tour_suivant(m["tour"]), m["ordre"] // 2),
            )
            suivant = one(cursor)
            if suivant and suivant["termine"]:
                raise HTTPException(status_code=409, detail="Le match suivant a déjà été joué : correction impossible.")

        cursor.execute(
            "UPDATE matchs_tournoi SET score1 = ?, score2 = ?, termine = ? WHERE id = ?",
            (data.score1, data.score2, True, data.match_id),
        )
        if en_tableau:
            if suivant:  # correction d'un score : on remplace le qualifié dans le match suivant
                gagnant = m["joueur1_id"] if data.score1 > data.score2 else m["joueur2_id"]
                colonne = "joueur1_id" if m["ordre"] % 2 == 0 else "joueur2_id"
                cursor.execute(f"UPDATE matchs_tournoi SET {colonne} = ? WHERE id = ?", (gagnant, suivant["id"]))
            avancer_tableau(cursor, m["tournoi_id"])
        conn.commit()
    finally:
        conn.close()
    return {"status": "Score enregistré"}


# ---------------------------------------------------------------------------
# Messagerie interne
# ---------------------------------------------------------------------------
class MessageModel(BaseModel):
    club_id: int = 1
    auteur: str = Field(min_length=1, max_length=80)
    contenu: str = Field(min_length=1, max_length=2000)


@app.post("/chat")
def envoyer_message(msg: MessageModel):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO messages (club_id, auteur, contenu) VALUES (?, ?, ?)",
        (msg.club_id, msg.auteur.strip(), msg.contenu.strip()),
    )
    conn.commit()
    conn.close()
    return {"status": "envoyé"}


@app.get("/chat/{club_id}")
def lire_chat(club_id: int):
    """Les 50 derniers messages du club, du plus ancien au plus récent."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT * FROM (
            SELECT id, club_id, auteur, contenu, date FROM messages
            WHERE club_id = ? ORDER BY id DESC LIMIT 50
        ) derniers ORDER BY id ASC
    """, (club_id,))
    msgs = rows(cursor)
    conn.close()
    return msgs


# ---------------------------------------------------------------------------
# Scores en direct (scoreboard)
# ---------------------------------------------------------------------------
# Stockage en mémoire : les lives sont éphémères par nature (perdus au redémarrage du serveur).
live_matches: Dict[str, dict] = {}

# Données de démonstration du bloc « International (WTT) » : désactivées par défaut,
# activables avec la variable d'environnement WTT_DEMO=1 (aucune source WTT n'est branchée).
WTT_DEMO = [
    {"id": "wtt1", "joueur1": "Joueur A", "joueur2": "Joueur B", "score": "2 - 1", "statut": "Démonstration"},
    {"id": "wtt2", "joueur1": "Joueur C", "joueur2": "Joueur D", "score": "0 - 0", "statut": "Démonstration"},
]


class LiveUpdateModel(BaseModel):
    match_id: str
    joueur1: str
    joueur2: str
    score1: int = Field(ge=0)
    score2: int = Field(ge=0)
    set1: int = Field(ge=0)
    set2: int = Field(ge=0)
    service: int = Field(ge=1, le=2)


@app.get("/lives")
def get_lives():
    return {
        "club": list(live_matches.values()),
        "wtt": WTT_DEMO if os.getenv("WTT_DEMO") == "1" else [],
    }


@app.post("/lives/update")
def update_live(data: LiveUpdateModel):
    live_matches[data.match_id] = data.model_dump()
    return {"status": "ok"}


@app.delete("/lives/{match_id}")
def stop_live(match_id: str):
    live_matches.pop(match_id, None)
    return {"status": "stopped"}
