"""Connexion à la base de données et schéma de PingMaster.

Fonctionnement hybride :
- variable d'environnement DATABASE_URL absente  -> SQLite (fichier local pingpong.db, développement)
- variable d'environnement DATABASE_URL présente -> PostgreSQL (production, ex. Neon.tech)
"""
import os
import re
import sqlite3
import threading
import time
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional, Set, Tuple

try:
    import psycopg2
    from psycopg2.extras import DictCursor, execute_batch
except ImportError:  # développement local sans pilote PostgreSQL installé
    psycopg2 = None

DATABASE_URL = os.getenv("DATABASE_URL")
IS_PG = bool(DATABASE_URL)
# Chiffrement exigé vers PostgreSQL si l'adresse ne dit rien (libpq ferait sinon « prefer » : TLS facultatif)
PG_OPTIONS = {} if not DATABASE_URL or "sslmode=" in DATABASE_URL else {"sslmode": "require"}
SQLITE_PATH = os.getenv(
    "SQLITE_PATH",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "pingpong.db"),
)

# Erreurs d'intégrité (contrainte UNIQUE, clé étrangère...) des deux moteurs
INTEGRITY_ERRORS = (sqlite3.IntegrityError,) + ((psycopg2.IntegrityError,) if psycopg2 else ())

# Caractères qu'une base refuse dans un texte : NUL (PostgreSQL) et demi-caractère UTF-16 isolé (les deux moteurs)
REFUSES = re.compile("[\x00\ud800-\udfff]")


def nettoyer(v):
    """Paramètre de requête sans caractère refusé (remplacé par U+FFFD) : l'écriture aboutit au lieu de lever une
    erreur (ligne du journal perdue, erreur 500). Un texte valide n'en contient pas et reste identique."""
    if isinstance(v, str):
        return REFUSES.sub("\ufffd", v)
    if isinstance(v, tuple):
        return tuple(nettoyer(x) for x in v)
    if isinstance(v, list):
        return [nettoyer(x) for x in v]
    return v


class _CurseurSqlite(sqlite3.Cursor):
    def execute(self, sql, parametres=()):
        return super().execute(sql, nettoyer(parametres))

    def executemany(self, sql, suite):
        return super().executemany(sql, (nettoyer(p) for p in suite))


class _Sqlite(sqlite3.Connection):
    def cursor(self, factory=_CurseurSqlite):
        return super().cursor(factory)


class PostgresWrapper:
    """Rend une connexion psycopg2 compatible avec le code écrit pour sqlite3.

    - convertit les marqueurs « ? » (SQLite) en « %s » (psycopg2) ;
    - utilise DictCursor : accès aux colonnes par nom (row["nom"]) et par index (row[0]).
    """

    def __init__(self, conn, reprise: bool = False):
        self.conn = conn
        self.reprise = reprise  # reprise de la réserve et encore aucune requête réussie

    def cursor(self):
        return _Curseur(self)

    def remplacer(self) -> bool:
        """Connexion de la réserve coupée par le serveur avant sa première requête :
        remplacée par une neuve (aucune transaction en cours n'est perdue)."""
        if not (self.reprise and self.conn.closed):
            return False
        _fermer(self.conn)
        self.conn, self.reprise = psycopg2.connect(DATABASE_URL, **PG_OPTIONS), False
        return True

    def commit(self):
        self.conn.commit()

    def rollback(self):
        self.conn.rollback()

    def close(self):
        if self.conn is not None:
            conn, self.conn = self.conn, None
            _rendre(conn)


class _Curseur:
    """Curseur DictCursor de la connexion courante du PostgresWrapper."""

    def __init__(self, wrapper: PostgresWrapper):
        self._w = wrapper
        self._c = wrapper.conn.cursor(cursor_factory=DictCursor)

    def execute(self, query, vars=None):
        vars = nettoyer(vars)
        self._lancer(query, lambda c, q: c.execute(q, vars))

    def executemany(self, query, seq):
        """Envoi groupé : jusqu'à 1 000 instructions par aller-retour réseau."""
        seq = [nettoyer(p) for p in seq]
        self._lancer(query, lambda c, q: execute_batch(c, q, seq, page_size=1000))

    def _lancer(self, query, envoyer):
        # « % » littéral échappé avant de convertir les marqueurs de paramètres
        query = query.replace("%", "%%").replace("?", "%s")
        if self._c.connection is not self._w.conn:
            self._c = self._w.conn.cursor(cursor_factory=DictCursor)
        try:
            envoyer(self._c, query)
        except (psycopg2.OperationalError, psycopg2.InterfaceError):
            if not self._w.remplacer():
                raise
            self._c = self._w.conn.cursor(cursor_factory=DictCursor)
            envoyer(self._c, query)
        self._w.reprise = False

    def __getattr__(self, nom):
        return getattr(self._c, nom)


# Connexions PostgreSQL réutilisées : une requête authentifiée en ouvre deux (compte, puis route)
# et ouvrir une connexion TLS vers Neon coûte bien plus cher qu'une requête SQL.
MAX_LIBRES = 8
VERIFIER_APRES = 10.0  # secondes d'inactivité avant de vérifier la connexion (SELECT 1)
INACTIVITE_MAX = 60.0  # au-delà, connexion fermée : le serveur a pu la couper (Neon en veille)
_libres: List[Tuple[float, object]] = []
_verrou = threading.Lock()


def _vivante(conn) -> bool:
    try:
        with conn.cursor() as c:
            c.execute("SELECT 1")
        conn.rollback()
        return True
    except Exception:
        return False


def _prendre() -> Tuple[object, bool]:
    """(connexion, reprise de la réserve ?)"""
    while True:
        with _verrou:
            if not _libres:
                break
            depuis, conn = _libres.pop()
        inactif = time.monotonic() - depuis
        if not conn.closed and inactif < INACTIVITE_MAX and (inactif < VERIFIER_APRES or _vivante(conn)):
            return conn, True
        _fermer(conn)
    return psycopg2.connect(DATABASE_URL, **PG_OPTIONS), False


def _fermer(conn):
    try:
        conn.close()
    except Exception:
        pass


def _rendre(conn):
    """Remet la connexion à disposition, toujours sans transaction en cours."""
    try:
        if not conn.closed:
            conn.rollback()
            with _verrou:
                if len(_libres) < MAX_LIBRES:
                    _libres.append((time.monotonic(), conn))
                    return
    except Exception:
        pass
    _fermer(conn)


def get_db_connection():
    """Ouvre une connexion vers PostgreSQL (production) ou SQLite (développement)."""
    if IS_PG:
        if psycopg2 is None:
            raise RuntimeError("DATABASE_URL est définie mais psycopg2 n'est pas installé.")
        return PostgresWrapper(*_prendre())
    conn = sqlite3.connect(SQLITE_PATH, factory=_Sqlite)
    conn.row_factory = sqlite3.Row
    return conn


def insert(cursor, query, params=()):
    """Exécute un INSERT et renvoie l'identifiant créé, quel que soit le moteur."""
    if IS_PG:
        cursor.execute(query + " RETURNING id", params)
        return cursor.fetchone()[0]
    cursor.execute(query, params)
    return cursor.lastrowid


