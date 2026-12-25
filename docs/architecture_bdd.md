# Architecture technique et base de données

| | |
| :--- | :--- |
| **Fichiers sources** | `src/backend/database.py` (connexion, schéma, migrations), `src/backend/routers/` (requêtes), `src/backend/securite.py` (mots de passe, jetons, rôles), `src/backend/comptes.py` (profil, club, rattachements, visibilité des fiches), `src/backend/fftt.py` (catégories, types de licence, phases, lecture des données de la FFTT), `src/backend/smartping.py` (API Smartping de la FFTT et son cache), `src/backend/equipes_fftt.py` (championnat par équipes de la FFTT), `src/backend/import_licencies.py` (lecture des fichiers de licenciés), `src/backend/championnat.py` (règles de qualification du championnat, rappels), `src/backend/canaux.py` (canaux et messages privés), `src/backend/entraide.py` (« Qui fait quoi »), `src/backend/vie.py` (rappels de l'agenda, anonymisation, ménage), `src/backend/sauvegarde.py` (sauvegarde du club et remise en place) |
| **Moteurs** | PostgreSQL en production (Neon.tech) · SQLite en développement local |
| **Dernière mise à jour** | 25 décembre 2026 (lot 17, migration 19) |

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
| API | Comptes et droits, règles métier (tournois, barème de points, import des licenciés, statistiques), accès aux données | Python 3, FastAPI, Pydantic, Uvicorn, PyJWT, bcrypt, openpyxl (lecture xlsx, avec defusedxml) | Service web Render |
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

`joueurs.points` est un `REAL`, donc en simple précision sous PostgreSQL : `612.37` y revient en `612.3699951171875`. L'API arrondit toujours les points à 2 décimales (`fftt.arrondi`). La table `points_historique` (lot 2) utilise `DOUBLE PRECISION` pour ne pas avoir ce défaut.

**Envois groupés et verrou (lot 2).** Le curseur PostgreSQL accepte `executemany` : les instructions partent par paquets de 1 000 (`execute_batch`), avec la même reconnexion que `execute`. L'import des licenciés écrit ainsi en un nombre fixe de requêtes. `verrou_club(cursor, club_id)` pose sous PostgreSQL un `SELECT … FOR UPDATE` sur la ligne du club, jusqu'à la fin de la transaction. Il est pris en premier par l'application d'un import, `POST` et `PATCH /admin/licencies`, `POST /joueur/ajouter` et `POST /match` : ces écritures sur les joueurs passent l'une après l'autre. Sans objet sous SQLite (développement).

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
| 3 | `licencies` | Lot 2 : colonne `joueurs.maj_le` ; tables `points_historique` (index unique `idx_ph_jour`) et `imports` ; licences vides ou faites d'espaces remises à `NULL` ; vocabulaire de `type_licence` converti en une seule instruction (`traditionnelle` → `competition`, `promotionnelle` → `loisir`, ancien `loisir` → `non_licencie` ; voir §4). Ajouts seulement : rien n'est supprimé. |
| 4 | `notifications` | Lot 3 : tables `appareils`, `preferences_notif` et `tickets_push` ; colonnes `posts.important`, `evenements.statut`, `motif_annulation`, `maj_le` et `auteur_id`, `messages.mentions`. Les lignes existantes reçoivent `important = 0` et `statut = 'prevu'`. Ajouts seulement. |
| 5 | `entrainements` | Lot 4 : tables `groupes`, `joueur_groupes`, `creneaux`, `fermetures`, `seances` ; `presences` complétée **sur place** (`seance_id`, `motif`, `motif_texte`, `pointe_par`, `par_encadrement`, `pointe_le`, index unique `idx_presences_seance`) pour que l'API précédente lise encore la table. Chaque jour déjà pointé devient une séance ponctuelle sans groupe ni heure ; un doublon du même jour garde le pointage le plus récent ; une date `JJ-MM-AAAA` est reprise, une date illisible laissée sans séance. Rien n'est supprimé. |
| 6 | `championnat` | Lot 5 : tables `equipes`, `equipe_joueurs`, `rencontres`, `disponibilites`, `compositions`, `covoiturages`, `passagers`, `officiels`, `regles` (remplie pour chaque club avec les valeurs FFTT de `championnat.REGLES`), `rappels` ; colonnes `joueurs.etranger`, `mute_saison`, `mutation_exceptionnelle`, `club_quitte` (anciens joueurs : `0`, `NULL`) et `posts.cle` (index unique `idx_posts_cle`). Ajouts seulement. |
| 7 | `tournois` | Lot 6 : options sur `tournois` (`jour`, `heure`, `cloture`, `description`, `double`, `manches`, `places`, `consolante`, `detail`, `handicap_pas`, `handicap_max`, `arbitrage`) ; partenaire (`joueur2_id`, `nom_invite2`) et `place` finale sur `participants_tournoi` ; sous-tableau (`place`, `taille`), table, arbitre, forfait et détail des manches sur `matchs_tournoi` ; index `idx_mt_tournoi`, `idx_pt_tournoi`. Les matchs de tableau existants reçoivent `place = 1` et la taille de leur tour (`Finale` = 2, `1/2` = 4…) ; les tournois existants : 3 manches gagnantes, simple, sans arbitre proposé. Ajouts seulement. |
| 8 | `vie_du_club` | Lot 7 : tables `canaux` (créée avec les 4 canaux fixes de chaque club), `canal_etats`, `reponses_evenement`, `droit_image`, `documents`, `dossiers`, `lives` ; colonnes `messages.canal_id`, `epingle_le`, `epingle_par` (index `idx_messages_canal`), `posts.epingle_le`, `utilisateurs.annonces_lues`, `telephone`, `annuaire`, `evenements.reponse`, `joueurs.inactif_depuis`, `anonymise_le`. Les anciens messages passent dans le canal Général ; les comptes existants ont tout lu (Général et annonces) ; un compte qui avait activé « Tous les messages » suit Général ; un joueur déjà inactif reçoit comme date d'inactivité celle de sa dernière modification (`maj_le`), sinon le jour de la migration. Ajouts seulement. |
| 9 | `tenues_sondages` | Fin du lot 7 (P3) : tables `tenues`, `sondages`, `sondage_options`, `sondage_votes` (index `idx_votes_sondage`), `signalements`. Tables neuves seulement. |
| 10 | `photos_salle` | Fin du lot 7 (photos, salle ouverte) : tables `photos` (index `idx_photos_cible`) et `salle_etats` ; colonne `utilisateurs.porte_cle` (défaut `0`). Ajouts seulement. |
| 11 | `web_push` | Lot 8 : colonne `appareils.cles` (clés de chiffrement d'un navigateur abonné ; `NULL` pour Android). Ajout seulement. |
| 12 | `securite` | Audit de sécurité : table `journal_securite` (index `idx_journal_securite_le`) ; colonne `utilisateurs.mdp_temp_expire` (les mots de passe temporaires en cours reçoivent 72 h à partir de la mise à niveau). |
| 13 | `fftt` | Lot 10 : tables `fftt_cache` et `reglages`. Les points viennent désormais de la seule API de la FFTT (CGU, art. 4.1) : **`joueurs.points` est mis à `NULL` et `points_historique` vidée**. Seule migration qui efface des données : des points recopiés d'un fichier, que la FFTT redonne. |
| 14 | `messages_prives` | Lot 14 : table `blocages` ; colonnes `canaux.membre1_id` et `membre2_id` (`NULL` : canal du club), `utilisateurs.prive` (défaut `1`). Le titre des tours du critérium déjà dans l'agenda suit le nouveau libellé (« Critérium fédéral, tour 2 » : `criterium.py` retrouve l'événement par son titre). Ajouts seulement. |
| 15 | `disponibilites` | Lot 15 : colonnes `disponibilites.sauf` (moments où le joueur n'est pas libre) et `disponibilites.voiture` (défaut `0`). Ajouts seulement ; le nouveau statut `reserve` n'a besoin d'aucun changement. |
| 16 | `lectures` | Lot 16 : colonnes `utilisateurs.messages_recus` et `utilisateurs.lecture` (défaut `1`). Les messages privés ont leur propre catégorie de notifications (`prives`) : le choix fait pour `messages` y est recopié. Ajouts seulement. |
| 17 | `messagerie` | Lot 16 : tables `reactions` et `salon_membres` ; colonnes `messages.reponse_a`, `modifie_le`, `transfere`, `systeme`, `cle` (index unique `idx_messages_cle`) et `appareils.bandeau`. Ajouts seulement. |
| 18 | `jeu` | Lot 16 : colonnes `joueurs.main` et `joueurs.style`, pour les doubles conseillés. Ajouts seulement. |
| 19 | `vie_pratique` | Lot 17 : tables `venues`, `entraide_taches`, `entraide_inscrits`, `reprise_campagnes`, `reprises`, `essais` ; colonnes `seances.programme`, `club.essai_ouvert` (défaut `0`), `essai_texte`, `essai_contact`. La liste habituelle des jours à domicile reçoit quatre tâches. Ajouts seulement. |

La base de production, déjà en lot 1 (`[1, 2]`), ne reçoit que la migration 3 au premier démarrage de l'API 1.3.0. Une base plus ancienne (sans `schema_version`) passe par les migrations 1, 2 et 3. Dans les deux cas, `schema_version` contient ensuite `[1, 2, 3]`. Pour le lot 1, une copie de la base de référence a été migrée deux fois : mêmes comptages de lignes, données d'origine intactes, schéma identique à celui d'une base neuve (essai fait avant l'ajout du rattachement des anciens messages au club 1). Pour le lot 2, une nouvelle copie de cette base de référence (antérieure au lot 1) a été migrée deux fois, migrations 1 à 3 : `[1, 2, 3]`, mêmes comptages de lignes dans les 9 tables d'origine, licences conservées, `points_historique.points` en double précision. `tests/test_api.py` vérifie ces passages sur chaque moteur lorsqu'il démarre sur une base vide : base « socle » avec des données anciennes → migrations 1 et 2 (`[1, 2]`), puis joueurs écrits avec l'ancien vocabulaire → migration 3, lancée deux fois de suite (`[1, 2, 3]`, lignes conservées, licences vides à `NULL`, nouveau vocabulaire, rattachement au club 1 des messages d'autres `club_id` et sans `club_id`).

