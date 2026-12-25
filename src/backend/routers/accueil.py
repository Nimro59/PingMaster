"""Accueil « Aujourd'hui » (lot 7) : ce qu'il reste à faire, prochaine convocation, prochaine rencontre, équipes du club
(lot 14) et non-lus, en une seule requête (le serveur gratuit met une cinquantaine de secondes à se réveiller : une requête
de moins compte)."""
from fastapi import APIRouter, Depends

import canaux
import criterium
import entraide
import entrainements as ent
import push
import suivi_fftt
from comptes import sans_main
from database import get_db_connection
from routers import championnat, dossiers, essais, reprise, salle, signalements, sondages, vestiaire
from securite import a_le_role, utilisateur_courant

router = APIRouter()


@router.get("/accueil")
def lire_accueil(u: dict = Depends(utilisateur_courant)):
    """À faire : dispos, convocations à confirmer, réponses attendues à l'agenda, droit à l'image à donner, dossiers
    incomplets (une fois le suivi de la saison commencé par le bureau), sondages ouverts sans réponse, signalements
    ouverts et visiteurs à accueillir (encadrement), main de mes joueurs à dire (doubles), saison prochaine (quand le
    bureau le demande). entraide : la prochaine liste où il manque quelqu'un. Points FFTT de mes joueurs, critérium
    fédéral (prochain tour, places du club au dernier tour) : d'après le cache seul."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        champ = championnat.accueil(cursor, u)
        cursor.execute("""SELECT COUNT(*) FROM evenements e WHERE e.club_id = ? AND e.reponse = 1
            AND COALESCE(e.statut, 'prevu') <> 'annule' AND e.date >= ? AND NOT EXISTS (
                SELECT 1 FROM reponses_evenement r WHERE r.evenement_id = e.id AND r.utilisateur_id = ?)""",
                       (u["club_id"], push.maintenant().date().isoformat(), u["id"]))
        agenda = cursor.fetchone()[0]
        licencies = dossiers.mes_licencies(cursor, u)
        vus = canaux.visibles(cursor, u)
        messages = sum(canaux.non_lus(cursor, u, [c["id"] for c in vus]).values())
        matchs = canaux.non_lus_matchs(cursor, u)
        canaux.marquer_recus(cursor, u)
        conn.commit()
        annonces = vestiaire.nouveaux(cursor, u)
        a_voter = sondages.a_repondre(cursor, u)
        jeu = sans_main(cursor, u)
        aide = entraide.accueil(cursor, u, champ["siennes"])
        saison = reprise.a_repondre(cursor, u)
        encadre = a_le_role(u, "entraineur")
        signales = signalements.ouverts(cursor, u["club_id"]) if encadre else 0
        visiteurs = essais.a_accueillir(cursor, u["club_id"]) if encadre else 0
        etat_salle, cle = salle.etat_du_jour(cursor, u["club_id"]), salle.annonceur(u)
        viennent = ent.nb_viennent(cursor, u["club_id"]) if cle else 0
        crit = criterium.accueil(cursor)
        points = suivi_fftt.mes_points(cursor, u)
    finally:
        conn.close()
    return {
        "a_faire": {"dispos": champ["dispos"], "convocations": champ["convocations"], "agenda": agenda,
                    "image": sum(1 for x in licencies if x["repondre"] and x["image"] is None),
                    "dossier": sum(1 for x in licencies if x["dossier"] and not x["dossier"]["complet"]),
                    "sondages": a_voter, "signalements": signales, "jeu": jeu, "reprise": saison,
                    "essais": visiteurs},
        "convocation": champ["convocation"],
        "rencontre": champ["rencontre"],
        "equipes": champ["equipes"],
        "non_lus": {"annonces": annonces, "messages": messages, "matchs": matchs},
        "salle": {"etat": etat_salle, "annoncer": cle, "viennent": viennent},
        "entraide": aide,
        "criterium": crit,
        "points": points,
    }
