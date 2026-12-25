# Documentation de PingMaster

Index des documents du projet. Dernière mise à jour : 25 décembre 2026 (API 1.21.0, application 1.2.0 mise à jour par `eas update` ; lot 17 : « Je viens », « Qui fait quoi », saison prochaine, carnet, exercices, bilan de saison, « Viens essayer »).

## Présentation du projet (grand public)

| Document | Pour qui | Contenu |
| :--- | :--- | :--- |
| `PingMaster_Presentation.pdf` (source `.docx`) | Membres, clubs, partenaires, entreprises | L'application expliquée simplement : à quoi elle sert, pour qui, ses fonctionnalités, sa sécurité (audit de décembre 2026), les appareils, la suite |

## Documentation technique

| Document | Contenu |
| :--- | :--- |
| [architecture_bdd.md](architecture_bdd.md) | Architecture client-serveur, connexion SQLite / PostgreSQL, migrations versionnées, schéma des tables, comptes et sécurité, données personnelles, limites connues |
| [algorithme_tournoi.md](algorithme_tournoi.md) | Poules, serpentin, round-robin, classement de poule (règles FFTT), tableaux, exempts, qualification automatique |
| [api_endpoints.md](api_endpoints.md) | Référence des routes de l'API REST : authentification, rôles requis, visibilité des données, exemples de requêtes et de réponses |
| [securite/audit-2026-12.md](securite/audit-2026-12.md) | Audit de sécurité de décembre 2026 : périmètre, constats et corrections, relecture adverse, vérifications, points restants |
| [ui_design_system.md](ui_design_system.md) | Charte « la table et la balle » : écrans de l'application, couleurs, typographie, composants, build Android (EAS), mises à jour `eas update` |

## Plan de travail (version J.S. Ouroux TT)

| Document | Contenu |
| :--- | :--- |
| [plan/01-remise-en-ordre.md](plan/01-remise-en-ordre.md) | Remise en ordre du dépôt et de la production (historique) |
| [plan/02-specs-jso-tt.md](plan/02-specs-jso-tt.md) | Spécifications par lots et décisions |
| [plan/03-prompts-claude-code.md](plan/03-prompts-claude-code.md) | Prompts de travail par lot |
| [plan/04-mise-en-service-lot1.md](plan/04-mise-en-service-lot1.md) | Lot 1 : socle, comptes et rôles |
| [plan/05-plan-lot2.md](plan/05-plan-lot2.md) | Lot 2 : licenciés et fiches joueurs |
| [plan/06-plan-lot3.md](plan/06-plan-lot3.md) | Lot 3 : notifications push |
| [plan/07-plan-lot4.md](plan/07-plan-lot4.md) | Lot 4 : entraînements et présences |
| [plan/08-plan-lot5.md](plan/08-plan-lot5.md) | Lot 5 : championnat par équipes |
| [plan/09-plan-lot6.md](plan/09-plan-lot6.md) | Lot 6 : tournoi interne complet |
| [plan/10-plan-lot7.md](plan/10-plan-lot7.md) | Lot 7 : vie du club |
| [plan/11-plan-lot8.md](plan/11-plan-lot8.md) | Lot 8 : version web et diffusion au club |
| [plan/12-plan-lot9.md](plan/12-plan-lot9.md) | Lot 9 : analyse vidéo de la balle |
| [plan/13-plan-lot10.md](plan/13-plan-lot10.md) | Lot 10 : données de la FFTT (socle Smartping et joueurs) |
| [plan/14-plan-lot11.md](plan/14-plan-lot11.md) | Lot 11 : données de la FFTT (championnat par équipes) |
| [plan/15-plan-lot12.md](plan/15-plan-lot12.md) | Lot 12 : données de la FFTT (critérium fédéral) |
| [plan/16-plan-lot13.md](plan/16-plan-lot13.md) | Lot 13 : données de la FFTT (tout le reste de l'API) |
| [plan/17-plan-lot14.md](plan/17-plan-lot14.md) | Lot 14 : refonte visuelle, analyse des matchs, messages privés ; audit des demandes d'origine |
| [plan/18-plan-lot15.md](plan/18-plan-lot15.md) | Lot 15 : premiers retours du club (disponibilités, équipes proposées, brûlage, discussions des matchs, installation) |
| [plan/19-plan-lot16.md](plan/19-plan-lot16.md) | Lot 16 : le club essaie l'application (doubles, notifications par rôle, messagerie complète) |
| [plan/20-plan-lot17.md](plan/20-plan-lot17.md) | Lot 17 : la vie du club, plus simple (séances, coups de main, saison prochaine, carnet, exercices, bilan, visiteurs) |

## Accès à l'API FFTT

Habilitation accordée au club du 15 décembre 2026 au 15 décembre 2028, pour 14 flux de l'API Smartping 2.0. Le dossier `demande-api-fftt-2026/` contient la demande : dossier technique, sécurité et conformité (`Dossier_Demande_API_FFTT_PingMaster.pdf`), formulaire officiel rempli, textes des mails (`Demande_API_FFTT.md`) et information de la FFTT à chaque mise en service. Il contient des coordonnées personnelles : il est exclu du dépôt Git.

## Diffusion

Fichiers locaux, non versionnés. Les trois premiers sont produits par `node docs/diffusion/affiche.js docs`, à partir des mêmes étapes que la page `/installer` (`src/mobile-app/constants/installation.ts`).

| Fichier | Pour qui |
| :--- | :--- |
| `PingMaster-affiche-installer.pdf` et `.png` | L'affiche A4 de la salle, avec QR code ; l'image pour le groupe WhatsApp |
| `PingMaster-guide-installation.pdf` | Ceux qui préfèrent le papier : Android, iPhone, compte, en quatre pages |
| `PingMaster-guide-bureau.pdf` | Le président, le bureau et les capitaines (adresse de contact : variable `PM_CONTACT`) |
| `PingMaster.apk` | L'application Android partagée sur Google Drive |

## Archives

Versions précédentes conservées pour l'historique, dans `Archives/` (non versionnées dans Git) :

| Fichier | Description |
| :--- | :--- |
| `PingMaster.docx` | Première présentation de l'idée (décembre 2025) |
| `PingMaster_retravaille.docx` | Version reformulée de cette présentation |
| `formulaire-api-1484.pdf` | Demande d'API envoyée à la FFTT le 15 décembre 2025 |
| `PingMaster_Dossier_Presentation_2026-10.docx` / `.pdf` | Dossier d'octobre 2026, qui mêlait présentation et demande d'API |
| `Demande_API_FFTT_2026-10.md`, `Formulaire_API_FFTT_PingMaster_2026-10.pdf` | Demande d'API préparée en octobre 2026, jamais envoyée |
