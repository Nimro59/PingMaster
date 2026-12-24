# Lot 16 — Le club essaie l'application (choix, règles et mise en service)

Lot fait le 24/12/2026, d'après les premiers retours des membres qui testent l'application.

## 1. Demandes de Gabriel (24/12/2026) et réponses

| Demande | Réponse |
| :--- | :--- |
| Des statistiques et des prévisions pour les doubles en championnat : d'abord le bilan de la première phase, puis de quoi choisir les bonnes paires selon chaque joueur et leur complémentarité | « Bilan des doubles », page ouverte sans compte ; « Doubles conseillés » pour les capitaines et le bureau, repris dans la composition, la page du match et les équipes proposées (§2). |
| Des notifications selon le rôle : le trésorier voudrait « seulement » celles du bureau (affiliations, organisation des équipes…) | Un interrupteur par rôle, et trois nouveaux sujets : organisation des équipes, licences et rattachements, matériel signalé (§3). |
| Voir si un message a été envoyé, mais aussi reçu et lu | Une coche : envoyé ; deux : reçu ; deux en bleu : lu. À plusieurs, « Lu par 3 sur 8 » et les noms au toucher (§4). |
| Répondre à un message précis, réagir avec un emoji : une messagerie complète, pour remplacer entièrement WhatsApp | Réponse citée, réactions, photos, groupes, modifier, copier, transférer, rechercher, envoi repris quand le réseau revient (§4). |
| Tenir compte de la main et du style de jeu dans les doubles ; chaque joueur les annonce dans les réglages de son compte (demande du soir, après la mise en ligne) | « Main et style de jeu » dans Mon compte, et pour les capitaines dans « Doubles conseillés » ; le calcul en tient compte et dit pourquoi (§2, point 4). |

## 2. Doubles : méthode (confirmée par Gabriel le 24/12/2026)

1. Un joueur ne dispute qu'un double par rencontre (règlements sportifs, I.203.3) : quatre joueurs ne donnent que **trois
   façons** de former les paires. L'application les classe par nombre de doubles qu'elles devraient gagner.
2. **Force d'une paire** : la moyenne des points de ses deux joueurs. Vérifié sur les 59 doubles du club en phase 1 (35 gagnés) :
   ce calcul désigne le vainqueur de trois doubles sur quatre.
3. **Entente** : manches gagnées ensemble au-delà, ou en deçà, de ce qu'annonçaient les points. Elle pèse peu tant que la paire a peu
   joué. « Mieux que prévu » ne s'écrit qu'à partir de deux doubles, et quand l'écart dépasse le hasard.
4. **Main et style de jeu** : des points ajoutés à la paire avant ses résultats, une fois les réponses données.

   | Accord | Points | Pourquoi |
   | :--- | :--- | :--- |
   | Un gaucher et un droitier | +20 | Ils dégagent la table sans se croiser ; beaucoup des meilleures paires mondiales sont faites ainsi |
   | Attaque et bloc | +10 | Le bloqueur renvoie la vitesse, l'attaquant conclut |
   | Deux jeux de défense | +10 | Même rythme ; deux défenseuses, Hashimoto et Sato, ont gagné le double des finales WTT 2024 |
   | Attaque et défense | −10 | Le défenseur laisse venir l'attaque adverse, que son partenaire doit subir |

   20 points, c'est à peu près ce qu'apporte à une paire un double gagné ensemble (25 pour un 3-0, 16 pour un 3-1) ; deux doubles perdus
   3-0 les effacent.
   Ce sont des **repères d'entraîneurs, pas une mesure** : aucune étude trouvée ne chiffre l'écart, et une phase du club (59 doubles) est
   bien trop courte pour le mesurer. Avec un seul gaucher à quatre, sa main ne change pas l'ordre des choix : il joue de toute façon avec
   un droitier. Les valeurs sont dans `doubles.py` (`ACCORDS`).

   **L'application ne montre rien de ce système de points** (décision de Gabriel, 24/12/2026) : ni avance, ni retard, ni valeur. Une paire
   indique seulement ce qui va bien ensemble, comme repère pour choisir ; attaque et défense ne sont pas signalées.
5. **Adversaires** : les paires déjà rencontrées cette saison dans la division ; sans elles, une équipe du même niveau.
6. **À chances égales** (moins de 0,05 double d'écart) : les paires qui ont déjà joué ensemble au moins deux doubles de plus, puis celles
   dont les mains et les styles vont le mieux ensemble ; sinon, l'application le dit et laisse le capitaine choisir.
7. Un double contre un joueur seul ne compte pas. Rien n'est enregistré, que la main et le style de chacun : tout se recalcule des feuilles
   de la FFTT.
8. **Qui les donne, qui les voit** : le joueur, un parent rattaché pour son enfant ; un capitaine ou le bureau peut compléter. Vus d'eux
   seuls, jamais des autres membres ni des pages publiques. L'accueil pose la question « Droitier ou gaucher ? » aux joueurs de
   compétition tant qu'ils n'ont pas répondu.

## 3. Notifications : qui est prévenu de quoi, à confirmer par Gabriel

| Au titre de | Reçoit |
| :--- | :--- |
| Joueur ou parent | Convocations, disponibilités, veille de match, points du mois, séances annulées, tournois, canal de son équipe |
| Membre du club | Annonces importantes, sondages, rappels de l'agenda |
| Capitaine | Refus, équipe à compléter, calendrier modifié, canal de son équipe |
| Entraîneur | Ses séances, matériel signalé, canaux Entraîneurs et Parents des jeunes |
| Bureau | Rattachements à valider, licences validées à la FFTT, organisation des équipes, matériel signalé, canal Bureau |
| Administrateur | Alertes de sécurité |

**Pour le trésorier** : Menu, Réglages, Notifications ; couper « Joueur ou parent » et « Membre du club », garder « Bureau ». Il ne
reçoit alors plus les annonces importantes (salle fermée, assemblée) : « Choisir sujet par sujet » permet de les garder.

1. **Le bureau n'est plus notifié des canaux de toutes les équipes** : il les lit toujours, mais n'est prévenu que de ceux qui le
   concernent. Chacun peut rallumer ceux qu'il veut suivre (Notifications, « Choisir sujet par sujet », ou la cloche d'une conversation) :
   confirmé par Gabriel le 24/12/2026.
