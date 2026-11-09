# Journal des modifications

Format : une entrée par lot du plan `docs/plan/02-specs-jso-tt.md`. Versions : API (`api.py`) et application (`app.json`).

## [1.2.0] — Lot 1 : socle club unique, comptes et rôles — 2026-11-07

**Nouvel APK obligatoire** (modules natifs ajoutés). Ensuite, le code de l'app passe par `eas update`.

### Backend (API 1.2.0)
- `api.py` ne fait plus qu'assembler l'application ; les routes sont réparties dans `routers/`
  (`auth`, `club`, `joueurs`, `presences`, `vestiaire`, `evenements`, `tournois`, `chat`, `lives`).
  Barème FFTT dans `fftt.py`, sécurité dans `securite.py`, profils dans `comptes.py`.
- Migrations versionnées : table `schema_version`, migrations numérotées appliquées une seule fois
  (1 « socle » = ancien schéma, 2 « comptes »). Une migration en échec bloque le démarrage.
- Comptes : inscription avec code club (haché), connexion par jeton JWT (30 jours), mots de passe bcrypt,
  rôles `membre` / `entraineur` / `bureau` / `admin`, premier admin = `ADMIN_EMAIL`.
- Rattachement d'un compte à un ou plusieurs licenciés (soi, ses enfants), validé par le bureau.
- Administration : membres, rôles, désactivation, mot de passe temporaire, rattachements, réglages et code du club.
- Toutes les routes (sauf `/` et `/auth/*`) exigent un jeton ; les écritures vérifient le rôle (tableau §2 des specs).
  Un membre ne pointe et n'inscrit en tournoi que lui-même ou ses enfants rattachés.
- Auteur des annonces et des messages fixé par le serveur ; `GET /chat` remplace `GET /chat/{club_id}`.
- `club_id` sur toutes les tables du club (valeur 1).
- Suppression de compte (`DELETE /moi`) avec anonymisation des annonces et messages.
- Limitation des échecs de connexion : 10 par quart d'heure, par adresse IP **et** par compte.
- Mot de passe temporaire : toutes les routes sont bloquées tant qu'il n'a pas été changé.
- `ADMIN_EMAIL` ne donne le rôle admin que tant que le club n'a aucun admin actif.
- Un membre ne pointe que « présent », le jour même, sans écraser une correction de l'entraîneur.
- Points de départ d'un licencié en tournoi lus sur sa fiche (plus envoyés par l'app).
- Lives : tailles limitées, 20 par club, modifiables par leur auteur ou un entraîneur.
- Anciens messages de la messagerie rattachés au club unique (migration 2).
- Réutilisation des connexions PostgreSQL (moins de latence avec Neon), reconnexion automatique si Neon coupe.
- Tests : 1 653 vérifications (SQLite) et 1 658 (PostgreSQL), dont la mise à niveau d'une base existante.

### Application (1.2.0)
- Écrans : Bienvenue (connexion / inscription avec code club et consentement), Qui es-tu ?, Mon compte,
  Changement de mot de passe, Administration (rattachements, membres, club), Confidentialité.
- Session : jeton dans `expo-secure-store` (`localStorage` sur le web), en-tête `Authorization`,
  retour à l'écran de connexion sur une réponse 401.
- Pointage « Je suis là » pour soi ou pour chacun de ses enfants rattachés.
- Boutons d'organisation (annonces, événements, tournois, scores) visibles selon le rôle.
- Supprimés : sélecteur de club, liste de clubs de démonstration, code `PING`, rôle et identité dans `AsyncStorage`.
- Modules natifs ajoutés : `expo-secure-store`, `expo-notifications`, `expo-device`, `expo-document-picker`, `expo-updates`.
- `expo-updates` configuré (canal `preview`, `runtimeVersion` = version de l'app) ;
  `google-services.json` (Firebase) gardé hors Git via `app.config.js`.

### Correctifs après mise en service (2026-11-09, par `eas update`, sans nouvel APK)
- `babel.config.js` ramené à la configuration Expo standard. Le plugin `class-properties` (mode loose) ajouté en mai
  transformait une annotation de type de React Native 0.81 (`Event.NONE`) en affectation, et toute requête réseau
  échouait sous Hermes (« Cannot assign to read-only property 'NONE' »).
- « Problème de connexion » indique désormais la cause technique de l'échec.

### À configurer avant le déploiement
- Render : `JWT_SECRET` (32 caractères aléatoires ou plus), `ADMIN_EMAIL` (ton adresse), en plus de `DATABASE_URL`.
- Firebase : `google-services.json` à fournir **avant** le build de l'APK (voir lot 3), sinon les notifications
  Android demanderont un nouvel APK.

## Remise en ordre — 2026-11-07

- Correctifs du 28/10 commités (prod PostgreSQL, schéma aligné, tournoi complet, tests).
- `node_modules`, `src/.vscode`, `pingpong.db`, `importer_joueurs.py` et `scraper.py` retirés du suivi Git ;
  `.gitignore` complété (environnements Python, `src/backend/donnees_locales/`).
