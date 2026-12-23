"""Tâches planifiées, lancées chaque jour par le workflow GitHub « Tâches quotidiennes ».

Variable d'environnement, relue à chaque appel :
- TASKS_TOKEN : secret partagé avec le workflow (en-tête X-Tasks-Token), 32 caractères au moins.
"""
import hmac
import os
from typing import Optional

from fastapi import APIRouter, Header, HTTPException, Request

import championnat
import criterium
import entrainements
import equipes_fftt
import push
import smartping
import suivi_fftt
import vie
import journal
from routers import licencies
from securite import journaliser, noter_echec, verifier_limite

router = APIRouter()

MIN_SECRET = 32


@router.post("/taches/quotidiennes")
def taches_quotidiennes(request: Request, x_tasks_token: Optional[str] = Header(default=None)):
    """Séances des 8 prochaines semaines, rappels du championnat (dispos à J-7 et J-3, veille des rencontres) et de
    l'agenda (veille), anonymisation des joueurs inactifs depuis 3 saisons, messages privés et de match de plus d'un an, reçus
    en attente, tickets de plus de 24 h, appareils inutiles, réponses FFTT de plus de 24 h, registre des licenciés tenu par
    la FFTT (FFTT_REGISTRE=1), équipes et calendrier du championnat d'après la FFTT, avec le cache du jour (classements,
    feuilles) ; critérium fédéral (repères, tours dans l'agenda, rappel de la veille, résultats) ; points FFTT du mois à
    chaque joueur.
    La réponse s'affiche dans le journal GitHub : elle ne contient que des compteurs. Idempotente."""
    secret = (os.getenv("TASKS_TOKEN") or "").strip()
    # Indispensable : compare_digest(b"", b"") vaut vrai, un en-tête vide ouvrirait la route
    if len(secret) < MIN_SECRET:
        raise HTTPException(status_code=503, detail="Tâches indisponibles : TASKS_TOKEN absente ou trop courte.")
    verifier_limite(request, famille="tache")
    # Sur des octets : sur des str, compare_digest lève une erreur dès qu'un caractère n'est pas ASCII
    if not hmac.compare_digest((x_tasks_token or "").strip().encode(), secret.encode()):
        noter_echec(request, famille="tache")
        journaliser("tache_refusee", request)
        raise HTTPException(status_code=401, detail="Jeton de tâche invalide.")
    try:
        journal.purger()
        with smartping.renouveler():
            return {"seances_creees": entrainements.generer_clubs(), **championnat.rappels(),
                    "rappels_agenda": vie.rappels_agenda(), "anonymises": vie.anonymiser(),
                    "messages_effaces": vie.purger_messages(), **push.quotidien(),
                    "fftt_purges": smartping.purger(), **_registre(), **equipes_fftt.quotidien(),
                    **criterium.quotidien(), **suivi_fftt.quotidien()}
    except Exception as e:
        # Comme les tâches de fond : la classe seulement, le message pourrait contenir un jeton
        print(f"[notif] échec de la tâche quotidienne : {type(e).__name__}")
        raise HTTPException(status_code=500, detail="Échec de la tâche quotidienne.") from None


def _registre() -> dict:
    """Une FFTT indisponible ne fait pas échouer les autres tâches."""
    if not smartping.registre():
        return {}
    try:
        return {"fftt_registre": licencies.synchroniser(1)}
    except smartping.Indisponible:
        return {"fftt_registre": "indisponible"}
