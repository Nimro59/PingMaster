# Architecture technique et base de données

| | |
| :--- | :--- |
| **Fichiers sources** | `src/backend/database.py` (connexion, schéma, migrations), `src/backend/api.py` (requêtes) |
| **Moteurs** | PostgreSQL en production (Neon.tech) · SQLite en développement local |
| **Dernière mise à jour** | 28 octobre 2026 |

## Sommaire

1. [Vue d'ensemble](#1-vue-densemble)
2. [Connexion hybride SQLite / PostgreSQL](#2-connexion-hybride-sqlite--postgresql)
3. [Initialisation et migrations](#3-initialisation-et-migrations)
4. [Schéma des tables](#4-schéma-des-tables)
5. [Données personnelles](#5-données-personnelles)
6. [Limites connues et évolutions prévues](#6-limites-connues-et-évolutions-prévues)

---

## 1. Vue d'ensemble

PingMaster suit une architecture client-serveur classique en trois couches :

```mermaid
flowchart LR
    M["Application mobile<br/>React Native · Expo<br/>(Android, iOS, web)"] -- "HTTPS / JSON" --> A["API REST<br/>Python · FastAPI<br/>(Render)"]
    A -- "SQL" --> P[("PostgreSQL<br/>Neon.tech<br/>production")]
    A -. "SQL" .-> S[("SQLite<br/>pingpong.db<br/>développement")]
```

| Couche | Rôle | Technologies | Hébergement |
| :--- | :--- | :--- | :--- |
| Application mobile | Interface utilisateur, saisie, affichage | React Native 0.81, Expo SDK 54, Expo Router, TypeScript | Application Android générée avec EAS Build (Expo Application Services) |
| API | Règles métier (tournois, barème de points, statistiques), accès aux données | Python 3, FastAPI, Pydantic, Uvicorn | Service web Render |
| Base de données | Stockage persistant | PostgreSQL (production), SQLite (local) | Neon.tech (PostgreSQL serverless) |

L'application mobile ne communique **qu'avec l'API** : elle n'a jamais d'accès direct à la base de données.

---

## 2. Connexion hybride SQLite / PostgreSQL

Le moteur est choisi automatiquement au démarrage selon la variable d'environnement `DATABASE_URL` :

| Situation | `DATABASE_URL` | Moteur utilisé |
| :--- | :--- | :--- |
| Développement local | absente | SQLite, fichier `src/backend/pingpong.db` (chemin modifiable via `SQLITE_PATH`) |
| Production (Render) | `postgresql://…` (Neon) | PostgreSQL via `psycopg2` |

Toutes les routes de l'API passent par une seule fonction, `get_db_connection()`, définie dans `database.py`. Le même code SQL fonctionne donc sur les deux moteurs grâce à trois éléments :

1. **`PostgresWrapper`** : enveloppe la connexion `psycopg2` pour qu'elle se comporte comme `sqlite3` :
   * conversion automatique des marqueurs de paramètres `?` (SQLite) en `%s` (psycopg2), avec échappement des `%` littéraux ;
   * curseur `DictCursor` : les colonnes sont accessibles par nom (`row["nom"]`) comme par position (`row[0]`).
2. **`insert(cursor, requete, params)`** : exécute un `INSERT` et renvoie l'identifiant créé (`lastrowid` sous SQLite, `RETURNING id` sous PostgreSQL, où `lastrowid` n'est pas disponible).
3. **`INTEGRITY_ERRORS`** : regroupe les erreurs de contrainte des deux pilotes (ex. licence en double), pour un traitement unique dans l'API.

Les lignes renvoyées par la base sont converties en dictionnaires avant d'être envoyées en JSON (fonctions `rows()` / `one()` de `api.py`), ce qui garantit le même format de réponse quel que soit le moteur.

Les booléens (`termine`) sont toujours passés en paramètre (`True` / `False`) et jamais écrits en dur (`= 1`), car PostgreSQL refuse de comparer un `BOOLEAN` à un entier.

---

## 3. Initialisation et migrations

La fonction `initialiser_db()` est appelée au **démarrage de l'API** (gestionnaire `lifespan` de FastAPI). Elle :

1. crée les tables manquantes (`CREATE TABLE IF NOT EXISTS`) ;
2. applique une liste de **migrations** qui mettent à niveau une base créée par une version antérieure (ajout de `joueurs.licence`, de `messages.club_id` / `messages.contenu`, de `matchs.points_perdus`, de `matchs_tournoi.ordre`, etc.).

Chaque instruction est exécutée et validée **séparément**, dans un bloc `try … except` avec `rollback()` en cas d'échec. C'est indispensable sous PostgreSQL : la moindre erreur SQL invalide toute la transaction en cours (`InFailedSqlTransaction`). Une migration déjà appliquée échoue simplement sans conséquence.

Commande manuelle (facultative) :

```bash
cd src/backend
python database.py          # crée / met à niveau la base configurée
```

---

## 4. Schéma des tables

```mermaid
erDiagram
    joueurs ||--o{ presences : "pointe"
    joueurs ||--o{ matchs : "gagne / perd"
    joueurs |o--o{ participants_tournoi : "s'inscrit"
    tournois ||--o{ participants_tournoi : "regroupe"
    tournois ||--o{ matchs_tournoi : "contient"
    participants_tournoi |o--o{ matchs_tournoi : "joue"
```

Les tables `posts`, `evenements` et `messages` sont indépendantes. Types indiqués sous la forme PostgreSQL / SQLite lorsqu'ils diffèrent.

### `joueurs` — membres du club

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | Identifiant interne |
| `licence` | `TEXT` | `UNIQUE`, facultatif | Numéro de licence FFTT |
| `nom` | `TEXT` | `NOT NULL` | Nom de famille |
| `prenom` | `TEXT` | `NOT NULL` | Prénom |
| `points` | `REAL` | défaut `500` | Classement interne (initialisé avec les points du joueur, puis modifié par les matchs libres) |
| `club` | `TEXT` | défaut `'Mon Club'` | Club d'appartenance |

### `presences` — pointages aux séances

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | |
| `joueur_id` | `INTEGER` | → `joueurs(id)` | Joueur pointé |
| `date` | `TEXT` | | Date de la séance (`AAAA-MM-JJ`) |
| `statut` | `TEXT` | | `present` ou `absent` (un seul pointage par joueur et par jour, géré par l'API) |

### `matchs` — matchs libres (classement interne)

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | |
| `date` | `TIMESTAMP` | défaut maintenant | Date d'enregistrement |
| `gagnant_id` | `INTEGER` | → `joueurs(id)` | Vainqueur |
| `perdant_id` | `INTEGER` | → `joueurs(id)` | Perdant |
| `points_echanges` | `REAL` | | Points gagnés par le vainqueur (barème FFTT) |
| `points_perdus` | `REAL` | | Points perdus par le perdant (barème FFTT) |

### `posts` — annonces du vestiaire

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | |
| `date` | `TIMESTAMP` | défaut maintenant | Date de publication |
| `auteur` | `TEXT` | `NOT NULL` | Auteur (ex. « Coach ») |
| `titre` | `TEXT` | `NOT NULL` | Titre |
| `contenu` | `TEXT` | `NOT NULL` | Texte de l'annonce |
| `type` | `TEXT` | défaut `'info'` | Catégorie |

### `evenements` — agenda du club

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | |
| `titre` | `TEXT` | `NOT NULL` | Intitulé |
| `date` | `TEXT` | `NOT NULL` | Date `AAAA-MM-JJ` (convertie depuis `JJ-MM-AAAA` si besoin) |
| `heure` | `TEXT` | `NOT NULL` | Heure de début (`HH:MM`) |
| `type` | `TEXT` | défaut `'entrainement'` | `entrainement`, `match` ou `reunion` |
| `lieu` | `TEXT` | défaut `'Salle du Club'` | Lieu |
| `description` | `TEXT` | facultatif | Informations complémentaires |

### `tournois` — en-tête d'un tournoi interne

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | |
| `nom` | `TEXT` | `NOT NULL` | Nom du tournoi |
| `date` | `TIMESTAMP` | défaut maintenant | Date de création |
| `status` | `TEXT` | défaut `'inscription'` | `inscription`, `poules`, `tableau`, `termine` |
| `nb_tables` | `INTEGER` | défaut `4` | Tables disponibles (information) |

### `participants_tournoi` — inscrits (membres ou invités)

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | Identifiant d'inscription (utilisé dans les matchs) |
| `tournoi_id` | `INTEGER` | → `tournois(id)` | Tournoi |
| `joueur_id` | `INTEGER` | → `joueurs(id)`, facultatif | Renseigné pour un membre du club |
| `nom_invite` | `TEXT` | facultatif | Renseigné pour un joueur extérieur |
| `points_depart` | `INTEGER` | défaut `500` | Points servant au placement en poule |
| `poule` | `TEXT` | facultatif | Lettre de poule (`A`, `B`…) attribuée à la génération |

### `matchs_tournoi` — rencontres d'un tournoi

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | |
| `tournoi_id` | `INTEGER` | → `tournois(id)` | Tournoi |
| `poule` | `TEXT` | | Lettre de poule, ou `'Tableau'` pour la phase finale |
| `joueur1_id` | `INTEGER` | → `participants_tournoi(id)`, facultatif | `NULL` = exempt |
| `joueur2_id` | `INTEGER` | → `participants_tournoi(id)`, facultatif | `NULL` = exempt |
| `score1` / `score2` | `INTEGER` | défaut `0` | Manches gagnées par chaque joueur |
| `termine` | `BOOLEAN` | défaut faux | Résultat validé |
| `tour` | `TEXT` | | `"1"`, `"2"`… en poule ; `1/16` … `Finale` en tableau |
| `ordre` | `INTEGER` | facultatif | Position du match dans son tour de tableau (sert à la qualification automatique) |

### `messages` — messagerie du club

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | |
| `club_id` | `INTEGER` | défaut `1` | Salon du club |
| `auteur` | `TEXT` | `NOT NULL` | Nom affiché de l'expéditeur |
| `contenu` | `TEXT` | `NOT NULL` | Message (2 000 caractères maximum) |
| `date` | `TIMESTAMP` | défaut maintenant | Horodatage (UTC) |

---

## 5. Données personnelles

| Donnée | Où | Finalité |
| :--- | :--- | :--- |
| Nom, prénom, numéro de licence, points | `joueurs` | Identifier les membres, classement interne |
| Présences aux séances | `presences` | Suivi de l'assiduité par l'encadrement |
| Résultats de matchs libres et de tournois | `matchs`, `matchs_tournoi` | Statistiques et organisation sportive |
| Messages et annonces | `messages`, `posts` | Communication interne |

Principes appliqués :

* **Minimisation :** aucune adresse, date de naissance, coordonnée téléphonique ou donnée de santé n'est collectée.
* **Secrets hors du code :** l'URL de connexion PostgreSQL est fournie par variable d'environnement (`DATABASE_URL`) ; les fichiers `.env` sont exclus du dépôt Git.
* **Données FFTT (à venir) :** en cas d'accès à l'API fédérale Smartping, les données récupérées ne seront conservées qu'en cache, 24 heures au maximum, conformément aux conditions générales d'utilisation de la FFTT, et ne seront ni revendues, ni utilisées à des fins publicitaires.

---

## 6. Limites connues et évolutions prévues

| Sujet | Situation actuelle | Évolution prévue |
| :--- | :--- | :--- |
| Authentification | Aucune : l'API est ouverte et le rôle « administrateur » est géré localement sur le téléphone. | Comptes utilisateurs, jetons d'accès et rôles (joueur, entraîneur, bureau) vérifiés côté serveur. |
| Multi-club | Seule la messagerie est séparée par club (`club_id`). Joueurs, tournois et agenda sont communs à une instance. | Ajout d'une table `clubs` et d'un `club_id` sur toutes les données. |
| Temps réel | Rafraîchissement périodique (2 s pour la discussion, 3 s pour les directs). | WebSocket ou notifications push. |
| Directs | Conservés en mémoire : perdus au redémarrage du serveur. | Persistance optionnelle des matchs diffusés. |
| CORS | Toutes les origines autorisées. | Restreindre aux domaines de l'application web une fois l'authentification en place. |
| Données de test dans le dépôt | Le fichier `src/backend/pingpong.db` et le script `importer_joueurs.py` (noms et licences de joueurs réels) sont versionnés dans le dépôt Git. | Les retirer du dépôt et de son historique, et utiliser uniquement des données fictives. |
| Hébergement | Sur une offre gratuite, le service Render se met en veille après une période d'inactivité : le premier appel peut prendre plusieurs dizaines de secondes. | Offre payante ou hébergeur sans mise en veille si l'usage le justifie. |
