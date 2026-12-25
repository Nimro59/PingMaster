# Design system et architecture de l'application

| | |
| :--- | :--- |
| **Dossier source** | `src/mobile-app` |
| **Technologies** | React Native 0.81 · Expo SDK 54 · Expo Router 6 · TypeScript 5.9 · Reanimated 4 |
| **Dernière mise à jour** | 25 décembre 2026 (lot 17) |

Une seule idée tient toute l'application : **la table et la balle**. Un match se lit toujours sur une table vue de
dessus, chaque camp de son côté du filet ; la **balle dorée** veut dire « c'est à toi ». Tout le reste est calme :
listes simples, icônes neutres, une couleur seulement quand elle dit quelque chose. Thème sombre unique, tiré de
l'icône de l'application, pensé pour un gymnase : contraste élevé, grandes zones tactiles, chiffres alignés.

## Sommaire

1. [Règles de dessin](#1-règles-de-dessin)
2. [Couleurs](#2-couleurs)
3. [Typographie, espacements et mouvement](#3-typographie-espacements-et-mouvement)
4. [Briques (`components/ui/`)](#4-briques-componentsui)
5. [Navigation et écrans](#5-navigation-et-écrans)
6. [Composants par domaine](#6-composants-par-domaine)
7. [Organisation du code](#7-organisation-du-code)
8. [Qualité, build et déploiement](#8-qualité-build-et-déploiement)

---

## 1. Règles de dessin

À relire avant d'ajouter ou de modifier un écran.

1. **Un match = une table.** Deux camps, un score ou une place : `MatchTable`. Pas d'autre dessin pour un match mis en
   avant ; dans une liste, une ligne simple suffit. Un exercice se lit sur la même table, debout, le joueur en bas (`Schema`) :
   ses coups en trait plein, ceux du partenaire en pointillé.
2. **La balle = à toi de jouer.** Une seule par écran, du côté de la personne qui doit répondre ou servir. Dans une
   liste de choses à faire, c'est le point doré (`Ball`).
3. **La couleur dit un état** : or (à faire, en direct, première place), vert (gagné, présent), rouge (perdu, absent,
   suppression), bleu clair (lien, choix actif, « toi »). Un menu, un titre ou une liste de faits reste neutre.
4. **Pas de décor** : ni dégradé, ni icône devant un bouton de texte (sauf partager, télécharger, itinéraire, agenda,
   appel, e-mail, lecture, direct), ni étiquette en capitales, ni flèche en bout de libellé.
5. **Des listes, pas des piles de cartes** : `Section` (titre) puis `List` (une carte, des lignes, un filet entre
   elles). Une carte seule est réservée à ce qui est unique sur l'écran.
6. **Des phrases** : « Journée 7, à domicile » et non « J7 · Domicile ». Casse normale, virgules plutôt que points
   médians, tutoiement, pluriels accordés (`plural`).
7. **Un bouton dit ce qu'il fait** et garde son nom jusqu'au bout (« Publier » donne « Publiée »). Un écran vide dit
   quoi faire ; une erreur dit ce qui s'est passé et propose « Réessayer ».
8. **Données de la FFTT** : la source et la date des données figurent sur chaque écran (`Source`, ou « Source : FFTT »
   dans le titre de la section). Aucun bouton d'impression ni d'export de ces données.
9. **Une conversation se lit d'un coup d'œil** : mes messages à droite, en bleu ; les messages d'une même personne se
   suivent sans répéter son nom ; l'heure au bout de chaque suite. L'état de mon dernier message s'écrit en toutes lettres
   (« Lu par 3 sur 8 »), les autres n'ont que leurs coches. Ce qu'on peut faire d'un message est dans un seul panneau
   (appui long, ou « … » à la souris).
10. **Accessibilité** : libellé sur tout bouton sans texte, état annoncé (`aria-checked`, `aria-selected`, `aria-expanded`… : la version web ignore `accessibilityState`), contraste du texte d'au
   moins 4,5 pour 1, 38 px au moins pour une zone tactile, mouvement coupé si le téléphone le demande.

---

## 2. Couleurs

Toutes les couleurs viennent de `constants/theme.ts` (objet `C`). Aucun écran n'écrit de code couleur (exception : les
couleurs des tenues, qui sont des données).

| Jeton | Valeur | Usage |
| :--- | :--- | :--- |
| `bgMain` | `#07102B` | Fond des écrans (bleu nuit de l'icône) |
| `bgCard` | `#0F1C40` | Cartes et listes, panneaux |
| `bgElevated` | `#1A2A58` | Bouton secondaire, fond d'icône, ligne pressée |
| `border`, `borderInput`, `borderFocus`, `divider` | `#2A3C70`, `#52659F`, `#86ACFF`, `#182650` | Filets, champs, champ actif, barre d'onglets |
| `primary` | `#86ACFF` | **Texte, icônes et traits** : lien, onglet actif, « toi » |
| `action` | `#2F66DC` | **Fond des boutons pleins** (texte blanc lisible dessus) |
| `live` | `#F3D074` | Or de l'anneau : à faire, en direct, première place, balle |
| `success`, `danger` | `#55CE92`, `#FF8580` | Gagné ou présent, perdu ou absent ou suppression |
| `accent` | `#62C8DC` | Deuxième série d'un dessin (coups de l'analyse vidéo) |
| `table`, `tableSub`, `tablePress`, `ball` | `#2A59A3`, `#D5E2FA`, blanc à 8 %, `#FEF9E5` | La table, ses textes secondaires, un côté touché, la bande du filet |
| `textMain`, `textSub`, `textMuted` | `#F6F8FF`, `#AAB8DB`, `#8494BF` | Texte, texte secondaire, texte désactivé |

`primary` et `action` ne se remplacent pas : un texte blanc sur `primary` serait illisible, un texte `action` sur le
fond aussi. Les versions à 16 % (`primaryMuted`…) servent aux fonds de badge et de ligne choisie ; `tone[t]` donne la
paire texte et fond des six tonalités (`primary`, `accent`, `live`, `success`, `danger`, `muted`).

---

## 3. Typographie, espacements et mouvement

**Barlow Condensed** (licence OFL, `assets/fonts/`) pour les titres, les noms d'équipe et les scores : étroite, elle
laisse tenir « JEUNESSE SPORTIVE OUROUX 4 » et un score sur la même ligne. La police du système pour tout le reste.
Chaque graisse est une famille à part : **ne jamais ajouter `fontWeight`** aux styles d'affichage (Android reviendrait à
la police du système).

| Style (`txt`) | Taille | Usage |
| :--- | :---: | :--- |
| `title` | 38 | Écran de connexion |
| `h1` | 30 | Titre d'écran |
| `h2` | 22 | Titre de section |
| `h3` | 18 | Titre d'une carte, chiffre d'une ligne |
| `score`, `fig` | 48, 24 | Score ou pourcentage, chiffre clé |
| `body`, `sub`, `caption` | 15, 13, 13 | Texte, texte secondaire, libellé d'un champ |
| `num` | | Chiffres de même largeur (`tabular-nums`) : scores, points, classements, heures |

Espacements `sp` : `xxs` 2, `xs` 4, `sm` 8, `md` 12, `lg` 16, `xl` 24, `xxl` 32. Rayons `rad` : `xs` 4, `sm` 8, `md` 12,
`lg` 16, `full`. Une page : 16 px de marge, 24 px entre deux sections, 10 px entre un titre et sa liste.

**Mouvement** (`motion`) : durées 120, 220, 320 et 560 ms (la balle), courbes sans rebond ; jamais de ressort. Un
mouvement répond à un geste (appuyer, ouvrir, tourner) ou suit la balle, rien ne bouge tout seul. `useReducedMotion`
coupe les déplacements.

**Vibration** : `utils/hap.ts` (`tap`, `hit`, `ok`, `err`), réglable dans Réglages.

---

## 4. Briques (`components/ui/`)

| Brique | Rôle |
| :--- | :--- |
| `Screen`, `Header` | Écran et ses marges de sécurité ; titre, sous-titre, boutons à droite, retour (ou « Accueil » quand la page s'ouvre depuis un lien partagé). |
| `MatchTable`, `Board` | La table vue de dessus : deux camps (`nom`, `big`, `sub`), la balle d'un côté ; `Board` seul pour y poser autre chose (score en direct). |
| `Section`, `Group`, `List`, `Row`, `edge` | Titre et lien « Tout voir » ; section et sa liste ; carte de lignes ; ligne (icône neutre facultative, libellé, précision, élément à droite ; sans action, ce n'est pas un bouton) ; la même carte dessinée ligne par ligne dans une `FlatList`. `edge` écrit toutes ses bordures, même nulles, et une liste filtrée garde `removeClippedSubviews={false}` : sans cela, Android n'affiche que le fond des lignes. |
| `Fold` | Partie repliée d'une liste (Confidentialité). |
| `PersonRow`, `Avatar` | Ligne d'une personne. |
| `DateTile` | Jour, quantième et mois d'une ligne datée ; « auj. » en or. |
| `Grid` | Tuiles du Menu. |
| `Btn`, `IconBtn`, `Fab` | Bouton (`primary`, `secondary`, `ghost`, `danger` ; 38, 48 ou 56 px), bouton rond, bouton flottant. |
| `Chip`, `Chips`, `ChipBar`, `Segmented`, `Toggle` | Choix, filtres (repliés ou défilants), onglets d'un écran, interrupteur. |
| `Badge`, `Dot`, `Ball` | État en un mot, point de couleur, « à toi ». |
| `Input`, `SearchInput`, `MdpInput` | Champs ; `err` écrit l'erreur sous le champ, en rouge ; `autoFocus` attend que le panneau soit en place. |
| `Check` | Case à cocher en toutes lettres (dossier, consentement, moments d'une dispo). |
| `Stepper` | Un nombre, avec moins et plus (personnes d'une tâche). |
| `Card`, `Sheet`, `Notice` | Carte, panneau du bas, message d'information ou d'erreur. |
| `Empty`, `Loader`, `LoadState`, `pull` | Vide, chargement, erreur avec « Réessayer », tirer pour rafraîchir. |

---

## 5. Navigation et écrans

**Expo Router** (un fichier par écran dans `app/`), cinq onglets : **Accueil, Séances, Équipes, Stats, Menu**.

| Écran | Fichier | Contenu |
| :--- | :--- | :--- |
| Accueil | `(tabs)/index.tsx` | Dans l'ordre : « À toi de jouer » (réponses attendues), prochaine rencontre sur la table avec les réponses, entraînement du jour et salle, annonces, « Nos équipes » (place, points, goal-average), points FFTT du mois, critérium, sondages. Un bloc vide n'apparaît pas. |
| Séances | `(tabs)/seances.tsx`, `seance/[id].tsx`, `seance/programme/[id].tsx` | À venir et passées, par mois ; « Je viens », puis présence en un geste. Une séance : qui vient, programme, visiteurs ; l'entraîneur choisit les exercices, leur ordre et leur durée. |
| Équipes | `(tabs)/equipes.tsx` | Phase à jouer d'abord : mes convocations, mes disponibilités, « Préparer les équipes » (capitaines et bureau), puis chaque équipe : place, points, goal-average, prochaine rencontre. |
| Stats | `(tabs)/stats.tsx` | Classement interne : points, progression, assiduité ; filtres. |
| Menu | `(tabs)/menu.tsx` | Mon profil, « La vie du club », « Jouer », « Gérer le club » (selon le rôle), Réglages et aide. |
| Réglages | `reglages.tsx`, `notifications.tsx` | Notifications, confirmations de lecture, messages privés, compte et sécurité, vibrations, mise à jour. Notifications : d'abord un interrupteur par rôle, puis, replié, sujet par sujet et canal par canal. |
| Annonces, Agenda | `actus.tsx`, `agenda.tsx` | Fil complet ; événements par type, à venir et passés. |
| Discussion | `chat.tsx`, `canal/[id].tsx`, `canal/infos/[id].tsx` | Toutes les conversations, la plus récente d'abord, matchs proches en tête ; filtres (non lues, club, groupes, privés) et recherche dans les messages. Une conversation ; ses infos (membres, photos, notifications, gestion d'un groupe). |
| Équipe, match, composition | `equipe/[id].tsx`, `rencontre/[id].tsx`, `compo/[id].tsx` | Poule, calendrier et équipes ouvertes à chaque joueur ; réponses, discussion, équipe, covoiturage, salle, feuille de rencontre ; composition et alertes. |
| Préparer les équipes | `prevision.tsx`, `disponibles.tsx`, `doubles.tsx`, `brulage.tsx` | Équipes proposées par journée ou par joueur ; réponses de tout le club et relance ; doubles conseillés, avec la main et le style de chacun (`JeuChoix`, aussi dans Mon compte) ; équipes où chacun peut encore jouer. |
| Fiche d'un joueur | `joueur/[id].tsx` | Points, présences, tournois, face-à-face, lien vers la fiche FFTT. |
| Pages de la FFTT, **sans compte** | `public/…` | Joueurs, fiche d'un joueur (Points, Saison, Parties), « Prévoir un match » (`duel.tsx`), équipes, adversaire, feuille d'une rencontre, bilan individuel, bilan des doubles (`doubles.tsx`), club en chiffres, critérium. |
| Exercices | `exercices/index.tsx`, `exercices/[cle].tsx` | Bibliothèque par thème ou « Tout seul » ; le dessin, l'échange animé, les coups racontés, plus facile et plus difficile. |
| Mon carnet | `carnet/index.tsx`, `carnet/[id].tsx` | Mon jeu, une fiche par adversaire, copie dans un fichier. Rien ne part au serveur. |
| Qui fait quoi | `entraide.tsx` | Les prochaines listes ; la liste habituelle, pour le bureau. Reprise dans la page d'une rencontre et d'un événement. |
| Saison prochaine | `reprise.tsx`, `saison.tsx` | Ma réponse et celle de mes enfants ; pour le bureau, les effectifs, qui veut jouer en équipe, la relance. |
| Viens essayer, **sans compte** | `essayer.tsx`, `essais.tsx` | Créneaux, salle et formulaire d'un visiteur ; pour l'encadrement, qui vient et l'ouverture de la page. |
| Jeu | `scoreboard.tsx`, `tournoi.tsx`, `tournoi/[id].tsx`, `analyse.tsx` | Score en direct ; tournois internes ; analyse vidéo (web). |
| Tenues | `tenues.tsx`, `studio.tsx` | Tenues du club et créations de l'appareil ; studio où la tenue tourne sous le doigt. |
| Mes disponibilités | `dispos.tsx` | Une réponse par journée (`DispoTiles`), détails, toute la phase d'un coup. |
| Bureau | `championnat.tsx`, `assiduite.tsx`, `groupes.tsx`, `dossiers.tsx`, `bilan.tsx`, `admin.tsx`, `securite.tsx` | Gestion ; bilan de saison. |
| Compte | `bienvenue.tsx`, `connexion.tsx`, `inscription.tsx`, `qui.tsx`, `compte.tsx`, `mdp.tsx`, `confidentialite.tsx`, `installer.tsx`, `nouveautes.tsx` | Première page (deux portes), connexion, inscription, rattachement, profil, données personnelles, installation dessinée étape par étape, nouveautés. |
| Adresse inconnue | `+not-found.tsx` | « Page introuvable ». |

`_layout.tsx` protège les écrans du club (`Stack.Protected`) ; les pages de la FFTT, « Viens essayer », l'analyse vidéo, l'installation et
la confidentialité s'ouvrent sans compte et sans attendre le serveur. Une notification n'ouvre que les adresses
permises par `utils/push.ts` (`isSafeLink`) : **y ajouter toute nouvelle destination**.

---

## 6. Composants par domaine

| Dossier | Composants marquants |
| :--- | :--- |
| `club/` | `Todos` (à toi de jouer), `PostCard` et `PostLine`, `EventRow`, `SalleCard`, `PointsCard`, `PtsLine` (courbe des points), `MonthBars`, `StatTile` (`StatGrid`), `CanalRow`, `ContactSheet`, `PlayerPicker`, `NewsSheet`, `MajCard` (nouvelle version prête), `EtapeInstall` (étape dessinée, la balle sur ce qu'il faut toucher). |
| `discussion/` | `Fil` (la conversation, dessinée à l'envers : elle s'ouvre sur le dernier message), `Bulle`, `Citation` (message auquel on répond), `Glisser` (glisser vers la droite pour répondre), `Etat` (envoyé, reçu, lu), `Saisie`, `MessageSheet` (réagir, répondre, copier, transférer, modifier, épingler, supprimer, qui a lu), `PhotoSheet`, `TransfertSheet`, `SalonSheets` (groupes), `Resultats` (recherche). |
| `equipes/` | `MatchHero` (prochaine rencontre), `Bilan` (place, points, goal-average, bilan), `ClubTable`, `PouleTable` (règle qui départage les ex æquo), `RencontreRow`, `Reponses`, `AlertesBox`, `DispoTiles` (les quatre réponses, partout les mêmes), `DispoSheets`, `Ouvertes` (en vert, les équipes où il peut jouer ; barré, il ne peut pas ; cerné, la sienne), `BrulageViews`, `PrevisionViews`, `Doubles` (paires, chances, écart avec ce qu'annonçaient les points). |
| `fftt/` | `FichePoints`, `FicheSaison`, `Forme` (forme, bête noire, favori, bilan par niveau), `CountBars`, `ChoixJoueur`, `Filtres` et `ScoreVD` (communs aux deux bilans), `Source`. |
| `tournoi/` | `TournoiRow`, `Inscrits`, `AddBar`, `PoolCard`, `MatchRow`, `BracketView`, `TableauView`, `TablesView` (appel des matchs), `ScoreModal` (score sur la table), `Classement`, `PalmaresSheet`. |
| `exercices/` | `Schema` (la table vue de dessus, le joueur en bas ; `isMini` pour une liste), `Echange` (la balle qui suit les coups), `ExerciceRow`, `SeanceSheet`. Les places se disent par rapport au joueur (`constants/exercices.ts`, `utils/echange.ts`) : le dessin d'un gaucher s'en déduit. |
| `carnet/`, `entraide/`, `reprise/`, `essais/` | `CarnetExtrait` (rappel d'une fiche sur une autre page), `TexteSheet` ; `Taches`, `TacheSheet`, `ModeleSheet` ; `ReponseForm`, `CampagneSheet` ; `SeancePick`, `PageSheet`. |
| `traceur/` | `Traceur.web` (calage, analyse, relecture), `Resultats`, `Echanges` (fin probable du point), `Schemas`, `Guide`. |
| `tenue/` | `TenueSvg` (dessin), `Stage` (rotation), `Palette`. |
| `championnat/`, `admin/`, `groupes/`, `seance/`, `criterium/` | Onglets et panneaux de gestion ; `Changes` (aperçu d'un calendrier) sert à la synchronisation et à l'import. |

**Graphiques** : une seule teinte pour une seule série, barres qui partent de zéro, valeur écrite au bout, axe discret,
valeur au toucher. Dessinés avec `View` ou `react-native-svg`, sans bibliothèque de graphiques.

---

## 7. Organisation du code

```text
src/mobile-app/
├── app/            Écrans (routage par fichiers Expo Router)
├── components/     ui/ (briques), puis un dossier par domaine
├── constants/      theme.ts (jetons), config.ts (adresse de l'API), nouveautes.ts (« Quoi de neuf »), emojis.ts,
│                   installation.ts (étapes de la page /installer, de l'affiche et du guide), exercices.ts (bibliothèque)
├── hooks/          Logique et appels au serveur (useApi, useSession, useAccueil, useEquipes, useConversation, usePrives…)
├── types/          Types partagés, alignés sur l'API
└── utils/          Formats (fmt.ts), liens et emojis d'un message (texte.ts), brouillons et envois en attente (envois.ts), carnet (carnet.ts),
                    tracé d'un exercice (echange.ts), vibration, jeton de session, rôles, confirmations, notifications, fichiers,
                    agenda, moteur de l'analyse vidéo (traceur/)
```

* Les écrans n'appellent jamais `fetch` : ils passent par un hook, lui-même sur `useApi.ts` (erreurs, session expirée,
  réveil du serveur).
* Une page qui se rafraîchit seule passe par `usePoll` : il s'arrête dès qu'elle n'est plus au premier plan, pour ne rien
  demander, ni marquer lu, dans la poche de quelqu'un.
* TypeScript strict, aucun `any` nouveau, pas de commentaire évident.
* Une dépendance native impose un nouvel APK : la signaler. Les lots 14 à 17 n'en ajoutent aucune (`expo-font`,
  `react-native-gesture-handler` et le presse-papiers sont déjà dans l'APK 1.2.0).

---

## 8. Qualité, build et déploiement

```powershell
cd src/mobile-app
npx tsc --noEmit
npm run lint
npx expo export --platform web --output-dir <dossier temporaire>
```

Moteur de l'analyse vidéo : banc d'essai `scripts/traceur-essai.ts` (échange simulé, mesures et fin du point comparées à
la vérité ; mode d'emploi en tête du fichier).

**`babel.config.js`** reste limité à `presets: ['babel-preset-expo']`. Ne jamais réintroduire les plugins
`@babel/plugin-transform-class-properties`, `private-methods` ou `private-property-in-object` en mode `loose` : ils
cassaient toute requête réseau sous Hermes (« Cannot assign to read-only property 'NONE' »).

| Profil EAS | Usage | Commande |
| :--- | :--- | :--- |
| `development` | Client de développement | `eas build --profile development --platform android` |
| `preview` | APK distribué au club | `eas build --profile preview --platform android` |
| `production` | Publication (numéro de build automatique) | `eas build --profile production --platform android` |

* Identifiant Android `com.gabrielmorin.pingmaster`, version `1.2.0` (`app.json`). `runtimeVersion` suit cette version :
  un `eas update` (canal `preview`) n'atteint que les APK de la même version ; ne la changer qu'avec un nouvel APK.
* Web (iPhone, ordinateur) : site statique `pingmaster-web` sur Render, reconstruit à chaque push sur `main` qui touche
  `src/mobile-app`.
* Adresse de l'API : `constants/config.ts` (`API_URL`). En développement seulement, `EXPO_PUBLIC_API_URL` la remplace.
