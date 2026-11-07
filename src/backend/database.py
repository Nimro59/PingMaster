"""Connexion à la base de données et schéma de PingMaster.

Fonctionnement hybride :
- variable d'environnement DATABASE_URL absente  -> SQLite (fichier local pingpong.db, développement)
- variable d'environnement DATABASE_URL présente -> PostgreSQL (production, ex. Neon.tech)
"""
import os
import sqlite3

try:
    import psycopg2
    from psycopg2.extras import DictCursor
except ImportError:  # développement local sans pilote PostgreSQL installé
    psycopg2 = None

DATABASE_URL = os.getenv("DATABASE_URL")
IS_PG = bool(DATABASE_URL)
SQLITE_PATH = os.getenv(
    "SQLITE_PATH",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "pingpong.db"),
)

# Erreurs d'intégrité (contrainte UNIQUE, clé étrangère...) des deux moteurs
INTEGRITY_ERRORS = (sqlite3.IntegrityError,) + ((psycopg2.IntegrityError,) if psycopg2 else ())


class PostgresWrapper:
    """Rend une connexion psycopg2 compatible avec le code écrit pour sqlite3.

    - convertit les marqueurs « ? » (SQLite) en « %s » (psycopg2) ;
    - utilise DictCursor : accès aux colonnes par nom (row["nom"]) et par index (row[0]).
    """

    def __init__(self, conn):
        self.conn = conn

    def cursor(self):
        cursor = self.conn.cursor(cursor_factory=DictCursor)
        original_execute = cursor.execute

        def execute_wrapper(query, vars=None):
            # « % » littéral échappé avant de convertir les marqueurs de paramètres
            return original_execute(query.replace("%", "%%").replace("?", "%s"), vars)

        cursor.execute = execute_wrapper
        return cursor

    def commit(self):
        self.conn.commit()

    def rollback(self):
        self.conn.rollback()

    def close(self):
        self.conn.close()


def get_db_connection():
    """Ouvre une connexion vers PostgreSQL (production) ou SQLite (développement)."""
    if IS_PG:
        if psycopg2 is None:
            raise RuntimeError("DATABASE_URL est définie mais psycopg2 n'est pas installé.")
        return PostgresWrapper(psycopg2.connect(DATABASE_URL))
    conn = sqlite3.connect(SQLITE_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def insert(cursor, query, params=()):
    """Exécute un INSERT et renvoie l'identifiant créé, quel que soit le moteur."""
    if IS_PG:
        cursor.execute(query + " RETURNING id", params)
        return cursor.fetchone()[0]
    cursor.execute(query, params)
    return cursor.lastrowid


def _schema():
    pk = "SERIAL PRIMARY KEY" if IS_PG else "INTEGER PRIMARY KEY AUTOINCREMENT"
    false = "FALSE" if IS_PG else "0"
    return [
        f"""CREATE TABLE IF NOT EXISTS joueurs (
            id {pk},
            licence TEXT UNIQUE,
            nom TEXT NOT NULL,
            prenom TEXT NOT NULL,
            points REAL DEFAULT 500.0,
            club TEXT DEFAULT 'Mon Club'
        )""",
        f"""CREATE TABLE IF NOT EXISTS presences (
            id {pk},
            joueur_id INTEGER REFERENCES joueurs(id),
            date TEXT,
            statut TEXT
        )""",
        f"""CREATE TABLE IF NOT EXISTS posts (
            id {pk},
            date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            auteur TEXT NOT NULL,
            titre TEXT NOT NULL,
            contenu TEXT NOT NULL,
            type TEXT DEFAULT 'info'
        )""",
        f"""CREATE TABLE IF NOT EXISTS evenements (
            id {pk},
            titre TEXT NOT NULL,
            date TEXT NOT NULL,
            heure TEXT NOT NULL,
            type TEXT DEFAULT 'entrainement',
            lieu TEXT DEFAULT 'Salle du Club',
            description TEXT
        )""",
        f"""CREATE TABLE IF NOT EXISTS matchs (
            id {pk},
            date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            gagnant_id INTEGER REFERENCES joueurs(id),
            perdant_id INTEGER REFERENCES joueurs(id),
            points_echanges REAL,
            points_perdus REAL
        )""",
        f"""CREATE TABLE IF NOT EXISTS tournois (
            id {pk},
            nom TEXT NOT NULL,
            date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            status TEXT DEFAULT 'inscription',
            nb_tables INTEGER DEFAULT 4
        )""",
        f"""CREATE TABLE IF NOT EXISTS participants_tournoi (
            id {pk},
            tournoi_id INTEGER REFERENCES tournois(id),
            joueur_id INTEGER NULL REFERENCES joueurs(id),
            nom_invite TEXT NULL,
            points_depart INTEGER DEFAULT 500,
            poule TEXT
        )""",
        f"""CREATE TABLE IF NOT EXISTS matchs_tournoi (
            id {pk},
            tournoi_id INTEGER REFERENCES tournois(id),
            poule TEXT,
            joueur1_id INTEGER NULL,
            joueur2_id INTEGER NULL,
            score1 INTEGER DEFAULT 0,
            score2 INTEGER DEFAULT 0,
            termine BOOLEAN DEFAULT {false},
            tour TEXT,
            ordre INTEGER
        )""",
        f"""CREATE TABLE IF NOT EXISTS messages (
            id {pk},
            club_id INTEGER DEFAULT 1,
            auteur TEXT NOT NULL,
            contenu TEXT NOT NULL,
            date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
    ]


# Mises à niveau des bases créées avec d'anciennes versions du schéma.
# Chaque instruction est tentée indépendamment : un échec signifie simplement
# qu'elle a déjà été appliquée (colonne existante, etc.).
MIGRATIONS = [
    "ALTER TABLE joueurs ADD COLUMN licence TEXT",
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_joueurs_licence ON joueurs(licence)",
    "ALTER TABLE messages ADD COLUMN club_id INTEGER DEFAULT 1",
    "ALTER TABLE messages ADD COLUMN contenu TEXT",
    "UPDATE messages SET contenu = texte WHERE contenu IS NULL",
    "ALTER TABLE messages ALTER COLUMN texte DROP NOT NULL",
    "ALTER TABLE matchs ADD COLUMN points_perdus REAL",
    "ALTER TABLE matchs_tournoi ADD COLUMN ordre INTEGER",
]


def initialiser_db():
    """Crée les tables manquantes puis applique les migrations (appelée au démarrage de l'API).

    Chaque instruction est validée séparément : sous PostgreSQL, une erreur
    invalide toute la transaction en cours (InFailedSqlTransaction), d'où le
    rollback systématique en cas d'échec.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    for query in _schema():
        try:
            cursor.execute(query)
            conn.commit()
        except Exception as e:
            conn.rollback()
            print(f"[initialiser_db] Erreur lors de la création d'une table : {e}")
    for query in MIGRATIONS:
        try:
            cursor.execute(query)
            conn.commit()
        except Exception:
            conn.rollback()
    conn.close()
    print(f"Base de données initialisée ({'PostgreSQL' if IS_PG else 'SQLite'}).")


if __name__ == "__main__":
    initialiser_db()
