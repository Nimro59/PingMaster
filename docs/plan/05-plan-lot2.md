# Lot 2 — Licenciés : import et fiches joueurs (plan à valider)

Plan établi le 09/11/2026 à partir de l'analyse du code, de la section « Lot 2 » de `02-specs-jso-tt.md`
et d'une relecture critique. **Aucun code n'est écrit avant ta validation** : réponds aux questions du §11.

## 0. En bref

| | |
| :--- | :--- |
| **Base** | Migration 3 « licencies » : table `points_historique`, journal `imports`, colonne `joueurs.maj_le`. Ajouts seulement, aucune suppression. |
| **Serveur** | Lecture des fichiers dans `licencies.py` (testable sans base). Routes bureau dans `routers/licencies.py`. Lecture pour tous : `GET /classement` et `GET /joueurs/{id}`. API en 1.3.0. |
| **App** | Onglet « Licenciés » dans Administration (choisir le fichier, aperçu, confirmer) ; Classement enrichi ; nouvelle fiche joueur avec graphique en barres. |
| **Natif** | **Aucun nouveau module** : `expo-document-picker` est déjà dans l'APK. Livraison par `eas update`, l'app reste en 1.2.0. |
| **Durée d'un import** | Nombre de requêtes fixe (environ 15), envois groupés : 1 à 2 s pour 60 lignes, critère < 10 s. |

## 1. Le fichier du club

Tableur tenu à la main (pas d'export SPID pour l'instant), gardé hors Git dans `src/backend/donnees_locales/`.
En-têtes : `PRÉNOM`, `NOM`, `NUMÉRO`, `POINTS`, `SEXE`, `CATÉGORIE`, `TYPE`. Formats constatés (sans lire les noms ni les numéros) :

| Colonne | Format |
| :--- | :--- |
| `NUMÉRO` | nombre entier de 5 à 7 chiffres (le numéro de licence) |
| `POINTS` | nombre entier |
| `SEXE` | `H` ou `F` |
| `CATÉGORIE` | libellé long : `Poussin`, `Benjamin 1`, `Minime 2`, `Cadet 2`, `Junior 3`, `Senior`, `Vétéran 40` … `Vétéran 85` |
| `TYPE` | `Compétition` ou `Loisir` |

Un fichier sans colonne de points reste accepté : les nouveaux joueurs n'ont alors **pas de points** (« non classés »),
jamais 500 inventés. Une catégorie absente est traitée comme celle d'un mineur (§5.3) ; le bureau peut la compléter dans l'app.
Un export SPID pourra remplacer ce tableur plus tard sans changement de code : ses intitulés sont aussi reconnus.

## 2. Base de données — migration 3 « licencies »

| Élément | Contenu |
| :--- | :--- |
| `joueurs.maj_le` | Date (AAAA-MM-JJ) de la dernière modification par import ou à la main. |
| `points_historique` | `id`, `club_id`, `joueur_id` (→ `joueurs`), `date` (texte AAAA-MM-JJ), `points` (`DOUBLE PRECISION` sous PostgreSQL), `source` (`import` / `fftt`). Une ligne au plus par joueur, jour et source (index unique). |
| `imports` | Journal : date, auteur, nombre de lignes, nouveaux, modifiés, rapprochés, réactivés, désactivés, erreurs. **Ni nom de fichier ni contenu.** Auteur remis à vide si son compte est supprimé. |
| Reprise | Licences vides → vide réel ; vocabulaire `type_licence` ramené à `competition`, `loisir`, `non_licencie` (ancien `loisir` → `non_licencie`, `promotionnelle` → `loisir`, `traditionnelle` → `competition`). |

- Ajout de `executemany` au curseur PostgreSQL de `database.py` (envois groupés, avec la même reconnexion que `execute`).
- La licence reste unique au niveau national (numéros FFTT) ; l'unicité par club attendra le multi-club.
- Les joueurs ne sont **jamais supprimés** : présences, tournois et rattachements y font référence.

## 3. Lecture du fichier (`licencies.py`)

**Formats** : `.xlsx` (première feuille) et `.csv`. Un vieux `.xls` est refusé avec un message clair
(« enregistre-le en .xlsx ou en CSV »). Le type est reconnu par le contenu, pas par l'extension.

