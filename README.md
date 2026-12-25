# 🏓 PingMaster

**PingMaster** est une application gratuite qui réunit, dans un seul outil, la vie quotidienne d'un club de tennis de table : entraînements et présences, championnat par équipes, tournois internes, annonces, agenda, discussion et scores en direct.

Projet personnel conçu et développé par un joueur licencié, arbitre régional et juge-arbitre, d'abord pour le club **J.S. Ouroux TT** (Ouroux-sur-Saône). Les points affichés sont les **points officiels** des licenciés : PingMaster ne calcule aucun classement.

| | |
| :--- | :--- |
| **Version** | API 1.21.0, application 1.2.0 mise à jour par `eas update` (décembre 2026) — historique dans [CHANGELOG.md](CHANGELOG.md) |
| **Plateformes** | Android (APK) · iPhone et ordinateur par la version web installable |
| **Statut** | En production pour le J.S. Ouroux TT depuis novembre 2026 |

---

## Fonctionnalités

| Domaine | Fonctionnalités |
| :--- | :--- |
| **Comptes et rôles** | Inscription avec le code du club, rôles membre / entraîneur / bureau / admin, rattachement des parents à leurs enfants validé par le bureau, suppression du compte |
| **Licenciés et classement** | Effectif importé par le bureau depuis le fichier du club (aperçu avant toute modification), classement du club par points officiels, fiche joueur (points, progression, forme, bête noire, assiduité, équipes, tournois) |
| **Entraînements** | Groupes et créneaux, séances générées, « je viens », « je suis là » et absences prévenues, vue de l'entraîneur, programme d'une séance, 28 exercices dessinés sur la table (échange animé), statistiques d'assiduité, export |
| **Championnat par équipes** | Équipes, calendrier, résultats et classements repris de la FFTT (goal-average, règle qui départage les ex æquo), disponibilités (dont « en réserve ») et relance, équipes proposées pour toutes les rencontres à venir, bilan des doubles et paires conseillées (niveau, main et style de chacun, résultats ensemble), contrôles réglementaires, brûlage et équipes encore ouvertes à chacun, convocations, covoiturage, feuille de rencontre à remplir (.xlsx) |
| **Tournois internes** | Poules, tableaux à places, consolante, simple ou double, handicap, appel des matchs et attribution des tables, palmarès |
| **Vie du club** | Accueil qui montre d'abord ce qui attend une réponse, annonces par catégorie, agenda avec réponses, « Qui fait quoi » les jours à domicile et pour les événements, sondages, documents, droit à l'image, suivi administratif, tenues du club, signalements, salle ouverte |
| **Joueurs** | Carnet privé, gardé sur le téléphone : son jeu, ses adversaires, retrouvés le jour où il les recroise |
| **Bureau** | Qui reprend la saison prochaine, bilan de saison pour l'assemblée, page publique « Viens essayer » et visiteurs annoncés |
| **Messagerie** | Une discussion par match, par équipe et pour tout le club, messages privés et groupes entre adultes ; réponse à un message précis, réactions, photos, « envoyé, reçu, lu », transfert, recherche, envoi repris quand le réseau revient |
| **Notifications** | Android et navigateur (iPhone compris), au choix par rôle (joueur, capitaine, bureau…), par sujet ou par canal |
| **Direct et analyse vidéo** | Scores en direct ; analyse d'une vidéo dans le navigateur : vitesse et effet de la balle, rebonds, fin probable du point |
| **Données FFTT** | Pages publiques, sans compte et limitées au club : joueurs et fiches, équipes et feuilles de match, critérium fédéral, club en chiffres, « Prévoir un match ». API fédérale Smartping 2.0, accès accordé au club du 15/12/2026 au 15/12/2028 |
| **Administration** | Membres et rôles, rattachements, licenciés, réglages du club, état et interrupteur des données FFTT, sauvegarde à télécharger, journal de sécurité |

---

## Architecture

| Couche | Technologies | Hébergement |
| :--- | :--- | :--- |
| **Application** | React Native 0.81, Expo SDK 54, Expo Router, TypeScript | APK Android via **EAS Build**, mises à jour `eas update` ; version web en site statique **Render** |
| **API REST** | Python 3, FastAPI, Pydantic, Uvicorn, PyJWT, bcrypt | Service web **Render** |
| **Base de données** | PostgreSQL (production) / SQLite (développement) | **Neon** |
| **Services** | Notifications Expo et Web Push, photos Cloudinary, données de la FFTT (Smartping 2.0), GitHub Actions : réveil et tâches du jour, tests à chaque push, mise à jour de l'application | |

