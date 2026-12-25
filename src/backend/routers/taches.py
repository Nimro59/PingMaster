"""Tâches lancées par le workflow GitHub « Réveil et tâches du jour » ; ce qu'elles font : horloge.py.

Variable d'environnement, relue à chaque appel :
- TASKS_TOKEN : secret partagé avec le workflow (en-tête X-Tasks-Token), 32 caractères au moins.
"""
import hmac
import os
from typing import Optional

from fastapi import APIRouter, Header, HTTPException, Query, Request

import horloge
from securite import journaliser, noter_echec, verifier_limite

router = APIRouter()

MIN_SECRET = 32


def _autoriser(request: Request, jeton: Optional[str]):
    secret = (os.getenv("TASKS_TOKEN") or "").strip()
    # Indispensable : compare_digest(b"", b"") vaut vrai, un en-tête vide ouvrirait la route
    if len(secret) < MIN_SECRET:
        raise HTTPException(status_code=503, detail="Tâches indisponibles : TASKS_TOKEN absente ou trop courte.")
    verifier_limite(request, famille="tache")
    # Sur des octets : sur des str, compare_digest lève une erreur dès qu'un caractère n'est pas ASCII
    if not hmac.compare_digest((jeton or "").strip().encode(), secret.encode()):
        noter_echec(request, famille="tache")
        journaliser("tache_refusee", request)
        raise HTTPException(status_code=401, detail="Jeton de tâche invalide.")


def _lancer(tache):
    try:
        return tache()
    except Exception as e:
        # Comme les tâches de fond : la classe seulement, le message pourrait contenir un jeton
        print(f"[notif] échec de la tâche quotidienne : {type(e).__name__}")
        raise HTTPException(status_code=500, detail="Échec de la tâche quotidienne.") from None


@router.post("/taches/tour")
def tour(request: Request, minutes: int = Query(0, ge=0, le=horloge.MAX_MINUTES),
         x_tasks_token: Optional[str] = Header(default=None)):
    """Appelée toutes les 3 heures : l'API lance les tâches du jour si elles sont dues. `minutes` : la garder éveillée."""
    _autoriser(request, x_tasks_token)
    if minutes:
        horloge.prolonger(minutes)
    taches = _lancer(horloge.taches_dues)
    fin = horloge.eveillee_jusqua()
    return {"eveillee_jusqua": fin and f"{fin:%d/%m %H:%M}", "taches": taches}


@router.post("/taches/quotidiennes")
def taches_quotidiennes(request: Request, x_tasks_token: Optional[str] = Header(default=None)):
    """Toutes les tâches du jour, tout de suite et sans condition d'heure. Idempotente."""
    _autoriser(request, x_tasks_token)
    return _lancer(horloge.quotidiennes)
