"""API REST de PingMaster (FastAPI).

Documentation interactive générée automatiquement : /docs (Swagger UI) et /redoc.
Référence détaillée des routes : docs/api_endpoints.md.
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from database import IS_PG, initialiser_db
from routers import auth, chat, club, evenements, joueurs, lives, presences, tournois, vestiaire


@asynccontextmanager
async def lifespan(_app: FastAPI):
    print("Démarrage du serveur : vérification de la base de données...")
    initialiser_db()
    yield


app = FastAPI(title="PingMaster API", version="1.2.0", lifespan=lifespan)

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


for module in (auth, club, joueurs, presences, vestiaire, evenements, tournois, chat, lives):
    app.include_router(module.router)
