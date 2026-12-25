# Journal des modifications

Format : une entrée par lot du plan `docs/plan/02-specs-jso-tt.md`. Versions : API (`api.py`) et application (`app.json`).

## [1.21.0] — Lot 17 : la vie du club, plus simple — 2026-12-25

**Une migration automatique (19, ajouts seulement) ; pas de nouvel APK.** Même ordre : push (API et site), puis mise à jour de
l'application. Une application pas encore mise à jour continue de marcher. Choix, règles à confirmer et essais :
`docs/plan/20-plan-lot17.md`.

### Au club
- **Je viens** : avant une séance, depuis l'accueil ou la séance, pour soi et ses enfants. Le groupe voit qui sera là ; l'entraîneur et le
  porteur de clé, combien.
- **Qui fait quoi** : pour un jour de rencontres à domicile ou un événement, une liste de tâches où chacun s'inscrit en un geste, avec un
  mot. Liste habituelle déjà prête, que le bureau change. Rappels la veille, et aux capitaines quand il manque du monde.
- **Saison prochaine** : quand le bureau le demande, chacun dit s'il reprend, en loisir ou en compétition, en équipe ou pour dépanner. Le
  bureau voit ses effectifs, relance en un geste, et note les réponses données de vive voix. Ni paiement, ni montant.

### Pour les joueurs
- **Exercices** : 28 classiques dessinés sur la table vue de dessus, coup par coup, pour un droitier ou un gaucher ; « Voir l'échange »
  fait partir la balle. À deux, en séance ou tout seul.
- **Programme d'une séance** : l'entraîneur choisit les exercices, leur ordre et leur durée, ou reprend le programme précédent ; le groupe le
  voit avant de venir.
- **Mon carnet** : notes sur son jeu et sur ses adversaires, retrouvées sur ses parties, la feuille de match, « Prévoir un match » et avant
  une rencontre contre leur club. Rien ne quitte l'appareil ; copie dans un fichier pour changer de téléphone.

### Pour le bureau
- **Bilan de saison**, pour l'assemblée : séances et présences, tournois, rendez-vous, coups de main, covoiturages, visiteurs, licenciés et
  championnat. Des totaux, aucun nom ; un texte à copier, sans les données de la FFTT.
- **Viens essayer** : page ouverte sans compte, éteinte au départ, avec les créneaux, la salle et un formulaire. L'entraîneur et le bureau
  sont prévenus ; prénom et contact sont effacés après 30 jours.
- Suivi administratif : une fiche rappelle qui avait dit qu'il arrêtait ; il n'est plus relancé.

### API
- Nouvelles routes : `PUT /seances/{id}/venue` et `/programme`, `/entraide…`, `/reprise` et `/admin/reprise…`, `/public/essai`, `/essais…`,
  `PUT /admin/essai`, `GET /admin/bilan`. Champs ajoutés : `viennent` et `programme` d'une séance, `entraide` d'un événement,
  `entraide`, `a_faire.reprise` et `a_faire.essais` de `GET /accueil`.
- Tâches du soir : `rappels_entraide`, `perimes_effaces`.

## [1.20.2] — Serveur éveillé aux heures du club, rappels à l'heure — 2026-12-25

À la demande de Gabriel (mardi 17 h-21 h, jeudi 17 h-20 h). Aucune migration, rien à mettre à jour sur les téléphones, aucun frais.

- Les jours d'entraînement, l'API réveillée une fois le reste jusqu'à la fin des séances : plus d'attente d'une minute à l'ouverture.
- Le workflow « Réveil et tâches du jour » la réveille huit fois par jour. Lancé à la main (Actions → Run workflow), il la garde
  éveillée le temps voulu : tournoi, assemblée, soirée de championnat.

