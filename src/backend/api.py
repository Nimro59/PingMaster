"""API REST de PingMaster (FastAPI).

Documentation interactive générée automatiquement : /docs (Swagger UI) et /redoc.
Référence détaillée des routes : docs/api_endpoints.md.
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from database import IS_PG, initialiser_db
from routers import (accueil, auth, championnat, chat, club, documents, dossiers, evenements, groupes, joueurs,
                     licencies, lives, notifications, photos, salle, seances, signalements, sondages, taches, tenues, tournois,
                     vestiaire)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    print("Démarrage du serveur : vérification de la base de données...")
    initialiser_db()
    yield


app = FastAPI(title="PingMaster API", version="1.11.0", lifespan=lifespan)

# Ajouté avant CORS, donc à l'intérieur : ses refus (413, 411) portent aussi les en-têtes CORS
app.add_middleware(licencies.LimiteEnvoi)
# Autorise l'application mobile et la version web (Expo) à appeler l'API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def home():
    return {"status": "online", "version": app.version, "base": "PostgreSQL" if IS_PG else "SQLite"}


for module in (auth, club, joueurs, licencies, groupes, seances, championnat, vestiaire, evenements, tournois, chat, lives,
               notifications, taches, accueil, documents, dossiers, tenues, sondages, signalements, photos, salle):
    app.include_router(module.router)
