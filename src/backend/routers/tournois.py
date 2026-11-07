"""Tournois internes : inscriptions, poules, tableau final."""
import itertools
import math
import string
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from comptes import joueurs_rattaches
from database import get_db_connection, insert, one, rows
from securite import a_le_role, exiger, utilisateur_courant

router = APIRouter(dependencies=[Depends(utilisateur_courant)])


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


def _tournoi(cursor, tournoi_id: int, club_id: int) -> dict:
    cursor.execute("SELECT * FROM tournois WHERE id = ? AND club_id = ?", (tournoi_id, club_id))
    t = one(cursor)
    if not t:
        raise HTTPException(status_code=404, detail="Tournoi introuvable")
    return t


@router.post("/tournois")
def creer_tournoi(t: TournoiModel, u: dict = Depends(exiger("entraineur"))):
    conn = get_db_connection()
    cursor = conn.cursor()
    tournoi_id = insert(
        cursor, "INSERT INTO tournois (club_id, nom, nb_tables) VALUES (?, ?, ?)", (u["club_id"], t.nom, t.nb_tables)
    )
    conn.commit()
    conn.close()
    return {"id": tournoi_id, "message": "Tournoi créé"}


@router.get("/tournois")
def get_tournois(u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM tournois WHERE club_id = ? ORDER BY date DESC, id DESC", (u["club_id"],))
    res = rows(cursor)
    conn.close()
    return res


@router.post("/tournois/inscription")
def inscrire_joueur(i: InscriptionModel, u: dict = Depends(utilisateur_courant)):
    """Un membre inscrit lui-même ou ses enfants rattachés ; l'encadrement inscrit aussi des invités."""
    if i.joueur_id is None and not (i.nom_invite or "").strip():
        raise HTTPException(status_code=400, detail="Indiquer un membre du club ou le nom d'un invité.")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        if not a_le_role(u, "entraineur") and (
            (i.nom_invite or "").strip() or i.joueur_id not in joueurs_rattaches(cursor, u["id"])
        ):
            raise HTTPException(status_code=403, detail="Tu ne peux inscrire que toi ou tes enfants rattachés.")
        if _tournoi(cursor, i.tournoi_id, u["club_id"])["status"] != "inscription":
            raise HTTPException(status_code=409, detail="Les inscriptions de ce tournoi sont closes.")
        points = i.points
        if i.joueur_id is not None:
            cursor.execute("SELECT points FROM joueurs WHERE id = ? AND club_id = ?", (i.joueur_id, u["club_id"]))
            fiche = cursor.fetchone()
            if not fiche:
                raise HTTPException(status_code=404, detail="Licencié introuvable.")
            points = math.floor((fiche[0] or 0) + 0.5)  # points de la fiche, jamais ceux envoyés
            cursor.execute(
                "SELECT id FROM participants_tournoi WHERE tournoi_id = ? AND joueur_id = ?",
                (i.tournoi_id, i.joueur_id),
            )
            if cursor.fetchone():
                raise HTTPException(status_code=409, detail="Ce joueur est déjà inscrit.")
        cursor.execute(
            "INSERT INTO participants_tournoi (tournoi_id, joueur_id, nom_invite, points_depart) VALUES (?, ?, ?, ?)",
            (i.tournoi_id, i.joueur_id, (i.nom_invite or "").strip() or None, points),
        )
        conn.commit()
    finally:
        conn.close()
    return {"status": "Inscrit"}


@router.get("/tournois/{id}/participants")
def get_participants(id: int, u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        _tournoi(cursor, id, u["club_id"])
        cursor.execute("""
            SELECT pt.id, pt.joueur_id, pt.nom_invite, j.nom, j.prenom, pt.points_depart
            FROM participants_tournoi pt
            LEFT JOIN joueurs j ON pt.joueur_id = j.id
            WHERE pt.tournoi_id = ?
            ORDER BY pt.points_depart DESC, pt.id ASC
        """, (id,))
        res = cursor.fetchall()
    finally:
        conn.close()
    return [
        {"id": p_id, "joueur_id": j_id, "nom": f"{prenom} {nom}" if nom else invite, "points": pts}
        for p_id, j_id, invite, nom, prenom, pts in res
    ]


@router.post("/tournois/{id}/generation")
def generer_poules(id: int, u: dict = Depends(exiger("entraineur"))):
    """Répartit les inscrits en poules (serpentin) et génère les rencontres (round-robin)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        if _tournoi(cursor, id, u["club_id"])["status"] != "inscription":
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


@router.post("/tournois/{id}/cloture-poules")
def cloturer_poules(id: int, u: dict = Depends(exiger("entraineur"))):
    """Clôt la phase de poules : 2 qualifiés par poule et génération du tableau final."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        if _tournoi(cursor, id, u["club_id"])["status"] != "poules":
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


@router.get("/tournois/{id}/poules")
def get_poules_display(id: int, u: dict = Depends(utilisateur_courant)):
    """Poules (joueurs classés + matchs) et tableau final, regroupés par clé (« A », « B »..., « Tableau »)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        _tournoi(cursor, id, u["club_id"])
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
    finally:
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


@router.post("/tournois/match")
def update_match_score(data: ScoreModel, u: dict = Depends(exiger("entraineur"))):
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
        statut = _tournoi(cursor, m["tournoi_id"], u["club_id"])["status"]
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
