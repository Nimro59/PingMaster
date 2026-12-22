# Lot 14 — Refonte visuelle, analyse des matchs, messages privés (choix et mise en service)

Lot fait les 21 et 22/12/2026, à la suite du lot 13 (toute l'API de la FFTT : `16-plan-lot13.md`). Les deux lots partent
ensemble en production.

## 1. Demandes de Gabriel (21/12/2026) et choix

| Demande | Réponse |
| :--- | :--- |
| « Que l'on voie le goal average apparent pour les équipes », comme l'équipe 4, à égalité de points avec la première | Goal-average affiché partout où une équipe a une place (accueil, Équipes, page d'une équipe, pages publiques), nombre d'équipes à égalité, et la **règle qui départage** écrite sous le classement. |
| « Que la page d'accueil soit refaite pour être la plus pratique et jolie possible » | Accueil réécrit : ce qui attend une réponse d'abord, puis le prochain match sur une table, avec la réponse en un geste ; ensuite l'entraînement, les annonces, les équipes, les points. Un bloc vide n'apparaît pas. |
| « Une refonte visuelle finale de l'application complète » | Une idée unique, **la table et la balle**, appliquée à tous les écrans : `docs/ui_design_system.md`. |
| « Que ce qui était noté dans les fichiers […] soit respecté avec toutes les fonctionnalités demandées » | Audit ci-dessous : tout ce qui manquait est construit. |
| « Mettre à jour la partie réglages pour que ce soit optimisé au mieux » | L'onglet devient **Menu** (vie du club, jeu, gestion) ; **Réglages** est une page courte : notifications, compte et sécurité, messages privés, vibrations, version et mise à jour. Le choix du thème, sans effet, est retiré. |

### Audit des demandes d'origine

D'après le document « PingMaster — Synthèse de la discussion Gemini » et le Word d'origine. « Etat pingmaster » est un fichier
Markdown qui décrit l'avancement de l'application : rien à y reprendre (Gabriel, 22/12/2026).

| Module | Demandé | État après ce lot |
| :--- | :--- | :--- |
| Vestiaires | Publications, débriefs | Annonces par catégorie, épinglées, photos, débrief d'une rencontre |
| Événements | Filtre par type | Agenda filtré, événements passés, réponses |
| Stats | Présences, motifs, évolution | Stats du club et, nouveau, **détail par joueur** mois par mois (encadrement et proches) |
| Équipe | Effectif par classement, automatique | Points FFTT, mis à jour chaque jour |
| Maillot | Créateur, version 3D | Studio : la tenue **tourne** sous le doigt, **créations gardées** sur l'appareil, galerie du club |
| Messagerie | Discuter avec les membres | Canaux et, nouveau, **messages privés** entre adultes |
| Paramètres | Réglages clairs, admin du club | Menu et Réglages séparés ; rôles vérifiés par le serveur |
| Moneyball | Données FFTT, taux de victoire, bête noire, forme, prédiction de match | Complet, nouveau : forme, **bête noire**, favori, bilan par niveau, **« Prévoir un match »** |
| Tournois | Niveaux proches, tables, tableau complet, tout le monde rejoue | Fait au lot 6 ; écrans refaits, appel d'un match mis en avant |
| Scoreboard | Suivre un match, événements WTT | Direct du club ; liens officiels vers les matchs internationaux (scores et vidéos WTT non diffusables) |
| Traceur | Balle, trajectoire, rebonds, arbitrer un point | Vitesse et effet au lot 9 ; nouveau : **échange rebond par rebond et fin probable du point** |
| Championnat | Feuille de rencontre | Nouveau : **feuille .xlsx à remplir**, avec la composition |
| Classement maison (Elo) | Abandonné par Gabriel | Rien, volontairement |
| Multi-club, Play Store | Plus tard | Données prêtes, rien d'exposé ; compte Google (environ 25 $) à la charge de Gabriel |

## 2. Ce que contient le lot

- **Refonte** : couleurs tirées de l'icône, police Barlow Condensed (licence libre, `assets/fonts/OFL.txt`) pour les titres,
  les équipes et les scores ; un match toujours lu sur une table vue de dessus ; la **balle dorée** veut dire « c'est à toi » ;
  des listes au lieu des piles de cartes ; textes réécrits (phrases, accords, boutons qui disent ce qu'ils font).
- **Accueil, Menu, Réglages**, pages **Annonces** et **Agenda** ; liens des notifications inchangés.
- **Équipes** : goal-average, ex æquo, place de l'adversaire sur la carte du prochain match.
- **Fiche d'un joueur** : forme, bête noire, favori, bilan par niveau, présences ; page publique « Prévoir un match ».
- **Messages privés** (migration 14), **feuille de rencontre**, **tenues**, **analyse vidéo**, tournois, page « introuvable ».
- **Corrigé**, en production depuis le lot 11 : une équipe de 4 joueurs qui dispute 18 parties était créée avec 6 joueurs
  par la mise à jour depuis la FFTT. La composition attendait 6 noms, la règle de la 2e journée acceptait 2 joueurs au lieu
  d'un. Les équipes concernées se corrigent seules à la prochaine mise à jour du calendrier.
- **Corrigé**, en ligne depuis le lot 8 : sans compte, « Ouvrir PingMaster » (page d'installation, celle qu'on partage aux
  membres) ne menait nulle part. Il ouvre la page de connexion ; une page ouverte depuis un lien partagé montre « Accueil »
  à la place du retour.

## 3. Règles suivies, à confirmer par Gabriel

### Égalité dans une poule (règlements sportifs de la FFTT 2026-2027, I.202)

1. **Toutes les parties sont jouées** : les équipes à égalité sont départagées par le quotient des parties gagnées et perdues
   dans toute la poule, puis par leurs rencontres directes.
2. **La rencontre s'arrête au score acquis** : par leurs rencontres directes.
3. La page dit laquelle a joué ; si aucune des deux ne retrouve l'ordre de la FFTT, elle n'affiche pas d'explication.
   **L'ordre de la FFTT fait toujours foi.** Le goal-average affiché est la différence (gagnées moins perdues), plus facile à
   lire que le quotient.

### Moneyball

1. **Forme** : 10 dernières parties hors forfaits ; les victoires sont comparées à celles qu'on attendait au vu des points des
   adversaires. « En forme » : une de plus au moins ; « En dessous de ses points » : une de moins ; entre les deux, « Dans ses points » ;
   rien avant 3 parties.
2. **Bête noire** : adversaire qui l'a battu 2 fois au moins cette saison, et plus souvent que l'inverse. **Favori** : le
   contraire. La FFTT ne donne que la saison en cours : la bête noire repart de zéro en septembre.
3. **Chances de gagner** : le barème officiel donne au favori un gain d'autant plus faible que l'écart est grand ; on en tire
   la chance qu'il lui prête (100 points de plus : 62 % ; 200 : 80 %). Corrections : 20 points par victoire de plus
   qu'attendu (forme), 30 points par victoire d'écart entre les deux joueurs, 60 points au plus pour chacune.
4. C'est une **estimation affichée**, jamais enregistrée. Aucun point à gagner ni à perdre n'est annoncé.

### Messages privés (confirmé par Gabriel le 22/12/2026)

1. Entre **adultes** seulement : licence d'adulte à son nom ; à défaut, parent rattaché d'un licencié, ou encadrement. Un
   jeune, ou un compte dont l'âge n'est pas établi, écrit dans les canaux.
2. **Personne d'autre ne lit** la conversation, pas même un admin ; pas de modération. Chacun peut couper les messages privés
   ou bloquer un membre, qui n'en est pas averti.
3. Effacés après un an, et avec l'un des deux comptes ; absents de la sauvegarde. La notification ne montre jamais le texte.

### Feuille de rencontre

Ordre des parties d'après les règlements sportifs, I.203 : équipes de 2, 3, 4 (14 ou 18 parties) ou 6 joueurs. Les numéros de
licence ne sont écrits que si c'est le bureau qui télécharge. Elle aide au bord des tables ; la feuille officielle reste celle
de la FFTT.

### Analyse vidéo

« Point probable » : double rebond, balle dans le filet, balle dehors ou sans retour. Donné avec un doute quand la vidéo ne
permet pas de trancher. C'est un avis, pas un arbitrage.

## 4. Appels à la FFTT

Aucun flux nouveau, aucun appel de plus par la tâche du soir. « Prévoir un match » lit deux fiches de joueurs (4 appels
chacune, une fois par jour au plus) ; les points d'un adversaire saisis à la main ne sont ni gardés ni envoyés. L'accueil et la
feuille de rencontre lisent le cache seul.

## 5. Mise en service (lots 13 et 14)

1. **Fait le 22/12/2026**, après accord de Gabriel : `main` poussée ; Render a déployé l'API 1.17.0 (migration 14) et
   reconstruit le site web ; première intégration continue réussie (SQLite, PostgreSQL, application). Contrôlé en ligne :
   nouvelles routes, pages publiques avec les vraies données, aucun numéro de licence. Puis `eas update` pour Android
   (runtime 1.2.0), relue comme la reçoit un téléphone. Aucune route n'a disparu : une application pas encore mise à jour
   continue de marcher.
2. **Registre et usages internes** (`FFTT_REGISTRE=1`, `FFTT_INTERNE=1`), soumis à la FFTT le 16/12/2026, sans réponse le
   22/12 : Gabriel décide de les mettre en service. Dans l'ordre :
   - mettre en ligne la page de confidentialité corrigée (API 1.17.2, puis `eas update`) ;
   - envoyer à la FFTT le texte de `docs/demande-api-fftt-2026/` (hors du dépôt), qui l'annonce et redemande un accord écrit
     (CGU, art. 4.2) ;
   - télécharger une première **sauvegarde** (Menu › Administration › Club), puis une par mois ;
   - poser les deux variables sur Render (service `pingmaster-api`, Environment). Les retirer arrête ces usages.
3. `FFTT_ADVERSAIRES=1` : un mois après l'avoir annoncé (même texte).

## 6. Essais

Faits le 22/12/2026 :

- `python tests\test_api.py` sur SQLite : 8 300 vérifications (goal-average, ex æquo selon les deux règles, forme, bête noire,
  chances, face-à-face, feuille de rencontre relue par openpyxl, messages privés : mineurs, blocage, suppression de compte,
  sauvegarde ; migration 14 rejouée sans effet).
- `npx tsc --noEmit` et `npm run lint` : ni erreur ni avertissement ; construction web réussie.
- Tous les écrans regardés un par un, au format d'un téléphone, sur des données inventées.
- Analyse vidéo : 27 fins de point sur 27 reconnues sur des échanges **simulés**, puis réglage sur sept vrais matchs : environ
  85 % d'avis justes sur une vidéo nouvelle (`12-plan-lot9.md`, §6). Pas encore essayée sur une vidéo du club.
- PostgreSQL 16 : 8 307 vérifications. Mise à jour essayée sur une base remplie par la version en production (API 1.15.0,
  50 tables, 9 128 lignes) : migration 14 en moins d'une seconde, aucune ligne perdue, 812 lectures sans erreur.
- Téléphone Android : pas encore.

À faire par Gabriel après la mise en service, sur Android et sur la version web :

1. Accueil : répondre à une disponibilité ou à une convocation, ouvrir le prochain match, la page d'une équipe.
2. Équipes : la place de l'équipe 4, son goal-average et la règle écrite sous le classement de sa poule.
3. Fiche FFTT d'un joueur, vue Saison : forme et bête noire ; « Prévoir un match » avec un joueur du club, puis avec des
   points saisis.
4. Discussion : un message privé avec un autre adulte ; vérifier qu'un compte de jeune ne le propose pas.
5. Rencontre à venir, en tant que capitaine : « Télécharger la feuille à remplir », l'ouvrir dans un tableur, changer un nom.
6. Tenues : faire tourner la tenue, garder une création, fermer et rouvrir l'application.
7. Analyse vidéo sur une **vraie vidéo** d'échange (téléphone sur le côté de la table, 120 images par seconde ou plus) :
   dire si la fin du point est juste.
8. Réglages : la version affichée et le bouton de mise à jour.
