# Lot 11 — Données FFTT : championnat par équipes (décisions et mise en service)

Lot fait le 16/12/2026, à la suite du lot 10 (socle Smartping et joueurs : `13-plan-lot10.md`). Flux de l'API utilisés :
`xml_equipe`, `xml_result_equ` (calendrier et classement d'une poule), `xml_chp_renc` (feuille de rencontre),
`xml_club_detail` (salle de l'adversaire) et, pour les usages internes seulement, des champs de plus dans
`xml_licence_b`.

## 1. Décisions de Gabriel (16/12/2026)

| Sujet | Décision |
| :--- | :--- |
| Calendrier | **Le maximum synchronisé avec la FFTT** : équipes, divisions, poules, dates, heures, adversaires, domicile ou extérieur. Chaque soir par la tâche quotidienne, et à la demande par un bouton du bureau. Les joueurs des rencontres à venir restent choisis par le président ou le capitaine ; l'app **propose** une composition (derniers joueurs de l'équipe, brûlage, disponibilités). « Tout au plus simple pour les gérants. » |
| Résultats | **FFTT prioritaire** : le capitaine peut toujours saisir un score et son compte rendu ; dès que la FFTT publie le résultat officiel, il le remplace à l'affichage et dans les contrôles. L'annonce « Résultats du week-end » reste faite avec les saisies du club. |
| Autres épreuves | Coupe nationale des vétérans et autres épreuves par équipes : **pages publiques seulement**. Seul le championnat (masculin et féminin) est repris dans l'app. |
| Usages internes | Mutation, étranger (RG II.609) et grades d'arbitrage lus à la FFTT pour les seuls contrôles : prêts mais éteints, variable `FFTT_INTERNE`, à poser à l'accord écrit de la FFTT (demandé le 16/12/2026). |

## 2. Ce que contient le lot

- **`equipes_fftt.py`** : lecture des équipes du club, des poules (calendrier, classement) et des feuilles ; mise à jour
  des équipes et du calendrier ; résultats officiels et joueurs des feuilles pour les contrôles ; tâche du soir.
- **Mise à jour du calendrier** (Réglages › Championnat › Équipes → « Mettre à jour depuis la FFTT », aperçu puis
  application ; et chaque soir) : équipe absente créée (nom « club numéro », capitaine et effectif de la phase
  précédente, formule déduite des feuilles), division et poule suivies ; rencontre absente créée ; rencontre non jouée
  alignée sur la FFTT, un report redevient « prévue » à sa nouvelle date. Ne change jamais : nom, capitaine, effectif
  d'une équipe existante, lieu, adresse, compositions, résultats saisis. Convoqués prévenus d'un changement de date ou
  d'heure (« … (calendrier FFTT). »).
- **Résultat officiel** : sur la rencontre (badge « Résultat officiel FFTT »), dans le bilan de l'équipe et dans les
  contrôles ; lien « Feuille de match (FFTT) » ; rang et classement de la poule sur la page de l'équipe.
- **Joueurs de la feuille officielle** à la place de la composition saisie pour le brûlage, la 2e journée et les
  autres règles (noms rapprochés des licenciés par la licence FFTT, puis par le nom).
- **Proposer une composition** (écran du capitaine, rien n'est enregistré) : équipes de la journée prises dans l'ordre
  des numéros ; habitués, titulaires, remplaçants, puis joueurs des équipes de numéro supérieur, sans équipe, enfin de
  numéro inférieur ; écarte les indisponibles, brûlés, déjà alignés, loisirs et joueurs hors des points de la division.
- **Pages publiques sans compte** « Équipes du club » : toutes les équipes du club (championnat d'abord), la poule de
  chacune (classement, rencontres par journée) et la feuille des rencontres jouées du club (joueurs et points, parties,
  manches, score qui avance). Liens depuis Bienvenue, « Joueurs du club », la page d'une équipe et d'une rencontre.
- **Salle de l'adversaire** : pour une rencontre à l'extérieur sans lieu saisi, salle déclarée à la FFTT et itinéraire
  (jamais le correspondant du club adverse).
- **Usages internes** (`FFTT_INTERNE=1`) : étranger et muté tenus par la FFTT (non modifiables dans l'app, « se corrigent
  dans SPID »), grades d'arbitrage ajoutés aux officiels (un JA de la FFTT peut être désigné).
- **Robustesse** : écrans des membres et contrôles lus dans le cache seul (aucun appel à la FFTT, la tâche du soir le
  remplit) ; après une panne de la FFTT, plus d'appel pendant 60 s.

Rien de nouveau en base, pas de migration : seule l'organisation du championnat (équipes, rencontres) est recopiée,
comme le club le faisait à la main ou par le fichier ; scores, classements et feuilles ne vivent que dans le cache de
24 h (CGU). Détail : `docs/api_endpoints.md`, §8 et §15 ; `docs/architecture_bdd.md` (`equipes`, `rencontres`).

## 3. Lecture des données de la FFTT : règles confirmées par Gabriel (JA1, 16/12/2026)

Points 1 à 4 confirmés par Gabriel ; points 5 et 6 : fonctionnement retenu.

1. **Nationalité** (usages internes) : code `E` = étranger hors Union européenne, qui compte pour RG II.609 ; `C`
   (ressortissant de l'UE) ne compte pas. Les cas particuliers (moins de 18 ans nés en France, EEE, Suisse,
   Royaume-Uni) suivent le code que la FFTT donne à chaque licence.
2. **Saison d'une mutation** : une mutation datée de mai ou juin vaut pour la saison qui commence en juillet.
3. **Domicile** : dans le calendrier de la FFTT, l'équipe A (`equa`) reçoit.
4. **Formule d'une équipe créée** : déduite du nombre de parties des feuilles de sa poule (10 au plus : 3 joueurs ;
   14 : 4 ; sinon 6). À vérifier sur chaque équipe créée (Réglages › Championnat › Équipes → Modifier).
5. **Noms des feuilles** : un joueur de la feuille introuvable parmi les licenciés, ou homonyme, est ignoré ; si aucun
   n'est retrouvé, la composition saisie reste celle qui compte.
6. **Forfaits (R5)** : toujours d'après les saisies du club (la FFTT ne dit pas quelle équipe a déclaré forfait).

## 4. Mise en service

1. Claude, après accord : `git push` (API 1.14.0, sans migration), contrôle de la version en ligne (`GET /`, puis
   `/public/equipes`), `eas update` pour Android ; le site web se reconstruit seul.
2. Gabriel : Réglages › Championnat › Équipes → « Mettre à jour depuis la FFTT ». Lire l'aperçu : équipes **nouvelles**
   (une équipe de l'app est retrouvée par championnat et numéro : si un numéro diffère de celui de la FFTT, corriger
   l'équipe avant d'appliquer), rencontres nouvelles et modifiées. Puis « Appliquer ». La tâche du soir (18 h 07) fera
   de même chaque jour.
3. Équipes créées : vérifier le nom, la formule et le capitaine.
4. À l'accord écrit de la FFTT sur les usages internes (décision du 22/12/2026 : `17-plan-lot14.md`, §5) : `FFTT_INTERNE=1` sur Render (avec `FFTT_REGISTRE=1` si le
   registre est accordé aussi), puis informer la FFTT de la mise en service (dossier §11).

## 5. Essais

Faits avant le commit (16/12/2026) :

- `python tests\test_api.py` sur SQLite (club, équipes et feuilles inventés) : lecture des flux (divisions, poules,
  journées, côté du club, manches), mise à jour (aperçu, application, rejeu sans effet, équipe d'une autre saison
  écartée, autres épreuves laissées aux pages publiques, convoqués prévenus), écrans lus dans le cache seul, tâche du
  soir, résultat officiel prioritaire, brûlage d'après les feuilles (et sans elles si l'accès est coupé), propositions
  de composition (indisponible, équipe déjà composée), pages publiques (aucun numéro de club ni de licence, `404`,
  `422`), usages internes (statuts tenus par la FFTT, grades, JA désignable), disjoncteur, aucun score de la FFTT
  enregistré. Toute la suite passe.
- Lecture vérifiée sur les vraies réponses de la FFTT pour le club (réponses gardées hors du dépôt).
- `npx tsc --noEmit`, `npm run lint` et `npx expo export --platform web` : sans erreur.
- PostgreSQL : non rejoué (Docker arrêté) ; aucune table ni requête nouvelle propre à un moteur.

À faire par Gabriel après la mise en service, sur Android et sur la version web :

1. Bienvenue (sans compte) → « Voir les équipes du club » : équipes, poule d'une équipe, feuille d'une rencontre jouée.
2. Réglages › Championnat › Équipes → « Mettre à jour depuis la FFTT » (aperçu, puis appliquer).
3. Page d'une équipe : rang de la FFTT, classement de la poule, « Rencontres et feuilles de match ».
4. Rencontre jouée : badge « Résultat officiel FFTT » et « Feuille de match (FFTT) » ; rencontre à venir à
   l'extérieur sans lieu : salle de l'adversaire et itinéraire.
5. Composition d'une rencontre à venir → « Proposer une composition » : la proposition, ses avertissements, puis
   enregistrement ou publication comme d'habitude.