### Corrigé
- GitHub lançait la tâche du soir avec 3 à 20 heures de retard : des rappels de la veille perdus, d'autres envoyés la nuit. L'API la
  lance maintenant elle-même à 18 h 07 quand elle est éveillée, sinon au réveil suivant, toujours entre 8 h et 22 h. Un rappel de la
  veille qui a du retard part le matin même (« Aujourd'hui : … »), sauf si le rendez-vous a commencé.

### API
- Nouvelle route : `POST /taches/tour` (en-tête `X-Tasks-Token`, `minutes` facultatif). `POST /taches/quotidiennes` ne change pas.

## [1.20.1] — Doubles conseillés : la main et le style, simple repère — 2026-12-24

À la demande de Gabriel. Aucune migration, pas de nouvel APK ; le calcul ne change pas.

- L'application ne dit plus ce que la main et le style pèsent dans le calcul : ni avance, ni retard, ni valeur. Une paire montre seulement
  ce qui va bien ensemble (« Bien assortis : mains gauche et droite »).
- API : `accords` n'envoie plus ce qui va moins bien.

## [1.20.0] — Lot 16 (suite) : main et style de jeu dans les doubles — 2026-12-24

**Une migration automatique (18, deux colonnes) ; pas de nouvel APK.** Même ordre : push, puis mise à jour de l'application, que GitHub
sait maintenant publier sans ordinateur (README, « Mettre en ligne »). Choix et règles à confirmer : `docs/plan/19-plan-lot16.md`, §2.

- **Main et style de jeu** : chaque joueur les donne dans Mon compte, un parent pour son enfant ; un capitaine ou le bureau les complète
  depuis « Doubles conseillés ». L'accueil le rappelle aux joueurs de compétition qui n'ont pas dit leur main.
- **Doubles conseillés** : un gaucher avec un droitier, attaque et bloc, deux jeux de défense passent devant à niveau égal ; attaque et
  défense, derrière. Chaque paire dit ce qui va bien, ou moins bien, ensemble ; ses résultats corrigent ce point de départ.
- Vus du joueur, de ses parents rattachés, des capitaines et du bureau, jamais des pages publiques ; effacés avec la fiche anonymisée.
- « Quoi de neuf » montre aussi la nouveauté d'avant à qui ne l'a pas lue.

### Corrigé
- Version web : les lecteurs d'écran annoncent ce qui est coché, choisi ou déplié (iPhone, ordinateur).
- La raison d'un double conseillé ne dit plus que les chances sont les mêmes « partout » quand un seul autre choix se vaut.
- Équipes proposées : le bouton « Composer » n'est plus coupé sur un petit écran.

### API
- Nouvelle route : `PUT /joueurs/{id}/jeu`. `main` et `style` dans `Lien` et `JoueurDouble`, `accords` de chaque paire conseillée,
  raison `jeu` ; `GET /accueil` : `a_faire.jeu`.

## [1.19.0] — Lot 16 : doubles, notifications par rôle, messagerie complète — 2026-12-24

**Deux migrations automatiques (16 et 17, ajouts seulement) ; pas de nouvel APK.** Ordre : push (API et site), puis `eas update`. Une
application pas encore mise à jour continue de marcher. Demandes, choix, règles à confirmer et essais : `docs/plan/19-plan-lot16.md`.

### Doubles du championnat
- **Bilan des doubles** (onglet Équipes, page ouverte sans compte) : par paire, par joueur et par équipe, comparé à ce qu'annonçaient
  les points ; rencontres jouées à un double près.
- **Doubles conseillés** (capitaines et bureau) : pour la prochaine rencontre de chaque équipe, ou pour les joueurs de son choix, les
  façons de former les paires, les chances de chacune, ce qu'elle a déjà fait ensemble et pourquoi elle passe devant. Repris dans la
  composition, la page du match et les équipes proposées.

### Notifications
- **Selon le rôle** : joueur ou parent, membre, capitaine, entraîneur, bureau, administrateur. Chacun se coupe d'un geste ; sujet par
  sujet et canal par canal pour qui veut aller plus loin.
- Trois nouveaux sujets : **organisation des équipes** (refus, équipes à compléter l'avant-veille, calendrier de la FFTT publié ou
  modifié), **licences et rattachements**, **matériel signalé**. Un membre est prévenu quand son rattachement est validé.
- Le bureau n'est plus notifié des canaux de toutes les équipes, seulement de ceux qui le concernent.
- Une notification par conversation tant qu'elle n'est pas lue, aucune à qui l'a sous les yeux ; sur Android, en haut de l'écran.
  Elle disparaît quand on lit la conversation.

### Messagerie
- **Envoyé, reçu, lu** : « Lu par 3 sur 8 », et les noms au toucher. Confirmations de lecture à couper dans Réglages.
- **Répondre** à un message précis (le glisser vers la droite), **réagir** avec un emoji, **modifier** dans le quart d'heure, copier,
  **transférer**.
- **Photos** dans les conversations, avec un mot ; toutes les photos d'une conversation dans ses infos.
- **Groupes** entre adultes du club : visibles de leurs seuls membres, gérés par qui les crée.
- **Recherche** dans toutes ses conversations, ou dans une seule.
- Lecture plus claire : jours, « Nouveaux messages », suites d'une même personne, liens et numéros à toucher, retour en bas.
- « Émilie écrit… » ; brouillon gardé ; un message écrit sans réseau attend et part tout seul, une seule fois.

### Corrigé
- Un onglet caché, ou un téléphone dans la poche, ne marque plus les messages comme lus.
- « Renommer » : le champ reçoit le clavier à l'ouverture du panneau.
- Les lecteurs d'écran n'annoncent plus « désactivé » un interrupteur qui ne l'est pas.
- Version web : une notification qui en remplace une autre sonne aussi.

### API
- Nouvelles routes : `GET /championnat/doubles` et `/conseil`, `GET /public/equipes/doubles` ; `GET /moi/notifications/roles`,
  `PUT /moi/notifications/roles/{code}` ; `PATCH /messages/{id}`, `POST …/transfert`, `GET …/lectures`, `GET …/reactions`,
  `PUT`/`DELETE …/reaction`, `GET /messages/recherche` ; `POST /canaux/{id}/ecrit`, `GET /canaux/{id}/photos` ; `/salons…`.
- `GET /canaux/{id}/messages?si=` : quelques octets, sans lire la base, tant que rien n'a changé. `POST /photos` avec `cible=canal`.
  `PATCH /moi` : `lecture`. `POST /moi/appareils` : `bandeau`.

## [1.18.1] — Équipes proposées d'après les habitués — 2026-12-23

Premiers réglages du lot 15 avec les vraies données du club. Aucune migration. Application et site à jour le 23/12/2026, nouvel APK sur
Google Drive (même lien ; empreinte dans `constants/config.ts`).

- **Équipes proposées** : tant qu'un joueur n'a pas répondu, la proposition part de ceux qui jouent le plus souvent (phase en cours et
  précédente), et plus seulement des points. Les remplaçants sont dans le même ordre. Qui se dit disponible passe devant.
- **Discussion** : entre deux phases, « Les matchs » dit quand les discussions s'ouvriront, au lieu de disparaître.
- **Équipes** : « Mes disponibilités » n'annonce plus « À jour pour toute la phase » quand la phase est finie.
- « Brûlée en équipe 4 » pour une joueuse : `sexe` ajouté aux réponses du brûlage, des disponibilités, des effectifs (encadrement), des
  candidats et des équipes proposées.

## [1.18.0] — Lot 15 : disponibilités, équipes proposées, brûlage, discussions des matchs, installation — 2026-12-23

**Une migration automatique (15) ; un nouvel APK, sans module natif de plus**, à mettre sur Drive avant d'inviter le club :
l'APK partagé jusqu'ici ne permet pas de créer un compte à son premier lancement. Ordre : push (API et site), `eas update`,
puis l'APK. Demandes, choix, causes, règles et essais : `docs/plan/18-plan-lot15.md`.

### Corrigé
- **Premier lancement** : l'APK partagé contenait la version du 8 novembre, où toute requête échouait ; la dernière version
  n'arrivait qu'au lancement suivant. L'application l'attend maintenant quelques secondes avant d'afficher quoi que ce soit
  (25 s au plus, rien hors connexion), et propose de redémarrer quand une nouvelle version est prête.
- **Page d'accueil sans compte** refaite : « Créer mon compte », « J'ai déjà un compte », chacun sur sa page. Mot de passe demandé
  deux fois, erreur écrite sous le champ concerné. Les nouveautés ne recouvrent plus les premiers pas d'un nouveau membre, qui
  trouve son nom en tête de la liste des licenciés.
- **Brûlage** : un joueur ne compte que pour une équipe par journée (règlements sportifs, II.112.1). Quand une équipe était
  exempte ou gagnait par forfait sans feuille, ses joueurs de la journée précédente étaient recomptés même s'ils avaient joué
  ailleurs. Un joueur inscrit sans avoir joué (adversaire forfait) est montré comme tel. Tant qu'une feuille officielle manque,
  le tableau le dit et se complète seul.
- **Suivi administratif** : sur Android, la recherche ne laissait parfois que le fond bleu de la ligne. Même correction dans
  toutes les longues listes. Page refaite : recherche sur tous les dossiers, cases à cocher, « Reste 3 ».
- Résultat officiel d'une rencontre gagnée par forfait : issue et joueurs lus sur la feuille.

### Disponibilités
- Quatrième réponse, **« En réserve »** : le joueur vient s'il manque quelqu'un. Moments de la journée où il n'est pas libre,
  voiture, mot aux capitaines ; même réponse pour toute la phase d'un coup.
- **« Qui est disponible ? »** (capitaines et bureau) : réponses de tout le club, journée par journée, équipes où chacun peut
  encore jouer, réponse notée à la place d'un joueur, relance par notification une fois par jour.
- Rappels à J-7 et J-3 : aussi aux joueurs qu'aucun effectif ne compte mais qui ont joué dans la phase.

### Équipes proposées (capitaines et bureau)
- Une composition pour **chaque rencontre à venir**, toutes équipes ensemble : disponibilités, brûlage d'une journée sur l'autre,
  équipe habituelle, niveau, temps de jeu, règles de l'app. Deux façons : équipes habituelles, ou les plus forts d'abord.
- Par journée (joueurs, remplaçants à appeler, places vides) ou par joueur (son équipe à chaque journée). « Garder en brouillon »
  enregistre sans prévenir personne ; le capitaine publie. Sans calendrier : équipes de départ de la phase suivante.
- Composition d'une rencontre : équipes encore ouvertes à chaque joueur, match qui le brûlerait, joueurs qui ne peuvent pas jouer
  à part ; « Proposer une composition » suit le même calcul.

### Discussions
- Une discussion par **match** et une par **journée**, pour les joueurs concernés, leurs parents, les capitaines et le bureau ; la
  prochaine journée est toujours dans la liste. Messages effacés au bout d'un an.

### Entre deux phases
- Dès que la FFTT publie le calendrier de la phase 2, accueil, équipes, disponibilités et brûlage s'ouvrent sur elle ; l'accueil
  garde les places de la phase finie jusqu'en janvier.
- Sans effectif choisi par le bureau, l'équipe d'un joueur est celle où il joue d'habitude, d'après les feuilles officielles.

### Installation
- Page `/installer` refaite : étapes dessinées, la balle sur le bouton à toucher, « Ça ne marche pas ? » (Samsung, WhatsApp,
  place insuffisante…), installation sans fichier depuis Chrome. L'APK se télécharge directement, sans la page de Google Drive.
- Affiche refaite, **guide d'installation** et **guide du bureau** de quatre pages, produits par `docs/diffusion/affiche.js` à partir
  des mêmes étapes que la page. Aperçu du lien dans WhatsApp.

### API
- Nouvelles routes : `GET /championnat/dispos`, `POST /championnat/dispos/relance`, `GET /championnat/prevision`,
  `POST /championnat/prevision/brouillons`, `PUT /dispos/phase`, `GET /rencontres/{id}/discussions`. `GET /canaux?matchs=true` pour
  les discussions des matchs. Tâche quotidienne : `prives_effaces` devient `messages_effaces`.

## [1.17.3] — Montée de version du serveur, analyse vidéo réglée sur de vrais matchs — 2026-12-22

**Pas de nouvel APK, pas de migration.**

### Serveur
- FastAPI 0.124.4 → 0.168.1 et Starlette 0.50.0 → 1.10.0, montée annoncée dans le dossier envoyé à la FFTT ; uvicorn,
  Pydantic et leurs dépendances suivent. Starlette 0.50 avait cinq failles publiées : deux étaient déjà neutralisées dans le
  code, les trois autres touchaient des fonctions que l'API n'utilise pas.
- Nouvelle dépendance, exigée par FastAPI : `opentelemetry-api`. Elle n'envoie rien tant qu'aucun export n'est réglé.
- Une adresse qui se termine par un saut de ligne (`/photos%0A`) est refusée (`404`). Elle atteignait la route sans passer par
  les limites propres à son chemin (débit, envoi de fichiers) ; la session et les droits, eux, restaient vérifiés.
- Plafond des messages : le même, quelle que soit l'écriture du numéro dans l'adresse (« 1 », « +1 », « 1.0 »).

### Analyse vidéo (page web, rien à mettre à jour sur Android)
- Réglée sur sept vrais matchs filmés à 120 images par seconde. Sur des matchs jamais regardés, l'avis sur la fin du point est
  juste dans environ 85 % des cas et faux dans 10 % ; avant, un sur trois était juste. Mesures : `docs/plan/12-plan-lot9.md`, §6.
- Coups mieux comptés : mains, balle qui bute sur le filet et balle renvoyée entre deux points ne faussent plus l'échange.
- Pas d'avis sous 50 images par seconde : un sur trois était faux.
- Le choix « Depuis un bout » disparaît, ses vitesses étaient fausses. La page reconnaît cette vue et demande de filmer de côté.
- Calcul trois fois plus rapide.

## [1.17.2] — Usages internes de la FFTT, conformes au dossier — 2026-12-22

**Pas de nouvel APK, pas de migration.**

### Serveur
- `GET /officiels` est réservé au bureau, comme l'annonce le dossier envoyé à la FFTT. Avec `FFTT_INTERNE=1`, tout membre
  connecté aurait pu lire les grades d'arbitrage de la FFTT. Aucun écran ne change : seuls ceux du bureau s'en servaient.

### Application
- Page « Confidentialité » : la liste des licenciés peut être tenue d'après la FFTT ; à quoi servent la nationalité, la mutation
  et les grades d'arbitrage ; qui voit la liste des arbitres.

## [1.17.1] — Noms des joueurs dans l'ordre de l'application — 2026-12-22

**Pas de nouvel APK, pas de migration.** Les noms viennent du serveur : les téléphones les affichent dès le déploiement.

### Serveur
- Pages publiques de la FFTT : les noms qu'elle envoie d'un bloc (« DUPONT Jean ») s'affichent « Jean DUPONT », comme dans
  le reste de l'application : bilan individuel, feuilles de match (doubles compris), adversaires d'une fiche, « Prévoir un
  match », prochain adversaire, critérium. Un nom impossible à découper reste tel quel.
- Classement général du critérium : `nom` et `prenom` séparés.

### Application
- Classement d'un groupe du critérium : « Prénom NOM » (site web au push ; Android à la prochaine `eas update`).

### Documentation
- `README.md`, `docs/README.md` et `docs/plan/02-specs-jso-tt.md` remis à jour (lots 10 à 14, lot de fin).

## [1.17.0] — Lot 14 : refonte visuelle, analyse des matchs, messages privés — 2026-12-22

**Pas de nouvel APK, une migration automatique (14)** : `eas update` pour Android, le site web se reconstruit au push.
L'API passe en 1.17.0, sans nouvelle dépendance ni variable. Audit des demandes, choix, règles, mise en service et
essais : `docs/plan/17-plan-lot14.md` ; nouvelle charte : `docs/ui_design_system.md`.

### Serveur
- Goal-average des équipes (`ga`), nombre d'équipes à égalité (`egalite`) et règle qui les départage (`regle` : toutes les
  parties, ou rencontres directes ; règlements sportifs I.202) dans `/championnat`, `/accueil`, `/equipes/{id}`,
  `/rencontres/{id}` et `/public/equipes` ; `egalites` détaille celles d'une poule. L'ordre de la FFTT fait toujours foi.
