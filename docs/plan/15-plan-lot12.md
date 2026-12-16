# Lot 12 — Données FFTT : critérium fédéral (décisions et mise en service)

Lot fait le 16/12/2026, à la suite du lot 11 (championnat par équipes : `14-plan-lot11.md`). Flux de l'API utilisés :
`xml_organisme`, `xml_epreuve`, `xml_division`, `xml_result_indiv` (tours d'une division, classement et parties d'un
groupe) et `xml_club_detail` (nom du club à la FFTT).

## 1. Décisions de Gabriel (16/12/2026)

| Sujet | Décision |
| :--- | :--- |
| Page d'un tour | **Groupe complet** : classement de tout le groupe, joueurs du club en évidence, et les parties des joueurs du club. |
| Dans l'app | Les quatre : **section « Critérium fédéral »** dans la fiche FFTT d'un joueur ; **tours dans l'agenda** du club, avec un **rappel la veille** aux joueurs concernés ; notification **« Résultats du critérium »** après chaque tour ; **carte d'accueil** (prochain tour, dernières places). |
| Appels à la FFTT | **Repères en base** : seuls les identifiants des divisions et des groupes du club et les dates des tours sont gardés (ni nom ni résultat). Les 40 divisions environ (comité, ligue, zone, national) ne sont parcourues qu'à la première lecture de la saison, du jour d'un tour aux 3 jours suivants et chaque lundi. |

## 2. Ce que contient le lot

- **`criterium.py`** : organismes du club, épreuve de la saison, divisions et tours ; repères ; classements et parcours
  des joueurs du club ; agenda, rappel et résultats ; tâche du soir.
- **Pages publiques sans compte** « Critérium fédéral » (`/public/criterium`) : prochain tour (dates par niveau),
  joueurs du club et leurs tours (division, niveau, place, points du critérium) ; page d'un tour joué
  (`/public/criterium/{tableau}`) : classement complet du groupe, joueurs du club en évidence (lien vers leur fiche
  FFTT), parties des joueurs du club (forfaits marqués). Liens depuis Bienvenue, « Joueurs du club » et l'onglet
  Équipes (« Compétitions individuelles »).
- **Fiche FFTT d'un joueur** : section « Critérium fédéral » (ses tours de la saison, lien vers chaque tour), lue dans
  les repères et le cache, sans appel de plus.
- **Agenda** : un événement « Critérium fédéral · tour N » par tour à venir, de type `criterium` (badge « Critérium »),
  créé une seule fois à la première date du tour (comité), lieu « Selon convocation », sans réponse demandée ; les
  dates des autres niveaux sont dans les précisions. Tant que le tour est à venir, date et précisions suivent la FFTT ;
  heure et lieu, s'ils sont saisis par le bureau, ne sont jamais touchés ; un événement supprimé ne revient pas.
- **Notifications** (catégorie « Championnat et critérium », lien vers la page publique) :
  - **la veille** du premier jour d'un tour, aux joueurs du club qui ont joué un tour de la saison et à leurs parents :
    « Dim. 27/01 (ligue), sam. 02/02 (comité). Lieu et horaire : ta convocation. » ;
  - **résultats** du tour, à tout le club : « Ana M. 1re (Seniors M D1), Bob R. 4e (… ) », quand tous les groupes du
    club sont saisis, ou 3 jours après le tour au plus tard ; plus rien au-delà de 7 jours.
- **Carte d'accueil** : prochain tour et places des joueurs du club au dernier tour joué (quatre noms, puis « et N
  autres »), lue dans le cache seul.

Rien de nouveau en base, pas de migration : un réglage (`reglages`, clé `criterium`) garde les repères, la table
`rappels` les envois faits ; classements et parties ne vivent que dans le cache de 24 h (CGU). Détail :
`docs/api_endpoints.md`, §15 ; `docs/architecture_bdd.md` (`reglages`, `rappels`, `evenements`).

## 3. Appels à la FFTT

- **Parcours des divisions** (≈ 50 à 66 appels) : organismes, épreuve, divisions des quatre niveaux, puis le
  classement de chaque division (sans groupe : tous les tours joués) pour savoir où jouent les joueurs du club, enfin
  les tours de ces divisions et du calendrier du comité. Une fois par jour au plus, et seulement les jours utiles
  (§1).
