# Lot 5 — Championnat par équipes (décisions et mise en service)

Lot réalisé le 12/11/2026. Spécification : section « Lot 5 » de `02-specs-jso-tt.md`. Référence technique :
`docs/api_endpoints.md` §8 et `docs/architecture_bdd.md` (migration 6). Règles lues dans les règlements FFTT édition 2025
(Règlements sportifs mis à jour le 13/02/2026, Règlements généraux mis à jour le 16/01/2026) ; aucune édition 2026 trouvée.

## 1. Règles des contrôles (validées par Gabriel, JA1, le 12/11/2026)

Avertissements au capitaine, jamais de blocage. Valeurs dans la table `regles`, modifiables dans Réglages → Championnat →
Règles. Détail du calcul : en-tête de `src/backend/championnat.py`.

| # | Contrôle | Règle | Défaut | Article |
|---|---|---|---|---|
| R1 | Brûlage | Sur la feuille de 2 rencontres de la phase (mêmes équipes ou non), plus de match dans une équipe de numéro supérieur à la 2e plus petite où il a joué. Remis à zéro à chaque phase. | 2 | RS II.112.1 |
| R2 | Une rencontre par journée | Numéro de journée, quelle que soit la date ; le même jour aussi. | actif | RS II.112.1 |
| R3 | 2e journée | Au plus 1 joueur (équipe de 4 ou moins) ou 2 venus d'une équipe de numéro inférieur en J1. | 1 / 2 | RS II.112.1 |
| R4 | Deux équipes dans la même poule | Un joueur de l'une ne joue pas pour l'autre. | actif | RS II.112.1 |
| R5 | Forfaits, exempts | Forfait en J1 : en J2 personne de la J1 d'une autre équipe ; forfait ensuite : les joueurs de la journée précédente ne descendent pas ; feuille d'un exempt comptée, sinon après 8 jours les joueurs de la journée précédente. | actif | RS II.112.2 |
| R6 | Étrangers | 1 au plus (4 joueurs ou moins), 2 au-delà ; seulement une case « compte comme étranger », pas de nationalité. | 1 / 2 | RG II.609 |
| R7 | Mutés | Sans limite depuis 2025-2026 ; mutation exceptionnelle : alerte si le club quitté est dans la poule. | illimité | RG II.610, II.608.1 |
| R8 | Licence | Loisir à requalifier en Compétition ; sans licence ou inactif. | actif | RS II.110 |
| R9 | Équipe incomplète | Moins de joueurs que la formule. | actif | RS II.603 |
| R10 | Points par division | **CD71 : pas plus de 550 points en D4** (la plus petite division ; équipes de 4 joueurs). À saisir dans l'app (§3). | — | RS II.112.4 |
| R11 | Disponibilité | Convoqué indisponible : alerte ; incertain ou sans réponse : information. | actif | — |
| R12 | Féminines | Brûlage séparé ; une même journée dans les deux championnats seulement par dérogation et à des dates différentes. | sans dérogation | RS II.112.3 |

## 2. Décisions

| Sujet | Décision |
| :--- | :--- |
| Navigation | L'onglet **Équipes** remplace Tournoi (Gabriel, 12/11) ; les tournois internes s'ouvrent par l'icône coupe de son en-tête. |
| Disponibilités | **Par journée** (Gabriel, 12/11) : une réponse vaut pour toutes les équipes ; un joueur sans équipe peut répondre. |
| Contenu | Inclus dès ce lot (Gabriel, 12/11) : covoiturage, officiels, rappels automatiques, import CSV du calendrier. |
| Capitaine | Un compte par équipe, désigné par le bureau. Il compose, publie, saisit le résultat et le rang, change date, heure, lieu, report. Le bureau fait tout. |
| Visibilité | Compositions publiées et résultats : tous les membres. Dispos et mots : capitaines de la phase, bureau, le joueur et ses parents. Statuts étranger et muté : bureau et capitaines. Covoiturage : convoqués, parents, conducteurs, capitaine, bureau. |
| Résultats du week-end | Annonce automatique dans le fil quand toutes les rencontres de la journée ont un résultat (reportées et exempts exclus), sans notification ; mise à jour si un score change. |
| Écarts assumés | Pas de table `phases` (saison et phase sur l'équipe, dates de `fftt.py`) ; classement de poule réduit au rang saisi et aux points de nos résultats ; dans l'app, tout l'effectif est titulaire (le statut remplaçant existe dans l'API). Les numéros de journée sont supposés correspondre d'une division à l'autre (le bureau saisit ceux du tableau de correspondance). |

## 3. Mise en service

1. Claude, après ton accord : `git push` (Render déploie l'API 1.6.0 : migration 6 au démarrage), contrôle de `GET /`
   (version 1.6.0), puis `eas update --channel preview --platform android`.
2. Toi, dans l'app (compte bureau ou admin) : Réglages → **Championnat**.
   - **Équipes** : « Nouvelle équipe » pour chacune (numéro dans l'ordre des divisions, nom, division, poule, 4 joueurs,
     capitaine) ; puis « Effectif et calendrier » → « Choisir l'effectif ».
   - Calendrier : « Ajouter une rencontre » sur chaque équipe, ou « Importer le calendrier » (tableur : Équipe, Journée,
     Date, Dom/Ext, Adversaire ; Heure, Salle, Adresse si besoin ; « Exempt » pour une journée sans rencontre).
   - **Règles** : Points maximum → « Ajouter une division » → `D4`, `550`.
   - **Officiels** : les JA et arbitres du club. **Statuts** : joueurs étrangers ou mutés de la saison.
   - En décembre : Phase 2 → « Recopier la phase précédente », puis corriger divisions et poules après les montées et descentes.

## 4. Essais sur le téléphone

- Onglet Équipes : équipes de la phase, « Phase 2 » ; l'icône coupe ouvre les tournois internes.
- Mes disponibilités : répondre pour une journée (et pour un enfant), ajouter un mot, retirer la réponse.
- Capitaine : rencontre → « Composer l'équipe » : joueurs de l'équipe d'abord, dispos, « Brûlé en N », avertissements qui
  changent quand on coche ; brouillon (invisible des joueurs), puis « Publier et convoquer » → notification reçue par un
  autre compte convoqué ; ce compte répond « Je ne peux pas » → notification « Refus » au capitaine.
- Rencontre : itinéraire, « Je propose ma voiture », « Monter » pour un convoqué ; changer l'heure → convoqués prévenus.
- Après la date : « Saisir le résultat » ; quand toute la journée est saisie, l'annonce « Résultats du week-end » apparaît
  dans le fil de l'accueil.
- Accueil : la prochaine convocation et « N dispos à donner ». Réglages → Notifications : catégorie « Championnat ».

## 5. Limites connues

- Les avertissements dépendent des feuilles saisies : une rencontre jouée sans résultat saisi compte quand même si sa
  composition a été publiée ; une composition non publiée et non jouée ne compte pas.
- La correspondance des journées entre divisions est celle des numéros saisis.
- Une notification d'une catégorie nouvelle (« Championnat ») n'apparaît qu'après la mise à jour de l'app sur le téléphone
  (le canal Android est créé au lancement).