- Analyse d'un joueur (`analyse`, fiche FFTT) : forme du moment, bête noire, adversaire favori, bilan selon le niveau de
  l'adversaire. `GET /public/duel` : face-à-face de deux joueurs du club, ou d'un joueur et d'un adversaire dont on donne
  les points, avec les chances de gagner (barème officiel, forme, parties entre eux) ; rien n'est enregistré.
  `GET /face-a-face` (membres) : leurs parties dans les tournois du club.
- `GET /accueil` : `equipes` (place, goal-average, prochaine rencontre de chaque équipe) ; `/championnat` : place du
  prochain adversaire ; `GET /rencontres/{id}` : place des deux équipes.
- `GET /rencontres/{id}/feuille` (`feuille.py`) : feuille de rencontre .xlsx à remplir, avec la composition et l'ordre
  des parties de la formule de l'équipe ; numéros de licence pour le bureau seulement.
- Messages privés entre adultes (migration 14 ; `/prives…`) : contacts, blocage, réglage du compte, effacement après un
  an ; aucun accès du bureau ni de l'admin, absents de la sauvegarde.
- `GET /joueurs/{id}` : `presences` (détail de la saison, mois par mois), pour l'encadrement et les proches seulement.
- Titres des notifications et des annonces automatiques réécrits sans point médian (« Convocation : Ouroux 1 »).
- **Corrigé** : une équipe de 4 joueurs qui dispute 18 parties était créée avec 6 joueurs par la mise à jour depuis la
  FFTT (composition, règle de la 2e journée, proposition) ; les équipes déjà créées sont corrigées à la prochaine mise à
  jour du calendrier.

### Application
- Refonte visuelle complète : couleurs de l'icône, police Barlow Condensed (déjà permise par l'APK 1.2.0), un match
  toujours lu sur une table vue de dessus, la balle dorée pour ce qui attend une réponse, des listes au lieu des piles de
  cartes, textes réécrits.
- Accueil refait : à toi de jouer, prochaine rencontre et réponse en un geste, entraînement et salle, annonces, équipes
  du club avec leur goal-average, points du mois.
- Onglet « Menu » (vie du club, jeu, gestion) à la place de « Réglages », qui devient une page courte : notifications,
  compte et sécurité, messages privés, vibrations, version et mise à jour. Annonces et Agenda ont leur page.
- Fiche joueur : forme, bête noire, favori, bilan par niveau, présences. Page « Prévoir un match » (sans compte).
- Discussion : messages privés. Équipes : goal-average et règle des ex æquo. Rencontre : feuille à télécharger.
- Tournois : inscrits, poules, tableau et score sur la table, « À toi de jouer » quand un match est appelé.
- Tenues : la tenue tourne sous le doigt, « Mes créations » gardées sur l'appareil. Analyse vidéo : échanges rebond par
  rebond, fin probable du point (un avis, pas un arbitrage ; essayé sur des échanges simulés seulement).
- Page « Page introuvable », contour visible au clavier, mouvements coupés si l'appareil le demande.
- Page ouverte depuis un lien partagé : un bouton « Accueil » à la place du retour.
- Page d'installation : empreinte SHA-256 de l'APK à côté de son lien (annoncée dans le dossier de demande à la FFTT). Elle
  change avec l'APK : `APK_URL` et `APK_SHA256` dans `constants/config.ts`.
