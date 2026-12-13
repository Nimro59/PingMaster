"""API REST de PingMaster (FastAPI).

Documentation interactive : /docs et /redoc, en développement seulement (fermées en production).
Référence détaillée des routes : docs/api_endpoints.md. Protections HTTP (en-têtes, CORS, débit, tailles) : protections.py.
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

import protections
from database import IS_PG, initialiser_db
from routers import (accueil, auth, championnat, chat, club, documents, dossiers, evenements, groupes, joueurs, journal,
                     licencies, lives, notifications, photos, salle, seances, signalements, sondages, taches, tenues, tournois,
                     vestiaire)
from securite import journaliser


@asynccontextmanager
async def lifespan(_app: FastAPI):
    protections.verifier_environnement()
    print("Démarrage du serveur : vérification de la base de données...")
    initialiser_db()
    yield


FERMEE = {"docs_url": None, "redoc_url": None, "openapi_url": None}
app = FastAPI(title="PingMaster API", version="1.12.0", lifespan=lifespan, **(FERMEE if protections.PRODUCTION else {}))

# Du plus intérieur au plus extérieur : les refus (413, 429) portent ainsi les en-têtes CORS et de sécurité
app.add_middleware(protections.TailleCorps)
app.add_middleware(protections.Debit)
app.add_middleware(
    CORSMiddleware,
    allow_origins=protections.origines(),
    allow_origin_regex=protections.ORIGINES_LOCALES,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["Retry-After"],
    max_age=600,
)
app.add_middleware(protections.EnTetes)


@app.exception_handler(RequestValidationError)
async def requete_invalide(_request: Request, e: RequestValidationError):
    """422 sans l'écho des valeurs reçues : ni mot de passe renvoyé tel quel, ni nombre infini (illisible en JSON : 500)."""
    return JSONResponse({"detail": [{k: v for k, v in x.items() if k in ("type", "loc", "msg")} for x in e.errors()]},
                        status_code=422)


@app.exception_handler(Exception)
async def erreur_interne(request: Request, e: Exception):
    """Erreur imprévue : réponse générique ; le journal ne garde que le type de l'erreur (un message SQL peut contenir
    des données personnelles)."""
    print(f"[api] erreur interne {type(e).__name__} : {request.method} {request.scope['path']}")
    await run_in_threadpool(journaliser, "erreur_interne", request, detail=type(e).__name__)
    return JSONResponse({"detail": "Erreur interne du serveur."}, status_code=500)


@app.get("/")
def home():
    """Réveil et contrôle de santé ; en production, ni version ni moteur de base."""
    if protections.PRODUCTION:
        return {"status": "online"}
    return {"status": "online", "version": app.version, "base": "PostgreSQL" if IS_PG else "SQLite"}


for module in (auth, club, joueurs, licencies, groupes, seances, championnat, vestiaire, evenements, tournois, chat, lives,
               notifications, taches, accueil, documents, dossiers, tenues, sondages, signalements, photos, salle, journal):
    app.include_router(module.router)