| Règle | Détail |
| :--- | :--- |
| Encodage CSV | UTF-8 avec ou sans marque en tête, sinon Windows-1252 (Excel FR). |
| Séparateur CSV | `;` ou `,` : on garde celui qui reconnaît le plus d'en-têtes. |
| Ligne d'en-tête | Cherchée dans les 15 premières lignes (les lignes de titre au-dessus sont ignorées). |
| Colonnes reconnues | Sans tenir compte des accents, majuscules et espaces : **licence** (`N° licence`, `Licence`, `Numéro`, `NUMÉRO`…), **nom**, **prénom**, **sexe** (`Sexe`, `Civilité` : M., Mme, Mlle…), **catégorie**, **points** (`Points`, `Pts`, `Points mensuels`, `Points licence`…), **classement** (`Clt`), **type de licence**, **date de naissance** (sert seulement à calculer la catégorie, **jamais stockée**). Repli : une colonne dont 90 % des cases ont 5 à 9 chiffres est prise pour la licence. |
| Colonnes ignorées | Adresse, téléphone, e-mail, certificat médical… listées dans l'aperçu pour que tu voies qu'elles **ne sont pas** importées. |
| Licence | Toujours du texte ; `712345` (Excel) et `0712345` (CSV) désignent le même joueur. |
| Points | « 1 234,5 » accepté ; `NC` ou vide = pas de valeur ; hors 100–4 000 = avertissement et champ ignoré. Si seul le classement est donné : points estimés (`clt × 100`) avec avertissement, jamais inscrits dans l'historique. |
| Valeur invalide d'un champ secondaire | Avertissement, **seul ce champ est ignoré** ; la ligne reste importée. |
| Erreurs de ligne | Licence absente ou illisible, licence en double (« déjà présente ligne N »). |
| Limites | 1 Mo, 2 000 lignes, contrôle anti « fichier piégé » sur le xlsx. Messages génériques : aucune valeur du fichier dans les journaux du serveur. |

## 4. Import : aperçu puis application

`POST /admin/licencies/import` (bureau et admin). Aucun état sur le serveur : l'app envoie le fichier une première fois
en **aperçu**, puis le **renvoie** pour l'appliquer. Le fichier n'est jamais écrit sur disque ni conservé.

**Rattachement de chaque ligne à un joueur :**

1. **Par numéro de licence** : le joueur est mis à jour, et réactivé s'il était inactif.
2. **Sinon, par nom et prénom**, avec un joueur existant **sans licence** (un essai devenu licencié, un enfant déjà rattaché
   à un parent) : il garde son identifiant, ses présences et ses rattachements, et reçoit sa licence.
   Ces « rapprochés » sont montrés à part dans l'aperçu, et **tu peux en refuser un** (il devient alors un nouveau joueur).
   En cas d'homonymes, rien n'est rapproché : ligne en erreur.
3. **Sinon, nouveau joueur.**
4. **Absents** : un licencié actif dont la licence ne figure **nulle part** dans le fichier (lignes en erreur comprises)
   passe inactif, jamais supprimé. Les non-licenciés ne sont jamais touchés. Au-delà de 30 % de désactivations : avertissement.
5. **Une case vide n'efface jamais** une valeur existante : réimporter le même fichier donne **0 modification**.

**Historique des points** : une ligne quand les points viennent d'une vraie colonne de points, pour un nouveau joueur,
un changement de points, ou un joueur sans historique. Deux imports le même jour : une seule ligne.

**Sécurité de l'application** : une « empreinte » des changements est calculée à l'aperçu et revérifiée à l'application.
Si la base a changé entre-temps (autre import), réponse 409 « relance l'aperçu », rien n'est écrit.
Tout se fait en **une seule transaction** ; en cas d'erreur, rien n'est modifié.

**Aperçu renvoyé** : résumé chiffré, puis listes nouveaux / modifiés (avec « avant → après ») / rapprochés / réactivés /
absents / erreurs (avec numéro de ligne), avertissements, colonnes lues et ignorées.

## 5. Autres routes et règles

### 5.1 Routes