- **Corrigé** : sans compte, « Ouvrir PingMaster » (page d'installation) ne menait nulle part ; le bouton ouvre maintenant
  la page de connexion.

## [1.16.0] — Lot 13 : toute l'API de la FFTT — 2026-12-21

**Pas de nouvel APK, pas de migration** : `eas update` pour Android, le site web se reconstruit au push. L'API passe en
1.16.0 ; variables facultatives `FFTT_ADVERSAIRES` et `FFTT_FIN`. Choix, appels à la FFTT, règles de lecture, mise en
service et essais : `docs/plan/16-plan-lot13.md`.

### Serveur
- Fiche FFTT : parcours complet (toutes les phases), écarts du mois et de la saison, classement proposé, places gagnées
  au rang mondial, performances et contre-performances, plus belle victoire, parties en attente, adversaires retrouvés,
  bilan par épreuve et par mois.
- Pages publiques sans compte : `GET /public/club` (le club en chiffres), `/public/equipes/bilan` (bilan individuel
  d'après les feuilles officielles), `/public/equipes/{cle}/adversaire/{journee}` (place et résultats du prochain
  adversaire ; ses joueurs avec `FFTT_ADVERSAIRES=1`), `/public/criterium/divisions/{id}` (classement général, quand la
  FFTT le publie) ; `/public/equipes` : toutes les rencontres de chaque équipe.
- `suivi_fftt.py` : notification « Points FFTT du mois » au joueur et à ses parents quand ses points changent (seule une
  empreinte est gardée) ; rappel aux admins 90, 30 et 7 jours avant la fin de l'habilitation ; `POST
  /admin/fftt/actualiser` (une fois par heure).
- `GET /championnat/brulage` (capitaines, bureau) : tableau du brûlage de la phase. `GET /rencontres/{id}` : coordonnées
  et distance de la salle adverse. `GET /accueil` : `points` ; `/classement` et `/joueurs/{id}` : `mois`, `saison`.
- `POST /tournois/invite` (organisateur) : nom, club et points d'un invité d'après son numéro de licence.
- Dossiers : licence validée à la FFTT reconnue (`licence_fftt`).
- `sauvegarde.py` : `POST /admin/sauvegarde` (données du club en un fichier, contre le mot de passe de l'admin) et remise
  en place dans une base neuve (`python sauvegarde.py <fichier>`).
- Cache : réponses relues par la tâche du soir (plus de 6 h) et servies 23 h, lectures groupées, poule relue après 3 h
  tant qu'un résultat du club est attendu.
- Intégration continue (`.github/workflows/verifications.yml`) : tests du serveur sur SQLite et PostgreSQL 17, types et
  lint de l'application, à chaque push.

### Application
- Fiche FFTT en trois vues (Points, Saison, Parties). Pages « Le club en chiffres », « Bilans », « Prochain
  adversaire », « Classement général » d'une division. Accueil : points du mois. Stats : mois, phase, saison.
- Équipes : calendrier et résultats de toutes les équipes, tableau du brûlage. Rencontre : itinéraire, distance, « Mon
  agenda ». Tournoi : invité retrouvé par son numéro de licence.
- Administration › Club : état de l'accès à la FFTT, « Actualiser », sauvegarde à télécharger.
- **Corrigé** : toucher une notification du critérium ou une alerte de l'administration n'ouvrait rien.

## [1.15.0] — Lot 12 : critérium fédéral de la FFTT — 2026-12-16

**Pas de nouvel APK, pas de migration** : `eas update` pour Android, le site web se reconstruit au push. L'API passe en
1.15.0, sans nouvelle dépendance ni variable. Décisions, appels à la FFTT, règles de lecture, mise en service et essais :
`docs/plan/15-plan-lot12.md`.

### Serveur
- `criterium.py` : organismes du club (`xml_organisme`), critérium de la saison (`xml_epreuve`), divisions des quatre
  niveaux (`xml_division`), tours, classement et parties d'un groupe (`xml_result_indiv`), nom du club à la FFTT
  (`xml_club_detail`).
- Repères en base (réglage `criterium` : épreuve, calendrier, divisions et groupes du club ; ni nom ni résultat),
  parcourus à la première lecture de la saison, du jour d'un tour aux 3 jours suivants et chaque lundi.
- Pages publiques sans compte : `GET /public/criterium` (joueurs du club tour par tour, prochain tour) et
  `/public/criterium/{tableau}` (classement complet du groupe, parties des joueurs du club).
- `/public/joueurs/{id}` : `criterium` (tours du joueur, sans appel de plus) ; `/accueil` : `criterium` (prochain
  tour, places au dernier tour, cache seul).
- Tâche quotidienne (`fftt_criterium`) : tours dans l'agenda (type `criterium`, date suivie tant qu'il est à venir),
  rappel la veille aux joueurs du club et à leurs parents, résultats du tour à tout le club ; une seule fois chacun.
- Catégorie de notification `championnat` renommée « Championnat et critérium ».

### Application
- Pages publiques « Critérium fédéral » (`/public/criterium`) et page d'un tour (`/public/criterium/{tableau}`) ;
  liens depuis Bienvenue, « Joueurs du club » et l'onglet Équipes (« Compétitions individuelles »).
- Fiche FFTT d'un joueur : section « Critérium fédéral ». Accueil : carte du critérium. Agenda : badge « Critérium ».
- Confidentialité et « Quoi de neuf » mis à jour.

## [1.14.0] — Lot 11 : championnat par équipes de la FFTT — 2026-12-16

**Pas de nouvel APK, pas de migration** : `eas update` pour Android, le site web se reconstruit au push. L'API passe en
1.14.0, sans nouvelle dépendance ni variable obligatoire (`FFTT_INTERNE=1` seulement après l'accord écrit de la FFTT).
Décisions, règles de lecture confirmées par Gabriel, mise en service et essais : `docs/plan/14-plan-lot11.md`.

### Serveur
- `equipes_fftt.py` : équipes du club (`xml_equipe`), calendrier et classement d'une poule (`xml_result_equ`), feuille
  d'une rencontre (`xml_chp_renc` : joueurs et points, parties, manches), salle de l'adversaire (`xml_club_detail`, sans
  le correspondant).
- `POST /championnat/fftt?simulation=` (bureau) et tâche quotidienne (`fftt_championnat`) : équipes du championnat
  (masculin, féminin) et calendrier de la saison d'après la FFTT ; équipe absente créée (capitaine et effectif de la
  phase précédente), division et poule suivies, rencontres créées ou alignées tant qu'elles ne sont pas jouées ;
  convoqués prévenus d'un changement de date ou d'heure. Le soir, cache rempli : classements, calendriers, feuilles.
- Résultat officiel de la FFTT prioritaire sur celui du capitaine (`officiel: true`) dans `/championnat`,
  `/equipes/{id}`, `/rencontres/{id}` et les contrôles, sans être recopié en base ; joueurs des feuilles officielles à
  la place des compositions pour le brûlage et les autres règles. Lectures dans le cache seul (`smartping.en_cache`).
- `/equipes/{id}` : `fftt` (rang, points et classement de la poule) ; `/championnat` : `fftt` par équipe ;
  `/rencontres/{id}` : `fftt` (rencontre et feuille de la FFTT) et `salle` de l'adversaire.
- `GET /rencontres/{id}/suggestion` (capitaine, bureau) : composition proposée et ses avertissements, rien d'enregistré.
- Pages publiques sans compte : `GET /public/equipes`, `/public/equipes/{cle}` (classement, rencontres) et
  `/public/equipes/{cle}/rencontres/{renc}` (feuille des rencontres jouées du club).
- Usages internes (`FFTT_INTERNE=1`, éteints) : étranger et muté lus à la FFTT (`PATCH /championnat/joueurs/{id}` en
  `409` pour ces deux statuts, `fftt` dans `GET /championnat/joueurs`), grades d'arbitrage dans `GET /officiels`
  (`id: null`, `fftt: true`), JA de la FFTT désignable ; `interne` dans `GET /admin/fftt`.
- `smartping.py` : champs gardés par type d'enregistrement (réponses à plusieurs types), plus d'appel pendant 60 s
  après une panne.

### Application
- Pages publiques « Équipes du club » (`/public/equipes`), poule d'une équipe (`/public/equipe/{cle}` : classement,
  rencontres par journée) et feuille de match (`/public/rencontre/{renc}` : joueurs, parties, manches) ; liens depuis
  Bienvenue, « Joueurs du club », la page d'une équipe et celle d'une rencontre.
- Équipe : rang de la FFTT, classement de la poule, « Rencontres et feuilles de match ». Rencontre : badge « Résultat
  officiel FFTT », « Feuille de match (FFTT) », salle de l'adversaire avec itinéraire.
- Composition : « Proposer une composition ».
- Réglages › Championnat › Équipes : « Mettre à jour depuis la FFTT » (aperçu, puis application). Statuts : étranger
  et muté verrouillés quand ils viennent de la FFTT ; Officiels : grades de la FFTT marqués, non retirables.
- Admin › Club, Confidentialité et « Quoi de neuf » mis à jour.

## [1.13.0] — Lot 10 : données de la FFTT (socle Smartping et joueurs) — 2026-12-16

**Pas de nouvel APK** : `eas update` pour Android, le site web se reconstruit au push. L'API passe en 1.13.0
(1.12.0 : audit de sécurité), sans nouvelle dépendance. À configurer **avant le push** : variables Render
`FFTT_ID`, `FFTT_MDP`, `FFTT_SERIE` (sans elles, points « momentanément indisponibles ») et numéro d'affiliation
du club (Admin › Club). Décisions, mise en service et essais : `docs/plan/13-plan-lot10.md`.

### Serveur
- `smartping.py` : appels signés à l'API Smartping 2.0 (HMAC-SHA1), un à la fois, espacés, plafonnés par jour,
  une relance après une panne ; réponses réduites aux champs utilisés ; cache `fftt_cache` renouvelé après 20 h et
  jamais servi au-delà de 24 h ; refus de la FFTT au journal de sécurité, sans identifiants.
- Migration 13 « fftt » : tables `fftt_cache` et `reglages` ; `joueurs.points` mis à `NULL` et
  `points_historique` vidée : les points viennent de la seule FFTT (CGU, art. 4.1).
- `GET /classement`, `/joueurs`, `/joueurs/{id}`, championnat (contrôles, compositions) et seeding des tournois :
  points, classement (points officiels) et progression de la phase de la FFTT, d'après la licence ; `fftt_id` ouvre
  la fiche FFTT ; `maj` = réception des données. La fiche du club perd `phases`, `historique` et `depuis`.
- Pages publiques sans compte : `GET /public/joueurs` (licences validées de la saison, par points) et
  `GET /public/joueurs/{id}` (identifiant FFTT, jamais la licence : points mensuels, officiels, de début de saison,
  rangs, points par phase, parties de la saison et bilan).
- `GET`/`PUT /admin/fftt` : état de l'accès et interrupteur de l'admin (coupé : plus d'appel, cache vidé).
- Import de licenciés : colonnes de points et de classement ignorées (avertissement), plus d'historique ; barème des
  points retiré de `fftt.py`. Registre tenu par la FFTT prêt mais éteint (`FFTT_REGISTRE=1` après l'accord écrit :
  synchronisation quotidienne, import de fichier en `409`).
- Tâche quotidienne : `fftt_purges` (réponses de plus de 24 h) et, avec le registre, `fftt_registre`.

### Application
- Pages publiques « Joueurs du club » (`/public/joueurs`, recherche, rang, points, progression) et fiche FFTT
  (`/public/joueur/{id}` : points, rangs, points par phase, parties) ; lien depuis Bienvenue et la fiche joueur.
- Stats et fiche joueur : « Source : FFTT · données du … » ; tuiles Points, Classement (officiels), Progression.
- Admin › Club : bloc « Données de la FFTT » (interrupteur, état, appels du jour, dernière erreur).
- Licenciés : import sans points ; « Dernière mise à jour par la FFTT » quand le registre est tenu par l'API.
- Confidentialité (partie « Données de la FFTT ») et « Quoi de neuf » mis à jour.

## Lot 9 : analyse vidéo de la balle — 2026-12-12

**API inchangée (1.11.0), pas de nouvel APK** : le site web se reconstruit au push, `eas update` pour Android.
Décisions, conseils de tournage, essais et limites : `docs/plan/12-plan-lot9.md`.

### Application
- Page publique `/analyse` (version web) : vitesse de chaque coup, effet estimé (lifté ou coupé, force, incertitude),
  hauteur au-dessus du filet et rebonds, à partir d'une vidéo au ralenti ; rejeu ×8, ×4 ou en temps réel avec la
  trace de la balle. Tout se calcule dans le navigateur : la vidéo n'est ni envoyée ni enregistrée.
- Calage sur les 4 coins de la table (loupe, haut du filet facultatif), choix de la cadence de tournage, alerte quand
  la cadence ne colle pas avec la chute de la balle (ralenti enregistré à vitesse normale).
- Android : Réglages → Outils → « Analyse vidéo » ouvre la page dans le navigateur, avec le guide « Bien filmer ».
- Les pages publiques (`/installer`, `/analyse`, `/confidentialite`) s'affichent sans attendre le réveil du serveur.
- Moteur `utils/traceur/` (calage, repérage, suivi, modèle physique) et banc d'essai `scripts/traceur-essai.ts`.

### Site web
- `render.yaml` : `media-src 'self' blob:` ajouté à la politique de sécurité du contenu (lecture de la vidéo choisie).

## [1.11.0] — Lot 8 : accès iPhone (version web) et diffusion au club — 2026-11-13

**Pas de nouvel APK** : `eas update` pour Android ; la version web est un site statique Render (`render.yaml`).
L'API passe en 1.11.0 ; nouvelle dépendance Python `pywebpush` (avec `cryptography`, `py-vapid`, `http_ece`,
`aiohttp`). À configurer : variable Render `VAPID_PRIVE` (sans elle, pas de notification web : `503` sur la clé).
Décisions, mise en service et plan de lancement : `docs/plan/11-plan-lot8.md`.

### Serveur
- Migration 11 « web_push » : colonne `appareils.cles` (clés de chiffrement d'un navigateur).
- Notifications web (Web Push signé VAPID, chiffrement aes128gcm) envoyées avec les mêmes catégories, préférences,
  limites et `PUSH_POUR` qu'Android ; abonnement expiré (`404`/`410`) désactivé ; aucune adresse ni clé dans le
  journal.
- `GET /moi/notifications/web` (clé publique) ; `POST /moi/appareils` accepte `plateforme: "web"` et ses clés,
  seulement vers les services Web Push connus ; `/appareils/retrait` accepte l'adresse d'un navigateur.

### Application
- Version web installable (PWA) : manifeste, icônes, plein écran sur iPhone, pas de zoom sur les champs, colonne
  centrée sur ordinateur, barre d'onglets corrigée ; service worker pour les notifications.
- Notifications dans le navigateur (iPhone depuis l'écran d'accueil, iOS 16.4+) : Réglages → Notifications, aide
  quand elles sont bloquées ou quand l'app n'est pas encore sur l'écran d'accueil.
- Page publique `/installer` (Android, iPhone, ordinateur ; lien de l'APK ; partage) ; carte d'installation sur la
  connexion et l'accueil d'un navigateur de téléphone ; Réglages → « Installer sur un autre appareil ».
- Affiche A4 avec QR code : `docs/diffusion/affiche.js`. Confidentialité et « Quoi de neuf » mis à jour.

## [1.10.0] — Fin du lot 7 : photos et salle ouverte — 2026-11-13

**Pas de nouvel APK** : `eas update`. L'API passe en 1.10.0 ; nouvelle dépendance Python `cloudinary` (pure Python).
À configurer : variable Render `CLOUDINARY_URL` (sans elle, l'envoi de photos répond 503). Décisions :
`docs/plan/10-plan-lot7.md`, §6.

### Serveur
- Migration 10 « photos_salle » : tables `photos` (référence Cloudinary) et `salle_etats`, colonne `utilisateurs.porte_cle`.
- Photos des annonces (4, par leur auteur) et des rencontres (30, par les joueurs de la composition, le capitaine, le
  bureau) chez Cloudinary en accès « authenticated », réduites à 1600 px ; liens signés ; format, poids et accord sur le
  droit à l'image vérifiés ; effacées avec leur annonce ou rencontre. L'image reste en mémoire pendant l'envoi.
- `GET /droit-image/sans-accord` pour l'encadrement ; la rencontre liste ses joueurs sans accord pour qui ajoute.
- Salle aujourd'hui : porteurs de clé désignés par le bureau ; « salle ouverte » ou « pas d'entraînement » pour la
  journée, sans notification ; affiché sur l'accueil.

### Application
- Photos : choix dans la galerie du téléphone (4 par annonce), envoi une à une, grille, visionneuse plein écran,
  retrait ; section Photos sur la page d'une rencontre ; rappel du droit à l'image avant chaque envoi.
- Accueil : carte « Salle aujourd'hui » ; boutons « J'ouvre la salle » / « Pas d'entraînement » pour les porteurs.
- Matériel et salle : liste des porteurs de clé (bureau). « Quoi de neuf » et Confidentialité mis à jour.

## [1.9.0] — Fin du lot 7 (P3) : tenues, sondages, signalements — 2026-11-12

**Pas de nouvel APK** (`react-native-svg`, déjà dans l'APK 1.2.0, dessine les tenues) : `eas update`. L'API passe en 1.9.0.
Décisions : `docs/plan/10-plan-lot7.md`, §5.

### Serveur
- Migration 9 « tenues_sondages » : tables `tenues`, `sondages`, `sondage_options`, `sondage_votes`, `signalements`.
- Tenues du club : modèle de dessin validé (couleurs, motif, col, texte du maillot ; couleur et motif du short),
  actuelle et anciennes ; écriture par le bureau. Ni commande ni photo.
- Sondages rapides : créés par l'encadrement, un ou plusieurs choix, nominatifs ou anonymes (totaux seulement, pour
  tous), clôture à une heure donnée ou à la main, notification facultative (nouvelle catégorie « Sondages »).
- Signalements du matériel et de la salle : par tout membre, suivis par l'encadrement (statut, réponse).
- Accueil : sondages à répondre, signalements ouverts (encadrement). Suppression du compte : votes effacés.

### Application
- Tenues du club : galerie (actuelle, anciennes) et studio — maillot de face et de dos avec ton nom et ton numéro,
  short, essai libre des couleurs et motifs ; le bureau enregistre les tenues. Remplace le « Studio maillot ».
- Sondages : vote en un geste, résultats en barres, prénoms (sauf anonyme), création par l'encadrement.
- Matériel et salle : signaler une table, un filet, des balles… ; suivi par l'encadrement.
- « Quoi de neuf » : les nouveautés s'affichent une fois après une mise à jour, puis dans Réglages → Nouveautés.

## [1.8.0] — Lot 7 : vie du club — 2026-11-12

**Pas de nouvel APK** : l'application reste en 1.2.0 et reçoit ce lot par `eas update` (aucun module natif ajouté).
L'API passe en 1.8.0, sans nouvelle dépendance. Décisions et mise en service : `docs/plan/10-plan-lot7.md`.

### Serveur
- Migration 8 « vie_du_club » : canaux de discussion, lectures et suivi, réponses aux événements, droit à l'image,
  documents, dossiers d'inscription, directs en base ; colonnes d'épinglage, de lecture, de téléphone et d'annuaire,
  date d'inactivité et d'anonymisation des joueurs. Anciens messages dans Général ; comptes existants : tout est lu,
  « Tous les messages » activé devient « Général suivi ». Ajouts seulement.
- `GET /accueil` : à faire (dispos, convocations, réponses d'agenda, droit à l'image, dossiers), prochaine convocation,
  prochaine rencontre de mes équipes et ma dispo, non-lus (annonces, messages), en une seule requête.
- Messagerie par canaux : Général, un canal par équipe (il suit l'équipe d'une phase à l'autre), Parents des jeunes,
  Entraîneurs, Bureau ; membres déduits des rôles et rattachements ; non-lus, pages, messages épinglés (encadrement,
  capitaine dans son équipe), suppression (auteur, bureau), mentions limitées aux membres du canal, suivi par canal.
  Notifications : titre = nom du canal, une toutes les 10 min par personne et par canal ; nouvelle valeur par défaut
  de « Messages des canaux suivis » : activée (Général non suivi par défaut). `/chat` reste le canal Général.
- Annonces : catégories (Général, Bureau, Sportif, Jeunes), épinglage, annonces nouvelles et lecture.
- Agenda : types AG, repas/fête, stage, portes ouvertes ; réponse demandée (« je viens », accompagnants) ; les
  personnes qui viennent sont prévenues d'un changement ou d'une annulation (nouvelle catégorie « Mes inscriptions à
  l'agenda », activée par défaut) et reçoivent un rappel la veille (tâche quotidienne).
- Droit à l'image (une autorisation : l'adulte pour lui, le parent pour son enfant mineur, papier par le bureau) et
  suivi administratif (licence, cotisation, attestation santé, autorisation parentale : statuts seulement), relance
  des familles par notification.
- Annuaire sur consentement (téléphone dans Mon compte) ; numéro du conducteur dans le covoiturage s'il y figure.
- Documents du club : liens gérés par le bureau (`http(s)` seulement).
- Scoreboard : directs enregistrés en base (survivent au redémarrage), liés à une rencontre, retirés après 6 h sans
  mise à jour ; matchs WTT simulés supprimés.
- Anonymisation des joueurs inactifs depuis 3 saisons (tâche quotidienne) : identité effacée, présences et résultats
  gardés anonymes.
- Matchs libres retirés : `POST /match` et `GET /joueur/{id}/historique` répondent 410.

### Application
- Accueil « Aujourd'hui » : liste « À faire », prochaine rencontre avec la dispo en un geste, convocation, badge des
  messages non lus ; actualités filtrées par catégorie, annonces épinglées et nouvelles.
- Agenda : fiche d'événement (je viens / je ne viens pas, accompagnants, qui vient, réponses pour l'organisateur),
  « Ajouter à mon agenda » (Google Agenda sur Android, fichier .ics sur le web).
- Discussion : liste des canaux (non-lus, dernier message, cloche), canal (messages plus anciens, épinglés, appui long
  pour épingler ou supprimer, mentions des membres du canal).
- Mon compte : téléphone et annuaire, droit à l'image de chaque licencié rattaché, état du dossier d'inscription.
- Réglages : Annuaire, Documents du club, Suivi administratif (bureau : pièces, droit à l'image papier, relance).
- Rencontre : diffuser un match en direct, appeler le conducteur d'un covoiturage.
- Confidentialité : nouvelles données (canaux, réponses, téléphone, droit à l'image, dossiers, directs, anonymisation).

## [1.7.0] — Lot 6 : tournoi interne complet — 2026-11-12

**Pas de nouvel APK** : l'application reste en 1.2.0 et reçoit ce lot par `eas update` (aucun module natif ajouté).
L'API passe en 1.7.0, sans nouvelle dépendance. Décisions et mise en service : `docs/plan/09-plan-lot6.md`.

### Serveur
- Migration 7 « tournois » : options du tournoi (date, heure, clôture des inscriptions, description, simple ou double,
  manches gagnantes, tous classés, consolante, détail des manches, handicap, arbitre proposé) ; partenaire et place
  finale des inscrits ; sous-tableau, table, arbitre, forfait et détail des manches des matchs. Les tableaux existants
  reçoivent leur sous-tableau ; rien n'est supprimé.
- Tableaux à places intégraux (« tous classés ») : les perdants continuent dans les tableaux des places du bas
  (3-4, 5-8…), chaque participant obtient une place distincte ; non-qualifiés dans un second tableau (places Q+1 à N).
  Consolante seule en option. Exempts gérés en cascade. Tests de 3 à 40 joueurs, avec et sans exempts.
- Classement des poules aux règles FFTT : points-parties 2-1-0 (forfait), mini-classement entre joueurs à égalité
  (points-parties, manches, points de jeu) avec reprise.
- Saisie : 2, 3 ou 4 manches gagnantes, détail des manches validé (11 points, 2 d'écart), forfait ; corrections
  propagées au vainqueur et au perdant tant qu'aucun match suivant n'est joué.
- Double (paires, points additionnés), handicap (1 point par 100 points d'écart, 7 au plus, réglable).
- Inscriptions des membres jusqu'à la clôture, désinscription ; invités par l'organisateur.
- Appel des matchs : file des matchs prêts (deux joueurs libres), table libre attribuée automatiquement, libérée à la
  saisie, arbitre proposé ; remise en attente et appel manuel. Notification « Table 3 · Léa M. » aux joueurs appelés et à
  l'arbitre (nouvelle catégorie « Tournois internes », activée par défaut).
- Fin : places enregistrées, annonce « Résultats » publiée dans le fil et mise à jour après correction, palmarès,
  place sur la fiche joueur. Modification et suppression d'un tournoi.
- Écritures sur un tournoi verrouillées sous PostgreSQL (scores saisis au même instant).

### Application
- Tournois : liste en cours / terminés avec podium, palmarès du club, création et réglages complets.
- Tournoi : onglets Inscrits, Poules, Tableau (tableau final, matchs de classement, consolante), Tables (appel des
  matchs, rafraîchi toutes les 15 s, « À toi de jouer »), Classement final.
- Feuille de score : manches gagnantes du tournoi, détail des manches, forfait, handicap affiché.
- Scoreboard : un match en table se diffuse en direct (noms pré-remplis) et son score s'enregistre à la fin.
- Fiche joueur : place obtenue à chaque tournoi. Notifications : catégorie Tournois internes.

## [1.6.0] — Lot 5 : championnat par équipes — 2026-11-12

**Pas de nouvel APK** : l'application reste en 1.2.0 et reçoit ce lot par `eas update` (aucun module natif ajouté ;
l'itinéraire ouvre Google Maps par un lien, l'import du calendrier utilise `expo-document-picker`, déjà dans l'APK).
L'API passe en 1.6.0, sans nouvelle dépendance. Décisions, règles validées et mise en service : `docs/plan/08-plan-lot5.md`.

### Serveur
- Migration 6 « championnat » : tables `equipes`, `equipe_joueurs`, `rencontres`, `disponibilites`, `compositions`,
  `covoiturages`, `passagers`, `officiels`, `regles` (valeurs FFTT par défaut), `rappels` ; statuts `etranger`, `muté` sur
  `joueurs` (sans aucune nationalité) ; clé unique des annonces automatiques sur `posts`.
- Équipes d'une phase (numéro, division, poule, formule, capitaine), effectifs, recopie d'une phase à l'autre ; calendrier
  par formulaire ou par fichier CSV / Excel avec aperçu (mêmes protections que l'import des licenciés).
- Disponibilités par journée (soi et ses enfants ; capitaines et bureau pour tous) ; tableau du capitaine (dispos, brûlage,
  joueurs déjà alignés, statuts) ; composition en brouillon ou publiée, convocations, retraits, réponses, refus signalé au
  capitaine.
- Contrôles réglementaires R1 à R12 validés par Gabriel (JA1) : brûlage, une rencontre par journée, 2e journée, deux
  équipes dans une poule, forfaits et exempts, étrangers, mutés (sans limite depuis 2025) et mutation exceptionnelle,
  licence, équipe incomplète, points par division, disponibilité, féminines. Toujours des avertissements, paramétrables
  dans la table `regles`.
- Résultats (score, forfait, pénalité, compte rendu, feuille), points-rencontre, rang saisi ; annonce « Résultats du
  week-end » publiée automatiquement quand la journée est complète, mise à jour si un score change.
- Covoiturage (voitures, places, passagers), officiels du club et désignation du juge-arbitre.
- Notifications : nouvelle catégorie « Championnat », activée par défaut (convocation, retrait, refus, changement, report) ;
  tâche quotidienne : dispos à J-7 puis J-3, rappel la veille, chacun une seule fois.
- `GET /moi` et la fiche joueur donnent les équipes ; `DELETE /moi` efface les voitures du compte et le retire des capitaines.

### Application
- L'onglet **Équipes** remplace Tournoi (les tournois internes s'ouvrent depuis son en-tête) : convocations à confirmer,
  dispos à donner, équipes de la phase avec bilan et prochaine rencontre.
- Écrans : équipe (calendrier, effectif, classement), rencontre (itinéraire, convocation, composition, résultat,
  covoiturage), composition du capitaine (avertissements en direct), mes disponibilités.
- Réglages → **Championnat** (bureau) : équipes, import du calendrier, règles, officiels, statuts étranger et muté.
- Accueil : prochaine convocation et dispos à donner. Fiche joueur : équipes de la saison. Confidentialité mise à jour.

### À faire pour la mise en service
- Gabriel : créer les équipes et leur calendrier, désigner les capitaines, saisir la règle du CD71 (D4 : 550 points au plus),
  les officiels et les statuts étranger ou muté.

## [1.5.0] — Lot 4 : entraînements et présences — 2026-11-11

**Pas de nouvel APK** : l'application reste en 1.2.0 et reçoit ce lot par `eas update` (aucun module natif ajouté ;
l'export CSV utilise `expo-file-system`, déjà dans l'APK). L'API passe en 1.5.0, avec une dépendance Python pure,
`tzdata` (fuseau `Europe/Paris`). Décisions et mise en service : `docs/plan/07-plan-lot4.md`.

### Serveur
- Migration 5 « entrainements » : tables `groupes`, `joueur_groupes`, `creneaux`, `fermetures`, `seances` ; `presences`
  complétée sur place (séance, motif, auteur, correction de l'encadrement). Chaque ancien jour pointé devient une séance
  ponctuelle ; rien n'est supprimé.
- Séances générées 8 semaines à l'avance depuis les créneaux (création ou modification d'un créneau, tâche quotidienne,
  première lecture du jour). Fermetures (vacances, salle) : séances des créneaux annulées, celles d'après naissent annulées.
- Pointage « Je suis là » de 30 min avant à 2 h après le début (heure de Paris), aux séances des groupes de ses joueurs ;
  absence prévenue avec motif jusqu'au début ; un parent pointe pour ses enfants ; corrections de l'encadrement protégées.
- Vue entraîneur : effectif, motifs, corrections, joueur venu en plus, notes, séance ponctuelle, annulation et
  rétablissement (notification au groupe : nouvelle catégorie « Entraînements », activée par défaut).
- Statistiques : taux par joueur (saison et 30 jours), par groupe, par mois, motifs ; blessé hors du taux ; une séance
  sans appel n'est pas comptée. Export CSV pour le bureau (sans motif, sans formule). Assiduité du classement et des
  fiches calculée de la même façon, sur la saison en cours.
- Droits : structure (groupes, joueurs, créneaux, fermetures) bureau et admin ; séances entraîneur et plus.
- `POST /presences` (pointage par date) répond `410` ; `DELETE /moi` efface aussi l'auteur des pointages et des fermetures.

### Application
- Nouvel onglet **Séances** (à venir, passées), écran de la séance (pointage, absence avec motif, vue entraîneur, notes,
  annulation), carte de l'accueil suivant la séance du jour ou la prochaine.
- Réglages → **Groupes et créneaux** (bureau) et **Présences** (statistiques, export CSV) ; « Appel manuel » retiré.
- Notifications : canal Android « Entraînements », ouverture de la séance ou de l'onglet Séances. Confidentialité mise à jour.

### À faire pour la mise en service
- Gabriel : créer les groupes, leurs joueurs et leurs créneaux réels dans l'app (Réglages → Groupes et créneaux).

## [1.4.0] — Lot 3 : notifications push — 2026-11-11

**Pas de nouvel APK** (expo-notifications, Firebase et l'autorisation Android sont déjà dans l'APK 1.2.0). L'API passe en
1.4.0 ; l'application reste en 1.2.0 et reçoit ce lot par `eas update`. Plan et décisions : `docs/plan/06-plan-lot3.md`.

### Serveur
- Migration 4 « notifications » : tables `appareils`, `preferences_notif`, `tickets_push` ; colonnes `posts.important`,
  `evenements.statut` / `motif_annulation` / `maj_le` / `auteur_id`, `messages.mentions`.
- Service `push.py` (API Expo, lots de 100, nouvel essai sur 429/5xx, tickets puis reçus, jetons d'un autre projet écartés,
  appareils désinscrits désactivés, journal en compteurs seulement). Variable `PUSH_POUR` : mode d'essai et arrêt d'urgence.
- Déclencheurs : annonce « Importante » (bureau et admin), événement créé / modifié (date, heure, lieu) / annulé, mention `@`,
  tous les messages (au plus 1 notification / 10 min). Par défaut, seules les annonces importantes sont activées.
- Routes : `/moi/appareils`, `/appareils/retrait` (sans session), `/moi/notifications` (+ essai), `/chat/membres`,
  `PATCH` / annulation / `DELETE` d'un événement (auteur, bureau, admin), `DELETE /vestiaire/{id}`, `/taches/quotidiennes`.
- Workflow GitHub `taches-quotidiennes.yml` (18 h 07, heure de Paris) : réveil du serveur, reçus et ménage des appareils.
- `DELETE /moi` efface aussi appareils, préférences et tickets ; `.gitignore` ignore toute clé `*firebase-adminsdk*.json`.

### Application
- Carte « Reste informé » sur l'accueil (jamais au premier lancement), écran Réglages → Notifications (catégories,
  état du téléphone, notification d'essai). Jeton jamais demandé sans autorisation ; retiré à la déconnexion (même hors ligne).
- Appui sur une notification : ouverture de l'annonce, de l'événement (mis en valeur), de la discussion ou des réglages.
- Formulaire d'événement : lieu, description, « Prévenir les membres » (décoché pour un entraînement), modification,
  annulation avec motif, suppression. Badge « Annulé » ; badge « Importante » et suppression d'une annonce.
- Discussion : suggestions `@` et mise en valeur des mentions. Confidentialité : notifications, Expo et Google (hors UE).

### À faire pour la mise en service
- Gabriel : clé FCM v1 (Firebase → expo.dev), `TASKS_TOKEN` (Render et GitHub), `PUSH_POUR` le temps des essais.

## [1.3.1] — Catégorie Junior 4 et animations — 2026-11-09

- Catégorie `J4` (Junior 4) ajoutée : choix dans la fiche d'un licencié, lecture de « J4 » / « Junior 4 » à l'import,
  déduction depuis l'année de naissance (18 ans atteints dans l'année où commence la saison : `J4` au lieu de `S`).
  Un `J4` est traité comme un mineur pour la visibilité de l'assiduité (il peut n'avoir que 17 ans en début de saison).
- Animations de l'app adoucies : plus aucun ressort (qui dépassait puis oscillait). Transitions avec décélération,
  réglées une seule fois dans `constants/theme.ts` (`motion`) : appui des boutons et cartes, curseur des onglets,
  montée des feuilles, podium en cascade, confirmation de pointage, score des matchs, point « en direct ».
- API 1.3.1 ; application mise à jour par `eas update` (pas de nouvel APK).

## [1.3.0] — Lot 2 : licenciés, import et fiches joueurs — 2026-11-09

**Pas de nouvel APK.** L'API passe en 1.3.0 ; l'application reste en 1.2.0 (`app.json`, `runtimeVersion`) et reçoit
ce lot par `eas update`. Plan détaillé et décisions : `docs/plan/05-plan-lot2.md`.

### Ajouté (API 1.3.0)
- Migration 3 « licencies » : colonne `joueurs.maj_le`, table `points_historique` (une ligne au plus par joueur,
  jour et source ; `DOUBLE PRECISION` sous PostgreSQL), journal `imports` (comptes seulement, ni nom de fichier
  ni contenu). Ajouts seulement.
- Import des licenciés par le bureau (`POST /admin/licencies/import`), en deux temps : aperçu (`simulation=true`),
  puis application du même fichier avec l'empreinte de l'aperçu (`409` si la liste a changé entre-temps),
  en une seule transaction. Fichier `.xlsx` ou CSV (`;` ou `,`, UTF-8 ou Windows-1252), reconnu par son contenu ;
  ligne d'en-tête cherchée, colonnes reconnues par leur intitulé (tableur du club ou export SPID).
- Lecture des fichiers dans `import_licencies.py`, sans base de données : licence en texte (zéros de tête ignorés),
  catégories en codes courts (`B2`, `S`, `V45`…), points « 1 234,5 », `NC`, points estimés d'après le classement.
  Une valeur invalide ignore seulement son champ ; les lignes en erreur sont listées avec leur numéro.
- Rapprochement : par numéro de licence FFTT, sinon par nom et prénom avec une fiche sans numéro FFTT
  (elle garde ses présences et rattachements ; rapprochement refusable), sinon nouveau joueur. Homonymes : ligne en erreur.
- Absents du fichier : passent inactifs, jamais supprimés ; avertissement au-delà de 30 %. Une case vide n'efface
  jamais une valeur : réimporter le même fichier donne 0 modification.
- Historique des points à chaque import (nouveau joueur, points changés ou premier historique).
- Gestion à la main (`GET`, `POST`, `PATCH /admin/licencies`) : liste avec inactifs, dernier import et nombre de
  joueurs sans catégorie ; ajout d'un non-licencié (homonyme sur confirmation) ; sexe, catégorie, actif ;
  nom et prénom seulement sans numéro FFTT.
- `GET /classement` : joueurs actifs par points (sans points en dernier), classement, progression de la phase
  (phases 01/07–31/12 et 01/01–30/06), date du dernier import. Les licences Loisir et les non-licenciés restent
  hors du classement par points.
- `GET /joueurs/{id}` : fiche joueur (points, classement, rang, progression, une valeur par phase, historique,
  assiduité, tournois joués ; équipes au lot 5).
- Tests : 1 990 vérifications (SQLite) et 1 997 (PostgreSQL), dont la mise à niveau d'une base du lot 1.

### Modifié
- Vocabulaire de `type_licence` : `competition`, `loisir`, `non_licencie` (migration 3 : `traditionnelle` → `competition`,
  `promotionnelle` → `loisir`, ancien `loisir` → `non_licencie`). `POST /joueur/ajouter` n'accepte que ces valeurs.
- Licences vides enregistrées `NULL` ; points `NULL` = non classé (plus de 500 inventés à l'import).
- `GET /joueurs` trie les joueurs sans points en dernier. `GET /stats/assiduite` retire de la liste les joueurs
  que le compte ne doit pas voir (règle de visibilité ci-dessous).
- `POST /match` refuse (`409`) un joueur sans points au lieu de le compter à 0.
- `DELETE /moi` met aussi à `NULL` l'auteur des imports du compte.
- Écritures sur les joueurs (import, ajout, modification, match) sérialisées sous PostgreSQL (`SELECT … FOR UPDATE`
  sur le club) ; envois groupés (`executemany`) dans `database.py`.

### Sécurité
- Visibilité des fiches (`comptes.Regard`), une seule règle pour toutes les routes : numéro et type de licence
  réservés au bureau, à l'admin, au joueur et à ses parents rattachés ; assiduité d'un mineur (ou de catégorie inconnue)
  masquée aux autres membres ; fiche d'un joueur inactif masquée (`404`). Un champ masqué est une clé absente.
  **Corrige une fuite** : `GET /joueurs` et `GET /joueur/{nom}` renvoyaient les numéros de licence à tous les comptes.
- Fichier d'import lu en mémoire, jamais écrit sur disque ni conservé ; date de naissance jamais enregistrée ;
  aucune valeur du fichier dans les messages ni dans les journaux du serveur.
- Protections de l'import : envoi limité à 1 Mio, refusé avant la lecture du corps (`411` sans `Content-Length`
  ou avec `Transfer-Encoding`, `413` au-delà, octets reçus comptés) ; fichier de 1 Mo, 2 000 lignes et 60 colonnes au plus ;
  anti « bombe zip » (décompression bornée, comptée pendant la lecture) ; XML lu avec `defusedxml`.

### Retiré
- `beautifulsoup4` et `soupsieve` de `requirements.txt` (ils ne servaient qu'à `scraper.py`, hors Git) ; ajout de `defusedxml`.
- Plugins Babel `class-properties`, `private-methods` et `private-property-in-object` des `devDependencies` (inutiles
  depuis le retour de `babel.config.js` à la configuration Expo standard).
- `src/backend/main.py` (ancien script) et `src/backend/joueurs_data.json` (fiches de joueurs) retirés du suivi Git.

### Application (1.2.0, par `eas update`)
Aucun module natif ajouté : `expo-document-picker` et `expo-updates` sont déjà dans l'APK 1.2.0.
- Administration : onglets selon le rôle (bureau « Liens · Licenciés », admin « Liens · Licenciés · Membres · Club ») ;
  sous-titre de la ligne Administration des Réglages adapté au rôle.
- Onglet Licenciés (`LicenciesTab`) : dernier import (date, auteur, comptes), recherche par nom ou numéro, filtres
  Actifs / Inactifs / Non-licenciés, alerte des joueurs actifs sans catégorie, ajout d'un non-licencié (homonyme sur
  confirmation) et modification d'une fiche (`LicencieSheet` : sexe, catégorie, actif ; nom et prénom sans numéro FFTT).
- Feuille d'import (`ImportSheet`) : choix du fichier (.xlsx ou .csv, 1 Mo au plus), message « le serveur se réveille »
  si l'envoi est lent, aperçu par sections (nouveaux, modifiés avec « avant → après », rapprochés par le nom refusables
  avec « Même personne », passent inactifs, erreurs, avertissements, colonnes lues et non importées), confirmation
  (bouton rouge s'il y a des désactivations), bilan ; « La liste est déjà à jour » si rien ne change ; aperçu périmé
  (`409`) : la feuille demande de relancer l'aperçu. Si des rapprochements refusés font passer les désactivations
  au-delà de 30 % des licenciés actifs, l'app affiche elle-même l'avertissement (celui du serveur est calculé sans refus).
- Classement (onglet Stats) : une seule requête `GET /classement` ; tris Points, Progression et Assiduité ; filtres sexe
  (Tous, Femmes, Hommes) et catégorie (Toutes, Jeunes, Seniors, Vétérans) ; ligne « Points : import du JJ/MM » ; podium
  et rangs ex æquo (1, 1, 3). Les tris Points et Progression ne listent que les joueurs classés : les licences Loisir,
  les non-licenciés et les joueurs sans points n'apparaissent que dans le tri Assiduité (décision 7 du plan).
  Un appui sur un joueur ouvre sa fiche.
- Fiche joueur `joueur/[id]` (`useFiche`, `PtsBars`) à la place de l'ancien écran `details/[id]` : points (« NC » si vides),
  classement, rang au club, progression de la phase (« depuis le JJ/MM »), graphique en barres par phase en simples `View`,
  assiduité si elle est visible, tournois joués ; numéro et type de licence seulement s'ils sont visibles.
- `react-native-chart-kit` retiré de `package.json` (plus utilisé ; JavaScript pur, `react-native-svg` reste dans l'APK).
- Bouton et écran « Saisir un match » retirés (`match.tsx`, `useMatchForm`, `useHisto` supprimés) ; la route `POST /match`
  reste jusqu'au lot 7.
- Points vides affichés « NC » partout (classement, podium, sélecteurs, inscrits et poules des tournois).
- « Qui es-tu ? » : recherche par nom et prénom, sans numéro de licence. Confidentialité mise à jour (import, historique
  des points, visibilité des licences, du sexe et de l'assiduité des mineurs, fiches des joueurs inactifs, copie
  temporaire du fichier importé).
- La copie du fichier choisi, faite par le sélecteur dans le cache du téléphone, est effacée dès que l'import est
  appliqué ou abandonné (`expo-file-system` 19.0.23 déclaré en version exacte : son code natif est déjà dans l'APK 1.2.0,
  embarqué par `expo` ; pas de nouvel APK).
- Réglages : date et identifiant de la mise à jour installée, ou « version intégrée » (pour vérifier qu'un `eas update`
  est arrivé).
- `EXPO_PUBLIC_API_URL` remplace l'adresse de l'API **en développement seulement** (essais contre l'API locale) ;
  un `eas update` embarque toujours l'adresse de production.

### À faire après la mise en ligne
1. Pousser sur `main` : Render déploie l'API 1.3.0 et applique la migration 3 au démarrage (`GET /` doit répondre
   `"version": "1.3.0"`).
2. Ensuite seulement : `eas update --branch preview --message "Lot 2 : licenciés et fiches joueurs"`, **sans toucher
   à `app.json`** (version et `runtimeVersion` restent 1.2.0) ; vérifier la ligne « Mise à jour » des Réglages.
3. Premier import en production : toujours l'**aperçu** du vrai fichier d'abord, vérifier les rapprochements par le nom,
   puis appliquer.
4. Les 14 anciens joueurs de test (licences qui ne sont pas des numéros FFTT, aucun nom commun avec le fichier) passeront
   inactifs au premier import : l'aperçu affichera l'avertissement « 14 licenciés passeraient inactifs (100 %) », attendu.

## [1.2.0] — Lot 1 : socle club unique, comptes et rôles — 2026-11-07

**Nouvel APK obligatoire** (modules natifs ajoutés). Ensuite, le code de l'app passe par `eas update`.

### Backend (API 1.2.0)
- `api.py` ne fait plus qu'assembler l'application ; les routes sont réparties dans `routers/`
  (`auth`, `club`, `joueurs`, `presences`, `vestiaire`, `evenements`, `tournois`, `chat`, `lives`).
  Barème FFTT dans `fftt.py`, sécurité dans `securite.py`, profils dans `comptes.py`.
- Migrations versionnées : table `schema_version`, migrations numérotées appliquées une seule fois
  (1 « socle » = ancien schéma, 2 « comptes »). Une migration en échec bloque le démarrage.
- Comptes : inscription avec code club (haché), connexion par jeton JWT (30 jours), mots de passe bcrypt,
  rôles `membre` / `entraineur` / `bureau` / `admin`, premier admin = `ADMIN_EMAIL`.
- Rattachement d'un compte à un ou plusieurs licenciés (soi, ses enfants), validé par le bureau.
- Administration : membres, rôles, désactivation, mot de passe temporaire, rattachements, réglages et code du club.
- Toutes les routes (sauf `/` et `/auth/*`) exigent un jeton ; les écritures vérifient le rôle (tableau §2 des specs).
  Un membre ne pointe et n'inscrit en tournoi que lui-même ou ses enfants rattachés.
- Auteur des annonces et des messages fixé par le serveur ; `GET /chat` remplace `GET /chat/{club_id}`.
- `club_id` sur toutes les tables du club (valeur 1).
- Suppression de compte (`DELETE /moi`) avec anonymisation des annonces et messages.
- Limitation des échecs de connexion : 10 par quart d'heure, par adresse IP **et** par compte.
- Mot de passe temporaire : toutes les routes sont bloquées tant qu'il n'a pas été changé.
- `ADMIN_EMAIL` ne donne le rôle admin que tant que le club n'a aucun admin actif.
- Un membre ne pointe que « présent », le jour même, sans écraser une correction de l'entraîneur.
- Points de départ d'un licencié en tournoi lus sur sa fiche (plus envoyés par l'app).
- Lives : tailles limitées, 20 par club, modifiables par leur auteur ou un entraîneur.
- Anciens messages de la messagerie rattachés au club unique (migration 2).
- Réutilisation des connexions PostgreSQL (moins de latence avec Neon), reconnexion automatique si Neon coupe.
- Tests : 1 653 vérifications (SQLite) et 1 658 (PostgreSQL), dont la mise à niveau d'une base existante.

### Application (1.2.0)
- Écrans : Bienvenue (connexion / inscription avec code club et consentement), Qui es-tu ?, Mon compte,
  Changement de mot de passe, Administration (rattachements, membres, club), Confidentialité.
- Session : jeton dans `expo-secure-store` (`localStorage` sur le web), en-tête `Authorization`,
  retour à l'écran de connexion sur une réponse 401.
- Pointage « Je suis là » pour soi ou pour chacun de ses enfants rattachés.
- Boutons d'organisation (annonces, événements, tournois, scores) visibles selon le rôle.
- Supprimés : sélecteur de club, liste de clubs de démonstration, code `PING`, rôle et identité dans `AsyncStorage`.
- Modules natifs ajoutés : `expo-secure-store`, `expo-notifications`, `expo-device`, `expo-document-picker`, `expo-updates`.
- `expo-updates` configuré (canal `preview`, `runtimeVersion` = version de l'app) ;
  `google-services.json` (Firebase) gardé hors Git via `app.config.js`.

### Correctifs après mise en service (2026-11-09, par `eas update`, sans nouvel APK)
- `babel.config.js` ramené à la configuration Expo standard. Le plugin `class-properties` (mode loose) ajouté en mai
  transformait une annotation de type de React Native 0.81 (`Event.NONE`) en affectation, et toute requête réseau
  échouait sous Hermes (« Cannot assign to read-only property 'NONE' »).
- « Problème de connexion » indique désormais la cause technique de l'échec.

### À configurer avant le déploiement
- Render : `JWT_SECRET` (32 caractères aléatoires ou plus), `ADMIN_EMAIL` (ton adresse), en plus de `DATABASE_URL`.
- Firebase : `google-services.json` à fournir **avant** le build de l'APK (voir lot 3), sinon les notifications
  Android demanderont un nouvel APK.

## Remise en ordre — 2026-11-07

- Correctifs du 28/10 commités (prod PostgreSQL, schéma aligné, tournoi complet, tests).
- `node_modules`, `src/.vscode`, `pingpong.db`, `importer_joueurs.py` et `scraper.py` retirés du suivi Git ;
  `.gitignore` complété (environnements Python, `src/backend/donnees_locales/`).
