"""Scores en direct (scoreboard)."""
import os
import threading
from typing import Dict, Tuple

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from securite import a_le_role, utilisateur_courant

router = APIRouter(dependencies=[Depends(utilisateur_courant)])

# Stockage en mémoire, par club : les lives sont éphémères par nature (perdus au redémarrage du serveur).
# match_id -> (compte qui tient le direct, données diffusées)
live_matches: Dict[int, Dict[str, Tuple[int, dict]]] = {}
MAX_LIVES = 20
_verrou = threading.Lock()

# Données de démonstration du bloc « International (WTT) » : désactivées par défaut,
# activables avec la variable d'environnement WTT_DEMO=1 (aucune source WTT n'est branchée).
WTT_DEMO = [
    {"id": "wtt1", "joueur1": "Joueur A", "joueur2": "Joueur B", "score": "2 - 1", "statut": "Démonstration"},
    {"id": "wtt2", "joueur1": "Joueur C", "joueur2": "Joueur D", "score": "0 - 0", "statut": "Démonstration"},
]


class LiveUpdateModel(BaseModel):
    match_id: str = Field(min_length=1, max_length=64)
    joueur1: str = Field(max_length=80)
    joueur2: str = Field(max_length=80)
    score1: int = Field(ge=0)
    score2: int = Field(ge=0)
    set1: int = Field(ge=0)
    set2: int = Field(ge=0)
    service: int = Field(ge=1, le=2)


def _verifier_auteur(live, u: dict):
    """Seul le compte qui tient le direct, ou l'encadrement, le modifie ou l'arrête."""
    if live and live[0] != u["id"] and not a_le_role(u, "entraineur"):
        raise HTTPException(status_code=403, detail="Ce direct est tenu par un autre membre.")


@router.get("/lives")
def get_lives(u: dict = Depends(utilisateur_courant)):
    return {
        "club": [data for _, data in live_matches.get(u["club_id"], {}).values()],
        "wtt": WTT_DEMO if os.getenv("WTT_DEMO") == "1" else [],
    }


@router.post("/lives/update")
def update_live(data: LiveUpdateModel, u: dict = Depends(utilisateur_courant)):
    with _verrou:
        lives = live_matches.setdefault(u["club_id"], {})
        live = lives.get(data.match_id)
        _verifier_auteur(live, u)
        if live is None and len(lives) >= MAX_LIVES:
            del lives[next(iter(lives))]  # le direct démarré le plus tôt
        lives[data.match_id] = (live[0] if live else u["id"], data.model_dump())
    return {"status": "ok"}


@router.delete("/lives/{match_id}")
def stop_live(match_id: str, u: dict = Depends(utilisateur_courant)):
    with _verrou:
        lives = live_matches.get(u["club_id"], {})
        _verifier_auteur(lives.get(match_id), u)
        lives.pop(match_id, None)
    return {"status": "stopped"}