| Route | Qui | Rôle |
| :--- | :--- | :--- |
| `GET /admin/licencies` | bureau | Tous les joueurs (inactifs compris), dernier import, nombre de joueurs sans catégorie. |
| `POST /admin/licencies` | bureau | Ajout d'un non-licencié (nom, prénom, sexe, catégorie). Homonyme : demande de confirmation. |
| `PATCH /admin/licencies/{id}` | bureau | Sexe, catégorie et actif pour tous ; nom et prénom pour les non-licenciés (les licenciés sont tenus par l'import). |
| `GET /classement` | membre | Joueurs actifs triés par points, classement (`max(5, points/100)`), progression de la phase, assiduité selon §5.3. |
| `GET /joueurs/{id}` | membre | Fiche : catégorie, points, classement, rang au club, progression, historique (graphique), assiduité, tournois joués. Équipes : vide jusqu'au lot 5. |

### 5.2 Phases et progression

- Phase 1 du 01/07 au 31/12, phase 2 du 01/01 au 30/06 (question 2). La table des phases arrivera au lot 5.
- **Progression** = points actuels − points de référence. La référence est la dernière valeur avant le début de la phase,
  sinon la première valeur dans la phase ; l'app affiche alors « depuis le JJ/MM » (cas du premier import en cours de phase).
- « Meilleure progression » : tri par progression, parmi les joueurs classés.

### 5.3 Qui voit quoi (RGPD, mineurs)

| Donnée | Autres membres | Soi / parent rattaché | Entraîneur | Bureau, admin |
| :--- | :---: | :---: | :---: | :---: |
| Nom, prénom, catégorie, points, classement, progression, tournois | ✓ | ✓ | ✓ | ✓ |
| Assiduité d'un adulte | ✓ | ✓ | ✓ | ✓ |
| Assiduité d'un **mineur** ou d'une catégorie inconnue | ✗ | ✓ | ✓ | ✓ |
| N° et type de licence | ✗ | ✓ | ✗ | ✓ |
| Fiche d'un joueur inactif | ✗ | ✓ | ✗ | ✓ |

Une seule fonction décide de ces champs pour **toutes** les routes, y compris `GET /joueurs` et `GET /joueur/{nom}`,
qui renvoient aujourd'hui les numéros de licence à tout le monde (fuite corrigée).

Limite assumée (réalisation) : le type Loisir reste devinable par un membre, puisqu'un joueur Loisir est absent du
classement par points et marqué « Non classé » sur sa fiche (conséquence directe de la décision 7).

### 5.4 Saisie de match libre

`POST /match` modifie les mêmes points que l'import. Le bouton « Saisir un match » disparaît de l'app (spec §5) ;
la route reste jusqu'au lot 7 (calculateur de points).

## 6. App

| Élément | Contenu |
| :--- | :--- |
| `useApi.ts` | Envoi d'un fichier (`FormData`) en plus du JSON. |
| `utils/fichier.ts` | Choix du fichier (`expo-document-picker`, tous types acceptés car Android grise parfois les CSV), préparation de l'envoi, refus au-delà de 1 Mo. |
| `hooks/useLicencies.ts` | Liste, import (aperçu → application), formulaire non-licencié. |
| Administration | Onglets selon le rôle : bureau « Liens · Licenciés », admin « Liens · Licenciés · Membres · Club ». |
| Onglet Licenciés | Dernier import, « Importer un fichier », « Ajouter un non-licencié », recherche, filtre Actifs / Inactifs / Non-licenciés, compteur « sans catégorie ». |
| Feuille d'import | ① choix du fichier (message « réveil du serveur » si lent) ② aperçu par sections, rapprochements refusables ③ confirmation (en rouge s'il y a des désactivations) ④ bilan. « La liste est déjà à jour » si rien ne change. |
| Classement | Une seule requête `GET /classement` ; tris points / progression / assiduité ; filtres sexe et catégorie ; « Points : import du JJ/MM » ; podium. |
| Fiche joueur `joueur/[id]` | Tuiles points, classement, rang, progression ; graphique en barres (simples `View`, une barre par phase) ; assiduité si visible ; tournois. Remplace l'ancien écran `details/[id]`. |
| « Qui es-tu ? » | Recherche par nom et prénom (plus de numéros de licence pour les membres). |
| Confidentialité, Réglages | Texte RGPD à jour ; date de la mise à jour installée (pratique pour vérifier qu'un `eas update` est arrivé). |

Les points vides (« non classé ») sont gérés partout : tri, affichage, podium.

## 7. Tests ajoutés à `tests/test_api.py` (SQLite et PostgreSQL)

Fichiers de test **fabriqués dans le test**, avec des noms et numéros inventés ; ton vrai fichier n'est jamais utilisé.

- **Migration** : version 3, nouvelles tables et colonnes, deux passages sans effet.
- **Lecture** : CSV `;` et `,`, UTF-8 avec et sans marque, Windows-1252, XLSX fabriqué en mémoire, **en-têtes `PRÉNOM / NOM / NUMÉRO`**,
  lignes de titre, colonne licence absente, « Prénom » non confondu avec « Nom », zéros de tête, doublons, `.xls` refusé,
  « 1 234,5 », `NC`, sexe et catégories, dates limites des phases.
- **Import** : aperçu sans écriture ; application ; **ré-import = 0 modification et aucune ligne d'historique** ;
  absents inactifs ; ligne en erreur qui ne désactive pas son joueur ; réactivation ; rapprochement par nom
  (rattachements conservés) ; refus d'un rapprochement ; homonymes ; empreinte périmée → 409 ; fichier trop gros → 413 ;
  fichier sans points → points vides ; 60 lignes en moins de 10 s.
- **Droits** : membre et entraîneur refusés (403), bureau et admin acceptés, sans connexion 401.
- **Visibilité** : licences invisibles pour un membre sur toutes les routes ; assiduité d'un mineur masquée sauf parent,
  entraîneur, bureau ; fiche d'un inactif.

## 8. Modules, dépendances, nettoyage

- **Aucun module natif.** Côté serveur : `defusedxml` (version fixée, protège la lecture xlsx).
  Réalisation : `expo-file-system` 19.0.23 est déclaré (version exacte) pour effacer la copie du fichier importé ;
  son code natif était déjà dans l'APK 1.2.0, embarqué par `expo` (vérifié dans l'APK) : pas de nouvel APK.