def verrou_club(cursor, club_id: int):
    """PostgreSQL : jusqu'à la fin de la transaction, les autres écritures sur les joueurs du club (import,
    modifications à la main, matchs) attendent. À prendre avant de lire les joueurs, toujours en premier
    (aucun interblocage). Sans objet sous SQLite (développement)."""
    if IS_PG:
        cursor.execute("SELECT id FROM club WHERE id = ? FOR UPDATE", (club_id,))


def rows(cursor) -> List[dict]:
    """Convertit le résultat d'une requête en liste de dictionnaires (identique SQLite / PostgreSQL)."""
    return [dict(r) for r in cursor.fetchall()]


def one(cursor) -> Optional[dict]:
    r = cursor.fetchone()
    return dict(r) if r else None


# ---------------------------------------------------------------------------
# Outils pour les migrations
# ---------------------------------------------------------------------------
def colonnes(cursor, table: str) -> Set[str]:
    """Noms des colonnes existantes d'une table."""
    if IS_PG:
        cursor.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND table_name = ?",
            (table,),
        )
        return {r[0] for r in cursor.fetchall()}
    cursor.execute(f"PRAGMA table_info({table})")
    return {r[1] for r in cursor.fetchall()}


def ajouter_colonne(cursor, table: str, definition: str):
    """Ajoute une colonne (ex. « club_id INTEGER DEFAULT 1 ») si elle n'existe pas encore."""
    if definition.split()[0] not in colonnes(cursor, table):
        cursor.execute(f"ALTER TABLE {table} ADD COLUMN {definition}")


def _tenter(cursor, query: str):
    """Instruction tolérée en échec, validée seule : sous PostgreSQL, une erreur
    invalide toute la transaction en cours (InFailedSqlTransaction), d'où le rollback."""
    conn = cursor.connection
    try:
        cursor.execute(query)
        conn.commit()
    except Exception:
        conn.rollback()


