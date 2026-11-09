# Design system et architecture de l'application mobile

| | |
| :--- | :--- |
| **Dossier source** | `src/mobile-app` |
| **Technologies** | React Native 0.81 · Expo SDK 54 · Expo Router 6 · TypeScript 5.9 · Reanimated 4 |
| **Dernière mise à jour** | 9 novembre 2026 (lot 2) |

L'application adopte un **thème sombre unique** (« dark mode sportif ») : contraste élevé pour une lecture confortable dans un gymnase, grandes zones tactiles pour une saisie d'une main en bord de table, chiffres alignés pour les scores et classements.

## Sommaire

1. [Navigation et écrans](#1-navigation-et-écrans)
2. [Couleurs](#2-couleurs)
3. [Typographie, espacements et formes](#3-typographie-espacements-et-formes)
4. [Composants](#4-composants)
5. [Organisation du code](#5-organisation-du-code)
6. [Qualité, build et déploiement](#6-qualité-build-et-déploiement)

---

## 1. Navigation et écrans

La navigation repose sur **Expo Router** (routage par fichiers dans `app/`), avec une barre d'onglets en bas d'écran.

| Onglet / écran | Fichier | Contenu |
| :--- | :--- | :--- |
| **Accueil** | `app/(tabs)/index.tsx` | Nom du club, prochain événement, pointage « Je suis là », fil d'actualités (vestiaire) et agenda. Accès rapide au direct et à la discussion. |
| **Tournoi** | `app/(tabs)/tournoi.tsx` | Liste des tournois, création, inscriptions, poules, saisie des scores, tableau final. |
| **Stats** | `app/(tabs)/stats.tsx` | Classement du club (`GET /classement`, hook `useStats`) : tris Points, Progression ou Assiduité, filtres sexe et catégorie (Jeunes, Seniors, Vétérans), ligne « Points : import du JJ/MM », podium, rangs ex æquo, recherche. Les tris Points et Progression ne listent que les joueurs classés ; ceux hors classement (licence Loisir, non-licencié, sans points) n'apparaissent que dans le tri Assiduité (décision 7 du plan du lot 2). Un appui sur une ligne ou sur le podium ouvre la fiche joueur. |
| **Réglages** | `app/(tabs)/settings.tsx` | Mon compte, confidentialité, préférences, outils (studio maillot, direct, discussion), appel manuel (entraîneur), administration (bureau) ; version de l'app et mise à jour installée (`expo-updates`). |
| Fiche joueur | `app/joueur/[id].tsx` | Ouverte depuis le classement (hook `useFiche`, `GET /joueurs/{id}`). Catégorie, sexe, badges (licence et type seulement s'ils sont visibles, « Non classé »), tuiles points, classement, rang au club et progression de la phase (« depuis le JJ/MM »), graphique en barres `PtsBars` (une barre par phase), assiduité si visible, tournois joués ; « Joueur introuvable » pour une fiche inconnue ou masquée. Remplace l'ancien écran `details/[id]` (lot 2). |
| Bienvenue | `app/bienvenue.tsx` | Connexion et inscription (code club, consentement). |
| Qui es-tu ? | `app/qui.tsx` | Choix de son licencié et de ses enfants, recherche par nom et prénom. |
| Mon compte | `app/compte.tsx` | Profil, licenciés rattachés, déconnexion, suppression du compte. |
| Mot de passe | `app/mdp.tsx` | Changement de mot de passe (obligatoire après un mot de passe temporaire). |
| Administration | `app/admin.tsx` | Onglets selon le rôle : bureau « Liens · Licenciés », admin « Liens · Licenciés · Membres · Club ». L'onglet Licenciés gère l'import du fichier du club et les non-licenciés. |
| Confidentialité | `app/confidentialite.tsx` | Données collectées, finalités, droits ; accessible sans compte. |
| Live & arbitrage | `app/scoreboard.tsx` | Diffusion d'un score en direct (points, sets, service) et suivi des directs du club. |
| Discussion | `app/chat.tsx` | Messagerie du club. |
| Studio maillot | `app/maillot.tsx` | Prototype de personnalisation d'un maillot (couleurs, nom, numéro). Aperçu uniquement, sans sauvegarde à ce stade. |
| Nouvelle annonce / événement | `app/modal.tsx` | Formulaire de publication. |

---

## 2. Couleurs

Toutes les couleurs sont centralisées dans `constants/theme.ts` (objet `C`). Aucun écran ne doit utiliser de code couleur en dur.

| Jeton | Valeur | Usage |
| :--- | :--- | :--- |
| `bgMain` | `#090D16` | Fond principal des écrans |
| `bgCard` | `#121826` | Cartes (poules, annonces, lignes de joueurs) |
| `bgElevated` | `#1C2536` | Surfaces surélevées (modales, champs de saisie, en-têtes) |
| `border` | `#263248` | Bordure fine des cartes |
| `borderFocus` | `#3B82F6` | Bordure d'un champ actif ou d'une carte pressée |
| `divider` | `#1E293B` | Séparateurs (barre d'onglets) |
| `primary` | `#3B82F6` | Bleu compétition : actions principales, onglet actif |
| `accent` | `#06B6D4` | Cyan : indicateurs statistiques secondaires |
| `live` | `#F59E0B` | Ambre : direct, matchs en cours, vainqueur du tournoi |
| `success` | `#10B981` | Vert : victoire, match validé, présence |
| `danger` | `#EF4444` | Rouge : défaite, suppression, erreur |
| `textMain` | `#F8FAFC` | Texte principal |
| `textSub` | `#94A3B8` | Texte secondaire (dates, clubs, sous-titres) |
| `textMuted` | `#64748B` | Texte désactivé, libellé « Exempté » |
| `overlay` | `rgba(3, 6, 12, 0.75)` | Voile derrière les modales |

Chaque couleur d'accent existe aussi en version atténuée à 15 % d'opacité (`primaryMuted`, `accentMuted`, `liveMuted`, `successMuted`, `dangerMuted`) pour les fonds de badges. L'objet `tone` associe ces paires (couleur du texte / fond) aux six tonalités disponibles : `primary`, `accent`, `live`, `success`, `danger`, `muted`.

---

## 3. Typographie, espacements et formes

| Style (`txt`) | Taille | Graisse | Usage |
| :--- | :---: | :---: | :--- |
| `h1` | 24 | 800 | Titre d'écran |
| `h2` | 18 | 700 | Titre de section, nom de tournoi |
| `body` | 15 | 600 | Texte courant, nom de joueur |
| `sub` | 13 | 500 | Texte secondaire |
| `caption` | 12 | 600, majuscules | Libellés, badges |
| `num` | — | — | `fontVariant: ['tabular-nums']` : chiffres de largeur fixe pour les scores, points et classements |

* **Espacements (`sp`)** : grille de 4 px — `xs` 4, `sm` 8, `md` 12, `lg` 16, `xl` 24, `xxl` 32.
* **Rayons (`rad`)** : `sm` 8, `md` 12, `lg` 16, `full` 999 (pastilles).
* **Zone tactile élargie (`hit`)** : 10 px autour des petites icônes.
* **Styles utilitaires (`gs`)** : `fill`, `row`, `between`, `center`.

---

## 4. Composants

### Briques d'interface (`components/ui/`)

| Composant | Rôle |
| :--- | :--- |
| `Screen` | Conteneur d'écran respectant les zones sûres (encoche, barre système). |
| `Header` | En-tête d'écran : sur-titre, titre, bouton retour, actions à droite, contenu additionnel (ex. sélecteur). |
| `Btn` / `IconBtn` | Bouton (variantes `primary`, `secondary`, `ghost`, `danger` ; tailles ; état de chargement) et bouton icône. Animation d'appui (léger rétrécissement). |
| `Card` | Carte standard (`bgCard`, bordure, rayon 16) ; peut être cliquable. |
| `Badge` / `Dot` | Pastille de statut ou de points, avec option clignotante pour le direct. |
| `Input` | Champ de saisie avec libellé, icône et bordure active au focus. |
| `Segmented` | Sélecteur d'onglets internes (ex. Inscrits / Poules / Tableau), avec compteurs. |
| `Sheet` | Panneau modal glissant depuis le bas. |
| `Fab` | Bouton d'action flottant. |
| `Avatar` | Initiales d'un joueur dans une pastille. |
| `Empty` / `Loader` / `LoadState` | États vide, erreur (avec « Réessayer ») et chargement. |
| `Group` / `Row` / `Section` | Liste groupée en carte (réglages, fiche joueur), ligne avec icône, titre de section. |
| `SearchInput` / `MdpInput` / `Toggle` | Champ de recherche, mot de passe masquable, interrupteur. |
| `Notice` / `pull` | Message d'information ou d'erreur ; tirer pour rafraîchir. |

### Composants « tournoi » (`components/tournoi/`)

| Composant | Rôle |
| :--- | :--- |
| `TournoiCard` / `StatusBadge` | Carte d'un tournoi et badge de statut (Inscriptions, Poules, Tableau final, Terminé). |
| `CreateSheet` | Création d'un tournoi (nom, nombre de tables). |
| `Inscrits` / `AddBar` | Liste des inscrits et ajout d'un membre ou d'un invité. |
| `PoolCard` | Classement d'une poule et liste de ses rencontres, par tour. |
| `MatchRow` | Ligne de rencontre ; le vainqueur est mis en évidence en vert. |
| `ScoreModal` | Saisie rapide du score d'un match, avec retour haptique. |
| `BracketView` | Tableau final à défilement horizontal (`1/16` → `Finale`), exempts grisés, vainqueur du tournoi mis en avant. |

### Composants « club » (`components/club/`)

| Composant | Rôle |
| :--- | :--- |
| `PostCard` | Annonce du vestiaire (auteur, date relative, contenu). |
| `EventRow` / `NextEvent` | Événement de l'agenda et encart « prochain événement ». |
| `CheckInCard` / `IdentitySheet` | Pointage « Je suis là » et choix de son identité de joueur. |
| `AppelSheet` | Appel manuel par l'encadrement (présent / absent). |
| `PlayerRow` / `Podium` / `PlayerPicker` | Ligne de classement, podium des trois premiers, sélecteur de joueur. |
| `PtsBars` | Graphique en barres des points par phase (fiche joueur), en simples `View` : hauteurs calculées depuis la plus petite valeur, dernière phase en `primary`, libellés « 26-1 » expliqués sous le graphique. `react-native-chart-kit` a été retiré au lot 2 (`react-native-svg` reste, module natif de l'APK). |
| `LienRow` / `RoleBadge` | Licencié rattaché à un compte, badge de rôle. |
| `ServerStatus` | Indicateur de connexion au serveur. |

### Composants « administration » (`components/admin/`)

| Composant | Rôle |
| :--- | :--- |
| `LiensTab` | Rattachements en attente, à valider ou refuser. |
| `LicenciesTab` / `LicencieSheet` | Dernier import, liste des licenciés (filtres Actifs, Inactifs, Non-licenciés ; recherche par nom ou numéro), alerte des joueurs sans catégorie ; ajout d'un non-licencié et modification d'une fiche (sexe, catégorie, actif ; nom et prénom seulement sans numéro FFTT). Hook `useLicencies`. |
| `ImportSheet` | Import du fichier du club en quatre temps : choix du fichier (`utils/fichier.ts`), aperçu par sections avec rapprochements refusables (« Même personne »), confirmation (bouton `danger` s'il y a des désactivations ; avertissement recalculé par l'app si des refus font dépasser 30 % de désactivations), bilan. Hook `useImport` (dans `useLicencies.ts`). |
| `MembresTab` / `MembreSheet` | Comptes, rôles, désactivation, mot de passe temporaire. |
| `ClubTab` | Informations et code du club. |

Le retour haptique est centralisé dans `utils/hap.ts` (`tap`, `hit`, `ok`, `err`, basé sur `expo-haptics`) et utilisé notamment par la barre d'onglets, la saisie des scores et les confirmations.

---

## 5. Organisation du code

```
src/mobile-app/
├── app/            Écrans (routage par fichiers Expo Router)
├── components/     ui/ (briques génériques), tournoi/, club/, admin/
├── constants/      theme.ts (design system), config.ts (URL de l'API, fréquences de rafraîchissement)
├── hooks/          Logique et appels réseau (useApi, useSession, useStats, useFiche, useLicencies, useTournoi…)
├── types/          Types TypeScript partagés (Joueur, Classement, Fiche, Apercu, Tournoi…)
└── utils/          Formatage (fmt.ts : dates, points, catégories), retour haptique (hap.ts), jeton (jeton.ts),
                    rôles (roles.ts), confirmations (ask.ts), choix et envoi d'un fichier (fichier.ts)
```

Règles suivies :

* **Séparation interface / logique** : les écrans ne font pas d'appel `fetch` ; ils utilisent des hooks (`hooks/`), qui s'appuient tous sur `useApi.ts` (gestion du chargement, des erreurs et des messages renvoyés par l'API).
* **Typage strict** : `npx tsc --noEmit` doit passer sans erreur.
* **Nommage court et explicite**, pas de commentaire superflu.
* **Uniquement les dépendances déjà présentes** dans `package.json`.

---

## 6. Qualité, build et déploiement

### Vérifications avant livraison

```bash
cd src/mobile-app
npx tsc --noEmit     # typage
npx expo lint        # ESLint (configuration Expo)
```

### Configuration Babel (`babel.config.js`)

Configuration Expo standard, **sans aucun plugin** :

```javascript
module.exports = function (api) {
  api.cache(true);
  return {
    presets: ['babel-preset-expo'],
  };
};
```

Ne jamais réintroduire les plugins `@babel/plugin-transform-class-properties`, `private-methods` ou `private-property-in-object` en mode `loose` : ils transformaient une annotation de type de React Native 0.81 (`Event.NONE`) en affectation, et toute requête réseau échouait sous Hermes (« Cannot assign to read-only property 'NONE' »). Ils ont été retirés de `package.json` au lot 2.

### Build Android avec EAS (`eas.json`)

| Profil | Usage | Commande |
| :--- | :--- | :--- |
| `development` | Client de développement | `eas build --profile development --platform android` |
| `preview` | APK de test à distribuer en interne | `eas build --profile preview --platform android` |
| `production` | Version de publication (numéro de build incrémenté automatiquement) | `eas build --profile production --platform android` |

* Identifiant Android : `com.gabrielmorin.pingmaster` · version de l'application : `1.2.0` (`app.json`).
* `runtimeVersion` suit la version de l'application : un `eas update` (canal `preview`) n'atteint que les APK de la même version. Le lot 2 est livré par `eas update` sans changer la version ; ne la modifier qu'avec un nouvel APK.
* L'URL de l'API de production est définie dans `constants/config.ts` (`API_URL`). **En développement seulement** (`__DEV__`), la variable `EXPO_PUBLIC_API_URL` la remplace, par exemple pour essayer la version web contre l'API locale (PowerShell : `$env:EXPO_PUBLIC_API_URL = "http://localhost:8000"; npx expo start --web`) ou un téléphone contre l'ordinateur (`http://192.168.X.X:8000`). Un `eas update` embarque toujours l'adresse de production, même lancé depuis un terminal où la variable est encore définie.