2. Un **refus** prévient le capitaine et le bureau.
3. **Équipes à compléter**, l'avant-veille : le bureau reçoit une seule notification pour toutes les équipes, chaque capitaine la
   sienne. Une équipe qui n'a encore publié aucune composition s'organise autrement : elle n'est pas relancée.
4. **Calendrier** publié ou modifié par la FFTT : capitaines et bureau.
5. **Rattachement** : le bureau est prévenu d'une demande, le membre de son acceptation.
6. Messages privés et groupes préviennent toujours, quel que soit le rôle ; chaque conversation se coupe avec sa cloche.

## 4. Messagerie : règles, à confirmer par Gabriel

1. **Reçu** : l'application du membre s'est ouverte depuis l'envoi. **Lu** : il a ouvert la conversation. Une notification affichée sans
   ouvrir l'application ne compte pas : Android ne le dit pas au serveur.
2. On ne compte que ceux que la conversation concerne : dans le canal d'une équipe, pas le bureau, qui peut tout lire.
3. **Confirmations de lecture** actives au départ ; chacun peut les couper dans Réglages, dans les deux sens (confirmé, 24/12/2026).
4. **Réactions** : 24 emojis, un par personne et par message, sans notification.
5. **Modifier** : son auteur, dans le quart d'heure ; le message porte la mention « modifié ». Supprimer : à tout moment.
6. **Transférer** : 5 conversations au plus, avec la mention « Transféré ».
7. **Groupes** : créés par n'importe quel adulte du club, entre adultes qui acceptent les messages privés ; visibles de leurs seuls
   membres, pas même du bureau (confirmé, 24/12/2026). Qui le crée le gère et peut confier ce rôle. Un nouveau membre ne voit que la suite. Messages
   effacés au bout d'un an.
8. **Photos** : une phrase rappelle l'accord des personnes avant chaque envoi, sans donner les noms de ceux qui l'ont refusé.
9. **Notifications** : une par conversation tant qu'elle n'est pas lue, aucune à qui l'a sous les yeux ; sur Android, en haut de
   l'écran. Elle disparaît quand on lit la conversation.

**Ce que WhatsApp fait et pas PingMaster** : messages vocaux, vidéos, appels, fichiers joints, chiffrement de bout en bout, et le
texte du message dans la notification (choix de confidentialité : il passerait par les serveurs d'Expo et de Google). Les messages
vocaux demandent un module natif, donc un nouvel APK : à décider avec le club.

## 5. Mise en service, dans l'ordre

En ligne depuis le 24/12/2026 : API et site vers 21 h 30, application Android à 21 h 43. La main et le style de jeu suivent le même chemin.

1. **Push sur `main`** : Render déploie l'API (migrations 16, 17 puis 18, ajouts seulement) et reconstruit le site. Vérifier :
   `/championnat/doubles` répond 401 sans compte (404 : ancienne version).
2. **Mise à jour Android** : `npm run maj` depuis `src/mobile-app`, ou, sans ordinateur, le workflow GitHub « Application Android »
   ([README](../../README.md), « Mettre en ligne »). La nouvelle app a besoin de la nouvelle API : jamais l'inverse. Une app pas encore
   mise à jour continue de marcher (vérifié) ; si on l'ajoute à un groupe, elle demande la mise à jour au lieu de l'ouvrir.
3. **Aucun nouvel APK** : pas de module natif de plus.
4. Annoncer la mise à jour dans l'application (« Quoi de neuf » s'affiche tout seul) et montrer au trésorier son réglage (§3).

## 6. Essais

Faits : suite de l'API sur SQLite et PostgreSQL ; toutes les pages ouvertes dans Chrome (taille téléphone) avec plusieurs comptes ;
une conversation entre deux téléphones simulés (réponse, réaction, photo, coupure du réseau, modification, recherche, transfert,
groupe) ; doubles comparés aux feuilles officielles de la phase 1.

À faire sur un téléphone Android :

- [ ] Glisser un message vers la droite pour y répondre ; appui long pour réagir.
- [ ] Notification d'un message, application fermée : elle s'affiche en haut de l'écran, puis disparaît une fois la conversation lue.
- [ ] Envoyer une photo depuis la galerie.
- [ ] Écrire en mode avion, puis remettre le réseau : le message part tout seul, une seule fois.
- [ ] Trésorier : couper « Joueur ou parent » et « Membre du club », puis demander un rattachement avec un autre compte.
