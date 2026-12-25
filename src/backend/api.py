"""API REST de PingMaster (FastAPI).

Documentation interactive : /docs et /redoc, en développement seulement (fermées en production).
Référence détaillée des routes : docs/api_endpoints.md. Protections HTTP (en-têtes, CORS, débit, tailles) : protections.py.
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

import horloge
import protections
from database import IS_PG, initialiser_db
from routers import (accueil, auth, bilan, championnat, chat, club, documents, dossiers, doubles, entraide, essais, evenements,
                     fftt, groupes, joueurs, journal, licencies, lives, notifications, photos, prevision, reprise, salle, salons,
                     seances, signalements, sondages, taches, tenues, tournois, vestiaire)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    protections.verifier_environnement()
    print("Démarrage du serveur : vérification de la base de données...")
    initialiser_db()
    horloge.demarrer()
    yield
    horloge.arreter()


FERMEE = {"docs_url": None, "redoc_url": None, "openapi_url": None}
app = FastAPI(title="PingMaster API", version="1.21.0", lifespan=lifespan, **(FERMEE if protections.PRODUCTION else {}))

# Du plus intérieur au plus extérieur : les refus (413, 429) et les erreurs 500 portent ainsi les en-têtes CORS et de
# sécurité, et un envoi de fichier refusé faute de place (TailleCorps) n'entame pas le débit du compte (Debit)
app.add_middleware(protections.Debit)
app.add_middleware(protections.TailleCorps)
app.add_middleware(protections.ErreurInterne)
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


@app.get("/")
def home():
    """Réveil et contrôle de santé ; en production, ni version ni moteur de base."""
    if protections.PRODUCTION:
        return {"status": "online"}
    return {"status": "online", "version": app.version, "base": "PostgreSQL" if IS_PG else "SQLite"}


for module in (auth, club, joueurs, licencies, groupes, seances, championnat, prevision, doubles, vestiaire, evenements, entraide,
               essais, tournois, chat, salons, lives, notifications, taches, accueil, documents, dossiers, reprise, bilan, tenues,
               sondages, signalements, photos, salle, journal, fftt):
    app.include_router(module.router)
