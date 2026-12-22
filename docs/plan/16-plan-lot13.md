# Lot 13 — Toute l'API de la FFTT (choix et mise en service)

Lot fait le 21/12/2026, à la suite du lot 12 (critérium fédéral : `15-plan-lot12.md`). Demande de Gabriel : « Maintenant
que j'ai l'accès à l'API, ajoute absolument TOUT ce qui doit être ajouté dans le projet, ce qui est prévu et non et tout ce
qu'il est possible de faire grâce à cette API. »

Le lot exploite donc à fond les **14 flux accordés** (habilitation du 15/12/2026 au 15/12/2028), dans les limites écrites
dans le dossier de demande et les CGU.

## 1. Choix faits dans ce lot

| Sujet | Choix |
| :--- | :--- |
| Ce qui est public | Tout écran de données FFTT s'ouvre **sans compte** (décision de Gabriel du 12/12/2026), limité au club, sans numéro de licence. |
| Points du mois | Notification au joueur et à ses parents quand la FFTT publie une nouvelle situation. **Aucun point n'est gardé** : seule une empreinte est comparée d'un jour à l'autre. |
| Prochain adversaire | Place et résultats dans la poule, lus dans des réponses déjà reçues. La liste des joueurs déjà alignés demande les feuilles des **autres** rencontres de la poule, que le dossier ne prévoit pas : prête mais éteinte (`FFTT_ADVERSAIRES`), à annoncer un mois avant à la FFTT. |
| Invité d'un tournoi | Nom, club et points lus par son numéro de licence : usage écrit dans le dossier (« licence d'un joueur du club ou d'un invité de tournoi interne »). Rien n'est enregistré. |
| Cache | La tâche du soir relit tout ; les pages du lendemain n'attendent pas la FFTT. |
| Sauvegarde | L'offre gratuite de Neon ne remonte que 6 heures en arrière : l'admin télécharge lui-même les données du club, contre son mot de passe. Une fois par mois suffit. |

**Laissé de côté, et pourquoi**

| Idée | Raison |
| :--- | :--- |
| Calculateur de points, points virtuels | « PingMaster ne calcule aucun classement » (dossier) ; retiré des specs par Gabriel. |
| Classement maison (Elo) | Abandonné par Gabriel. |
| Recherche d'un joueur ou d'un club dans toute la base fédérale | « Aucun moteur de recherche dans la base fédérale » (dossier) ; flux non accordés. |
| Impression ou export des données FFTT, fichier d'agenda public | Le dossier impose le logo de la FFTT sur toute impression et interdit toute redistribution. |
| Actualités de la FFTT, liste des clubs du département | Flux non accordés (`xml_new_actu`, `xml_club_dep2`…). |
| Autres compétitions individuelles | Pas de joueur du club repérable sans parcourir toutes les épreuves : trop d'appels. |

## 2. Ce que contient le lot

- **Fiche FFTT d'un joueur**, en trois vues : *Points* (parcours depuis sa première licence, mois, phase, saison, rangs,
  classement proposé), *Saison* (victoires, performances et contre-performances, plus belle victoire, parties en attente,
  adversaires retrouvés, bilan par épreuve et par mois, critérium), *Parties*.
- **Pages publiques** : le club en chiffres ; bilan individuel des joueurs au championnat par équipes ; prochain
  adversaire ; classement général d'une division du critérium ; calendrier et résultats de toutes les équipes.
- **Accueil** : points du mois de ses joueurs. **Stats** : progression du mois, de la phase, de la saison.
- **Championnat** : tableau du brûlage de la phase (capitaines et bureau) ; itinéraire et distance jusqu'à la salle ; « Mon
  agenda ».
- **Bureau et admin** : licence validée à la FFTT reconnue dans les dossiers ; état de l'accès, « Actualiser », sauvegarde
  à télécharger.
- **Notifications** : points du mois ; fin de l'habilitation dans 90, 30 et 7 jours (admins).
- **Intégration continue** : à chaque push, tests du serveur sur SQLite et sur PostgreSQL 17, types et lint de
  l'application.
- **Corrigé** : toucher une notification du critérium ou une alerte de l'administration n'ouvrait rien (adresse refusée
  par la liste de l'application).

Pas de migration : deux réglages de plus (`situation`, `sauvegarde`). Détail : `docs/api_endpoints.md`, §4, §8 et §15 ;
`docs/architecture_bdd.md` (`reglages`).

## 3. Appels à la FFTT

- **Tâche du soir** : licenciés, équipes, poules (calendrier et classement), feuilles des rencontres jouées du club,
  critérium les jours utiles. Toute réponse de plus de 6 h est relue.
- **Fiche d'un joueur** : 4 appels la première fois de la journée, puis plus aucun.
- **Bilans** : un appel par feuille qui manque au cache, 8 secondes au plus par requête ; la page redemande la suite.
- **Poule dont un résultat du club est attendu** : relue après 3 h, pendant 3 jours au plus après la rencontre.
- Volume observé et prévu : bien en dessous du plafond déclaré (« quelques centaines d'appels par jour au maximum ») ; le
  serveur s'arrête de lui-même à 1 500.

## 4. Lecture des données de la FFTT : règles suivies, à confirmer par Gabriel

1. **Mois** : points mensuels moins ceux de la situation précédente (`pointm − apointm`) ; **saison** : points moins ceux du
   début de saison (`initm`). Un point de départ à 0 (licence récente) ne donne pas de progression.
2. **Performance** : victoire sur un adversaire **mieux classé** (centaines de points), au classement du joueur à la phase
   de la partie ; **contre-performance** : défaite contre un moins bien classé. Un forfait ne compte pas.
3. **Partie en attente** : dans SPID, mais pas encore dans la base classement : ses points arrivent avec la prochaine
   situation mensuelle.
4. **Bilan au championnat** : feuilles officielles seulement ; une partie contre un absent ne compte pas ; une performance
   s'y lit avec les points de la feuille.
5. **Classement proposé** (`clpro`) et **rang mondial** (`clglob`, `aclglob`) : affichés tels que la FFTT les donne.
6. **Distance** jusqu'à une salle : à vol d'oiseau, d'après les coordonnées déclarées à la FFTT ; ignorée si elles sortent
   de France métropolitaine (saisie fausse).

## 5. Mise en service

En même temps que le lot 14 : voir `17-plan-lot14.md`, §5.

## 6. Essais

- `python tests\test_api.py` sur SQLite, avec des joueurs, poules et feuilles inventés : toute la suite passait à la fin du
  lot (8 171 vérifications).
- Lectures vérifiées sur les vraies réponses de la FFTT pour le club, gardées hors du dépôt.
- `npx tsc --noEmit`, `npm run lint` et construction web : sans erreur.
- PostgreSQL : pas rejoué sur ce poste (Docker arrêté) ; l'intégration continue s'en charge au premier push.