- **Pages et tâche du soir** : un appel par groupe du club et par tour joué (classement), un par page de tour ouverte
  (parties), chacun gardé 20 h dans le cache. Hors des jours utiles, la tâche du soir ne fait aucun appel de plus que
  ces lectures.
- **Accueil et fiche d'un joueur** : cache seul, aucun appel.

## 4. Lecture des données de la FFTT : fonctionnement retenu (à confirmer par Gabriel)

1. **Organismes** d'après le numéro d'affiliation du club : 2 premiers chiffres = ligue, 2 suivants = comité ; zone
   d'après la ligue (Bourgogne-Franche-Comté, ligue 02 : zone 05).
2. **Épreuve** : critérium fédéral de type `C` du comité, d'identifiant le plus élevé, limité aux tours datés de la
   saison (juillet à juin) : l'épreuve de la saison passée est écartée au changement de saison.
3. **Joueur du club** : colonne `club` du classement égale au nom du club à la FFTT (sans casse ni ponctuation). Un
   joueur prêté ou muté en cours de saison n'apparaît qu'aux tours joués sous les couleurs du club.
4. **Tableau** « T2 Gr1 » : tour 2, groupe 1 ; tableau sans groupe (division à un seul groupe) accepté.
5. **Place** : rang `999` = non classé (absent), affiché « Non classé » et jamais notifié ;
   **points** « 50E » : 50 points de critérium, la lettre (barème de la division) n'est pas gardée.
6. **Dates d'un tour** : chaque niveau a sa date (comité le samedi, ligue le dimanche, par exemple) ; le rappel part la
   veille de la première, les résultats après la dernière.
7. **Pas de rappel avant le tour 1** : les joueurs du club ne sont connus qu'après leur premier tour joué (inscriptions
   absentes de l'API).
8. **Fiche FFTT** d'un joueur du critérium : par le nom, parmi les licenciés actifs du club ; un homonyme n'a pas de
   lien.

## 5. Mise en service

1. Claude, après accord : `git push` (API 1.15.0, sans migration), contrôle de la version en ligne (`GET /`), puis une
   première lecture de `/public/criterium` (parcours des divisions, 30 à 40 s) ; `eas update` pour Android ; le site
   web se reconstruit seul.
2. Rien à configurer : les identifiants FFTT du lot 10 suffisent. La tâche du soir (18 h 07) crée les tours dans
   l'agenda dès son premier passage.
3. Gabriel : Agenda → vérifier les tours du critérium créés ; y ajouter l'heure ou le lieu si le club les connaît
   (ils ne seront plus touchés).

## 6. Essais

Faits avant le commit (16/12/2026) :

- `python tests\test_api.py` sur SQLite (saison, divisions, groupes et joueurs inventés) : lecture des flux (tableau,
  division, place non classée, points), repères (aucun nom), page publique et page d'un tour (classement complet,
  parties du club, `404`, `422`), lecture dans le cache sans appel, fiche FFTT, accueil, tâche du soir (deux tours dans
  l'agenda, résultats notifiés une fois, rejeu sans effet), lundi (date suivie, heure et lieu gardés, événement
  supprimé non recréé), mercredi sans appel, rappel de la veille une seule fois, changement de saison, accès coupé
  (`503`, accueil sans résultat). Toute la suite passe (7 996 vérifications).
- Lecture vérifiée sur les vraies réponses de la FFTT pour le club (13 joueurs dans 6 divisions, du comité à la zone ;
  réponses gardées hors du dépôt).
- `npx tsc --noEmit`, `npm run lint` et `npx expo export --platform web` : sans erreur.
- PostgreSQL : non rejoué (Docker arrêté) ; aucune table ni requête nouvelle propre à un moteur.

À faire par Gabriel après la mise en service, sur Android et sur la version web :

1. Bienvenue (sans compte) → « Voir le critérium fédéral des joueurs du club » : prochain tour, joueurs du club ; ouvrir un tour joué (classement
   du groupe, parties).
2. Onglet Équipes → « Compétitions individuelles » → « Critérium fédéral ».
3. Fiche FFTT d'un joueur du critérium : section « Critérium fédéral ».
4. Accueil : carte du critérium (prochain tour, dernières places).
5. Agenda : tours du critérium, badge « Critérium ».
6. La veille du prochain tour et après lui : rappel et résultats reçus (Réglages › Notifications › « Championnat et
   critérium »).