Le moteur de base de données est choisi automatiquement : PostgreSQL si la variable `DATABASE_URL` est définie, SQLite (`src/backend/pingpong.db`) sinon.

```
PingMaster/
├── README.md
├── CHANGELOG.md               Journal des modifications, par lot
├── CLAUDE.md                  Consignes de développement avec Claude Code
├── render.yaml                Version web (site statique Render)
├── .github/workflows/         Tâche quotidienne, tests automatiques, mise à jour de l'application Android
├── docs/                      Documentation (voir docs/README.md)
└── src/
    ├── backend/               API Python
    │   ├── api.py             Point d'entrée FastAPI : assemble les routeurs
    │   ├── routers/           Routes par domaine (auth, club, licenciés, séances, championnat,
    │   │                      tournois, chat, notifications, photos, données de la FFTT…)
    │   ├── securite.py        Mots de passe, jetons JWT, rôles, limitation des tentatives
    │   ├── protections.py     En-têtes de sécurité, CORS, débit et taille des requêtes
    │   ├── comptes.py         Profil « Moi », club, rattachements, visibilité des fiches des joueurs
    │   ├── championnat.py     Règles du championnat : brûlage, contrôles des compositions, rappels
    │   ├── prevision.py       Équipes proposées pour les rencontres à venir ; doubles.py : bilan des doubles et paires conseillées
    │   ├── canaux.py          Conversations : qui voit quoi, non-lus, lectures ; messagerie.py : messages ; salons.py : groupes
    │   ├── push.py            Notifications (Expo, Web Push) ; qualites.py : à quel titre un compte est prévenu
    │   ├── smartping.py       Accès à l'API de la FFTT : signature, cache de 24 h au plus, plafond d'appels
    │   ├── fftt.py            Catégories, types de licence, phases, fiche FFTT et analyse d'un joueur
    │   ├── equipes_fftt.py    Équipes, poules et feuilles de match de la FFTT ; criterium.py : critérium fédéral
    │   ├── import_licencies.py  Lecture du fichier des licenciés (xlsx, CSV) et aperçu de l'import
    │   ├── sauvegarde.py      Sauvegarde du club et sa remise en place
    │   ├── database.py        Connexion SQLite / PostgreSQL, schéma et migrations versionnées
    │   ├── tests/             Scénario de test de l'API
    │   └── requirements.txt   Dépendances Python
    └── mobile-app/            Application React Native (Expo)
        ├── app/               Écrans (Expo Router)
        ├── components/        Composants d'interface
        ├── constants/         Design system (theme.ts) et configuration (config.ts)
        ├── hooks/             Logique et appels à l'API
        ├── types/             Types TypeScript partagés
        └── utils/             Formatage, stockage du jeton, rôles, analyse vidéo (traceur/)
```

---

## Documentation

