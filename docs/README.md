# Documentation de PingMaster

Index des documents du projet, du plus général au plus technique. Dernière mise à jour : 9 novembre 2026 (API 1.3.1, application 1.2.0 mise à jour par `eas update` ; lot 2 : licenciés, import et fiches joueurs).

## Présentation du projet

| Document | Pour qui | Contenu |
| :--- | :--- | :--- |
| `PingMaster_Dossier_Presentation.pdf` (et sa source `.docx`) | Tout public, clubs, partenaires, entreprises, FFTT | Le projet en un seul document : besoin, fonctionnalités, fonctionnement, technique, données personnelles, demande d'accès aux données FFTT, feuille de route |

## Documentation technique

| Document | Contenu |
| :--- | :--- |
| [architecture_bdd.md](architecture_bdd.md) | Architecture client-serveur, connexion hybride SQLite / PostgreSQL, migrations versionnées, schéma des tables, comptes et sécurité (mots de passe, jetons, rôles, tentatives), données personnelles, limites connues |
| [algorithme_tournoi.md](algorithme_tournoi.md) | Nombre de poules, serpentin, round-robin, classement de poule (règles FFTT), tableau final, exempts, qualification automatique |
| [api_endpoints.md](api_endpoints.md) | Référence de toutes les routes de l'API REST : authentification par jeton, rôles requis, visibilité des données des joueurs, import des licenciés, exemples de requêtes et de réponses, barème de points |
| [ui_design_system.md](ui_design_system.md) | Écrans de l'application, couleurs, typographie, composants, build Android (EAS), mises à jour `eas update` |

## Plan de travail (version J.S. Ouroux TT)

| Document | Contenu |
| :--- | :--- |
| [plan/01-remise-en-ordre.md](plan/01-remise-en-ordre.md) | Remise en ordre du dépôt et de la production (historique) |
| [plan/02-specs-jso-tt.md](plan/02-specs-jso-tt.md) | Spécifications par lots |
| [plan/03-prompts-claude-code.md](plan/03-prompts-claude-code.md) | Prompts de travail par lot |
| [plan/04-mise-en-service-lot1.md](plan/04-mise-en-service-lot1.md) | Mise en service du lot 1 (historique) |
| [plan/05-plan-lot2.md](plan/05-plan-lot2.md) | Plan du lot 2 et décisions de Gabriel du 09/11/2026 |

## Demande d'accès à l'API FFTT

Le dossier `demande-api-fftt-2026/` contient la nouvelle demande d'habilitation à l'API Smartping (formulaire rempli et texte du mail). Il contient des coordonnées personnelles : il est exclu du dépôt Git.

## Archives

Versions précédentes conservées pour l'historique (non versionnées dans Git) :

| Fichier | Description |
| :--- | :--- |
| `PingMaster.docx` | Première présentation de l'idée (décembre 2025) |
| `PingMaster_retravaille.docx` | Version reformulée de cette présentation |
| `formulaire-api-1484.pdf` | Demande d'API envoyée à la FFTT le 15 décembre 2025 |