- Retrait des plugins Babel devenus inutiles de `package.json` (ceux de la panne Hermes).
- Retrait de `beautifulsoup4` / `soupsieve`, qui ne servaient qu'à `scraper.py`.
- `src/backend/main.py` et `src/backend/joueurs_data.json`, encore suivis par Git (ancien script et fiches de joueurs) : retrait (question 9).
- `importer_joueurs.py` et `scraper.py` restent hors Git ; tu pourras les supprimer de ton PC après le premier import réussi.

## 9. Ordre de travail (backend et tests d'abord)

1. Migration 3, `executemany`, tests de migration.
2. Règles FFTT (catégories, phases, mineurs) dans `fftt.py`, lecture des fichiers dans `licencies.py`, tests de lecture.
3. Calcul des différences (rapprochement, absents, historique, empreinte), tests.
4. Routes d'import et des non-licenciés, tests d'import et de droits (deux moteurs).
5. Classement, fiche, visibilité sur toutes les routes, tests.
6. Nettoyage, version API 1.3.0, docs (`architecture_bdd.md`, `api_endpoints.md`), `CHANGELOG.md`.
7. App : envoi de fichier, types, onglet Licenciés et feuille d'import.
8. App : classement, fiche joueur, « Qui es-tu ? », Confidentialité, Réglages.
9. Vérifications (tests, `tsc`, `lint`), essai complet **sur le web contre l'API locale**, puis un commit local
   `feat: lot 2 — licenciés, import et fiches joueurs`. Pas de push.

## 10. Livraison, essais, retour arrière

- **Essais avant mise en ligne** : `config.ts` accepte une adresse d'API de test
  (`EXPO_PUBLIC_API_URL`, la production restant la valeur par défaut). L'app web est essayée contre l'API locale
  avec des fichiers inventés. **En production, uniquement ton vrai fichier**, toujours en aperçu d'abord.
- **Mise en ligne** : tu pousses (Render passe en 1.3.0 et applique la migration 3), puis
  `eas update --branch preview --message "Lot 2 : licenciés et fiches joueurs"`, sans toucher à `app.json`.
- **Sur le téléphone** : import du vrai fichier (aperçu, application, ré-import = « déjà à jour ») ;
  classement ; fiche ; ajout d'un non-licencié ; rattachement parent/enfant et pointage (tests reportés du lot 1) ;
  compte membre sans numéros de licence.
- **Retour arrière** : app → `eas update:republish` de la mise à jour précédente ; API → « Rollback » sur Render
  (sans risque : la migration 3 ne fait qu'ajouter).

## 11. Décisions de Gabriel (09/11/2026)

1. **Source** : tableur du club rempli à la main (§1) ; un export SPID sera demandé plus tard au club ou à la ligue.
2. **Phases** : 01/07–31/12 et 01/01–30/06 (modifiable plus tard dans `fftt.py`).
3. **Types de licence** : le club n'a que `Compétition` et `Loisir`. Vocabulaire : `competition`, `loisir`,
   `non_licencie` (personne sans licence : parent, essai). Toute autre valeur du fichier : avertissement, champ ignoré.
4. **Ligne sans numéro de licence** : erreur de ligne ; ajout à la main comme non-licencié.
5. **Visibilité** : comme le §5.3, y compris dans l'onglet Classement actuel.
6. **Match libre** : bouton retiré dès le lot 2, route conservée jusqu'au lot 7.
7. **Classement par points** : sans les non-licenciés ni les licences Loisir ; ils restent dans le tri par assiduité.
8. **Désactivations massives** : avertissement au-delà de 30 %, pas de blocage.
9. **`main.py` et `joueurs_data.json`** : retirés du suivi Git.
10. **Joueurs inactifs (RGPD)** : anonymisation après **3 saisons** sans licence, à coder au lot 7.
