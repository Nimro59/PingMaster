# Architecture technique et base de données

| | |
| :--- | :--- |
| **Fichiers sources** | `src/backend/database.py` (connexion, schéma, migrations), `src/backend/routers/` (requêtes), `src/backend/securite.py` (mots de passe, jetons, rôles), `src/backend/comptes.py` (profil, club, rattachements) |
| **Moteurs** | PostgreSQL en production (Neon.tech) · SQLite en développement local |
| **Dernière mise à jour** | 7 novembre 2026 |

## Sommaire

1. [Vue d'ensemble](#1-vue-densemble)
2. [Connexion hybride SQLite / PostgreSQL](#2-connexion-hybride-sqlite--postgresql)
3. [Initialisation et migrations](#3-initialisation-et-migrations)
4. [Schéma des tables](#4-schéma-des-tables)
5. [Comptes et sécurité](#5-comptes-et-sécurité)
6. [Données personnelles](#6-données-personnelles)
7. [Limites connues et évolutions prévues](#7-limites-connues-et-évolutions-prévues)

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
| API | Comptes et droits, règles métier (tournois, barème de points, statistiques), accès aux données | Python 3, FastAPI, Pydantic, Uvicorn, PyJWT, bcrypt | Service web Render |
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

Les lignes renvoyées par la base sont converties en dictionnaires avant d'être envoyées en JSON (fonctions `rows()` / `one()` de `database.py`), ce qui garantit le même format de réponse quel que soit le moteur.

Les booléens (`termine`) sont toujours passés en paramètre (`True` / `False`) et jamais écrits en dur (`= 1`), car PostgreSQL refuse de comparer un `BOOLEAN` à un entier. Les indicateurs ajoutés au lot 1 (`actif`, `doit_changer_mdp`) sont au contraire des colonnes `INTEGER` valant `0` / `1` sur les deux moteurs : on leur passe toujours des entiers Python, jamais `True` / `False`. L'API les convertit en vrais booléens JSON.

**Réutilisation des connexions PostgreSQL.** Depuis le lot 1, une requête authentifiée lit d'abord le compte connecté, puis exécute la route : deux connexions. Ouvrir une connexion TLS vers Neon coûte bien plus cher qu'une requête SQL. `PostgresWrapper.close()` ne ferme donc pas la connexion : il annule toute transaction restée ouverte (`rollback()`) et la remet dans une petite réserve (8 connexions au plus), reprise par le prochain `get_db_connection()`. Une connexion inactive depuis plus de 10 secondes est vérifiée (`SELECT 1`) avant d'être reprise, et elle est fermée après 60 secondes d'inactivité (le serveur a pu la couper, par exemple pendant la mise en veille de Neon). Si le serveur a coupé une connexion reprise de la réserve (redémarrage de Neon, coupure réseau), sa première requête échoue : la connexion est alors remplacée par une neuve et la requête rejouée, **une seule fois et seulement avant toute requête réussie** sur cette connexion (aucune transaction en cours n'est perdue) ; une coupure en cours de transaction remonte en erreur. Fermer deux fois la même connexion est sans effet. Sous SQLite, rien ne change.

---

## 3. Initialisation et migrations

La fonction `initialiser_db()` est appelée au **démarrage de l'API** (gestionnaire `lifespan` de FastAPI). Les migrations sont **versionnées** :

- la table `schema_version` (`version`, `nom`, `applique_le`) liste les migrations déjà appliquées ;
- `MIGRATIONS` (dans `database.py`) est la liste ordonnée `(numéro, nom, fonction)` ; chaque fonction reçoit un curseur ;
- au démarrage, chaque migration absente de `schema_version` est appliquée **une seule fois**, puis enregistrée et validée (`commit`) ;
- si une migration échoue : `rollback()`, puis exception — le démarrage de l'API s'arrête au lieu de tourner sur un schéma incomplet. Sous SQLite, un `BEGIN` explicite rend la migration atomique.

| Version | Nom | Contenu |
| :---: | :--- | :--- |
| 1 | `socle` | Schéma d'origine (`CREATE TABLE IF NOT EXISTS`) et anciennes mises à niveau (ajout de `joueurs.licence`, de `messages.club_id` / `messages.contenu`, de `matchs.points_perdus`, de `matchs_tournoi.ordre`, etc.). Ces dernières sont tentées une par une avec `rollback()` en cas d'échec (indispensable sous PostgreSQL, où la moindre erreur invalide toute la transaction en cours) : une base créée par une version antérieure de l'API arrive ainsi dans le même état qu'une base neuve. |
| 2 | `comptes` | Lot 1 : tables `club` (créée avec **une ligne** : id `1`, nom `'Mon club'`, le vrai nom étant saisi dans l'écran d'administration), `utilisateurs` et `utilisateur_joueurs` ; colonnes `club_id INTEGER DEFAULT 1` sur `joueurs`, `posts`, `evenements`, `presences`, `tournois`, `matchs` ; `actif INTEGER DEFAULT 1`, `sexe`, `categorie`, `type_licence` sur `joueurs` ; `auteur_id` sur `posts` et `messages` ; index `idx_uj_joueur` et `idx_messages_club`. Les lignes existantes reçoivent `club_id = 1` et `actif = 1` (valeurs par défaut). Les anciens messages dont `club_id` n'est pas `1` (l'ancienne application envoyait l'identifiant d'un club de démonstration : `2`, `Date.now()`…) ou est `NULL` sont rattachés au club 1 (`UPDATE messages SET club_id = 1`). Rien n'est supprimé ; aucune autre donnée n'est réécrite. |

Une base de production antérieure au lot 1 (sans `schema_version`) passe donc par les migrations 1 puis 2 au premier démarrage, et `schema_version` contient ensuite `[1, 2]`. Une copie de la base de référence a été migrée deux fois : mêmes comptages de lignes, données d'origine intactes, schéma identique à celui d'une base neuve (essai fait avant l'ajout du rattachement des anciens messages au club 1). `tests/test_api.py` vérifie ce passage sur chaque moteur lorsqu'il démarre sur une base vide, y compris le rattachement au club 1 de messages d'autres `club_id` et sans `club_id`.

Pour une nouvelle migration : ajouter `(N, "nom", fonction)` en fin de liste, sans jamais modifier une migration déjà livrée. Outils disponibles : `colonnes(cursor, table)` (noms des colonnes existantes) et `ajouter_colonne(cursor, table, "nom TYPE DEFAULT ...")` (sans effet si la colonne existe). Ne jamais écrire de « ? » littéral dans le texte SQL (converti en paramètre sous PostgreSQL).

Commande manuelle (facultative) :

```bash
cd src/backend
python database.py          # crée / met à niveau la base configurée
```

---

## 4. Schéma des tables

```mermaid
erDiagram
    club ||--o{ utilisateurs : "regroupe"
    utilisateurs ||--o{ utilisateur_joueurs : "demande"
    joueurs ||--o{ utilisateur_joueurs : "est rattaché"
    joueurs ||--o{ presences : "pointe"
    joueurs ||--o{ matchs : "gagne / perd"
    joueurs |o--o{ participants_tournoi : "s'inscrit"
    tournois ||--o{ participants_tournoi : "regroupe"
    tournois ||--o{ matchs_tournoi : "contient"
    participants_tournoi |o--o{ matchs_tournoi : "joue"
```

Les données du club (`joueurs`, `posts`, `evenements`, `presences`, `tournois`, `matchs`, `messages`) portent un `club_id` (valeur `1`) : toutes les lectures de l'API sont filtrées dessus et toute création reçoit le `club_id` du compte connecté. `participants_tournoi` et `matchs_tournoi` dépendent de leur tournoi. `posts.auteur_id` et `messages.auteur_id` désignent le compte auteur (sans clé étrangère : ils passent à `NULL` à la suppression du compte). Types indiqués sous la forme PostgreSQL / SQLite lorsqu'ils diffèrent.

### `schema_version` — migrations appliquées

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `version` | `INTEGER` | clé primaire | Numéro de migration |
| `nom` | `TEXT` | `NOT NULL` | Nom de la migration (`socle`, `comptes`) |
| `applique_le` | `TIMESTAMP` | défaut maintenant | Date d'application |

### `club` — le club (une seule ligne aujourd'hui)

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | `1` |
| `nom` | `TEXT` | `NOT NULL` | Nom affiché (`'Mon club'` tant que l'admin ne l'a pas saisi) |
| `numero_affiliation` | `TEXT` | facultatif | N° d'affiliation FFTT |
| `ville` | `TEXT` | facultatif | Ville |
| `salle_nom` | `TEXT` | facultatif | Nom de la salle |
| `salle_adresse` | `TEXT` | facultatif | Adresse de la salle |
| `code_invitation_hash` | `TEXT` | facultatif | Code club haché (bcrypt) ; `NULL` tant qu'aucun code n'est défini |
| `cree_le` | `TIMESTAMP` | défaut maintenant | |

### `utilisateurs` — comptes

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | |
| `club_id` | `INTEGER` | défaut `1`, → `club(id)` | Club du compte |
| `email` | `TEXT` | `UNIQUE`, `NOT NULL` | En minuscules, sans espaces autour |
| `mdp_hash` | `TEXT` | `NOT NULL` | Mot de passe haché (bcrypt) |
| `prenom` / `nom` | `TEXT` | `NOT NULL` | Identité affichée (auteur des annonces et messages) |
| `role` | `TEXT` | défaut `'membre'` | `membre`, `entraineur`, `bureau` ou `admin` |
| `actif` | `INTEGER` | défaut `1` | `0` = compte désactivé |
| `doit_changer_mdp` | `INTEGER` | défaut `0` | `1` après un mot de passe temporaire |
| `jeton_version` | `INTEGER` | défaut `0` | Augmentée pour fermer toutes les sessions du compte |
| `consenti_le` | `TIMESTAMP` | facultatif | Date d'acceptation de la politique de confidentialité |
| `cree_le` | `TIMESTAMP` | défaut maintenant | |
| `derniere_connexion` | `TIMESTAMP` | facultatif | |

### `utilisateur_joueurs` — rattachements compte ↔ licencié

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | |
| `utilisateur_id` | `INTEGER` | → `utilisateurs(id)` | Compte demandeur |
| `joueur_id` | `INTEGER` | → `joueurs(id)` | Licencié |
| `lien` | `TEXT` | `NOT NULL` | `moi` (le licencié est le titulaire du compte) ou `enfant` |
| `statut` | `TEXT` | défaut `'en_attente'` | `en_attente`, `valide` ou `refuse` |
| `cree_le` | `TIMESTAMP` | défaut maintenant | Date de la (dernière) demande |
| `valide_par` | `INTEGER` | facultatif | Compte du bureau qui a validé ou refusé |
| `valide_le` | `TIMESTAMP` | facultatif | |

Contrainte `UNIQUE (utilisateur_id, joueur_id)`. Règles appliquées par l'API : un seul lien `moi` non refusé par compte, un seul lien `moi` **validé** par licencié ; plusieurs comptes peuvent avoir un lien `enfant` vers le même licencié.

### `joueurs` — membres du club

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | Identifiant interne |
| `licence` | `TEXT` | `UNIQUE`, facultatif | Numéro de licence FFTT |
| `nom` | `TEXT` | `NOT NULL` | Nom de famille |
| `prenom` | `TEXT` | `NOT NULL` | Prénom |
| `points` | `REAL` | défaut `500` | Classement interne (initialisé avec les points du joueur, puis modifié par les matchs libres) |
| `club` | `TEXT` | défaut `'Mon Club'` | Club d'appartenance (texte libre ; l'API y met par défaut le nom du club) |
| `club_id` | `INTEGER` | défaut `1` | Club |
| `actif` | `INTEGER` | défaut `1` | `0` = licencié masqué (n'apparaît plus dans `GET /joueurs`) |
| `sexe` | `TEXT` | facultatif | |
| `categorie` | `TEXT` | facultatif | Catégorie d'âge |
| `type_licence` | `TEXT` | facultatif | `traditionnelle`, `promotionnelle` ou `loisir` |

### `presences` — pointages aux séances

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | |
| `joueur_id` | `INTEGER` | → `joueurs(id)` | Joueur pointé |
| `date` | `TEXT` | | Date de la séance (`AAAA-MM-JJ`, validée par l'API) |
| `statut` | `TEXT` | | `present` ou `absent`, seules valeurs acceptées par l'API (un seul pointage par joueur et par jour, géré par l'API) |
| `club_id` | `INTEGER` | défaut `1` | Club |

### `matchs` — matchs libres (classement interne)

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | |
| `date` | `TIMESTAMP` | défaut maintenant | Date d'enregistrement |
| `gagnant_id` | `INTEGER` | → `joueurs(id)` | Vainqueur |
| `perdant_id` | `INTEGER` | → `joueurs(id)` | Perdant |
| `points_echanges` | `REAL` | | Points gagnés par le vainqueur (barème FFTT) |
| `points_perdus` | `REAL` | | Points perdus par le perdant (barème FFTT) |
| `club_id` | `INTEGER` | défaut `1` | Club |

### `posts` — annonces du vestiaire

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | |
| `date` | `TIMESTAMP` | défaut maintenant | Date de publication |
| `auteur` | `TEXT` | `NOT NULL` | « Prénom Nom » du compte auteur, fixé par l'API (« Ancien membre » après suppression du compte) |
| `titre` | `TEXT` | `NOT NULL` | Titre |
| `contenu` | `TEXT` | `NOT NULL` | Texte de l'annonce |
| `type` | `TEXT` | défaut `'info'` | Catégorie |
| `club_id` | `INTEGER` | défaut `1` | Club |
| `auteur_id` | `INTEGER` | facultatif | Compte auteur (`NULL` pour les annonces antérieures au lot 1 ou après suppression du compte) |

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
| `club_id` | `INTEGER` | défaut `1` | Club |

### `tournois` — en-tête d'un tournoi interne

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | |
| `nom` | `TEXT` | `NOT NULL` | Nom du tournoi |
| `date` | `TIMESTAMP` | défaut maintenant | Date de création |
| `status` | `TEXT` | défaut `'inscription'` | `inscription`, `poules`, `tableau`, `termine` |
| `nb_tables` | `INTEGER` | défaut `4` | Tables disponibles (information) |
| `club_id` | `INTEGER` | défaut `1` | Club organisateur |

### `participants_tournoi` — inscrits (membres ou invités)

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | Identifiant d'inscription (utilisé dans les matchs) |
| `tournoi_id` | `INTEGER` | → `tournois(id)` | Tournoi |
| `joueur_id` | `INTEGER` | → `joueurs(id)`, facultatif | Renseigné pour un membre du club |
| `nom_invite` | `TEXT` | facultatif | Renseigné pour un joueur extérieur |
| `points_depart` | `INTEGER` | défaut `500` | Points servant au placement en poule : ceux de la fiche du licencié (arrondis), ou ceux saisis pour un invité |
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
| `club_id` | `INTEGER` | défaut `1` | Salon du club (celui du compte expéditeur ; `1` pour les messages antérieurs au lot 1, voir migration 2) |
| `auteur` | `TEXT` | `NOT NULL` | « Prénom Nom » du compte, fixé par l'API (« Ancien membre » après suppression du compte) |
| `contenu` | `TEXT` | `NOT NULL` | Message (2 000 caractères maximum) |
| `date` | `TIMESTAMP` | défaut maintenant | Horodatage (UTC) |
| `auteur_id` | `INTEGER` | facultatif | Compte expéditeur (`NULL` pour les messages antérieurs au lot 1 ou après suppression du compte) |

Index `idx_messages_club (club_id, id)` pour la lecture des 50 derniers messages.

---

## 5. Comptes et sécurité

| Élément | Fonctionnement |
| :--- | :--- |
| Mots de passe | Hachés avec **bcrypt** (coût `BCRYPT_ROUNDS`, 12 par défaut ; seuls les 72 premiers octets comptent). Jamais renvoyés. |
| Code club | Haché avec bcrypt dans `club.code_invitation_hash`, comparé sans tenir compte de la casse ni des espaces autour. Jamais renvoyé. |
| Jetons | JWT HS256 signé avec `JWT_SECRET`, valable 30 jours : `{"sub": "<id>", "ver": <jeton_version>, "exp": …}`. À chaque requête, l'API relit le compte : compte supprimé ou désactivé, ou `ver` ≠ `jeton_version` → `401`. |
| Fermer les sessions | `jeton_version` augmente au changement de mot de passe, au mot de passe temporaire et à la désactivation du compte. |
| Mot de passe temporaire | Tant que `doit_changer_mdp = 1`, `utilisateur_courant` répond `403` sur toute route sauf `GET /moi`, `POST /moi/mdp` et `GET /club`. |
| Rôles | `membre` < `entraineur` < `bureau` < `admin`, vérifiés côté serveur par les dépendances FastAPI `utilisateur_courant` et `exiger(rôle)` (`securite.py`). |
| Premier admin | Le compte de l'e-mail `ADMIN_EMAIL` devient admin **uniquement si le club n'a aucun admin actif** : à l'inscription (sans code tant que le club n'en a pas), ou à la connexion (secours). Une fois un admin en place, ce compte s'inscrit comme simple membre. Il reste toujours au moins un admin actif. |
| Tentatives | 10 échecs en 15 minutes → `429`, par adresse IP (connexion et code club ; `True-Client-IP` ou `CF-Connecting-IP` posés par Cloudflare devant Render, à défaut première valeur de `X-Forwarded-For`) et par e-mail de connexion (normalisé). Compteurs en mémoire, 5 000 au plus. |

Variables d'environnement (Render) :

| Variable | Rôle |
| :--- | :--- |
| `DATABASE_URL` | Base PostgreSQL (absente : SQLite local) |
| `JWT_SECRET` | Clé de signature des jetons : longue chaîne aléatoire (32 caractères au moins). Absente : clé aléatoire générée au démarrage, avec un avertissement, et toutes les sessions sont perdues à chaque redémarrage. |
| `ADMIN_EMAIL` | E-mail du premier administrateur (admin seulement tant que le club n'a aucun admin actif) |
| `BCRYPT_ROUNDS` | Coût bcrypt (facultatif, 12 par défaut ; 4 dans les tests) |

---

## 6. Données personnelles

| Donnée | Où | Finalité |
| :--- | :--- | :--- |
| E-mail, prénom, nom, mot de passe haché, rôle | `utilisateurs` | Compte, connexion, droits dans l'application |
| Date de consentement, dates de création et de dernière connexion | `utilisateurs` | Preuve du consentement, suivi des comptes inactifs |
| Lien compte ↔ licencié (soi, ses enfants) | `utilisateur_joueurs` | Pointer et inscrire ses enfants ; validé par le bureau |
| Nom, prénom, numéro de licence, points, sexe, catégorie, type de licence | `joueurs` | Identifier les licenciés, classement interne |
| Présences aux séances | `presences` | Suivi de l'assiduité par l'encadrement |
| Résultats de matchs libres et de tournois | `matchs`, `matchs_tournoi` | Statistiques et organisation sportive |
| Messages et annonces | `messages`, `posts` | Communication interne |

Principes appliqués :

* **Minimisation :** aucune adresse postale, date de naissance, coordonnée téléphonique ou donnée de santé n'est collectée.
* **Consentement :** l'inscription exige l'acceptation de la politique de confidentialité (`consenti_le`).
* **Suppression du compte** (`DELETE /moi`) : le compte et ses rattachements sont effacés ; ses annonces et messages restent visibles mais anonymisés (« Ancien membre », `auteur_id` à `NULL`). Les fiches licenciés, qui appartiennent au club, sont conservées.
* **Mineurs :** un enfant n'a pas besoin de compte : un parent rattache sa fiche licencié (lien `enfant`), après validation par le bureau.
* **Secrets hors du code :** `DATABASE_URL`, `JWT_SECRET` et `ADMIN_EMAIL` sont des variables d'environnement ; les fichiers `.env` sont exclus du dépôt Git.
* **Données FFTT (à venir) :** en cas d'accès à l'API fédérale Smartping, les données récupérées ne seront conservées qu'en cache, 24 heures au maximum, conformément aux conditions générales d'utilisation de la FFTT, et ne seront ni revendues, ni utilisées à des fins publicitaires.

---

## 7. Limites connues et évolutions prévues

| Sujet | Situation actuelle | Évolution prévue |
| :--- | :--- | :--- |
| Multi-club | Toutes les données portent `club_id = 1` et l'API filtre dessus, mais l'inscription rattache toujours au club 1 et aucun écran ne gère plusieurs clubs. | Choix du club à l'inscription (code club propre à chaque club) quand l'application s'ouvrira à d'autres clubs. |
| Limitation des tentatives | Compteurs en mémoire (remis à zéro au redémarrage, propres à chaque processus). L'adresse vient de `True-Client-IP` / `CF-Connecting-IP`, posés par Cloudflare devant Render mais non documentés par Render : à revérifier en cas de changement d'hébergeur (sans eux, le repli `X-Forwarded-For` peut être falsifié par le client). Une adresse IPv6 est comptée seule (pas de regroupement par préfixe /64). Le compteur par compte permet à un tiers de bloquer la connexion d'un compte pendant 15 minutes. | Stocker les échecs en base ; regrouper les adresses IPv6 par /64. |
| Temps réel | Rafraîchissement périodique (2 s pour la discussion, 3 s pour les directs). | WebSocket ou notifications push. |
| Directs | Conservés en mémoire (20 par club au plus) : perdus au redémarrage du serveur. | Persistance optionnelle des matchs diffusés. |
| CORS | Toutes les origines autorisées. | Restreindre aux domaines de la version web (lot 8). |
| Hébergement | Sur une offre gratuite, le service Render se met en veille après une période d'inactivité : le premier appel peut prendre plusieurs dizaines de secondes. | Offre payante ou hébergeur sans mise en veille si l'usage le justifie. |
