# Lot 6 — Tournoi interne complet (décisions et mise en service)

Lot réalisé le 12/11/2026. Spécification : section « Lot 6 » de `02-specs-jso-tt.md`. Référence technique :
`docs/algorithme_tournoi.md`, `docs/api_endpoints.md` §11 et `docs/architecture_bdd.md` (migration 7).

## 1. Décisions

| Sujet | Décision |
| :--- | :--- |
| « Tous classés » | **Deux tableaux à places** (Gabriel, 12/11) : 1ers et 2es de poule jouent les places 1 à Q, les autres les places Q+1 à N, comme au Critérium fédéral. Chaque sous-tableau envoie ses perdants vers les places du bas : chacun obtient une place distincte. |
| Consolante | Option seule : tableau des non-qualifiés, 3es de poule en têtes de série ; ex aequo sans « tous classés » (demi-finalistes 3es…). Comprise dans « tous classés ». |
| Arbitre proposé | **Aucun par défaut** (Gabriel, 12/11) ; réglable par tournoi : perdant ou vainqueur du match précédent sur la table, sinon un joueur libre de la poule sans match prêt. |
| Saisie des scores | **Organisateur seul** (entraîneur, bureau, admin) (Gabriel, 12/11). Les membres voient l'appel des matchs, leurs matchs mis en avant. |
| Compléments | Inclus (Gabriel, 12/11) : **notification d'appel** (« Table 3 · Léa M. », nouvelle catégorie Tournois, activée par défaut), **forfaits**, **score du direct** enregistré à la fin. Pas d'annonce à l'ouverture des inscriptions. |
| Manches | « 3 ou 5 manches gagnantes » des specs compris comme « au meilleur des 3, 5 ou 7 » : 2, 3 (défaut) ou 4 manches gagnantes. |
| Départage des poules | Points-parties FFTT 2-1-0 (forfait 0), puis entre les seuls joueurs à égalité : points-parties, quotient des manches, quotient des points (détail saisi) ; reprise dès qu'un joueur est départagé ; points de départ en dernier. |
| Handicap | 1 point d'avance par 100 points d'écart, 7 au plus, réglable ; manches toujours à 11 ; en double, écart des moyennes. |
| Double | Paire de deux joueurs (un membre s'inscrit avec un partenaire du club ; les invités, par l'organisateur) ; points = somme. |
| Inscriptions | Membres jusqu'à la clôture (date et heure de Paris, facultative) ; organisateur jusqu'au lancement. Désinscription dans les mêmes limites. |
| Fin | Places enregistrées, annonce « Résultats » dans le fil (sans notification, mise à jour après correction), palmarès (licenciés encore au club), place sur la fiche joueur. |
| Suppression | Organisateur ; tournoi terminé (palmarès) : bureau et admin. |

## 2. Mise en service

1. Claude, après ton accord : `git push` (Render déploie l'API 1.7.0 : migration 7 au démarrage), contrôle de `GET /`
   (version 1.7.0), puis `eas update --channel preview --platform android`.
2. Rien à régler sur Render, Neon ou Expo. Le canal de notification « Tournois internes » apparaît sur un téléphone
   après la mise à jour de l'application.

## 3. Essais sur le téléphone

- Équipes → icône coupe : liste « En cours et à venir » / « Terminés » ; icône ruban : palmarès.
- Organisateur : « + » → nom, date, clôture, tables, options (double, manches, tous classés, consolante, détail des
  manches, handicap, arbitre) → le tournoi s'ouvre. Réglages : roue dentée (suppression en bas).
- Membre : s'inscrire (et son enfant), se retirer avant la clôture ; en double, choisir un partenaire du club.
- Lancer les poules : onglet **Tables** = appel des matchs ; « Score » libère la table et appelle le suivant ; un autre
  compte joueur reçoit « Table N · … » et voit « À toi de jouer ». Essayer « Remettre en attente » et « Table N ».
- Poules : classement (forfait : bouton du joueur forfait dans la feuille de score) ; « Générer le tableau final ».
- Tableau : tableau final, matchs de classement (« Places 5 à 8 »…), consolante ; corriger un score.
- Direct : icône radio sur une table → scoreboard pré-rempli → « Arrêter la diffusion » → enregistrer le score.
- Fin : onglet **Classement** ; annonce « Résultats » dans le fil ; place sur la fiche joueur ; palmarès.

## 4. Limites connues

- 2 qualifiés par poule, poules de 3 ou 4 ; pas de tableau direct sans poules.
- Pas de délai de repos imposé entre deux matchs d'un joueur ; pas de retrait d'un joueur en un geste (forfaits un par un).
- La notification d'appel n'atteint que les joueurs dont un compte est rattaché (ni les invités ni les licenciés sans compte).
- L'appel se rafraîchit toutes les 15 s (pas de mise à jour instantanée sans tirer l'écran).
