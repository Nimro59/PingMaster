# 🏓 PingMaster

**PingMaster** est une application mobile gratuite qui réunit, dans un seul outil, la vie quotidienne d'un club de tennis de table : annonces et agenda, pointage des présences, classement interne, organisation de tournois internes, scores en direct et messagerie.

Projet personnel conçu et développé par un joueur licencié et juge-arbitre, à partir des besoins concrets d'un club amateur.

| | |
| :--- | :--- |
| **Version** | API 1.3.1, application 1.2.0 mise à jour par `eas update` (novembre 2026) — historique dans [CHANGELOG.md](CHANGELOG.md) |
| **Plateformes** | Android (build EAS) · iOS et web via Expo |
| **Statut** | Version fonctionnelle, en développement actif |

---

## Fonctionnalités

| Domaine | Fonctionnalités | Statut |
| :--- | :--- | :--- |
| **Comptes et rôles** | Inscription avec le code du club, connexion, rôles membre / entraîneur / bureau / admin, rattachement du compte à son licencié et à ceux de ses enfants (validé par le bureau), administration des membres, suppression du compte | Disponible |
| **Vie du club** | Fil d'annonces (« vestiaire »), agenda des entraînements, matchs et réunions | Disponible |
| **Présences** | Pointage « Je suis là » par le joueur, appel manuel par l'encadrement, taux d'assiduité | Disponible |
| **Licenciés** | Import du fichier des licenciés du club par le bureau (.xlsx ou CSV, aperçu avant toute modification), ajout des non-licenciés, joueurs absents du fichier passés inactifs sans être supprimés, historique des points | Disponible |
| **Classement du club** | Classement par points du dernier import, progression de la phase, assiduité, filtres sexe et catégorie ; fiche joueur avec graphique des points par phase ; numéros de licence et assiduité des mineurs visibles seulement des personnes concernées | Disponible |
| **Tournois internes** | Inscriptions (membres et invités), poules de 3-4 par serpentin, rencontres round-robin, classement de poule selon les règles FFTT, tableau final avec têtes de série et exempts, qualification automatique jusqu'à la finale | Disponible |
| **Direct** | Diffusion du score d'un match (points, sets, service) suivie en temps réel par les autres membres | Disponible |
| **Messagerie** | Salon de discussion du club | Disponible |
| **Studio maillot** | Personnalisation visuelle d'un maillot (couleurs, nom, numéro) | Prototype |
| **Données FFTT** | Récupération automatique des classements et résultats officiels via l'API fédérale Smartping | En attente d'accès |

---

## Architecture

| Couche | Technologies | Hébergement |
| :--- | :--- | :--- |
| **Application mobile** | React Native 0.81, Expo SDK 54, Expo Router, TypeScript | Build Android via **EAS Build** |
| **API REST** | Python 3, FastAPI, Pydantic, Uvicorn, PyJWT, bcrypt, openpyxl (avec defusedxml) | Service web **Render** |
| **Base de données** | PostgreSQL (production) / SQLite (développement) | **Neon.tech** |

Le moteur de base de données est choisi automatiquement : PostgreSQL si la variable `DATABASE_URL` est définie, SQLite (`src/backend/pingpong.db`) sinon.

```
PingMaster/
├── README.md
├── CHANGELOG.md               Journal des modifications, par lot
├── docs/                      Documentation (voir docs/README.md)
└── src/
    ├── backend/               API Python
    │   ├── api.py             Point d'entrée FastAPI : assemble les routeurs
    │   ├── routers/           Routes par domaine (auth, club, joueurs, licencies, presences,
    │   │                      vestiaire, evenements, tournois, chat, lives)
    │   ├── securite.py        Mots de passe, jetons JWT, rôles, limitation des tentatives
    │   ├── comptes.py         Profil « Moi », club, rattachements, visibilité des fiches des joueurs
    │   ├── fftt.py            Barème FFTT des points, catégories, types de licence, phases
    │   ├── import_licencies.py  Lecture du fichier des licenciés (xlsx, CSV) et aperçu de l'import
    │   ├── database.py        Connexion SQLite / PostgreSQL, schéma et migrations versionnées
    │   ├── tests/             Scénario de test de l'API
    │   └── requirements.txt   Dépendances Python
    └── mobile-app/            Application React Native (Expo)
        ├── app/               Écrans (Expo Router)
        ├── components/        Composants d'interface (ui/, tournoi/, club/, admin/)
        ├── constants/         Design system (theme.ts) et configuration (config.ts)
        ├── hooks/             Logique et appels à l'API
        ├── types/             Types TypeScript partagés
        └── utils/             Formatage, retour haptique, stockage du jeton, rôles
```

---

## Documentation

| Document | Contenu |
| :--- | :--- |
| [Architecture et base de données](docs/architecture_bdd.md) | Connexion hybride SQLite / PostgreSQL, migrations, schéma des tables, données personnelles, limites connues |
| [Algorithmes de tournoi](docs/algorithme_tournoi.md) | Nombre de poules, serpentin, round-robin, classement de poule, tableau final et exempts |
| [Référence de l'API REST](docs/api_endpoints.md) | Toutes les routes, formats de requête et de réponse, barème de points |
| [Design system et application mobile](docs/ui_design_system.md) | Écrans, couleurs, typographie, composants, build EAS |

La documentation interactive de l'API est aussi disponible sur la route `/docs` du serveur.

---

## Installation en local

### Prérequis

* Python 3.10 ou plus
* Node.js 18 ou plus et npm
* L'application **Expo Go** sur un téléphone, ou un émulateur Android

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
| `JWT_SECRET` | Clé de signature des jetons de connexion, longue chaîne aléatoire. Absente : clé aléatoire à chaque démarrage, toutes les sessions sont perdues au redémarrage. |
| `ADMIN_EMAIL` | E-mail du premier administrateur : ce compte s'inscrit sans code club et devient admin tant que le club n'a aucun admin actif. Il définit ensuite le code club dans Réglages → Administration. |
| `BCRYPT_ROUNDS` | Coût du hachage des mots de passe (facultatif, 12 par défaut) |

### 2. Démarrer l'application mobile

```bash
cd src/mobile-app
npm install
npx expo start
```

L'application utilise l'API de production (`src/mobile-app/constants/config.ts`). Pour essayer l'API locale, définir **en développement** la variable `EXPO_PUBLIC_API_URL` avant `npx expo start` : `http://localhost:8000` pour la version web, l'adresse IP de l'ordinateur sur le réseau local (`http://192.168.X.X:8000`) pour un téléphone. Elle est ignorée hors développement : un `eas update` embarque toujours l'adresse de production.

### 3. Vérifications

```bash
# API : scénario de test complet (près de 2 000 vérifications), sur une base NEUVE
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
npx expo lint
```

---

## Auteur

**Gabriel MORIN**

* Étudiant en Licence Informatique Générale — CNAM, Chalon-sur-Saône
* Technicien support utilisateur en alternance — Comeca France, Châtenoy-le-Royal
* Arbitre régional (AR) et juge-arbitre 1er degré (JA1) — FFTT