| Document | Contenu |
| :--- | :--- |
| [Index de la documentation](docs/README.md) | Tous les documents, dont la présentation grand public et le plan de travail par lots |
| [Architecture et base de données](docs/architecture_bdd.md) | Connexion SQLite / PostgreSQL, migrations, schéma des tables, comptes et sécurité, données personnelles |
| [Algorithmes de tournoi](docs/algorithme_tournoi.md) | Poules, serpentin, round-robin, classement de poule, tableaux et exempts |
| [Référence de l'API REST](docs/api_endpoints.md) | Routes, rôles requis, formats de requête et de réponse |
| [Design system et application](docs/ui_design_system.md) | Écrans, couleurs, typographie, composants, build EAS |

La documentation interactive de l'API (route `/docs`) est ouverte en développement seulement, fermée en production.

---

## Installation en local

### Prérequis

* Python 3.14 (version des tests automatiques)
* Node.js 22 (version des tests automatiques ; 20.19.4 au minimum) et npm
* L'application **Expo Go** sur un téléphone (sans les notifications), un émulateur Android ou un navigateur (`npx expo start --web`)

### 1. Démarrer l'API

```bash
cd src/backend
python -m venv venv
venv\Scripts\activate            # Windows
source venv/bin/activate         # Linux / macOS

pip install -r requirements.txt
uvicorn api:app --host 0.0.0.0 --port 8000 --reload
```

Sans variable `DATABASE_URL`, l'API crée et utilise la base locale SQLite `pingpong.db`. La documentation interactive est alors accessible sur `http://localhost:8000/docs`.

Variables d'environnement (en production : réglages du service Render ; jamais dans le code) :

| Variable | Rôle |
| :--- | :--- |
| `DATABASE_URL` | Base PostgreSQL (absente : SQLite local) |
| `JWT_SECRET` | Clé de signature des jetons de connexion, longue chaîne aléatoire (32 caractères au moins). Obligatoire en production : sans elle, l'API refuse de démarrer. En développement, absente : clé aléatoire à chaque démarrage, toutes les sessions sont perdues. |
| `ADMIN_EMAIL` | E-mail du premier administrateur : ce compte s'inscrit sans code club et devient admin tant que le club n'a aucun admin actif. Il définit ensuite le code club dans Menu › Administration › Club. |
| `BCRYPT_ROUNDS` | Coût du hachage des mots de passe (facultatif, 12 par défaut) |
| `TASKS_TOKEN` | Secret partagé avec le workflow « Réveil et tâches du jour » de GitHub Actions |
| `VAPID_PRIVE`, `EXPO_ACCESS_TOKEN` | Notifications du navigateur et d'Android |
| `CLOUDINARY_URL` | Stockage des photos |
| `FFTT_ID`, `FFTT_MDP`, `FFTT_SERIE` | Accès à l'API de la FFTT ; autres réglages dans la [référence de l'API](docs/api_endpoints.md), §15 |

Sans les variables des quatre dernières lignes, l'API fonctionne : seules les fonctions concernées sont éteintes.

### 2. Démarrer l'application mobile

```bash
cd src/mobile-app
npm install
npx expo start
```

L'application utilise l'API de production (`src/mobile-app/constants/config.ts`). Pour essayer l'API locale, définir **en développement** la variable `EXPO_PUBLIC_API_URL` avant `npx expo start` : `http://localhost:8000` pour la version web, l'adresse IP de l'ordinateur sur le réseau local (`http://192.168.X.X:8000`) pour un téléphone. Elle est ignorée hors développement : un `eas update` embarque toujours l'adresse de production.

### 3. Vérifications

```bash
# API : scénario de test complet (plus de 9 000 vérifications), sur une base NEUVE
cd src/backend
pip install httpx
python tests/test_api.py           # SQLite : base temporaire créée pour l'occasion

# PostgreSQL : base vide et dédiée aux tests (elle est remplie de données fictives ;
# le test s'arrête sans rien écrire si elle contient déjà des comptes)
DATABASE_URL=postgresql://postgres:motdepasse@localhost:5432/pingmaster_test python tests/test_api.py
#   PowerShell : $env:DATABASE_URL = "postgresql://..."; python tests\test_api.py

# Application mobile : typage et lint
cd ../mobile-app
npx tsc --noEmit
npm run lint
```

GitHub Actions relance ces vérifications à chaque push : serveur sur SQLite et sur PostgreSQL, application (`.github/workflows/verifications.yml`).

### 4. Mettre en ligne

1. **`git push` sur `main`** : Render déploie l'API et reconstruit la version web.
2. **Application Android**, une fois la nouvelle API en ligne (l'application a besoin d'elle, jamais l'inverse) : `npm run maj` depuis `src/mobile-app`. La commande lance `eas update` sur le canal `preview`, avec le titre de la dernière nouveauté pour message. Sans ordinateur : GitHub → Actions → « Application Android » → « Run workflow », après avoir ajouté une fois pour toutes au dépôt le secret `EXPO_TOKEN` (jeton créé sur expo.dev, accès limité au rôle Developer).
3. **Nouvel APK** (`eas build -p android --profile preview`) seulement quand un module natif a été ajouté.

---

## Auteur

**Gabriel MORIN**

* Étudiant en Licence Informatique Générale — CNAM, Chalon-sur-Saône
* Technicien support utilisateur en alternance — Comeca France, Châtenoy-le-Royal
* Arbitre régional (AR) et juge-arbitre 1er degré (JA1) — FFTT