# ---------------------------------------------------------------------------
# Migrations versionnées (chacune appliquée une seule fois, voir schema_version)
# ---------------------------------------------------------------------------
def _socle(cursor):
    """Schéma d'origine. Idempotent : une base créée par les anciennes versions
    de l'API (sans schema_version) arrive dans le même état qu'une base neuve."""
    pk = "SERIAL PRIMARY KEY" if IS_PG else "INTEGER PRIMARY KEY AUTOINCREMENT"
    false = "FALSE" if IS_PG else "0"
    tables = [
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
    for query in tables:
        cursor.execute(query)
        cursor.connection.commit()
    # Mises à niveau des bases antérieures : un échec signifie « déjà appliquée »
    for query in [
        "ALTER TABLE joueurs ADD COLUMN licence TEXT",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_joueurs_licence ON joueurs(licence)",
        "ALTER TABLE messages ADD COLUMN club_id INTEGER DEFAULT 1",
        "ALTER TABLE messages ADD COLUMN contenu TEXT",
        "UPDATE messages SET contenu = texte WHERE contenu IS NULL",
        "ALTER TABLE messages ALTER COLUMN texte DROP NOT NULL",
        "ALTER TABLE matchs ADD COLUMN points_perdus REAL",
        "ALTER TABLE matchs_tournoi ADD COLUMN ordre INTEGER",
    ]:
        _tenter(cursor, query)


def _comptes(cursor):
    """Lot 1 : club, comptes, rattachements aux licenciés et club_id sur les données du club."""
    pk = "SERIAL PRIMARY KEY" if IS_PG else "INTEGER PRIMARY KEY AUTOINCREMENT"
    cursor.execute(f"""CREATE TABLE IF NOT EXISTS club (
        id {pk},
        nom TEXT NOT NULL,
        numero_affiliation TEXT,
        ville TEXT,
        salle_nom TEXT,
        salle_adresse TEXT,
        code_invitation_hash TEXT,
        cree_le TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""")
    cursor.execute("SELECT COUNT(*) FROM club")
    if cursor.fetchone()[0] == 0:
        # Le vrai nom est saisi dans l'écran d'administration, jamais écrit en dur.
        cursor.execute("INSERT INTO club (id, nom) VALUES (1, 'Mon club')")
        if IS_PG:
            cursor.execute("SELECT setval(pg_get_serial_sequence('club', 'id'), (SELECT MAX(id) FROM club))")
    cursor.execute(f"""CREATE TABLE IF NOT EXISTS utilisateurs (
        id {pk},
        club_id INTEGER DEFAULT 1 REFERENCES club(id),
        email TEXT UNIQUE NOT NULL,
        mdp_hash TEXT NOT NULL,
        prenom TEXT NOT NULL,
        nom TEXT NOT NULL,
        role TEXT DEFAULT 'membre',
        actif INTEGER DEFAULT 1,
        doit_changer_mdp INTEGER DEFAULT 0,
        jeton_version INTEGER DEFAULT 0,
        consenti_le TIMESTAMP,
        cree_le TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        derniere_connexion TIMESTAMP
    )""")
    cursor.execute(f"""CREATE TABLE IF NOT EXISTS utilisateur_joueurs (
        id {pk},
        utilisateur_id INTEGER REFERENCES utilisateurs(id),
        joueur_id INTEGER REFERENCES joueurs(id),
        lien TEXT NOT NULL,
        statut TEXT DEFAULT 'en_attente',
        cree_le TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        valide_par INTEGER,
        valide_le TIMESTAMP,
        UNIQUE (utilisateur_id, joueur_id)
    )""")
    for table, definition in [
        ("joueurs", "club_id INTEGER DEFAULT 1"),
        ("joueurs", "actif INTEGER DEFAULT 1"),
        ("joueurs", "sexe TEXT"),
        ("joueurs", "categorie TEXT"),
        ("joueurs", "type_licence TEXT"),
        ("posts", "club_id INTEGER DEFAULT 1"),
        ("posts", "auteur_id INTEGER"),
        ("messages", "auteur_id INTEGER"),
        ("evenements", "club_id INTEGER DEFAULT 1"),
        ("presences", "club_id INTEGER DEFAULT 1"),
        ("tournois", "club_id INTEGER DEFAULT 1"),
        ("matchs", "club_id INTEGER DEFAULT 1"),
    ]:
        ajouter_colonne(cursor, table, definition)
    # L'ancienne application envoyait l'identifiant d'un club de démonstration (2, Date.now()...).
    cursor.execute("UPDATE messages SET club_id = 1 WHERE club_id IS NULL OR club_id <> 1")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_uj_joueur ON utilisateur_joueurs(joueur_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_messages_club ON messages(club_id, id)")


def _licencies(cursor):
    """Lot 2 : historique des points, journal des imports, vocabulaire du type de licence."""
    pk = "SERIAL PRIMARY KEY" if IS_PG else "INTEGER PRIMARY KEY AUTOINCREMENT"
    reel = "DOUBLE PRECISION" if IS_PG else "REAL"
    ajouter_colonne(cursor, "joueurs", "maj_le TEXT")
    cursor.execute(f"""CREATE TABLE IF NOT EXISTS points_historique (
        id {pk},
        club_id INTEGER DEFAULT 1,
        joueur_id INTEGER NOT NULL REFERENCES joueurs(id),
        date TEXT NOT NULL,
        points {reel} NOT NULL,
        source TEXT NOT NULL DEFAULT 'import'
    )""")
    cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_ph_jour ON points_historique(joueur_id, date, source)")
    # Ni nom de fichier ni contenu ; pas de clé étrangère vers utilisateurs (compte supprimable)
    cursor.execute(f"""CREATE TABLE IF NOT EXISTS imports (
        id {pk},
        club_id INTEGER DEFAULT 1,
        utilisateur_id INTEGER,
        date TEXT NOT NULL,
        lignes INTEGER DEFAULT 0,
        nouveaux INTEGER DEFAULT 0,
        modifies INTEGER DEFAULT 0,
        rapproches INTEGER DEFAULT 0,
        reactives INTEGER DEFAULT 0,
        desactives INTEGER DEFAULT 0,
        erreurs INTEGER DEFAULT 0,
        cree_le TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""")
    cursor.execute("UPDATE joueurs SET licence = NULL WHERE TRIM(licence) = ''")
    # Une seule instruction : l'ancien « loisir » (sans licence) ne doit pas être confondu avec le nouveau
    cursor.execute("""UPDATE joueurs SET type_licence = CASE type_licence
        WHEN 'loisir' THEN 'non_licencie' WHEN 'promotionnelle' THEN 'loisir' ELSE 'competition' END
        WHERE type_licence IN ('loisir', 'promotionnelle', 'traditionnelle')""")


def _notifications(cursor):
    """Lot 3 : appareils (jetons Expo), préférences, tickets d'envoi ; annonces importantes, événements modifiables
    ou annulés, mentions. Dates en texte ISO UTC écrites par push.horodatage() : l'ordre des textes est celui des dates."""
    pk = "SERIAL PRIMARY KEY" if IS_PG else "INTEGER PRIMARY KEY AUTOINCREMENT"
    cursor.execute(f"""CREATE TABLE IF NOT EXISTS appareils (
        id {pk},
        utilisateur_id INTEGER NOT NULL REFERENCES utilisateurs(id),
        expo_token TEXT NOT NULL UNIQUE,
        plateforme TEXT NOT NULL,
        version INTEGER NOT NULL DEFAULT 0,
        actif INTEGER NOT NULL DEFAULT 1,
        cree_le TEXT NOT NULL,
        maj_le TEXT NOT NULL
    )""")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_appareils_utilisateur ON appareils(utilisateur_id)")
    # Seulement les choix faits par la personne : sans ligne, la catégorie prend son défaut (push.CATEGORIES)
    cursor.execute("""CREATE TABLE IF NOT EXISTS preferences_notif (
        utilisateur_id INTEGER NOT NULL REFERENCES utilisateurs(id),
        categorie TEXT NOT NULL,
        active INTEGER NOT NULL,
        PRIMARY KEY (utilisateur_id, categorie)
    )""")
    # Pas de clé étrangère : l'appareil peut être effacé avant la lecture du reçu
    cursor.execute("""CREATE TABLE IF NOT EXISTS tickets_push (
        id TEXT PRIMARY KEY,
        appareil_id INTEGER NOT NULL,
        cree_le TEXT NOT NULL
    )""")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tickets_cree ON tickets_push(cree_le)")
    for table, definition in [
        ("posts", "important INTEGER DEFAULT 0"),
        ("evenements", "statut TEXT DEFAULT 'prevu'"),
        ("evenements", "motif_annulation TEXT"),
        ("evenements", "maj_le TEXT"),
        ("evenements", "auteur_id INTEGER"),
        ("messages", "mentions TEXT"),  # comptes mentionnés : identifiants séparés par des virgules (« 12,15 »)
    ]:
        ajouter_colonne(cursor, table, definition)
    cursor.execute("UPDATE posts SET important = 0 WHERE important IS NULL")
    cursor.execute("UPDATE evenements SET statut = 'prevu' WHERE statut IS NULL")


def _entrainements(cursor):
    """Lot 4 : groupes, créneaux, fermetures, séances ; presences complétée sur place (seance_id, motif, auteur),
    sans rien effacer : l'ancienne API lit encore la table. Chaque ancien jour pointé devient une séance ponctuelle."""
    pk = "SERIAL PRIMARY KEY" if IS_PG else "INTEGER PRIMARY KEY AUTOINCREMENT"
    cursor.execute(f"""CREATE TABLE IF NOT EXISTS groupes (
        id {pk},
        club_id INTEGER DEFAULT 1,
        nom TEXT NOT NULL,
        cree_le TEXT
    )""")
    # depuis : un joueur entré en cours de saison n'est compté que pour les séances qui suivent
    cursor.execute("""CREATE TABLE IF NOT EXISTS joueur_groupes (
        joueur_id INTEGER NOT NULL REFERENCES joueurs(id),
        groupe_id INTEGER NOT NULL REFERENCES groupes(id),
        depuis TEXT NOT NULL,
        PRIMARY KEY (joueur_id, groupe_id)
    )""")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_jg_groupe ON joueur_groupes(groupe_id)")
    cursor.execute(f"""CREATE TABLE IF NOT EXISTS creneaux (
        id {pk},
        club_id INTEGER DEFAULT 1,
        groupe_id INTEGER NOT NULL REFERENCES groupes(id),
        jour_semaine INTEGER NOT NULL,
        heure_debut TEXT NOT NULL,
        heure_fin TEXT NOT NULL,
        lieu TEXT,
        entraineur_id INTEGER,
        saison TEXT NOT NULL,
        actif INTEGER NOT NULL DEFAULT 1,
        maj_le TEXT
    )""")
    cursor.execute(f"""CREATE TABLE IF NOT EXISTS fermetures (
        id {pk},
        club_id INTEGER DEFAULT 1,
        groupe_id INTEGER REFERENCES groupes(id),
        du TEXT NOT NULL,
        au TEXT NOT NULL,
        motif TEXT NOT NULL,
        cree_par INTEGER,
        cree_le TEXT NOT NULL
    )""")
    # maj_le non vide : séance retouchée à la main, qu'un changement de créneau ne remplace plus
    cursor.execute(f"""CREATE TABLE IF NOT EXISTS seances (
        id {pk},
        club_id INTEGER DEFAULT 1,
        creneau_id INTEGER REFERENCES creneaux(id),
        groupe_id INTEGER REFERENCES groupes(id),
        fermeture_id INTEGER REFERENCES fermetures(id),
        titre TEXT,
        date TEXT NOT NULL,
        heure_debut TEXT NOT NULL DEFAULT '',
        heure_fin TEXT,
        lieu TEXT,
        statut TEXT NOT NULL DEFAULT 'prevue',
        motif_annulation TEXT,
        notes TEXT,
        maj_le TEXT,
        UNIQUE (creneau_id, date)
    )""")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_seances_date ON seances(club_id, date)")
    for definition in ("seance_id INTEGER REFERENCES seances(id)", "motif TEXT", "motif_texte TEXT",
                       "pointe_par INTEGER", "par_encadrement INTEGER DEFAULT 0", "pointe_le TEXT"):
        ajouter_colonne(cursor, "presences", definition)

    cursor.execute("SELECT club_id, joueur_id, date FROM presences WHERE seance_id IS NOT NULL")
    repris = {(r[0] or 1, r[1], r[2]) for r in cursor.fetchall()}
    cursor.execute("SELECT id, club_id, joueur_id, date, statut FROM presences WHERE seance_id IS NULL ORDER BY id")
    retenus = {}
    for r in rows(cursor):
        jour = _jour_ancien(r["date"])
        if r["joueur_id"] is not None and jour and (r["club_id"] or 1, r["joueur_id"], jour) not in repris:
            retenus[(r["club_id"] or 1, r["joueur_id"], jour)] = r["id"]  # doublons : le plus récent gagne
    seances = {}
    for club_id, jour in sorted({(c, j) for c, _, j in retenus}):
        seances[(club_id, jour)] = insert(
            cursor, "INSERT INTO seances (club_id, titre, date, statut) VALUES (?, 'Entraînement', ?, 'prevue')",
            (club_id, jour))
    cursor.executemany(
        "UPDATE presences SET seance_id = ?, date = ?, statut = CASE WHEN statut = 'present' THEN 'present' "
        "ELSE 'absent' END, par_encadrement = 0 WHERE id = ?",
        [(seances[(c, j)], j, pid) for (c, _, j), pid in retenus.items()])
    cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_presences_seance ON presences(seance_id, joueur_id)")


def _championnat(cursor):
    """Lot 5 : équipes d'une phase, calendrier, disponibilités par journée, compositions, covoiturage, officiels,
    règles de qualification (valeurs FFTT de championnat.REGLES), rappels envoyés ; statuts des joueurs (étranger,
    muté) ; clé unique d'une annonce automatique (résultats d'une journée)."""
    pk = "SERIAL PRIMARY KEY" if IS_PG else "INTEGER PRIMARY KEY AUTOINCREMENT"
    cursor.execute(f"""CREATE TABLE IF NOT EXISTS equipes (
        id {pk},
        club_id INTEGER DEFAULT 1,
        saison TEXT NOT NULL,
        phase INTEGER NOT NULL,
        championnat TEXT NOT NULL DEFAULT 'masculin',
        numero INTEGER NOT NULL,
        nom TEXT NOT NULL,
        division TEXT,
        poule TEXT,
        nb_joueurs INTEGER NOT NULL DEFAULT 4,
        capitaine_id INTEGER REFERENCES utilisateurs(id),
        rang INTEGER,
        maj_le TEXT,
        UNIQUE (club_id, saison, phase, championnat, numero)
    )""")
    cursor.execute("""CREATE TABLE IF NOT EXISTS equipe_joueurs (
        equipe_id INTEGER NOT NULL REFERENCES equipes(id),
        joueur_id INTEGER NOT NULL REFERENCES joueurs(id),
        titulaire INTEGER NOT NULL DEFAULT 1,
        PRIMARY KEY (equipe_id, joueur_id)
    )""")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_ej_joueur ON equipe_joueurs(joueur_id)")
    # juge_arbitre_id : un joueur du club inscrit comme JA dans officiels
    cursor.execute(f"""CREATE TABLE IF NOT EXISTS rencontres (
        id {pk},
        club_id INTEGER DEFAULT 1,
        equipe_id INTEGER NOT NULL REFERENCES equipes(id),
        journee INTEGER NOT NULL,
        date TEXT NOT NULL,
        heure TEXT,
        domicile INTEGER NOT NULL DEFAULT 1,
        adversaire TEXT NOT NULL,
        lieu TEXT,
        adresse TEXT,
        statut TEXT NOT NULL DEFAULT 'prevue',
        issue TEXT,
        score_pour INTEGER,
        score_contre INTEGER,
        compte_rendu TEXT,
        compo_publiee_le TEXT,
        juge_arbitre_id INTEGER REFERENCES joueurs(id),
        maj_le TEXT,
        UNIQUE (equipe_id, journee)
    )""")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_rencontres_date ON rencontres(club_id, date)")
    cursor.execute("""CREATE TABLE IF NOT EXISTS disponibilites (
        club_id INTEGER DEFAULT 1,
        joueur_id INTEGER NOT NULL REFERENCES joueurs(id),
        saison TEXT NOT NULL,
        phase INTEGER NOT NULL,
        journee INTEGER NOT NULL,
        statut TEXT NOT NULL,
        commentaire TEXT,
        maj_par INTEGER,
        maj_le TEXT NOT NULL,
        PRIMARY KEY (joueur_id, saison, phase, journee)
    )""")
    cursor.execute("""CREATE TABLE IF NOT EXISTS compositions (
        rencontre_id INTEGER NOT NULL REFERENCES rencontres(id),
        joueur_id INTEGER NOT NULL REFERENCES joueurs(id),
        position INTEGER NOT NULL,
        statut TEXT NOT NULL DEFAULT 'convoque',
        repondu_le TEXT,
        PRIMARY KEY (rencontre_id, joueur_id)
    )""")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_compo_joueur ON compositions(joueur_id)")
    cursor.execute(f"""CREATE TABLE IF NOT EXISTS covoiturages (
        id {pk},
        rencontre_id INTEGER NOT NULL REFERENCES rencontres(id),
        conducteur_id INTEGER NOT NULL REFERENCES utilisateurs(id),
        places INTEGER NOT NULL,
        depart_lieu TEXT,
        depart_heure TEXT,
        commentaire TEXT,
        cree_le TEXT NOT NULL
    )""")
    cursor.execute("""CREATE TABLE IF NOT EXISTS passagers (
        covoiturage_id INTEGER NOT NULL REFERENCES covoiturages(id),
        joueur_id INTEGER NOT NULL REFERENCES joueurs(id),
        inscrit_par INTEGER,
        PRIMARY KEY (covoiturage_id, joueur_id)
    )""")
    cursor.execute(f"""CREATE TABLE IF NOT EXISTS officiels (
        id {pk},
        club_id INTEGER DEFAULT 1,
        joueur_id INTEGER NOT NULL REFERENCES joueurs(id),
        grade TEXT NOT NULL,
        UNIQUE (joueur_id, grade)
    )""")
    # division '' : toutes les divisions ; valeur NULL : sans limite
    cursor.execute("""CREATE TABLE IF NOT EXISTS regles (
        club_id INTEGER NOT NULL DEFAULT 1,
        code TEXT NOT NULL,
        division TEXT NOT NULL DEFAULT '',
        valeur INTEGER,
        PRIMARY KEY (club_id, code, division)
    )""")
    cursor.execute("""CREATE TABLE IF NOT EXISTS rappels (
        cle TEXT PRIMARY KEY,
        envoye_le TEXT NOT NULL
    )""")
    for table, definition in [
        ("joueurs", "etranger INTEGER DEFAULT 0"),  # compte comme étranger en championnat (RG II.609), sans nationalité
        ("joueurs", "mute_saison TEXT"),
        ("joueurs", "mutation_exceptionnelle INTEGER DEFAULT 0"),
        ("joueurs", "club_quitte TEXT"),
        ("posts", "cle TEXT"),
    ]:
        ajouter_colonne(cursor, table, definition)
    cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_posts_cle ON posts(cle)")
    from championnat import REGLES
    cursor.execute("SELECT id FROM club")
    for club_id in [r[0] for r in cursor.fetchall()]:
        for r in REGLES:
            if not r.par_division:
                cursor.execute("INSERT INTO regles (club_id, code, division, valeur) VALUES (?, ?, '', ?) "
                               "ON CONFLICT (club_id, code, division) DO NOTHING", (club_id, r.code, r.defaut))


def _tournois(cursor):
    """Lot 6 : tournoi interne complet. Options du tournoi ; partenaire (double) et place finale des inscrits ;
    sous-tableau (place, taille), table, arbitre, forfait et détail des manches des matchs."""
    for table, definition in [
        ("tournois", "jour TEXT"),
        ("tournois", "heure TEXT"),
        ("tournois", "cloture TEXT"),  # fin des inscriptions par les membres, heure de Paris « AAAA-MM-JJTHH:MM »
        ("tournois", "description TEXT"),
        ("tournois", "double INTEGER DEFAULT 0"),
        ("tournois", "manches INTEGER DEFAULT 3"),  # manches gagnantes
        ("tournois", "places INTEGER DEFAULT 0"),
        ("tournois", "consolante INTEGER DEFAULT 0"),
        ("tournois", "detail INTEGER DEFAULT 0"),
        ("tournois", "handicap_pas INTEGER"),
        ("tournois", "handicap_max INTEGER"),
        ("tournois", "arbitrage TEXT DEFAULT 'aucun'"),
        ("participants_tournoi", "joueur2_id INTEGER REFERENCES joueurs(id)"),
        ("participants_tournoi", "nom_invite2 TEXT"),
        ("participants_tournoi", "place INTEGER"),
        ("matchs_tournoi", "place INTEGER"),
        ("matchs_tournoi", "taille INTEGER"),
        ("matchs_tournoi", "table_num INTEGER"),
        ("matchs_tournoi", "appele_le TEXT"),
        ("matchs_tournoi", "fini_le TEXT"),
        ("matchs_tournoi", "arbitre_id INTEGER"),
        ("matchs_tournoi", "forfait INTEGER DEFAULT 0"),
        ("matchs_tournoi", "manches TEXT"),
    ]:
        ajouter_colonne(cursor, table, definition)
    # Tableaux des versions précédentes : un seul sous-tableau, celui des places 1 à 2 × (matchs du tour)
    cursor.execute("""UPDATE matchs_tournoi SET place = 1, taille = CASE tour WHEN 'Finale' THEN 2 WHEN '1/2' THEN 4
        WHEN '1/4' THEN 8 WHEN '1/8' THEN 16 WHEN '1/16' THEN 32 WHEN '1/32' THEN 64 ELSE 128 END
        WHERE poule = 'Tableau' AND place IS NULL""")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_mt_tournoi ON matchs_tournoi(tournoi_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_pt_tournoi ON participants_tournoi(tournoi_id)")


def _vie_du_club(cursor):
    """Lot 7 : canaux de discussion (lectures, suivi, messages épinglés), annonces épinglées et lues, réponses aux
    événements, droit à l'image, annuaire, documents, dossiers d'inscription, directs en base, anonymisation des
    joueurs inactifs. Les comptes existants ont tout lu ; « Tous les messages » activé devient « Général suivi »."""
    pk = "SERIAL PRIMARY KEY" if IS_PG else "INTEGER PRIMARY KEY AUTOINCREMENT"
    cursor.execute(f"""CREATE TABLE IF NOT EXISTS canaux (
        id {pk},
        club_id INTEGER NOT NULL DEFAULT 1,
        code TEXT NOT NULL,
        nom TEXT NOT NULL,
        UNIQUE (club_id, code)
    )""")
    # suivi NULL : défaut du canal ; dernier_lu NULL : non lus = messages postérieurs à la création du compte
    cursor.execute("""CREATE TABLE IF NOT EXISTS canal_etats (
        utilisateur_id INTEGER NOT NULL REFERENCES utilisateurs(id),
        canal_id INTEGER NOT NULL REFERENCES canaux(id),
        suivi INTEGER,
        dernier_lu INTEGER,
        PRIMARY KEY (utilisateur_id, canal_id)
    )""")
    cursor.execute("""CREATE TABLE IF NOT EXISTS reponses_evenement (
        evenement_id INTEGER NOT NULL REFERENCES evenements(id),
        utilisateur_id INTEGER NOT NULL REFERENCES utilisateurs(id),
        statut TEXT NOT NULL,
        accompagnants INTEGER NOT NULL DEFAULT 0,
        maj_le TEXT NOT NULL,
        PRIMARY KEY (evenement_id, utilisateur_id)
    )""")
    # par : compte qui a répondu (pas de clé étrangère : compte supprimable) ; source « papier » : saisi par le bureau
    cursor.execute("""CREATE TABLE IF NOT EXISTS droit_image (
        joueur_id INTEGER PRIMARY KEY REFERENCES joueurs(id),
        autorise INTEGER NOT NULL,
        source TEXT NOT NULL,
        par INTEGER,
        maj_le TEXT NOT NULL
    )""")
    cursor.execute(f"""CREATE TABLE IF NOT EXISTS documents (
        id {pk},
        club_id INTEGER NOT NULL DEFAULT 1,
        titre TEXT NOT NULL,
        url TEXT NOT NULL,
        categorie TEXT NOT NULL DEFAULT 'club',
        cree_le TEXT NOT NULL
    )""")
    # Statuts seulement, jamais de document ni de détail médical
    cursor.execute("""CREATE TABLE IF NOT EXISTS dossiers (
        club_id INTEGER NOT NULL DEFAULT 1,
        joueur_id INTEGER NOT NULL REFERENCES joueurs(id),
        saison TEXT NOT NULL,
        licence INTEGER NOT NULL DEFAULT 0,
        cotisation INTEGER NOT NULL DEFAULT 0,
        sante INTEGER NOT NULL DEFAULT 0,
        autorisation INTEGER NOT NULL DEFAULT 0,
        maj_par INTEGER,
        maj_le TEXT NOT NULL,
        PRIMARY KEY (joueur_id, saison)
    )""")
    # ordre : rang de démarrage (les plus anciens directs sont retirés au-delà de la limite)
    cursor.execute("""CREATE TABLE IF NOT EXISTS lives (
        club_id INTEGER NOT NULL,
        cle TEXT NOT NULL,
        compte_id INTEGER NOT NULL,
        donnees TEXT NOT NULL,
        rencontre_id INTEGER,
        ordre INTEGER NOT NULL,
        maj_le TEXT NOT NULL,
        PRIMARY KEY (club_id, cle)
    )""")
    for table, definition in [
        ("messages", "canal_id INTEGER REFERENCES canaux(id)"),
        ("messages", "epingle_le TEXT"),
        ("messages", "epingle_par INTEGER"),
        ("posts", "epingle_le TEXT"),
        ("utilisateurs", "annonces_lues INTEGER"),
        ("utilisateurs", "telephone TEXT"),
        ("utilisateurs", "annuaire INTEGER DEFAULT 0"),
        ("evenements", "reponse INTEGER DEFAULT 0"),
        ("joueurs", "inactif_depuis TEXT"),
        ("joueurs", "anonymise_le TEXT"),
    ]:
        ajouter_colonne(cursor, table, definition)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_messages_canal ON messages(canal_id, id)")
    from canaux import FIXES
    cursor.execute("SELECT id FROM club")
    for club_id in [r[0] for r in cursor.fetchall()]:
        for code, nom in FIXES:
            cursor.execute("INSERT INTO canaux (club_id, code, nom) VALUES (?, ?, ?) ON CONFLICT (club_id, code) DO NOTHING",
                           (club_id, code, nom))
        cursor.execute("SELECT id FROM canaux WHERE club_id = ? AND code = 'general'", (club_id,))
        general = cursor.fetchone()[0]
        cursor.execute("UPDATE messages SET canal_id = ? WHERE club_id = ? AND canal_id IS NULL", (general, club_id))
        cursor.execute("SELECT COALESCE(MAX(id), 0) FROM messages WHERE canal_id = ?", (general,))
        lu = cursor.fetchone()[0]
        cursor.execute("""INSERT INTO canal_etats (utilisateur_id, canal_id, suivi, dernier_lu)
            SELECT u.id, ?, (SELECT MAX(p.active) FROM preferences_notif p WHERE p.utilisateur_id = u.id
                             AND p.categorie = 'messages' AND p.active = 1), ?
            FROM utilisateurs u WHERE u.club_id = ? ON CONFLICT (utilisateur_id, canal_id) DO NOTHING""",
                       (general, lu, club_id))
        cursor.execute("UPDATE utilisateurs SET annonces_lues = (SELECT COALESCE(MAX(id), 0) FROM posts WHERE club_id = ?) "
                       "WHERE club_id = ? AND annonces_lues IS NULL", (club_id, club_id))
    cursor.execute("SELECT id, maj_le FROM joueurs WHERE actif = 0 AND inactif_depuis IS NULL")
    jour = date.today().isoformat()
    cursor.executemany("UPDATE joueurs SET inactif_depuis = ? WHERE id = ?",
                       [(_jour_ancien(maj) or jour, jid) for jid, maj in cursor.fetchall()])


def _tenues_sondages(cursor):
    """Fin du lot 7 (P3) : tenues du club (modèle de dessin en JSON, ni photo ni commande), sondages rapides (choix et
    votes), signalements du matériel et de la salle."""
    pk = "SERIAL PRIMARY KEY" if IS_PG else "INTEGER PRIMARY KEY AUTOINCREMENT"
    cursor.execute(f"""CREATE TABLE IF NOT EXISTS tenues (
        id {pk},
        club_id INTEGER NOT NULL DEFAULT 1,
        nom TEXT NOT NULL,
        periode TEXT,
        actuelle INTEGER NOT NULL DEFAULT 0,
        modele TEXT NOT NULL,
        maj_le TEXT NOT NULL
    )""")
    # auteur_id sans clé étrangère : compte supprimable ; cloture : heure de Paris « AAAA-MM-JJTHH:MM »
    cursor.execute(f"""CREATE TABLE IF NOT EXISTS sondages (
        id {pk},
        club_id INTEGER NOT NULL DEFAULT 1,
        auteur_id INTEGER,
        question TEXT NOT NULL,
        multiple INTEGER NOT NULL DEFAULT 0,
        anonyme INTEGER NOT NULL DEFAULT 0,
        cloture TEXT,
        clos_le TEXT,
        cree_le TEXT NOT NULL
    )""")
    cursor.execute(f"""CREATE TABLE IF NOT EXISTS sondage_options (
        id {pk},
        sondage_id INTEGER NOT NULL REFERENCES sondages(id),
        libelle TEXT NOT NULL,
        ordre INTEGER NOT NULL
    )""")
    cursor.execute("""CREATE TABLE IF NOT EXISTS sondage_votes (
        sondage_id INTEGER NOT NULL REFERENCES sondages(id),
        option_id INTEGER NOT NULL REFERENCES sondage_options(id),
        utilisateur_id INTEGER NOT NULL REFERENCES utilisateurs(id),
        vote_le TEXT NOT NULL,
        PRIMARY KEY (option_id, utilisateur_id)
    )""")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_votes_sondage ON sondage_votes(sondage_id, utilisateur_id)")
    cursor.execute(f"""CREATE TABLE IF NOT EXISTS signalements (
        id {pk},
        club_id INTEGER NOT NULL DEFAULT 1,
        auteur_id INTEGER,
        categorie TEXT NOT NULL,
        objet TEXT,
        detail TEXT NOT NULL,
        statut TEXT NOT NULL DEFAULT 'ouvert',
        reponse TEXT,
        traite_par INTEGER,
        cree_le TEXT NOT NULL,
        maj_le TEXT NOT NULL
    )""")


def _photos_salle(cursor):
    """Fin du lot 7 (P2 photos, salle ouverte) : photos des annonces et des rencontres (stockées chez Cloudinary, ici
    leur référence seulement), état de la salle du jour annoncé par un porteur de clé, porteurs de clé."""
    pk = "SERIAL PRIMARY KEY" if IS_PG else "INTEGER PRIMARY KEY AUTOINCREMENT"
    # cible : « post » (annonce) ou « rencontre » ; auteur_id sans clé étrangère (compte supprimable)
    cursor.execute(f"""CREATE TABLE IF NOT EXISTS photos (
        id {pk},
        club_id INTEGER NOT NULL DEFAULT 1,
        cible TEXT NOT NULL,
        cible_id INTEGER NOT NULL,
        auteur_id INTEGER,
        public_id TEXT NOT NULL,
        version INTEGER,
        largeur INTEGER,
        hauteur INTEGER,
        octets INTEGER,
        cree_le TEXT NOT NULL
    )""")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_photos_cible ON photos(cible, cible_id)")
    # jour : date de Paris ; un état ne vaut que pour sa journée
    cursor.execute("""CREATE TABLE IF NOT EXISTS salle_etats (
        club_id INTEGER NOT NULL,
        jour TEXT NOT NULL,
        statut TEXT NOT NULL,
        message TEXT,
        par INTEGER,
        le TEXT NOT NULL,
        PRIMARY KEY (club_id, jour)
    )""")
    ajouter_colonne(cursor, "utilisateurs", "porte_cle INTEGER DEFAULT 0")


def _web_push(cursor):
    """Lot 8 : navigateurs abonnés (plateforme « web ») ; expo_token porte alors l'adresse d'envoi du navigateur,
    cles ses clés de chiffrement (JSON p256dh et auth). NULL pour Android."""
    ajouter_colonne(cursor, "appareils", "cles TEXT")


def _securite(cursor):
    """Audit de sécurité (12/2026) : journal de sécurité (admin, 90 jours) et mots de passe temporaires valables 72 h
    (ceux déjà en cours reçoivent 72 h à partir de la mise à niveau)."""
    pk = "SERIAL PRIMARY KEY" if IS_PG else "INTEGER PRIMARY KEY AUTOINCREMENT"
    cursor.execute(f"""CREATE TABLE IF NOT EXISTS journal_securite (
        id {pk},
        club_id INTEGER NOT NULL,
        le TEXT NOT NULL,
        type TEXT NOT NULL,
        utilisateur_id INTEGER,
        cible_id INTEGER,
        ip TEXT,
        detail TEXT
    )""")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_journal_securite_le ON journal_securite (club_id, le)")
    ajouter_colonne(cursor, "utilisateurs", "mdp_temp_expire TEXT")
    fin = (datetime.now(timezone.utc) + timedelta(hours=72)).strftime("%Y-%m-%dT%H:%M:%SZ")
    cursor.execute("UPDATE utilisateurs SET mdp_temp_expire = ? WHERE doit_changer_mdp = 1 AND mdp_temp_expire IS NULL",
                   (fin,))


def _fftt(cursor):
    """Lot 10 : cache des réponses de l'API Smartping (24 h au plus), réglages du serveur (interrupteur FFTT). Les points
    viennent désormais de l'API seule (CGU, art. 4.1) : ceux des imports de fichier et leur historique sont effacés."""
    cursor.execute("CREATE TABLE IF NOT EXISTS fftt_cache "
                   "(cle TEXT PRIMARY KEY, contenu TEXT NOT NULL, recu TEXT NOT NULL)")
    cursor.execute("CREATE TABLE IF NOT EXISTS reglages (cle TEXT PRIMARY KEY, valeur TEXT)")
    cursor.execute("UPDATE joueurs SET points = NULL")
    cursor.execute("DELETE FROM points_historique")


def _messages_prives(cursor):
    """Lot 14 : messages privés entre deux adultes du club. Une conversation est un canal qui n'a que deux membres (code
    « prive:<id>-<id> ») ; prive : le compte accepte d'en échanger ; blocages : comptes dont on n'en veut plus."""
    ajouter_colonne(cursor, "canaux", "membre1_id INTEGER REFERENCES utilisateurs(id)")
    ajouter_colonne(cursor, "canaux", "membre2_id INTEGER REFERENCES utilisateurs(id)")
    ajouter_colonne(cursor, "utilisateurs", "prive INTEGER DEFAULT 1")
    cursor.execute("""CREATE TABLE IF NOT EXISTS blocages (
        utilisateur_id INTEGER NOT NULL REFERENCES utilisateurs(id),
        bloque_id INTEGER NOT NULL REFERENCES utilisateurs(id),
        le TEXT NOT NULL,
        PRIMARY KEY (utilisateur_id, bloque_id)
    )""")
    # Le rendez-vous d'un tour se retrouve par son titre (criterium.agenda) : ceux déjà créés suivent le nouveau libellé.
    cursor.execute("UPDATE evenements SET titre = REPLACE(titre, ' · ', ', ') WHERE type = 'criterium'")


def _disponibilites(cursor):
    """Lot 15 : une disponibilité peut écarter des créneaux de la journée (codes de championnat.creneau, « sam-so,dim-ap ») et
    proposer une voiture. Son statut accepte « reserve » : vient dépanner s'il manque quelqu'un."""
    ajouter_colonne(cursor, "disponibilites", "sauf TEXT")
    ajouter_colonne(cursor, "disponibilites", "voiture INTEGER DEFAULT 0")


def _lectures(cursor):
    """Lot 16 : messages reçus (identifiant du dernier que l'application du compte a reçu) et confirmations de lecture ; les
    messages privés ont leur propre catégorie de notifications, avec le choix fait pour les canaux."""
    ajouter_colonne(cursor, "utilisateurs", "messages_recus INTEGER")
    ajouter_colonne(cursor, "utilisateurs", "lecture INTEGER DEFAULT 1")
    cursor.execute("""INSERT INTO preferences_notif (utilisateur_id, categorie, active)
        SELECT utilisateur_id, 'prives', active FROM preferences_notif WHERE categorie = 'messages'
        ON CONFLICT (utilisateur_id, categorie) DO NOTHING""")


def _messagerie(cursor):
    """Lot 16 : un message peut répondre à un autre (reponse_a), être modifié ou transféré, ou annoncer un changement du groupe
    (systeme) ; cle : identifiant donné par l'application, pour qu'un envoi répété après une coupure ne le double pas. Un emoji
    au plus par personne et par message. Groupes créés par les membres : des canaux de code « salon:… », ouverts à leurs seuls
    membres ; gere : peut renommer, ajouter, retirer ; depuis : dernier message d'avant son arrivée, qu'il ne voit pas.
    appareils.bandeau : son application a le canal Android « conversations », dont les messages s'affichent en haut de l'écran."""
    ajouter_colonne(cursor, "appareils", "bandeau INTEGER DEFAULT 0")
    for colonne in ("reponse_a INTEGER", "modifie_le TEXT", "transfere INTEGER DEFAULT 0", "systeme INTEGER DEFAULT 0", "cle TEXT"):
        ajouter_colonne(cursor, "messages", colonne)
    cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_messages_cle ON messages(auteur_id, cle)")
    cursor.execute("""CREATE TABLE IF NOT EXISTS reactions (
        message_id INTEGER NOT NULL,
        utilisateur_id INTEGER NOT NULL,
        emoji TEXT NOT NULL,
        le TEXT NOT NULL,
        PRIMARY KEY (message_id, utilisateur_id)
    )""")
    cursor.execute("""CREATE TABLE IF NOT EXISTS salon_membres (
        canal_id INTEGER NOT NULL,
        utilisateur_id INTEGER NOT NULL,
        gere INTEGER DEFAULT 0,
        depuis INTEGER NOT NULL DEFAULT 0,
        le TEXT NOT NULL,
        PRIMARY KEY (canal_id, utilisateur_id)
    )""")


def _jeu(cursor):
    """Lot 16 : main (droitier, gaucher) et style de jeu (attaque, bloc, defense, tout) d'un licencié, pour former les doubles."""
    ajouter_colonne(cursor, "joueurs", "main TEXT")
    ajouter_colonne(cursor, "joueurs", "style TEXT")


# Rencontre à domicile : ce qu'il y a à faire, proposé d'office ; le bureau change la liste dans « Qui fait quoi »
ENTRAIDE = (("Ouvrir la salle", 1), ("Monter les tables", 2), ("Boissons et de quoi grignoter", 2), ("Ranger la salle", 2))


def _vie_pratique(cursor):
    """Lot 17. venues : « je viens » avant une séance ; seances.programme : exercices choisis par l'entraîneur (JSON).
    Qui fait quoi : une tâche vaut pour un jour de rencontres à domicile (jour), pour un événement (evenement_id), ou, sans l'un ni
    l'autre, pour tous les jours à domicile (modèle du club) ; modele_id : tâche du modèle reprise un jour donné, parce que quelqu'un
    s'y est inscrit ou qu'on l'a changée ; retiree : inutile ce jour-là. Un inscrit est un licencié ou, à défaut, un compte.
    Saison suivante : reprise_campagnes (ouverte par le bureau), reprises (une réponse par licencié). essais : visiteurs qui ont
    annoncé leur venue sur la page publique « Venir essayer », éteinte tant que le bureau ne l'ouvre pas (club.essai_ouvert)."""
    pk = "SERIAL PRIMARY KEY" if IS_PG else "INTEGER PRIMARY KEY AUTOINCREMENT"
    cursor.execute("""CREATE TABLE IF NOT EXISTS venues (
        seance_id INTEGER NOT NULL,
        joueur_id INTEGER NOT NULL,
        le TEXT NOT NULL,
        PRIMARY KEY (seance_id, joueur_id)
    )""")
    ajouter_colonne(cursor, "seances", "programme TEXT")
    cursor.execute(f"""CREATE TABLE IF NOT EXISTS entraide_taches (
        id {pk},
        club_id INTEGER NOT NULL DEFAULT 1,
        jour TEXT,
        evenement_id INTEGER,
        modele_id INTEGER,
        libelle TEXT NOT NULL,
        places INTEGER NOT NULL DEFAULT 1,
        ordre INTEGER NOT NULL DEFAULT 0,
        retiree INTEGER NOT NULL DEFAULT 0,
        cree_le TEXT NOT NULL,
        UNIQUE (club_id, jour, modele_id)
    )""")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_entraide_evenement ON entraide_taches(evenement_id)")
    cursor.execute(f"""CREATE TABLE IF NOT EXISTS entraide_inscrits (
        id {pk},
        tache_id INTEGER NOT NULL,
        joueur_id INTEGER,
        utilisateur_id INTEGER,
        mot TEXT,
        par INTEGER,
        le TEXT NOT NULL,
        UNIQUE (tache_id, joueur_id),
        UNIQUE (tache_id, utilisateur_id)
    )""")
    le = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    cursor.execute("SELECT id FROM club")
    for club_id in [r[0] for r in cursor.fetchall()]:
        cursor.executemany("INSERT INTO entraide_taches (club_id, libelle, places, ordre, cree_le) VALUES (?, ?, ?, ?, ?)",
                           [(club_id, libelle, places, i, le) for i, (libelle, places) in enumerate(ENTRAIDE)])
    cursor.execute("""CREATE TABLE IF NOT EXISTS reprise_campagnes (
        club_id INTEGER NOT NULL,
        saison TEXT NOT NULL,
        mot TEXT,
        fin TEXT,
        ouverte_le TEXT NOT NULL,
        close_le TEXT,
        PRIMARY KEY (club_id, saison)
    )""")
    cursor.execute("""CREATE TABLE IF NOT EXISTS reprises (
        joueur_id INTEGER NOT NULL,
        saison TEXT NOT NULL,
        choix TEXT NOT NULL,
        licence TEXT,
        equipe TEXT,
        mot TEXT,
        par INTEGER,
        le TEXT NOT NULL,
        PRIMARY KEY (joueur_id, saison)
    )""")
    cursor.execute(f"""CREATE TABLE IF NOT EXISTS essais (
        id {pk},
        club_id INTEGER NOT NULL DEFAULT 1,
        seance_id INTEGER,
        date TEXT NOT NULL,
        heure TEXT,
        prenom TEXT NOT NULL,
        age TEXT NOT NULL,
        contact TEXT,
        mot TEXT,
        statut TEXT NOT NULL DEFAULT 'annonce',
        cree_le TEXT NOT NULL
    )""")
    for colonne in ("essai_ouvert INTEGER DEFAULT 0", "essai_texte TEXT", "essai_contact TEXT"):
        ajouter_colonne(cursor, "club", colonne)


def _jour_ancien(valeur) -> Optional[str]:
    """Date d'un ancien pointage en « AAAA-MM-JJ » (l'ancienne app a pu envoyer « JJ-MM-AAAA ») ; None si illisible."""
    texte = str(valeur or "").strip()[:10]
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", texte) or re.fullmatch(r"(\d{2})[-/](\d{2})[-/](\d{4})", texte)
    if not m:
        return None
    a, b, c = (int(x) for x in m.groups())
    try:
        return (date(a, b, c) if a > 31 else date(c, b, a)).isoformat()
    except ValueError:
        return None


MIGRATIONS = [
    (1, "socle", _socle),
    (2, "comptes", _comptes),
    (3, "licencies", _licencies),
    (4, "notifications", _notifications),
    (5, "entrainements", _entrainements),
    (6, "championnat", _championnat),
    (7, "tournois", _tournois),
    (8, "vie_du_club", _vie_du_club),
    (9, "tenues_sondages", _tenues_sondages),
    (10, "photos_salle", _photos_salle),
    (11, "web_push", _web_push),
    (12, "securite", _securite),
    (13, "fftt", _fftt),
    (14, "messages_prives", _messages_prives),
    (15, "disponibilites", _disponibilites),
    (16, "lectures", _lectures),
    (17, "messagerie", _messagerie),
    (18, "jeu", _jeu),
    (19, "vie_pratique", _vie_pratique),
]


def initialiser_db():
    """Applique les migrations manquantes, dans l'ordre (appelée au démarrage de l'API).

    Chaque migration est validée avec son enregistrement dans schema_version.
    En cas d'échec : annulation puis exception, le démarrage s'arrête.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""CREATE TABLE IF NOT EXISTS schema_version (
            version INTEGER PRIMARY KEY,
            nom TEXT NOT NULL,
            applique_le TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")
        conn.commit()
        cursor.execute("SELECT version FROM schema_version")
        faites = {r[0] for r in cursor.fetchall()}
        for version, nom, migrer in MIGRATIONS:
            if version in faites:
                continue
            try:
                if not IS_PG:
                    # sqlite3 n'ouvre pas seul de transaction avant un ALTER / CREATE :
                    # sans BEGIN, une migration interrompue resterait à moitié appliquée.
                    cursor.execute("BEGIN")
                migrer(cursor)
                cursor.execute("INSERT INTO schema_version (version, nom) VALUES (?, ?)", (version, nom))
                conn.commit()
            except Exception as e:
                conn.rollback()
                raise RuntimeError(f"Migration {version} « {nom} » en échec : {e}") from e
            print(f"[initialiser_db] Migration {version} « {nom} » appliquée.")
    finally:
        conn.close()
    print(f"Base de données initialisée ({'PostgreSQL' if IS_PG else 'SQLite'}).")


if __name__ == "__main__":
    initialiser_db()