Pour le lot 4, une copie PostgreSQL de la base de référence (antérieure au lot 1) a été migrée deux fois, migrations 1 à 5 : `[1, 2, 3, 4, 5]`, 4 anciens pointages sur 2 jours repris en 2 séances ; `tests/test_api.py` vérifie la reprise (doublon, date `JJ-MM-AAAA`, date illisible) et le rejeu sans effet.

Pour le lot 5, une copie PostgreSQL de la base de référence a été migrée (migrations 1 à 6 : `[1, 2, 3, 4, 5, 6]`, 14 règles FFTT, joueurs marqués non étrangers) ; `tests/test_api.py` vérifie les colonnes exactes des nouvelles tables, les règles par défaut et le rejeu sans effet. La base de production (`[1 … 5]`) ne reçoit que la migration 6.

Pour le lot 6, une copie PostgreSQL de la base de référence a été migrée deux fois (migrations 1 à 7 : `[1, 2, 3, 4, 5, 6, 7]`, nouvelles colonnes présentes, second passage sans effet). La base de production (`[1 … 6]`) ne reçoit que la migration 7.

Pour le lot 7, une copie PostgreSQL de la base de référence a été migrée deux fois (migrations 1 à 8 : `[1 … 8]`, 4 canaux fixes, les 60 anciens messages dans Général). `tests/test_api.py` vérifie les colonnes exactes des nouvelles tables, le rejeu sans effet, et la migration 8 sur une base qui a déjà des comptes (Général suivi si « Tous les messages » était activé, tout lu, date d'inactivité). La base de production (`[1 … 7]`) ne reçoit que la migration 8. Pour la fin du lot 7, la même copie passe à `[1 … 9]` (deux passages) ; la production (`[1 … 8]`) ne reçoit que la migration 9. Même essai pour la migration 10 (`[1 … 10]`), puis pour la migration 11 du lot 8 (`[1 … 11]`, deux passages).

Pour le lot 10, la migration 13 n'utilise que du SQL commun aux deux moteurs (`CREATE TABLE IF NOT EXISTS`, `UPDATE`, `DELETE`) et les écritures du cache `INSERT … ON CONFLICT (cle) DO UPDATE … excluded` (SQLite 3.24 et plus, PostgreSQL) ; `tests/test_api.py` vérifie, après migration, qu'aucun point n'est enregistré et que `points_historique` reste vide. La production (`[1 … 12]`) ne reçoit que la migration 13.

Pour le lot 14, la migration 14 n'utilise aussi que du SQL commun (`ajouter_colonne`, `CREATE TABLE IF NOT EXISTS`, `UPDATE … REPLACE`) ; `tests/test_api.py` vérifie les colonnes, le rejeu sans effet et le titre des tours. La production (`[1 … 13]`) ne reçoit que la migration 14. Pour le lot 15, la migration 15 ajoute deux colonnes (`ajouter_colonne`) ; la production (`[1 … 14]`) ne reçoit qu'elle. Pour le lot 16, les migrations 16 et 17 n'ajoutent que des colonnes, un index et deux tables ; la production (`[1 … 15]`) a reçu les deux le 24/12/2026, puis la migration 18, deux colonnes. Pour le lot 17, la migration 19 n'ajoute que des tables et des colonnes ; la production (`[1 … 18]`) ne reçoit qu'elle. Depuis le lot 13, l'intégration continue (`.github/workflows/verifications.yml`) rejoue toute la suite sur SQLite et sur PostgreSQL 17 à chaque push.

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
    seances ||--o{ presences : "reçoit"
    groupes ||--o{ joueur_groupes : "regroupe"
    joueurs ||--o{ joueur_groupes : "s'entraîne dans"
    groupes ||--o{ creneaux : "a pour créneaux"
    creneaux |o--o{ seances : "génère"
    groupes |o--o{ seances : "attend"
    fermetures |o--o{ seances : "annule"
    joueurs ||--o{ points_historique : "a pour historique"
    utilisateurs |o..o{ imports : "applique (sans clé étrangère)"
    joueurs ||--o{ matchs : "gagne / perd"
    joueurs |o--o{ participants_tournoi : "s'inscrit"
    tournois ||--o{ participants_tournoi : "regroupe"
    tournois ||--o{ matchs_tournoi : "contient"
    participants_tournoi |o--o{ matchs_tournoi : "joue"
    equipes ||--o{ equipe_joueurs : "a pour effectif"
    joueurs ||--o{ equipe_joueurs : "joue dans"
    equipes ||--o{ rencontres : "dispute"
    rencontres ||--o{ compositions : "aligne"
    joueurs ||--o{ compositions : "est convoqué"
    joueurs ||--o{ disponibilites : "donne"
    rencontres ||--o{ covoiturages : "organise"
    utilisateurs ||--o{ covoiturages : "conduit"
    covoiturages ||--o{ passagers : "emmène"
    joueurs ||--o{ officiels : "arbitre"
    utilisateurs |o--o{ equipes : "capitaine"
    canaux ||--o{ messages : "contient"
    utilisateurs |o--o{ canaux : "converse en privé"
    utilisateurs ||--o{ blocages : "bloque"
    canaux ||--o{ canal_etats : "lu, suivi"
    utilisateurs ||--o{ canal_etats : "lit, suit"
    canaux ||--o{ salon_membres : "groupe"
    utilisateurs ||--o{ salon_membres : "membre"
    messages ||--o{ reactions : "reçoit"
    messages |o--o{ messages : "répond à"
    evenements ||--o{ reponses_evenement : "reçoit"
    utilisateurs ||--o{ reponses_evenement : "répond"
    joueurs ||--o| droit_image : "autorise"
    joueurs ||--o{ dossiers : "a pour dossier"
    seances ||--o{ venues : "attend"
    joueurs ||--o{ venues : "vient"
    evenements |o--o{ entraide_taches : "a besoin de"
    entraide_taches ||--o{ entraide_inscrits : "prise par"
    joueurs ||--o{ reprises : "reprend"
    reprise_campagnes ||--o{ reprises : "demande"
    seances |o--o{ essais : "accueille"
```

Les données du club (`joueurs`, `posts`, `evenements`, `presences`, `tournois`, `matchs`, `messages`, `points_historique`, `imports`, `groupes`, `creneaux`, `fermetures`, `seances`, `equipes`, `rencontres`, `disponibilites`, `officiels`, `regles`) portent un `club_id` (valeur `1`) : toutes les lectures de l'API sont filtrées dessus et toute création reçoit le `club_id` du compte connecté. `participants_tournoi` et `matchs_tournoi` dépendent de leur tournoi, `joueur_groupes` de son groupe. `posts.auteur_id`, `messages.auteur_id` et `imports.utilisateur_id` désignent le compte auteur (sans clé étrangère : ils passent à `NULL` à la suppression du compte). Types indiqués sous la forme PostgreSQL / SQLite lorsqu'ils diffèrent.

### `schema_version` — migrations appliquées

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `version` | `INTEGER` | clé primaire | Numéro de migration |
| `nom` | `TEXT` | `NOT NULL` | Nom de la migration (`socle`, `comptes`, `licencies`) |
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
| `essai_ouvert` | `INTEGER` | défaut `0` | `1` : la page publique « Viens essayer » est ouverte (migration 19) |
| `essai_texte`, `essai_contact` | `TEXT` | facultatif | Mot d'accueil et contact affichés à tous sur cette page |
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
| `cree_le` | `TIMESTAMP` | défaut maintenant | Point de départ des non-lus (messages et annonces) tant que le compte n'a rien lu |
| `derniere_connexion` | `TIMESTAMP` | facultatif | |
| `annonces_lues` | `INTEGER` | facultatif | Identifiant de la dernière annonce lue (jamais en arrière) ; `NULL` : les annonces publiées depuis la création du compte sont nouvelles (migration 8) |
| `telephone` | `TEXT` | facultatif | Numéro donné dans Mon compte (migration 8) |
| `annuaire` | `INTEGER` | défaut `0` | `1` : le compte figure dans l'annuaire (nom, numéro, équipes visibles des membres) ; impossible sans numéro |
| `prive` | `INTEGER` | défaut `1` | `1` : accepte les messages privés, entre adultes seulement, et l'ajout à des groupes (migration 14) |
| `messages_recus` | `INTEGER` | facultatif | Dernier message que l'application du compte a reçu (ouverture de l'accueil ou de la discussion) : « Reçu » chez son auteur (migration 16) |
| `lecture` | `INTEGER` | défaut `1` | `1` : confirmations de lecture, dans les deux sens (migration 16) |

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
| `licence` | `TEXT` | `UNIQUE`, facultatif | Numéro de licence FFTT, toujours en texte. `NULL` si le joueur n'en a pas : une licence vide est enregistrée `NULL` (migration 3, import, ajout à la main) |
| `nom` | `TEXT` | `NOT NULL` | Nom de famille |
| `prenom` | `TEXT` | `NOT NULL` | Prénom |
| `points` | `REAL` | défaut `500` | **Plus utilisée depuis le lot 10** : toujours `NULL` (migration 13 ; l'API écrit `NULL` explicitement, le défaut `500` ne pouvant être retiré sous SQLite). Les points affichés viennent de l'API de la FFTT, d'après `licence`, et ne sont jamais enregistrés ici |
| `club` | `TEXT` | défaut `'Mon Club'` | Club d'appartenance (texte libre ; l'API y met par défaut le nom du club) |
| `club_id` | `INTEGER` | défaut `1` | Club |
| `actif` | `INTEGER` | défaut `1` | `0` = joueur inactif : licencié absent du dernier import, ou désactivé par le bureau. Absent de `GET /joueurs` et `GET /classement` ; **jamais supprimé** (présences, tournois et rattachements y font référence) |
| `sexe` | `TEXT` | facultatif | `M` ou `F` |
| `categorie` | `TEXT` | facultatif | Catégorie d'âge en **code court** : `P`, `B1`, `B2`, `M1`, `M2`, `C1`, `C2`, `J1`, `J2`, `J3`, `J4`, `S`, `V40`, `V45` … `V90` (libellés longs dans `fftt.CATEGORIES`). `NULL` = inconnue, traitée comme celle d'un mineur (§6) |
| `type_licence` | `TEXT` | facultatif | `competition`, `loisir` ou `non_licencie` (tableau ci-dessous) ; `NULL` = inconnu |
| `maj_le` | `TEXT` | facultatif | Date (`AAAA-MM-JJ`, UTC) de la dernière modification par un import ou par le bureau (migration 3) |
| `etranger` | `INTEGER` | défaut `0` | `1` : compte comme étranger en championnat par équipes (RG II.609 : ni UE, ni EEE, ni Suisse, ni Royaume-Uni, sauf moins de 18 ans nés en France ou professionnel reconnu). **Aucune nationalité n'est enregistrée** (migration 6, bureau). Avec `FFTT_INTERNE=1` (lot 11), étranger et muté viennent de la FFTT à la lecture et ces colonnes ne servent plus |
| `mute_saison` | `TEXT` | facultatif | Saison de la mutation (« 2026-2027 ») : muté pour cette saison seulement |
| `mutation_exceptionnelle` | `INTEGER` | défaut `0` | Mutation exceptionnelle (RG II.608.1) |
| `club_quitte` | `TEXT` | facultatif | Club quitté, comparé aux adversaires de la poule (contrôle R7) |
| `main` | `TEXT` | facultatif | `droitier` ou `gaucher`, pour les doubles conseillés ; donné par le joueur ou un parent rattaché, complété par un capitaine ou le bureau ; `NULL` : pas encore dit (migration 18) |
| `style` | `TEXT` | facultatif | Style de jeu : `attaque`, `bloc`, `defense` ou `tout` (varié) ; mêmes règles que `main` |
| `inactif_depuis` | `TEXT` | facultatif | Date (`AAAA-MM-JJ`) où le joueur est devenu inactif, notée par la tâche quotidienne et effacée à sa réactivation (migration 8) |
| `anonymise_le` | `TEXT` | facultatif | Date de l'anonymisation (3 saisons sans licence, voir §6) ; une fiche anonymisée ne l'est qu'une fois |

**Vocabulaire de `type_licence`** (depuis la migration 3) :

| Valeur | Sens | Classement par points | Valeurs reconnues à l'import | Ancienne valeur convertie |
| :--- | :--- | :---: | :--- | :--- |
| `competition` | Licence compétition | oui | `Compétition`, `Traditionnelle`, `T` | `traditionnelle` |
| `loisir` | Licence loisir | non | `Loisir`, `Promotionnelle`, `P` | `promotionnelle` |
| `non_licencie` | Personne sans licence (parent, essai), ajoutée à la main par le bureau | non | jamais importé | `loisir` |
| `NULL` | Type inconnu (dont la licence Dirigeant, `A` à la FFTT, qui permet la compétition) | oui | — | — |

La conversion se fait en une seule instruction `UPDATE … CASE`, pour que l'ancien `loisir` (sans licence) ne soit pas confondu avec le nouveau. Les autres valeurs ne sont pas touchées. Un joueur hors classement par points (`loisir`, `non_licencie` ou points `NULL`) reste dans les listes et dans le tri par assiduité. Un `non_licencie` rapproché par l'import prend le type du fichier, sinon `NULL`.

### `points_historique` — historique des points (migration 3, vidée à la migration 13)

**Plus écrite depuis le lot 10** (les points par phase viennent de la FFTT, `xml_histo_classement`) ; la table est gardée vide pour l'API précédente.

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | |
| `club_id` | `INTEGER` | défaut `1` | Club |
| `joueur_id` | `INTEGER` | `NOT NULL`, → `joueurs(id)` | Joueur |
| `date` | `TEXT` | `NOT NULL` | Jour de l'import (`AAAA-MM-JJ`, UTC) |
| `points` | `DOUBLE PRECISION` / `REAL` | `NOT NULL` | Points à cette date |
| `source` | `TEXT` | `NOT NULL`, défaut `'import'` | `import` ; `fftt` est réservé aux données fédérales (pas encore utilisé) |

Index unique `idx_ph_jour (joueur_id, date, source)` : une ligne au plus par joueur, jour et source. Deux imports le même jour gardent une seule ligne, avec la dernière valeur (`ON CONFLICT … DO UPDATE`). Une ligne est écrite seulement quand les points viennent d'une vraie colonne de points du fichier (jamais des points estimés d'après le classement), et que le joueur est nouveau, que ses points changent ou qu'il n'a pas encore d'historique. Réimporter le même fichier n'écrit rien. Les matchs libres (`POST /match`) n'écrivent pas dans cette table.

Jusqu'au lot 9, cette table servait à la progression de la phase et au graphique de la fiche joueur. Phases : du 1er juillet au 31 décembre et du 1er janvier au 30 juin (`fftt.DEBUT_PHASES`).

### `imports` — journal des imports de licenciés (migration 3)

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | |
| `club_id` | `INTEGER` | défaut `1` | Club |
| `utilisateur_id` | `INTEGER` | facultatif | Compte qui a appliqué l'import. Sans clé étrangère : mis à `NULL` à la suppression du compte (`DELETE /moi`) |
| `date` | `TEXT` | `NOT NULL` | Jour de l'import (`AAAA-MM-JJ`, UTC) |
| `lignes` | `INTEGER` | défaut `0` | Lignes de données lues, lignes en erreur comprises |
| `nouveaux` / `modifies` / `rapproches` / `reactives` | `INTEGER` | défaut `0` | Joueurs créés, mis à jour, rapprochés par le nom, réactivés |
| `desactives` | `INTEGER` | défaut `0` | Licenciés absents du fichier, passés inactifs |
| `erreurs` | `INTEGER` | défaut `0` | Lignes en erreur (ignorées) |
| `cree_le` | `TIMESTAMP` | défaut maintenant | |

Le journal ne contient **que des comptes** : ni nom de fichier, ni contenu, ni nom de joueur. Le fichier importé est lu en mémoire, jamais écrit sur disque ni conservé. Une ligne est ajoutée à chaque import appliqué, jamais lors d'un aperçu.

### `presences` — pointages aux séances (complétée sur place à la migration 5)

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | |
| `seance_id` | `INTEGER` | → `seances(id)` | Séance pointée. Index **unique** `idx_presences_seance` (`seance_id`, `joueur_id`) : un pointage par joueur et par séance. `NULL` : ligne ancienne non reprise (doublon du même jour, date illisible), ignorée partout |
| `joueur_id` | `INTEGER` | → `joueurs(id)` | Joueur pointé |
| `date` | `TEXT` | | Date de la séance (`AAAA-MM-JJ`), recopiée pour que l'API d'avant le lot 4 lise encore la table |
| `statut` | `TEXT` | | `present`, `absent_prevenu`, `absent` (noté par l'encadrement), `blesse` |
| `motif` | `TEXT` | | Absence prévenue : `malade`, `ecole_travail`, `indisponible`, `autre` ; `blessure` pour `blesse`. **Donnée sensible** (§6) |
| `motif_texte` | `TEXT` | | Précision de `autre` seulement (200 caractères) |
| `pointe_par` | `INTEGER` | | Compte qui a pointé (sans clé étrangère, `NULL` à la suppression du compte) |
| `par_encadrement` | `INTEGER` | défaut `0` | `1` : pointé ou corrigé par l'encadrement ; le membre ne peut plus le changer |
| `pointe_le` | `TEXT` | | ISO UTC |
| `club_id` | `INTEGER` | défaut `1` | Club |

### `groupes` — groupes d'entraînement (migration 5)

`id`, `club_id`, `nom` (unique dans le club, casse ignorée, contrôlé par l'API), `cree_le`.

### `joueur_groupes` — joueurs d'un groupe (migration 5)

Clé primaire (`joueur_id`, `groupe_id`) ; `depuis` (`AAAA-MM-JJ`, heure de Paris) : un joueur entré en cours de saison n'est attendu
(et compté) qu'aux séances qui suivent. Index `idx_jg_groupe`.

### `creneaux` — créneaux hebdomadaires (migration 5)

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | |
| `club_id` | `INTEGER` | défaut `1` | Club |
| `groupe_id` | `INTEGER` | `NOT NULL`, → `groupes` | Groupe |
| `jour_semaine` | `INTEGER` | `NOT NULL` | 0 = lundi … 6 = dimanche |
| `heure_debut`, `heure_fin` | `TEXT` | `NOT NULL` | `HH:MM`, heure de Paris |
| `lieu` | `TEXT` | | |
| `entraineur_id` | `INTEGER` | | Compte de l'encadrement (sans clé étrangère, `NULL` à la suppression du compte) |
| `saison` | `TEXT` | `NOT NULL` | `2026-2027` : les séances ne sont générées qu'entre le 1er juillet et le 30 juin |
| `actif` | `INTEGER` | défaut `1` | `0` : supprimé mais gardé pour ses séances passées |
| `maj_le` | `TEXT` | | ISO UTC |

### `fermetures` — vacances, salle indisponible (migration 5)

`id`, `club_id`, `groupe_id` (`NULL` : tous les groupes), `du`, `au` (`AAAA-MM-JJ`, inclus), `motif`, `cree_par` (compte, sans clé
étrangère), `cree_le`.

### `seances` — séances d'entraînement (migration 5)

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | |
| `club_id` | `INTEGER` | défaut `1` | Club ; index `idx_seances_date` (`club_id`, `date`) |
| `creneau_id` | `INTEGER` | → `creneaux` ; **unique** avec `date` | Créneau d'origine ; `NULL` : séance ponctuelle (stage, ancien jour pointé) |
| `groupe_id` | `INTEGER` | → `groupes` | Groupe attendu ; `NULL` : ouverte à tout le club |
| `fermeture_id` | `INTEGER` | → `fermetures` | Fermeture qui l'a annulée |
| `titre` | `TEXT` | | Séance ponctuelle (« Stage ») ; sinon le nom du groupe s'affiche |
| `date` | `TEXT` | `NOT NULL` | `AAAA-MM-JJ` |
| `heure_debut` | `TEXT` | `NOT NULL`, défaut `''` | `HH:MM` ; vide pour les anciens jours pointés repris (pas de fenêtre de pointage) |
| `heure_fin`, `lieu` | `TEXT` | | |
| `statut` | `TEXT` | défaut `prevue` | `prevue` ou `annulee` |
| `motif_annulation` | `TEXT` | | Affiché dans l'app, jamais dans une notification |
| `notes` | `TEXT` | | Notes de séance (encadrement seulement) |
| `programme` | `TEXT` | | JSON `[{"cle", "nom", "minutes"}]` : ce qu'on y fera, choisi par l'entraîneur (migration 19) ; `NULL` : rien. Les exercices sont dans l'application (`constants/exercices.ts`), la base n'en garde que la clé et le nom |
| `maj_le` | `TEXT` | | Non vide : séance retouchée à la main (notes, horaire, annulation), qu'un changement de créneau ne remplace plus |

**Génération** (`entrainements.py`) : pour chaque créneau actif, les dates de son jour de la semaine d'aujourd'hui à 8 semaines,
dans sa saison ; insertion `ON CONFLICT DO NOTHING` (idempotente). Lancée à la création ou à la modification d'un créneau,
par la tâche quotidienne et à la première lecture de `GET /seances` de la journée. Toutes les règles horaires (génération,
fenêtre de pointage de 30 min avant à 2 h après le début, statistiques) suivent l'heure de Paris (`zoneinfo`, paquet `tzdata`).

### `equipes` — équipes d'une phase du championnat (migration 6)

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | |
| `club_id` | `INTEGER` | défaut `1` | Club ; **unique** avec `saison`, `phase`, `championnat`, `numero` |
| `saison`, `phase` | `TEXT`, `INTEGER` | `NOT NULL` | « 2026-2027 » et `1` ou `2` (dates de phase : `fftt.py`) |
| `championnat` | `TEXT` | défaut `masculin` | `masculin` (ouvert aux féminines) ou `feminin` : brûlage séparé (RS II.112.3) |
| `numero` | `INTEGER` | `NOT NULL` | Rang dans la hiérarchie du club (1 = plus haute division) : base du brûlage |
| `nom` | `TEXT` | `NOT NULL` | Nom affiché (défaut : nom du club et numéro) |
| `division`, `poule` | `TEXT` | | « R3 », « D4 »… ; deux équipes de même division et poule déclenchent le contrôle R4 |
| `nb_joueurs` | `INTEGER` | défaut `4` | Formule (2 à 6) : contrôles R3, R6, R9 |
| `capitaine_id` | `INTEGER` | → `utilisateurs` | Compte capitaine (`NULL` après suppression du compte) |
| `rang`, `maj_le` | `INTEGER`, `TEXT` | | Rang dans la poule, saisi à la main (le rang de la FFTT passe devant à l'affichage, sans être enregistré) |

Depuis le lot 11, la mise à jour depuis la FFTT (`equipes_fftt.synchroniser`, bouton du bureau et tâche du soir) crée les
équipes absentes de la saison en cours et met à jour `division` et `poule` ; elle ne touche jamais au nom, au capitaine,
à l'effectif ni à la formule d'une équipe existante. Équipe FFTT ↔ équipe de l'app : par `championnat` et `numero`.

### `equipe_joueurs` — effectif d'une équipe (migration 6)

`equipe_id` → `equipes`, `joueur_id` → `joueurs` (clé primaire double, index `idx_ej_joueur`), `titulaire` (`1` par défaut).
Un joueur n'est que dans une équipe par phase et par championnat (l'API le déplace).

### `rencontres` — calendrier et résultats (migration 6)

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | |
| `club_id` | `INTEGER` | défaut `1` | Club ; index `idx_rencontres_date` (`club_id`, `date`) |
| `equipe_id` | `INTEGER` | → `equipes`, **unique** avec `journee` | Équipe du club |
| `journee` | `INTEGER` | `NOT NULL` | Numéro de journée (tableau de correspondance de l'échelon) : une rencontre reportée garde sa journée |
| `date`, `heure` | `TEXT` | `date` `NOT NULL` | `AAAA-MM-JJ`, `HH:MM` |
| `domicile` | `INTEGER` | défaut `1` | `0` : à l'extérieur |
| `adversaire`, `lieu`, `adresse` | `TEXT` | `adversaire` `NOT NULL` | « Exempt » pour une journée sans rencontre |
| `statut` | `TEXT` | défaut `prevue` | `prevue`, `reportee` (ne compte pour le brûlage qu'une fois jouée), `jouee` |
| `issue` | `TEXT` | | `exempt`, `forfait_pour`, `forfait_contre`, `penalite` ; `NULL` : score |
| `score_pour`, `score_contre` | `INTEGER` | | Points-parties |
| `compte_rendu` | `TEXT` | | Repris dans l'annonce des résultats de la journée |
| `compo_publiee_le` | `TEXT` | | Publication de la composition (convocations envoyées) ; `NULL` : brouillon |
| `juge_arbitre_id` | `INTEGER` | → `joueurs` | JA du club désigné (liste `officiels`) |
| `maj_le` | `TEXT` | | |

Depuis le lot 11, la mise à jour depuis la FFTT crée les rencontres absentes et aligne les rencontres **non jouées** sur la
FFTT (`date`, `heure`, `adversaire`, `domicile` ; `reportee` redevient `prevue` avec une nouvelle date) : c'est
l'organisation du championnat, que le club tient de toute façon. Le **score officiel** et la feuille de la FFTT ne sont
jamais recopiés ici : lus dans `fftt_cache`, ils remplacent à l'affichage le score saisi (`score_pour`, `score_contre`),
qui reste celui du capitaine. Lieu, adresse, compte rendu, composition et JA ne viennent jamais de la FFTT.

### `disponibilites` — dispos par journée (migration 6)

Clé primaire (`joueur_id`, `saison`, `phase`, `journee`) ; `statut` : `dispo`, `reserve` (vient s'il manque quelqu'un), `incertain`,
`indispo` ; `sauf` (migration 15) : moments où il n'est pas libre, séparés par des virgules (`sam-ap,dim-ma`) ; `voiture` 0/1
(migration 15) ; `commentaire` (200 caractères, visible des capitaines et du bureau) ; `maj_par` (compte qui a répondu, `NULL` après suppression) ; `maj_le`.
Une dispo vaut pour toutes les équipes de la journée.

### `compositions` — joueurs alignés et convocations (migration 6)

Clé primaire (`rencontre_id`, `joueur_id`), index `idx_compo_joueur` ; `position` (ordre de la feuille), `statut`
(`convoque`, `confirme`, `decline`), `repondu_le`. Les joueurs non déclinés d'une rencontre jouée (ou publiée, ou d'un
exempt) forment la feuille comptée par le brûlage.

### `covoiturages` et `passagers` — déplacements (migration 6)

`covoiturages` : `id`, `rencontre_id` → `rencontres`, `conducteur_id` → `utilisateurs`, `places`, `depart_lieu`,
`depart_heure`, `commentaire`, `cree_le`. `passagers` : (`covoiturage_id`, `joueur_id`) clé primaire, `inscrit_par` (compte,
`NULL` après suppression). Aucun numéro de téléphone.

### `officiels` — arbitres et juges-arbitres du club (migration 6)

`id`, `club_id`, `joueur_id` → `joueurs`, `grade` (`JA1`, `JA2`, `JA3`, `AC`, `AR`, `AN`…), **unique** (`joueur_id`, `grade`).
Avec les usages internes de la FFTT (`FFTT_INTERNE=1`, lot 11), les grades lus à la FFTT s'ajoutent à la liste sans être
enregistrés ici.

### `regles` — paramètres des contrôles réglementaires (migration 6)

Clé primaire (`club_id`, `code`, `division`) ; `division` vide = toutes divisions (seules `points_min` et `points_max` ont des
lignes par division) ; `valeur` entière, `NULL` = sans limite, `1` / `0` pour un interrupteur. Remplie à la migration avec les
valeurs FFTT de `championnat.REGLES` ; une règle sans ligne prend sa valeur FFTT. Liste des codes : `api_endpoints.md`, §8.

### `rappels` — rappels déjà envoyés (migration 6)

`cle` (clé primaire : `dispos7:{club}:{saison}:{phase}:{journée}`, `dispos3:…`, `veille:{rencontre}` ; lot 12 :
`crit-evt:{épreuve}:{tour}` (événement créé), `crit-veille:{épreuve}:{tour}`, `crit-resultats:{épreuve}:{tour}`) et `envoye_le` : la
tâche quotidienne n'envoie chaque rappel qu'une fois ; lignes de plus de 400 jours effacées. Aucune donnée personnelle.


### `matchs` — matchs libres (classement interne)

Plus alimentée depuis le lot 7 (`POST /match` répond 410) : les anciens matchs restent.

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
| `type` | `TEXT` | défaut `'info'` | Catégorie : `info` (Général), `bureau` (bureau et admin), `sportif`, `jeunes` ; `resultats` et `tournoi` pour les annonces automatiques (rangées dans Sportif par l'app) |
| `club_id` | `INTEGER` | défaut `1` | Club |
| `auteur_id` | `INTEGER` | facultatif | Compte auteur (`NULL` pour les annonces antérieures au lot 1 ou après suppression du compte) |
| `important` | `INTEGER` | défaut `0` | `1` : annonce importante, notifiée au club (migration 4 ; bureau et admin seulement) |
| `epingle_le` | `TEXT` | facultatif | Date d'épinglage (ISO UTC) : les annonces épinglées passent en tête, la plus récemment épinglée d'abord (migration 8) |
| `cle` | `TEXT` | **unique** (`idx_posts_cle`) | Annonce automatique : `resultats:{club}:{saison}:{phase}:{journée}` (« Résultats du week-end »), mise à jour au lieu d'être doublée ; `NULL` pour les annonces écrites à la main (migration 6) |

### `evenements` — agenda du club

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | |
| `titre` | `TEXT` | `NOT NULL` | Intitulé |
| `date` | `TEXT` | `NOT NULL` | Date `AAAA-MM-JJ` (convertie depuis `JJ-MM-AAAA` si besoin) |
| `heure` | `TEXT` | `NOT NULL` | Heure de début (`HH:MM`) |
| `type` | `TEXT` | défaut `'entrainement'` | `entrainement`, `match`, `reunion`, et depuis le lot 7 `ag`, `fete` (repas, galette), `stage`, `portes` (portes ouvertes), et depuis le lot 12 `criterium` (tours du critérium fédéral, créés par la tâche quotidienne, sans auteur) ; texte libre accepté |
| `lieu` | `TEXT` | défaut `'Salle du Club'` | Lieu |
| `description` | `TEXT` | facultatif | Informations complémentaires |
| `club_id` | `INTEGER` | défaut `1` | Club |
| `statut` | `TEXT` | défaut `'prevu'` | `prevu` ou `annule` : un événement annulé reste dans l'agenda (migration 4) |
| `motif_annulation` | `TEXT` | facultatif | Motif affiché dans l'agenda, jamais dans une notification |
| `maj_le` | `TEXT` | facultatif | Dernière modification (ISO UTC) |
| `auteur_id` | `INTEGER` | facultatif | Compte créateur : avec le bureau et l'admin, seul à pouvoir modifier, annuler ou supprimer (`NULL` avant le lot 3 ou après suppression du compte) |
| `reponse` | `INTEGER` | défaut `0` | `1` : réponse demandée (« je viens », accompagnants) ; rappel la veille à ceux qui viennent (migration 8) |

### `tournois` — en-tête d'un tournoi interne

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | |
| `nom` | `TEXT` | `NOT NULL` | Nom du tournoi |
| `date` | `TIMESTAMP` | défaut maintenant | Date de création |
| `status` | `TEXT` | défaut `'inscription'` | `inscription`, `poules`, `tableau`, `termine` |
| `nb_tables` | `INTEGER` | défaut `4` | Tables numérotées de 1 à `nb_tables` pour l'appel des matchs |
| `club_id` | `INTEGER` | défaut `1` | Club organisateur |
| `jour` / `heure` | `TEXT` | facultatif | Date (`AAAA-MM-JJ`) et heure (`HH:MM`) du tournoi (migration 7) |
| `cloture` | `TEXT` | facultatif | Fin des inscriptions par les membres, heure de Paris `AAAA-MM-JJTHH:MM` ; l'encadrement inscrit jusqu'au lancement |
| `description` | `TEXT` | facultatif | Texte libre (horaires, lots…) |
| `double` | `INTEGER` | défaut `0` | `1` : paires de deux joueurs |
| `manches` | `INTEGER` | défaut `3` | Manches gagnantes (2, 3 ou 4) |
| `places` | `INTEGER` | défaut `0` | « Tous classés » : chaque participant joue toutes ses places |
| `consolante` | `INTEGER` | défaut `0` | Tableau des non-qualifiés des poules (toujours créé en « tous classés ») |
| `detail` | `INTEGER` | défaut `0` | Détail des manches exigé à la saisie |
| `handicap_pas` / `handicap_max` | `INTEGER` | facultatif | Handicap : 1 point d'avance par `handicap_pas` points d'écart, `handicap_max` au plus (`NULL` : sans handicap) |
| `arbitrage` | `TEXT` | défaut `'aucun'` | Arbitre proposé à l'appel : `aucun`, `perdant` ou `vainqueur` du match précédent sur la table |

### `participants_tournoi` — inscrits (membres ou invités)

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | Identifiant d'inscription (utilisé dans les matchs) |
| `tournoi_id` | `INTEGER` | → `tournois(id)` | Tournoi |
| `joueur_id` | `INTEGER` | → `joueurs(id)`, facultatif | Renseigné pour un membre du club |
| `nom_invite` | `TEXT` | facultatif | Renseigné pour un joueur extérieur |
| `points_depart` | `INTEGER` | défaut `500` | Points servant au placement en poule : ceux de la fiche du licencié (arrondis ; `0` pour un licencié sans points, affiché « NC » dans l'application), ou ceux saisis pour un invité |
| `poule` | `TEXT` | facultatif | Lettre de poule (`A`, `B`…) attribuée à la génération |
| `joueur2_id` / `nom_invite2` | `INTEGER` → `joueurs(id)` / `TEXT` | facultatif | Partenaire en double (licencié ou invité) ; `points_depart` = somme des deux (migration 7) |
| `place` | `INTEGER` | facultatif | Place finale, écrite quand le tournoi est terminé (ex aequo possibles sans « tous classés ») |

### `matchs_tournoi` — rencontres d'un tournoi

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | |
| `tournoi_id` | `INTEGER` | → `tournois(id)` | Tournoi |
| `poule` | `TEXT` | | Lettre de poule, `'Tableau'` (tableau final) ou `'Consolante'` (non-qualifiés ; places suivantes en « tous classés ») |
| `joueur1_id` | `INTEGER` | → `participants_tournoi(id)`, facultatif | `NULL` = exempt |
| `joueur2_id` | `INTEGER` | → `participants_tournoi(id)`, facultatif | `NULL` = exempt |
| `score1` / `score2` | `INTEGER` | défaut `0` | Manches gagnées par chaque joueur |
| `termine` | `BOOLEAN` | défaut faux | Résultat validé |
| `tour` | `TEXT` | | `"1"`, `"2"`… en poule ; `1/16` … `Finale` en tableau |
| `ordre` | `INTEGER` | facultatif | Position du match dans son tour de tableau (sert à la qualification automatique) |
| `place` / `taille` | `INTEGER` | facultatif | Sous-tableau du match en tableau : places `place` à `place + taille - 1` (migration 7) |
| `table_num` | `INTEGER` | facultatif | Table de l'appel ; libérée quand le match est terminé (la valeur reste pour l'arbitre proposé) |
| `appele_le` / `fini_le` | `TEXT` | facultatif | Appel et fin du match (ISO UTC) |
| `arbitre_id` | `INTEGER` | → `participants_tournoi(id)`, facultatif | Arbitre proposé à l'appel |
| `forfait` | `INTEGER` | défaut `0` | `1` ou `2` : joueur 1 ou 2 forfait (0 point-partie) |
| `manches` | `TEXT` | facultatif | Détail des manches `11-8 9-11 11-5` |

### `messages` — messagerie du club

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | |
| `club_id` | `INTEGER` | défaut `1` | Salon du club (celui du compte expéditeur ; `1` pour les messages antérieurs au lot 1, voir migration 2) |
| `auteur` | `TEXT` | `NOT NULL` | « Prénom Nom » du compte, fixé par l'API (« Ancien membre » après suppression du compte) |
| `contenu` | `TEXT` | `NOT NULL` | Message (2 000 caractères maximum) |
| `date` | `TIMESTAMP` | défaut maintenant | Horodatage (UTC) |
| `auteur_id` | `INTEGER` | facultatif | Compte expéditeur (`NULL` pour les messages antérieurs au lot 1 ou après suppression du compte) |

| `mentions` | `TEXT` | facultatif | Comptes mentionnés (`@`), identifiants séparés par des virgules (`12,15`) ; 10 au plus, membres du canal seulement (migration 4) |
| `canal_id` | `INTEGER` | → `canaux(id)` | Canal du message ; les messages d'avant le lot 7 sont dans Général (migration 8) |
| `epingle_le`, `epingle_par` | `TEXT`, `INTEGER` | facultatifs | Message épinglé en haut du canal : date (ISO UTC) et compte (encadrement, capitaine dans le canal de son équipe, ou qui gère le groupe) |
| `reponse_a` | `INTEGER` | facultatif | Message de la même conversation auquel il répond ; supprimé depuis, il reste cité « Message supprimé » (migration 17) |
| `modifie_le` | `TEXT` | facultatif | Corrigé par son auteur, dans le quart d'heure (ISO UTC) |
| `transfere`, `systeme` | `INTEGER` | défaut `0` | Copie d'un message d'une autre conversation ; changement d'un groupe, sans auteur |
| `cle` | `TEXT` | facultatif | Identifiant donné par l'application : unique par auteur, un envoi répété après une coupure ne compte qu'une fois |

Index `idx_messages_club (club_id, id)` et `idx_messages_canal (canal_id, id)` pour la lecture des 50 derniers messages d'un canal.

### `canaux` — canaux de discussion (migration 8)

`id`, `club_id`, `code` (unique par club), `nom`. Codes fixes : `general`, `parents`, `entraineurs`, `bureau` ; un canal par équipe de la phase en cours, créé à la première lecture, de code `equipe:{championnat}:{numero}` : il garde ses messages d'une phase à l'autre et prend le nom de l'équipe. Le canal d'une équipe qui n'est plus dans la phase n'est plus listé (ses messages restent). Les membres ne sont pas enregistrés : ils se déduisent des rôles et des rattachements (`canaux.py`) — Général : tous ; équipe : comptes rattachés aux joueurs de l'effectif, capitaine, bureau et admin ; Parents des jeunes : comptes rattachés (lien `enfant`) à un mineur actif, et l'encadrement ; Entraîneurs : entraîneurs, bureau, admin ; Bureau : bureau et admin. Chacun écrit dans les canaux qu'il voit.

**Conversations privées (migration 14)** : un canal à deux membres, `membre1_id` et `membre2_id` → `utilisateurs` (`NULL` pour les canaux du club), de code `prive:{id}-{id}` (le plus petit identifiant d'abord) et de nom vide. Ouverte entre deux adultes seulement (`canaux._adultes`) ; lue de ses deux membres seuls, ni modérée ni sauvegardée ; messages effacés après un an par la tâche quotidienne ; tout est effacé avec l'un des deux comptes.

**Discussions des matchs (lot 15, sans migration)** : `match:{rencontre}` et `journee:{saison}:{phase}:{journée}`, créées à la première lecture. Membres déduits de l'effectif (à défaut, des feuilles de match), des convocations et des disponibilités (`canaux._journee`). Supprimées avec la rencontre ; messages effacés après un an par la tâche quotidienne.

**Groupes créés par les membres (migration 17)** : canaux de code `salon:{aléa}`, dont les membres sont dans `salon_membres`. « Salon » dans le code, car `groupes` est la table de l'entraînement. Lus de leurs seuls membres, ni modérés par le bureau ni sauvegardés ; messages effacés après un an, le groupe avec son dernier membre.

### `salon_membres` — membres d'un groupe (migration 17)

Clé primaire (`canal_id`, `utilisateur_id`) ; `gere` (`1` : peut renommer, ajouter, retirer), `depuis` (dernier message d'avant son arrivée, qu'il ne voit pas), `le` (ISO UTC).

### `reactions` — emojis sur un message (migration 17)

Clé primaire (`message_id`, `utilisateur_id`) : un emoji au plus par personne ; `emoji`, `le`. Effacées avec le message ou le compte.

### `blocages` — comptes dont on ne veut plus de message privé (migration 14)

Clé primaire (`utilisateur_id`, `bloque_id`) → `utilisateurs` ; `le` (ISO UTC). Un blocage ferme la conversation dans les deux sens, sans que l'autre en soit averti ; effacé avec l'un des deux comptes.

### `canal_etats` — lecture et suivi d'un canal par un compte (migration 8)

Clé primaire (`utilisateur_id`, `canal_id`) ; `dernier_lu` (identifiant du dernier message lu, jamais en arrière ; `NULL` : non lus = messages postérieurs à la création du compte) ; `suivi` (`NULL` = défaut : suivi si le canal le concerne à un titre qu'il n'a pas coupé, toujours pour un message privé ou un groupe, jamais pour Général ; `0`/`1` = choix du compte).

### `reponses_evenement` — « je viens » (migration 8)

Clé primaire (`evenement_id`, `utilisateur_id`) ; `statut` (`oui`, `non`), `accompagnants` (0 à 10, `0` pour un « non »), `maj_le`. Effacées avec l'événement ou le compte.

### `venues` — « je viens » avant une séance (migration 19)

Clé primaire (`seance_id`, `joueur_id`), `le`. Ce n'est pas un pointage : la ligne disparaît quand le joueur pointe ou prévient de son absence, et la tâche quotidienne efface celles des séances passées. Absente de la sauvegarde.

### `entraide_taches` et `entraide_inscrits` — « Qui fait quoi » (migration 19)

`entraide_taches` : `id`, `club_id`, `jour` ou `evenement_id` (ni l'un ni l'autre : liste habituelle des jours à domicile), `modele_id` (tâche de la liste habituelle reprise ce jour-là, parce que quelqu'un s'y est inscrit ou qu'on l'a changée ; **unique** avec `club_id` et `jour`), `libelle`, `places`, `ordre`, `retiree` (`1` : inutile ce jour-là), `cree_le`. Une ligne de la liste habituelle n'est donc enregistrée pour un jour que si ce jour s'en écarte. `entraide_inscrits` : `id`, `tache_id`, `joueur_id` ou `utilisateur_id` (un parent sans licence), chacun unique par tâche, `mot`, `par` (qui l'a inscrit), `le`. Effacés avec l'événement ; ceux d'avant la saison dernière, par la tâche quotidienne.

### `reprise_campagnes` et `reprises` — saison prochaine (migration 19)

`reprise_campagnes` : clé primaire (`club_id`, `saison`), `mot`, `fin` (dernier jour pour répondre), `ouverte_le`, `close_le` (`NULL` : en cours). `reprises` : clé primaire (`joueur_id`, `saison`), `choix` (`oui`, `hesite`, `non`), `licence` (`competition`, `loisir`), `equipe` (`toujours`, `parfois`, `non`), `mot`, `par`, `le`. Effacées par la tâche quotidienne une fois cette saison finie.

### `essais` — visiteurs de la page « Viens essayer » (migration 19)

`id`, `club_id`, `seance_id`, `date` et `heure` (gardées si la séance change), `prenom`, `age` (`enfant`, `ado`, `adulte`), `contact`, `mot`, `statut` (`annonce`, `venu`, `absent`), `cree_le`. 30 jours après la séance, `prenom` est vidé, `contact` et `mot` effacés : il ne reste qu'un nombre, pour le bilan de saison, jusqu'à la fin de la saison suivante. Absente de la sauvegarde.

### `droit_image` — autorisation de photos d'un licencié (migration 8)

`joueur_id` (clé primaire), `autorise` (0/1), `source` (`app` : réponse du licencié adulte ou d'un parent d'un mineur ; `papier` : formulaire enregistré par le bureau), `par` (compte, sans clé étrangère), `maj_le`. Une seule autorisation (décision de Gabriel du 12/11/2026) : photos du club dans l'application et sur ses supports publics. Sans ligne : pas de réponse, aucune photo publiée.

### `documents` — documents du club (migration 8)

`id`, `club_id`, `titre`, `url` (`http(s)://` seulement), `categorie` (`club`, `inscription`, `autre`), `cree_le`. Des liens : aucun fichier n'est stocké.

### `dossiers` — suivi administratif (migration 8)

Clé primaire (`joueur_id`, `saison`) ; `club_id` ; `licence`, `cotisation`, `sante` (attestation fournie), `autorisation` (autorisation parentale, mineurs) en 0/1 ; `maj_par`, `maj_le`. **Statuts seulement** : aucun document, aucun détail médical. Pas de dossier pour un non-licencié.

### `tenues` — tenues du club (migration 9)

`id`, `club_id`, `nom`, `periode` (texte libre : « Depuis 2024 », « 2018-2024 »), `actuelle` (0/1), `modele` (JSON du dessin : maillot — couleurs `fond`, `manches`, `col`, `col_forme` `rond`/`v`/`polo`, `motif` `uni`/`bande`/`diagonale`/`rayures`/`cotes`/`epaules`/`degrade`, `motif_couleur`, `texte`, `texte_couleur` ; short — `fond`, `motif` `uni`/`bande`/`cotes`, `motif_couleur` ; couleurs `#RRGGBB`), `maj_le`. Ni photo ni commande : le flocage (nom, numéro) n'est qu'un aperçu dans l'application, jamais enregistré.

### `sondages`, `sondage_options`, `sondage_votes` — sondages rapides (migration 9)

`sondages` : `id`, `club_id`, `auteur_id` (sans clé étrangère), `question`, `multiple`, `anonyme` (0/1), `cloture` (heure de Paris `AAAA-MM-JJTHH:MM`, facultative), `clos_le` (clôture à la main), `cree_le`. `sondage_options` : `id`, `sondage_id`, `libelle`, `ordre`. `sondage_votes` : clé primaire (`option_id`, `utilisateur_id`), `sondage_id`, `vote_le`. Le compte est gardé même pour un sondage anonyme (un vote par personne, modifiable) ; l'API ne dit alors à personne qui a voté quoi.

### `signalements` — matériel et salle (migration 9)

`id`, `club_id`, `auteur_id` (sans clé étrangère), `categorie` (`table`, `filet`, `separations`, `balles`, `eclairage`, `sol`, `vestiaires`, `autre`), `objet` (« Table 4 », facultatif), `detail`, `statut` (`ouvert`, `en_cours`, `resolu`), `reponse` (mot de l'encadrement), `traite_par`, `cree_le`, `maj_le`. Un signalement résolu reste affiché un mois.

### `photos` — photos des annonces, des rencontres et des messages (migration 10)

`id`, `club_id`, `cible` (`post`, `rencontre` ou, depuis le lot 16, `message`), `cible_id`, `auteur_id` (sans clé étrangère), `public_id` et `version` (référence chez Cloudinary), `largeur`, `hauteur`, `octets`, `cree_le`. **L'image n'est pas dans la base** : elle est chez Cloudinary (décision de Gabriel du 13/11/2026), en accès « authenticated » (liens signés fabriqués par l'API). Effacées avec leur annonce, leur rencontre ou leur message ; le fichier l'est avec sa dernière référence (un message transféré partage celui de l'original).

### `salle_etats` — salle du jour (migration 10)

Clé primaire (`club_id`, `jour` : date de Paris) ; `statut` (`ouverte`, `fermee` : pas d'entraînement), `message`, `par` (porteur de clé), `le`. Un état ne vaut que pour sa journée ; sans ligne, la salle est ouverte comme d'habitude les jours du club. `utilisateurs.porte_cle` désigne les porteurs de clé (bureau).

### `lives` — scores en direct (migration 8)

Clé primaire (`club_id`, `cle`) ; `compte_id` (qui tient le direct), `donnees` (JSON du score), `rencontre_id` (facultatif), `ordre` (rang de démarrage : 20 directs par club au plus, les plus anciens retirés), `maj_le`. Un direct sans mise à jour depuis 6 h est retiré à la lecture.

### `appareils` — téléphones et navigateurs qui reçoivent les notifications (migrations 4 et 11)

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` / `INTEGER` | clé primaire | |
| `utilisateur_id` | `INTEGER` | `NOT NULL`, → `utilisateurs` | Compte connecté sur ce téléphone (un jeton repris par un autre compte change de propriétaire) |
| `expo_token` | `TEXT` | `NOT NULL`, **unique** | Android : jeton Expo (`ExponentPushToken[…]`) ; web : adresse d'envoi du navigateur (service Web Push). Jamais renvoyé par l'API ni écrit dans le journal |
| `plateforme` | `TEXT` | `NOT NULL` | `android` ou `web` |
| `cles` | `TEXT` | | Web : JSON `{"p256dh", "auth"}` qui chiffre les messages pour ce seul navigateur ; `NULL` pour Android |
| `version` | `INTEGER` | défaut `0` | `jeton_version` du compte à l'enregistrement : différente = session coupée, plus d'envoi |
| `bandeau` | `INTEGER` | défaut `0` | `1` : l'application a le canal Android « conversations », affiché en haut de l'écran (migration 17) |
| `actif` | `INTEGER` | défaut `1` | `0` : désinscrit chez Expo (`DeviceNotRegistered`) ou abonnement web expiré (`404`/`410`) |
| `cree_le`, `maj_le` | `TEXT` | `NOT NULL` | ISO UTC ; `maj_le` rafraîchi au plus une fois par jour par l'app |

Index `idx_appareils_utilisateur`. 10 appareils au plus par compte.

### `preferences_notif` — choix de notifications (migration 4)

Clé primaire (`utilisateur_id`, `categorie`), `active` 0/1. Seuls les choix faits par la personne sont enregistrés : sans ligne, la catégorie prend son défaut (`push.CATEGORIES` ; `evenements` et `mentions` coupées, les autres actives), tant que l'un des rôles qui la reçoivent n'est pas coupé. Un rôle coupé est une ligne de code `role:bureau`, `role:joueur`… (lot 16, `qualites.py`). Tableau complet : `api_endpoints.md`, §14. Le suivi de chaque canal est dans `canal_etats`.

### `tickets_push` — tickets d'envoi Expo en attente de reçu (migration 4)

`id` (identifiant du reçu Expo, clé primaire), `appareil_id` (sans clé étrangère), `cree_le` ; index `idx_tickets_cree`. Lus 15 minutes après l'envoi, effacés au bout de 24 à 48 h par la tâche quotidienne.

### `fftt_cache` — réponses de l'API de la FFTT (migration 13)

| Colonne | Type | Contraintes | Description |
| :--- | :--- | :--- | :--- |
| `cle` | `TEXT` | clé primaire | Flux et paramètres de l'appel (`xml_licence_b?club=…`, `xml_joueur?licence=…`, `xml_result_equ?D1=…&auto=1&cx_poule=…`, `xml_chp_renc?…` ; paramètres triés ; `#interne` à la fin de la liste du club lue avec les champs des usages internes) |
| `contenu` | `TEXT` | `NOT NULL` | Enregistrements en JSON, réduits aux champs utilisés (`smartping.CHAMPS`) |
| `recu` | `TEXT` | `NOT NULL` | Réception, ISO UTC `AAAA-MM-JJTHH:MM:SSZ` |

Renouvelée après 23 h (6 h pendant la tâche quotidienne), jamais servie au-delà de 24 h (CGU de l'API, art. 4.2), supprimée par la tâche quotidienne au-delà de 24 h et vidée entièrement quand l'admin coupe les données FFTT. Détail : `api_endpoints.md`, §15.

### `reglages` — réglages du serveur (migration 13)

`cle` (clé primaire), `valeur` (texte). Clés : `fftt_coupe` (`1` : données FFTT coupées par l'admin, `PUT /admin/fftt`) ;
`criterium` (lot 12, JSON) : **repères du critérium fédéral** de la saison, organisation du club comme le calendrier du
championnat : épreuve, nom du club à la FFTT, date du dernier parcours, calendrier des tours du comité, divisions où
jouent des joueurs du club (identifiant FFTT, libellé, niveau, tableaux : tour, groupe, date). Ni nom de joueur ni
résultat (classements et parties ne vivent que dans `fftt_cache`). Détail : `api_endpoints.md`, §15. `situation`
(lot 13, JSON) : empreinte HMAC de la situation mensuelle de chaque joueur rattaché à un compte, pour annoncer un
changement sans garder un seul point. `licences` (lot 16, JSON) : empreintes des licences validées déjà vues cette saison,
pour annoncer les nouvelles au bureau. `sauvegarde` (lot 13) : date du dernier téléchargement de la sauvegarde.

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
| Nom, prénom, numéro de licence, sexe, catégorie, type de licence, date de dernière modification | `joueurs` | Identifier les licenciés |
| Données publiques de la FFTT (licenciés du club et leurs points, rangs, points par phase, parties de la saison ; critérium fédéral : classements et parties des groupes des joueurs du club) | `fftt_cache` (24 h au plus) | Classement du club, fiches FFTT, pages publiques « Joueurs du club », « Équipes », « Critérium fédéral ». L'analyse d'un joueur (forme, bête noire) et l'estimation d'un match sont calculées à l'affichage, jamais enregistrées |
| Comptes chiffrés de chaque import et compte auteur | `imports` | Suivi des imports par le bureau (« dernier import ») |
| Groupes d'entraînement, présences aux séances, absences prévenues et leur motif | `joueur_groupes`, `presences` | Organisation des entraînements, suivi de l'assiduité par l'encadrement |
| Équipes, disponibilités (moments, voiture, mot), compositions et réponses aux convocations, résultats | `equipe_joueurs`, `disponibilites`, `compositions`, `rencontres` | Organisation du championnat par équipes |
| Statuts « compte comme étranger » et « muté » | `joueurs` | Contrôles réglementaires du championnat (bureau et capitaines seulement) |
| Voitures proposées et passagers | `covoiturages`, `passagers` | Déplacements aux rencontres |
| Grade d'arbitre ou de juge-arbitre | `officiels` | Désignation du juge-arbitre des rencontres à domicile |
| Résultats de matchs libres et de tournois | `matchs`, `matchs_tournoi` | Statistiques et organisation sportive |
| Messages et annonces, réponses, réactions, messages épinglés, dernier message reçu et lu, dernière annonce lue, suivi des canaux | `messages`, `reactions`, `posts`, `canal_etats`, `utilisateurs` | Communication interne ; « envoyé, reçu, lu » |
| Messages privés et groupes entre adultes, choix d'en recevoir, personnes bloquées | `canaux`, `messages`, `salon_membres`, `utilisateurs`, `blocages` | Échange entre membres (un an au plus) |
| Empreintes de la situation mensuelle (sans les points) et des licences validées (sans les n°) | `reglages` (`situation`, `licences`) | Annoncer ses nouveaux points à un joueur, une licence validée au bureau |
| Numéro de téléphone et choix de l'annuaire (facultatifs) | `utilisateurs` | Annuaire du club, covoiturage |
| Réponses aux événements (je viens, accompagnants) | `reponses_evenement` | Organisation des événements (AG, repas, stages) |
| Droit à l'image (autorisé ou refusé, par qui, quand) | `droit_image` | Savoir qui peut être photographié |
| Statuts du dossier d'inscription | `dossiers` | Suivi administratif par le bureau |
| Score des matchs diffusés | `lives` | Scoreboard du club (effacé à l'arrêt ou après 6 h) |
| Votes aux sondages | `sondage_votes` | Décisions du club (date d'un repas…) ; anonymes si le créateur l'a choisi |
| Signalements de matériel (auteur) | `signalements` | Entretien de la salle |
| Photos (chez Cloudinary) et leur auteur | `photos` | Vie du club (annonces, équipes) ; droit à l'image confirmé à chaque envoi |
| Porteur de clé, état de la salle annoncé | `utilisateurs`, `salle_etats` | Savoir si la salle est ouverte |
| « Je viens » avant une séance | `venues` (jusqu'à la séance) | Savoir qui sera là |
| Coups de main pris pour une rencontre ou un événement, et leur mot | `entraide_inscrits` (deux saisons) | Répartir ce qu'il y a à faire |
| Réponse sur la saison prochaine (reprend ou non, licence, équipe, mot) | `reprises` (jusqu'à la fin de cette saison) | Préparer les effectifs et les équipes |
| Visiteur : prénom, tranche d'âge, contact et mot facultatifs | `essais` (30 jours, puis un simple nombre) | L'accueillir, le prévenir si la séance est annulée |

Principes appliqués :

* **Minimisation :** aucune adresse postale ni date de naissance n'est collectée ; le numéro de téléphone est facultatif, donné par la personne, et n'est visible des autres membres que si elle choisit l'annuaire. Seule donnée proche de la santé : le **motif d'une absence prévenue** (« Malade », « Blessure »), choisi dans une liste courte, sans détail médical. Il n'est visible que de l'encadrement et des comptes rattachés au joueur ; il n'apparaît ni dans les notifications, ni dans l'export CSV, ni pour les autres membres (qui ne voient que les prénoms des présents des séances de leurs groupes).
* **Consentement :** l'inscription exige l'acceptation de la politique de confidentialité (`consenti_le`).
* **Suppression du compte** (`DELETE /moi`) : le compte (numéro compris), ses rattachements, ses lectures et suivis de canaux, ses réactions, ses réponses aux événements, ses votes, ses directs, ses conversations privées (chez l'autre membre aussi) et ses blocages sont effacés ; il quitte ses groupes ; ses sondages et signalements restent, signés « Ancien membre » ; ses annonces et ses messages dans les canaux et les groupes restent visibles mais anonymisés (« Ancien membre », `auteur_id` à `NULL`) ; l'auteur de ses imports, de ses pointages (`pointe_par`), de ses fermetures et l'entraîneur de ses créneaux passent à `NULL` (les pointages restent) ; ses voitures proposées et leurs passagers sont effacés ; il n'est plus capitaine ; l'auteur des disponibilités et des passagers inscrits passe à `NULL`. Les fiches licenciés, qui appartiennent au club, sont conservées.
* **Championnat :** les disponibilités et leur mot ne sont visibles que des capitaines de la phase, du bureau, du joueur et de ses parents ; les statuts étranger et muté, du bureau et des capitaines (sans nationalité) ; le covoiturage, des convoqués, de leurs parents, des conducteurs, du capitaine et du bureau, avec le numéro d'un conducteur seulement s'il figure dans l'annuaire. Une notification ne contient jamais de nom complet (« Prénom N. » au capitaine et au bureau pour un refus). Une composition publiée est visible de tous les membres, comme les feuilles de rencontre de la FFTT.
* **Messages privés et groupes :** entre adultes seulement (licence d'adulte à son nom, à défaut parent d'un licencié ou encadrement) ; un mineur, ou un compte dont l'âge n'est pas établi, ne peut ni en écrire ni en recevoir. Leurs membres sont seuls à les lire dans l'application, un nouveau membre d'un groupe seulement depuis son arrivée ; ils sont enregistrés sur le serveur sans chiffrement de bout en bout. Effacés après un an, absents de la sauvegarde.
* **Sauvegarde** (`POST /admin/sauvegarde`, admin et mot de passe) : ni mots de passe, ni motifs d'absence, ni messages privés ou de groupe, ni visiteurs, ni données de la FFTT ; un vote anonyme n'y est qu'un total. Chaque téléchargement est noté au journal et signalé aux admins ; le fichier se garde en lieu sûr et remplace le précédent.
* **Main et style de jeu (lot 16) :** facultatifs, pour les seuls doubles conseillés ; le joueur ou un parent rattaché les donne, les corrige et les efface dans Mon compte, un capitaine ou le bureau peut les compléter. Vus d'eux seuls, jamais des autres membres ni des pages publiques.
* **Confirmations de lecture (lot 16) :** visibles du seul auteur d'un message, et seulement pour ceux que la conversation concerne ; chacun peut les couper, dans les deux sens. Qui écrit et qui regarde une conversation ne sont gardés qu'en mémoire, quelques secondes.
* **Carnet du joueur (lot 17) :** ses notes sur son jeu et ses adversaires restent sur son appareil (`AsyncStorage`, ou stockage du navigateur) ; aucune route ne les reçoit. Il est effacé quand le compte est supprimé depuis cet appareil.
* **Visiteurs (lot 17) :** la page `/essayer` est fermée tant que le bureau ne l'ouvre pas ; elle ne montre aucun nom de membre. Vus de l'encadrement seulement, les visiteurs peuvent être effacés à tout moment ; le contact n'apparaît jamais dans une notification.
* **Mineurs :** un enfant n'a pas besoin de compte : un parent rattache sa fiche licencié (lien `enfant`), après validation par le bureau. Le droit à l'image d'un mineur n'est donné que par un parent rattaché (ou sur papier, saisi par le bureau) ; celui d'un adulte, par lui-même.
* **Droit à l'image et dossiers :** visibles du bureau, de l'intéressé et de ses parents rattachés ; une relance du bureau ne dit que les pièces manquantes.
* **Visibilité des fiches** (`comptes.Regard`, une seule règle pour toutes les routes) : numéro et type de licence visibles seulement du bureau, de l'admin, du joueur et de ses parents rattachés ; assiduité d'un mineur (catégorie `P` à `J4`) ou de catégorie inconnue masquée aux autres membres (visible de l'encadrement et des proches) ; détail des présences d'un joueur, même adulte, réservé à l'encadrement et aux proches ; fiche d'un joueur inactif visible seulement du bureau, de l'admin et des proches. Un champ masqué est retiré de la réponse (clé absente). Détail : `api_endpoints.md`, §1.
* **Fichier d'import :** lu en mémoire, jamais écrit sur disque ni conservé. Les colonnes non reconnues (adresse, téléphone, e-mail, certificat…) ne sont pas importées : l'aperçu les liste pour le montrer. La date de naissance sert seulement à calculer la catégorie, elle n'est jamais enregistrée. Les messages d'erreur et les journaux du serveur ne reprennent aucune valeur du fichier (numéro de ligne et motif seulement).
* **Joueurs inactifs :** un licencié absent d'un import passe inactif, il n'est jamais supprimé (présences, tournois et rattachements y font référence). La tâche quotidienne note la date d'inactivité et **anonymise la fiche après 3 saisons sans licence** (la saison de la désactivation compte : inactif en septembre 2026, anonymisé le 1er juillet 2029) : nom « Ancien Licencié », licence, points, sexe, catégorie, type, statuts, main et style de jeu effacés ; historique des points, rattachements, groupes, officiels, droit à l'image, dossiers, disponibilités, coups de main et réponses sur la saison prochaine supprimés ; texte libre des absences effacé. Présences, compositions et résultats restent, anonymes (`vie.py`).
* **Secrets hors du code :** `DATABASE_URL`, `JWT_SECRET` et `ADMIN_EMAIL` sont des variables d'environnement ; les fichiers `.env` sont exclus du dépôt Git.
* **Données FFTT (lot 10) :** l'API Smartping est appelée par le serveur seulement, pour le seul club ; ses réponses, réduites aux champs utilisés (ni certificat médical, ni nationalité, ni mutation, ni grades, ni coordonnées), ne sont gardées qu'en cache, 24 heures au plus, conformément aux CGU de l'API, et ne sont ni revendues ni utilisées à des fins publicitaires. Les points ne sont plus enregistrés dans `joueurs` ni dans `points_historique`. Les pages publiques ne montrent que les licences validées de la saison, sans numéro de licence. Identifiants de l'accès dans les variables Render `FFTT_ID`, `FFTT_MDP`, `FFTT_SERIE`.

---

## 7. Limites connues et évolutions prévues

| Sujet | Situation actuelle | Évolution prévue |
| :--- | :--- | :--- |
| Multi-club | Toutes les données portent `club_id = 1` et l'API filtre dessus, mais l'inscription rattache toujours au club 1 et aucun écran ne gère plusieurs clubs. `joueurs.licence` est unique sur toute la table (numéros FFTT nationaux). | Choix du club à l'inscription (code club propre à chaque club) quand l'application s'ouvrira à d'autres clubs ; unicité de la licence par club. |
| Phases | Dates de début écrites dans `fftt.py` (1er juillet, 1er janvier) ; une équipe porte sa saison et sa phase, sans table des phases (décision du lot 5). | Table des phases si un échelon change le calendrier. |
| Championnat | Classement, résultats et feuilles viennent de la FFTT (lot 11), au plus tard le soir même par la tâche quotidienne ; journées supposées correspondre d'une division à l'autre (le bureau saisit le numéro du tableau de correspondance d'une rencontre ajoutée à la main). | |
| Sauvegarde | L'offre gratuite de Neon ne remonte que 6 heures en arrière : un admin télécharge la sauvegarde du club une fois par mois (Administration › Club), à garder hors du téléphone. Les photos (Cloudinary) n'y sont pas. | Sauvegarde automatique avec une offre payante. |
| Limitation des tentatives | Compteurs en mémoire (remis à zéro au redémarrage, propres à chaque processus). L'adresse vient de `True-Client-IP` / `CF-Connecting-IP`, posés par Cloudflare devant Render mais non documentés par Render : à revérifier en cas de changement d'hébergeur (sans eux, le repli `X-Forwarded-For` peut être falsifié par le client). | Stocker les échecs en base si l'API tourne un jour sur plusieurs processus. |
| Temps réel | Rafraîchissement périodique, au premier plan seulement (2 s pour une conversation ouverte, avec une réponse de quelques octets tant que rien ne change ; 10 s pour la liste des conversations, 3 s pour les directs). Versions des conversations, signal « écrit » et présence en mémoire d'un seul processus (`direct.py`). | WebSocket si le club grandit ; mémoire partagée si l'API tourne sur plusieurs processus. |
| Messagerie | Ni message vocal, ni appel, ni vidéo : ils demandent un module natif, donc un nouvel APK. Pas de chiffrement de bout en bout. | Messages vocaux au prochain APK, si le club les demande. |
| Photos | Chez Cloudinary (offre gratuite), liens signés mais permanents (une adresse copiée reste valable jusqu'au retrait de la photo) ; pas de prise de vue directe (sélecteur de fichiers de l'APK 1.2.0). | Liens expirants (offre payante) ; appareil photo au prochain APK. |
| Hébergement | Sur l'offre gratuite, Render endort l'API après 15 minutes sans visite : le premier appel prend près d'une minute. Les jours d'entraînement, réveillée une fois, elle s'appelle elle-même et reste éveillée jusqu'à la fin des séances (`horloge.py`). 750 heures gratuites par mois pour tout l'espace Render ; au-delà, l'API s'arrête jusqu'au mois suivant. | Étendre les heures d'éveil si aucun autre service gratuit ne partage l'espace, ou offre payante (7 $ par mois). |
| Tâches du jour | GitHub lance ses tâches planifiées avec plusieurs heures de retard, et les coupe après 60 jours sans activité du dépôt. L'API lance donc elle-même les siennes à 18 h 07 quand elle est éveillée, sinon au réveil suivant, de jour (`horloge.py`). | Planificateur extérieur (cron-job.org) si une heure exacte devient nécessaire tous les jours. |
