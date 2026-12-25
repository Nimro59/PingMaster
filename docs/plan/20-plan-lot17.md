# Lot 17 — La vie du club, plus simple (choix, règles et mise en service)

Lot fait le 25/12/2026, à partir d'une question de Gabriel : que manque-t-il encore pour le bon fonctionnement du club et pour les
joueurs ? Des idées proposées, il a gardé celles-ci.

## 1. Demandes de Gabriel (25/12/2026) et réponses

| Demande | Réponse |
| :--- | :--- |
| Garder le serveur éveillé aux heures du club : mardi 17 h-21 h, jeudi 17 h-20 h | En ligne depuis le 25/12/2026 (API 1.20.2) : voir §4. |
| « Qui vient ce soir ? » | « Je viens » avant une séance ; les prénoms pour le groupe, le nombre pour l'entraîneur et le porteur de clé. |
| « Qui fait quoi » les jours de rencontre à domicile et pour les événements | Une liste habituelle déjà prête, que le bureau change ; chacun prend une tâche en un geste. |
| « Je reprends l'an prochain », **sans lien de paiement pour le moment** | Le bureau ouvre la question quand il veut ; il voit ses effectifs, et qui veut jouer en équipe. |
| Pour les joueurs : **le carnet et les exercices seulement**, sans validation de l'entraîneur pour l'instant | « Mon carnet », gardé sur le téléphone ; 28 exercices dessinés sur la table, et le programme d'une séance. |
| Pour le bureau : bilan de saison et page publique, **sans les kilomètres par conducteur** | « Bilan de saison » : des totaux, aucun nom ; « Viens essayer », ouverte sans compte quand le bureau l'allume. |

Laissés de côté, avec son accord : lien de paiement, photo de profil, « ma raquette », kilomètres par conducteur, thèmes de couleur,
anniversaires, badges d'assiduité.

## 2. Règles, à confirmer par Gabriel

1. **Je viens** : les membres du groupe voient les prénoms de ceux qui viennent, comme ils voient déjà ceux des présents. Ce n'est pas un
   pointage : « Je suis là » se dit toujours sur place. Si la salle reste fermée, personne n'est notifié, même ceux qui avaient dit venir
   (décision du 12/11/2026 : l'état de la salle s'affiche, sans notification).
2. **Qui fait quoi** : une seule liste par jour, pour toutes les équipes qui reçoivent. Liste de départ : ouvrir la salle (1), monter les
   tables (2), boissons et de quoi grignoter (2), ranger la salle (2). La gèrent le bureau, les capitaines qui reçoivent ce jour-là et
   l'auteur d'un événement. Rappel la veille à ceux qui s'en chargent ; l'avant-veille, aux capitaines, ce qui manque encore. Une liste
   habituelle vide éteint tout.
3. **Saison prochaine** : l'adulte répond pour lui, un parent pour son enfant mineur ; le bureau peut noter une réponse donnée de vive
   voix. De janvier à juin, la question porte sur la saison suivante. C'est une intention, pas une inscription.
4. **Exercices** : des classiques de l'entraînement (régularité, déplacement, service et remise, attaque, défense, matchs à thème), écrits
   pour l'application et **pas encore relus par un entraîneur**. Le programme d'une séance est vu du groupe, sans notification.
5. **Mon carnet** : rien ne quitte l'appareil. Une fiche ressort par le nom de l'adversaire (parties, feuille de match, « Prévoir un
   match ») ou par son club (page de la rencontre à venir). Changer de téléphone : « Enregistrer dans un fichier », puis « Reprendre une
   copie ».
6. **Viens essayer** : fermée tant que le bureau ne l'ouvre pas (Menu, Visiteurs). Elle montre les créneaux, la salle et le contact
   choisi, aucun nom. Un visiteur donne son prénom et s'il est enfant, ado ou adulte ; l'entraîneur du créneau et le bureau sont prévenus.
   Tout est effacé 30 jours après la séance, sauf le nombre de visiteurs.
7. **Bilan de saison** : licenciés et résultats du championnat viennent de la FFTT ; l'application les montre avec leur source, mais ne les
   met pas dans le texte à copier pour le rapport.

## 3. Mise en service, dans l'ordre

1. **Push sur `main`** : Render déploie l'API 1.21.0 (migration 19, ajouts seulement) et reconstruit le site. Vérifier : `/public/essai`
   répond `{"ouvert": false, …}`.
2. **Mise à jour Android** : workflow GitHub « Application Android » ([README](../../README.md), « Mettre en ligne »). Une application pas
   encore mise à jour continue de marcher.
3. **Aucun nouvel APK** : pas de module natif de plus.
4. Avec le bureau : vérifier la liste habituelle (Menu, Qui fait quoi) ; ouvrir « Viens essayer » après avoir relu les créneaux et
   l'adresse de la salle ; en mai, ouvrir « Saison prochaine ».

## 4. Serveur éveillé aux heures du club

- Le mardi et le jeudi, l'API réveillée une fois s'appelle elle-même toutes les dix minutes jusqu'à 21 h ou 20 h. **Essai du 25/12/2026** :
  réveillée à 3 h 32 pour 50 minutes, elle répondait encore en moins d'une seconde à 4 h 08, sans aucune visite entre-temps ; à 4 h 45,
  l'heure passée, elle s'était bien rendormie (28 secondes pour répondre).
- Elle doit être réveillée une première fois ce jour-là : par un membre, ou par GitHub, qui passe huit fois par jour sans horaire garanti.
  Sinon, le premier attend une minute, comme avant.
- Render donne 750 heures gratuites par mois pour **tout** l'espace de travail. Ces heures d'éveil en prennent une trentaine.

## 5. Essais

Faits : suite de l'API sur SQLite et PostgreSQL ; toutes les pages ouvertes dans Chrome (taille téléphone) avec plusieurs comptes ; un
visiteur, du formulaire à la notification ; le carnet écrit, rechargé, copié, effacé, repris ; l'échange animé, droitier et gaucher.

À faire sur un téléphone Android :

- [ ] « Je viens » depuis l'accueil, puis « Je suis là » sur place.
- [ ] « Voir l'échange » d'un exercice : la balle suit les flèches.
- [ ] Mon carnet : une note, fermer l'application, la rouvrir ; enregistrer une copie dans un fichier et la reprendre.
- [ ] « Viens essayer », ouverte sur un téléphone sans compte, depuis le lien partagé.
