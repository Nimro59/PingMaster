# PingMaster — Version J.S. Ouroux TT

Spécifications de la version « club unique », à réaliser lot par lot avec Claude Code.
Prérequis : `docs/plan/01-remise-en-ordre.md` terminé (correctifs du 28/10 en prod, dépôt nettoyé).

---

## 1. Objectif et principes

**Objectif** : une application que **tout le club J.S. Ouroux TT** utilise chaque semaine — joueurs, parents des jeunes,
capitaines, entraîneurs, bureau — pour les entraînements, le championnat par équipes, les tournois internes et la vie du club.
L'ouverture aux autres clubs viendra après.

**Club** (à saisir dans l'écran d'administration au premier lancement, pas en dur dans le code) :

| Champ | Valeur |
| :--- | :--- |
| Nom | J.S. Ouroux TT |
| N° d'affiliation FFTT | 02710041 *(relevé sur un annuaire en ligne, à confirmer)* |
| Salle | Salle G. Dangin, complexe communal, 25 rue Gaillard, 71370 Ouroux-sur-Saône |

**Principes**

1. **Tout en base, rien d'important dans le téléphone** : rôles, clubs, identité passent par le compte, plus par `AsyncStorage`.
2. **Un club, mais un modèle prêt pour plusieurs** : chaque table « club » porte `club_id` (valeur 1). Aucun sélecteur de club dans l'interface.
3. **Gratuit** pour le club : Render (API), Neon (base), Expo/EAS (builds, push), GitHub Actions (tâches planifiées).
4. **Un seul nouvel APK** au lot 1 (tous les modules natifs d'un coup), puis tout le reste en `eas update`.
5. **Aucune donnée simulée en production** (plus de faux matchs WTT, plus de clubs de démonstration).
6. **RGPD dès le départ** : données minimales, consentements, suppression de compte, vigilance sur les mineurs.
7. **Chaque lot se termine par** : tests backend à jour, `tsc` et `lint` OK, doc `docs/` mise à jour, APK ou `eas update` livré.

---

## 2. Rôles et droits

Un compte a **un rôle de base** ; être capitaine se règle **par équipe** ; un compte peut être relié à **plusieurs licenciés** (un parent et ses enfants).

| Action | Membre | Entraîneur | Bureau | Admin |
| :--- | :---: | :---: | :---: | :---: |
| Lire annonces, agenda, équipes, résultats, tournois | ✓ | ✓ | ✓ | ✓ |
| Pointer sa présence / celle de ses enfants, donner ses dispos | ✓ | ✓ | ✓ | ✓ |
| Écrire dans la messagerie (canaux autorisés) | ✓ | ✓ | ✓ | ✓ |
| Corriger les présences, annuler une séance, notes de séance | | ✓ | ✓ | ✓ |
| Publier une annonce, créer un événement | | ✓ | ✓ | ✓ |
| Organiser un tournoi interne | | ✓ | ✓ | ✓ |
| Gérer équipes et calendrier du championnat | | | ✓ | ✓ |
| Composer une équipe, saisir un résultat | capitaine de l'équipe | | ✓ | ✓ |
| Importer les licenciés, valider les rattachements | | | ✓ | ✓ |
| Gérer les comptes, rôles, code club, réglages du club | | | | ✓ |

Premier admin : le compte inscrit avec l'e-mail défini dans la variable Render `ADMIN_EMAIL` devient admin automatiquement.

---

## 3. Lots, dans l'ordre de réalisation

| Lot | Contenu | Nouvel APK ? |
| :---: | :--- | :---: |
| 1 | Socle club unique, comptes et rôles, restructuration du backend | **Oui** (le seul) |
| 2 | Licenciés : import de fichier, fiches joueurs | Non |
| 3 | Notifications push (infrastructure + premiers déclencheurs) | Non |
| 4 | Entraînements et présences | Non |
| 5 | Championnat par équipes | Non |
| 6 | Tournoi interne complet | Non |
| 7 | Vie du club (compléments) | Non |
| 8 | Accès iPhone (version web) et diffusion au club | Non |
| 9 | Analyse vidéo de la balle (traceur) | Non |
| 10 | Données FFTT : socle Smartping et joueurs | Non |
| 11 | Données FFTT : championnat par équipes | Non |
| 12 | Données FFTT : critérium fédéral | Non |
| 13 | Données FFTT : tout le reste de l'API | Non |
| 14 | Refonte visuelle, analyse des matchs, messages privés | Non |
| Fin | Rattrapage des corrections relevées à l'usage (§7) | Non |

---

### Lot 1 — Socle club unique, comptes et rôles

**But** : chaque membre a un compte rattaché à J.S. Ouroux TT ; le serveur connaît qui fait quoi.

**Backend — restructuration**

- `api.py` reste le point d'entrée (la commande Render ne change pas) mais n'inclut plus que des routeurs :
  `routers/auth.py`, `club.py`, `joueurs.py`, `presences.py`, `vestiaire.py`, `evenements.py`, `tournois.py`, `chat.py`, `lives.py`.
- Migrations versionnées : table `schema_version` + liste numérotée de migrations appliquées une seule fois (remplace la liste `MIGRATIONS` tentée à chaque démarrage).
- Dépendances : `PyJWT`, `bcrypt` (ou `argon2-cffi`), `python-multipart` (formulaires), `openpyxl` (lot 2).
- Variables Render : `JWT_SECRET`, `ADMIN_EMAIL`.

**Données**

| Table | Colonnes principales |
| :--- | :--- |
| `club` | id, nom, numero_affiliation, ville, salle_nom, salle_adresse, code_invitation_hash, cree_le |
| `utilisateurs` | id, club_id, email (unique), mdp_hash, prenom, nom, role (`membre`/`entraineur`/`bureau`/`admin`), actif, cree_le, derniere_connexion |
| `utilisateur_joueurs` | utilisateur_id, joueur_id, lien (`moi`/`enfant`), statut (`en_attente`/`valide`) |
| `joueurs` (existante) | + club_id, actif, sexe, categorie, type_licence (`competition`/`loisir`/`non_licencie` depuis le lot 2 ; `traditionnelle`/`promotionnelle`/`loisir` au lot 1, convertis par la migration 3) |
| toutes les tables « club » | + `club_id INTEGER DEFAULT 1` (posts, evenements, presences, tournois, messages, matchs…) |

**API**

| Route | Rôle |
| :--- | :--- |
| `POST /auth/inscription` | e-mail, mot de passe, prénom, nom, **code club** → compte `membre` |
| `POST /auth/connexion` | renvoie un jeton JWT (durée 30 jours) |
| `GET /moi` | profil, rôle, licenciés rattachés, équipes |
| `POST /moi/joueurs` | demander le rattachement à un ou plusieurs licenciés (soi, ses enfants) |
| `DELETE /moi` | supprimer son compte (et ses données personnelles) |
| `GET /admin/utilisateurs`, `PATCH /admin/utilisateurs/{id}` | lister, changer le rôle, désactiver |
| `POST /admin/rattachements/{id}/valider` | valider ou refuser un rattachement |
| `POST /admin/utilisateurs/{id}/mdp-temporaire` | réinitialiser un mot de passe oublié |
| `GET/PUT /admin/club`, `POST /admin/club/code` | réglages du club, nouveau code d'invitation |

Toutes les routes existantes passent derrière l'authentification ; celles qui écrivent vérifient le rôle (tableau du §2).
Limiter les tentatives de connexion (par exemple 10 par quart d'heure et par adresse IP).

**Application**

- Écrans : Bienvenue (connexion / inscription avec code club), « Qui es-tu ? » (choisir son nom, ajouter ses enfants),
  Réglages → Mon compte (déconnexion, suppression), Réglages → Administration (membres, rôles, rattachements en attente, code club, infos du club).
- `useApi.ts` ajoute l'en-tête `Authorization` ; une réponse 401 renvoie à l'écran de connexion.
- Jeton stocké avec `expo-secure-store` (repli `localStorage` sur la version web).
- **À supprimer** : `ClubSheet`, le sélecteur de club, la liste `DEMO`, `ADMIN_CODE = 'PING'`, les clés `mesClubs`, `activeClubId`, `isAdmin`, `monJoueurId`.
- Écran « Confidentialité » : données collectées, finalités, contact, suppression du compte.

**Modules natifs à installer dans ce lot** (un seul APK) :
`expo-secure-store`, `expo-notifications`, `expo-device`, `expo-document-picker`, `expo-updates` (si pas fait à l'étape 8 du guide).

**Critères d'acceptation**

- [x] Sans jeton, toute route (sauf `/`, `/auth/*`) répond 401 ; un membre qui tente de publier une annonce reçoit 403. Depuis, les pages de la FFTT sans compte (`/public/*`) se sont ajoutées aux exceptions : liste `PUBLIQUES` de `tests/test_api.py`.
- [x] Un mauvais code club est refusé ; le code peut être changé par l'admin.
- [x] Un parent rattaché à deux enfants peut pointer et donner des dispos pour chacun.
- [x] Plus aucune donnée de rôle ou de club dans `AsyncStorage`.
- [x] Tests : inscription, connexion, droits par rôle, rattachement, suppression de compte.

Critères relus un par un dans le code et les tests le 22/12/2026.

---

### Lot 2 — Licenciés : import et fiches joueurs

**But** : la liste des joueurs du club vient d'un fichier, sans saisie à la main (en attendant l'API FFTT).

- **Import** (bureau/admin) : fichier CSV ou Excel (tableur du club ; un export SPID est aussi reconnu), choisi avec `expo-document-picker`.
  - Reconnaissance souple des colonnes : licence, nom, prénom, sexe, catégorie, points ou classement, type de licence.
  - CSV : séparateur `;` ou `,`, encodage UTF-8 ou Windows-1252.
  - `POST /admin/licencies/import?simulation=true` → aperçu : nouveaux, modifiés, rapprochés par le nom, absents du fichier, lignes en erreur.
  - Confirmation → application : création/mise à jour par numéro de licence ; les absents passent `actif = false` (jamais supprimés).
  - Le fichier n'est **pas** conservé sur le serveur.
- **Historique des points** : table `points_historique` (joueur_id, date, points, source `import`/`fftt`), alimentée à chaque import.
- **Types de licence** : `competition`, `loisir`, `non_licencie`. Le club n'a que des licences Compétition et Loisir ;
  `non_licencie` désigne une personne sans licence (parent, essai). Toute autre valeur du fichier : avertissement, champ ignoré.
- **Non-licenciés** (essais, parents) : ajout manuel par le bureau, `type_licence = non_licencie`. Une ligne du fichier sans numéro
  de licence est une ligne en erreur : la personne s'ajoute à la main comme non-licencié.
- **Fiche joueur** : catégorie, points actuels, progression par phase (graphique), équipe(s), assiduité, tournois joués.
- **Classement du club** par points + « meilleure progression » de la phase. Sans les licences Loisir ni les non-licenciés,
  qui restent dans le tri par assiduité.
- **Phases** : phase 1 du 01/07 au 31/12, phase 2 du 01/01 au 30/06 (modifiables dans `fftt.py` en attendant la table des phases du lot 5).
- **Visibilité** (RGPD, mineurs), une seule règle pour toutes les routes et tous les écrans, y compris le classement :
  numéro et type de licence visibles du bureau, de l'admin, du joueur et de ses parents rattachés ;
  assiduité d'un mineur (ou de catégorie inconnue) visible seulement de l'encadrement, du joueur et de ses parents ;
  fiche d'un joueur inactif visible seulement du bureau, de l'admin, du joueur et de ses parents.
- **Match libre** : le bouton « Saisir un match » disparaît de l'app dès ce lot ; la route `POST /match` reste jusqu'au lot 7.
- **Désactivations massives** : avertissement dans l'aperçu au-delà de 30 % de licenciés absents, sans blocage.
- Retirer `importer_joueurs.py` de l'usage (il reste dans `donnees_locales/`, hors Git).

Décisions de Gabriel du 09/11/2026 : `docs/plan/05-plan-lot2.md`, §11.

**Critères** : import d'un fichier de 60 lignes en moins de 10 s ; ré-import du même fichier = 0 modification ; tests du parseur (CSV `;`, CSV `,`, XLSX, colonnes manquantes).

---

### Lot 3 — Notifications push

**But** : prévenir les bonnes personnes au bon moment, sans qu'elles aient à ouvrir l'app.

- **Infrastructure**
  - `expo-notifications` ; projet Firebase (gratuit) et clé FCM v1 déposée dans les identifiants EAS (`eas credentials`).
  - Tables `appareils` (utilisateur_id, expo_token, plateforme, actif, maj_le) et `preferences_notif` (utilisateur_id, categorie, active).
  - Service backend `notifier(utilisateurs, titre, corps, lien)` via l'API Expo Push (envois groupés par 100 ; jeton invalide → `actif = false`).
  - Appui sur une notification → ouverture de l'écran concerné (lien Expo Router).
- **Tâches planifiées gratuites** : un workflow GitHub Actions quotidien (par exemple 18 h) appelle `POST /taches/quotidiennes`
  avec un en-tête secret (`TASKS_TOKEN`, stocké dans les secrets GitHub et dans Render). Il réveille aussi le serveur.
- **Déclencheurs de ce lot** : annonce marquée importante, nouveau message (canal suivi, mention `@`), événement créé, modifié ou annulé.
- **Réglages → Notifications** : activer ou couper chaque catégorie.

**Critères** : un membre reçoit l'annonce importante en moins d'une minute ; couper une catégorie stoppe ses envois ; aucune notification aux comptes désactivés.

---

### Lot 4 — Entraînements et présences

**But** : savoir qui vient, sans faire l'appel, et suivre l'assiduité.

| Table | Colonnes principales |
| :--- | :--- |
| `groupes` | id, club_id, nom (ex. Jeunes, Adultes compétition, Loisirs) |
| `joueur_groupes` | joueur_id, groupe_id |
| `creneaux` | id, groupe_id, jour_semaine, heure_debut, heure_fin, lieu, entraineur_id, saison, actif |
| `seances` | id, creneau_id (vide si séance ponctuelle), date, heure_debut, statut (`prevue`/`annulee`), motif_annulation, notes |
| `presences` (refondue) | seance_id, joueur_id, statut (`present`/`absent_prevenu`/`absent`/`blesse`), motif, pointe_par, pointe_le |

- Séances générées automatiquement à partir des créneaux (8 semaines à l'avance) ; fermetures en lot (vacances, salle indisponible).
- **Pointage « Je suis là »** : seulement pour les séances du jour de ses groupes, de 30 min avant à 2 h après le début ; un parent pointe pour ses enfants.
- **Absence prévenue** avant la séance, avec motif (blessure, malade, école/travail, indisponible, autre + texte).
- **Vue entraîneur** : présents, absents prévenus, sans réponse ; corrections ; notes de séance (contenu travaillé).
- **Annulation d'une séance** → notification au groupe.
- **Stats** : taux par joueur (saison, 30 derniers jours), évolution mensuelle, par groupe, répartition des motifs ; export CSV pour le bureau.
- Migration : reprendre les présences existantes (table actuelle `presences` par date) dans des séances ponctuelles.

**Critères** : pointer est impossible hors fenêtre ; les stats d'un joueur ne comptent que les séances de ses groupes ; tests de génération des séances.

---

### Lot 5 — Championnat par équipes

**But** : le cœur de la vie du club — dispos, compositions, convocations, déplacements, résultats.

| Table | Colonnes principales |
| :--- | :--- |
| `saisons` / `phases` | libellé (2026-2027), phase 1 ou 2, dates |
| `equipes` | id, phase_id, numero (Ouroux 1, 2…), division (ex. R3, D1…), poule, nb_joueurs (configurable), capitaine_id |
| `equipe_joueurs` | equipe_id, joueur_id, titulaire |
| `rencontres` | id, equipe_id, journee, date, heure, domicile, adversaire, lieu, adresse, statut (`prevue`/`reportee`/`jouee`), score_pour, score_contre, compte_rendu |
| `disponibilites` | rencontre_id, joueur_id, statut (`dispo`/`indispo`/`incertain`), commentaire, maj_le |
| `compositions` | rencontre_id, joueur_id, position, statut (`convoque`/`confirme`/`decline`) |
| `covoiturages` / `passagers` | rencontre_id, conducteur_id, places, heure et lieu de rendez-vous ; passagers inscrits |

**Parcours**

1. Le bureau saisit les équipes et le calendrier de la phase (formulaire, ou import CSV).
2. Chaque joueur donne ses dispos pour toutes les journées en un écran ; rappels push à J-7 et J-3 pour ceux qui n'ont pas répondu.
3. Le capitaine voit le tableau des dispos de son équipe **et** des joueurs disponibles des autres équipes ; il compose.
4. Publication de la compo → notification aux convoqués, qui confirment ou déclinent ; le capitaine est prévenu d'un refus.
5. Jour J : adresse avec lien d'itinéraire, covoiturage, rappel la veille.
6. Le capitaine saisit le score (et un compte rendu) → publication automatique « Résultats du week-end » dans les annonces, une fois toutes les équipes saisies.
7. Classement de poule : saisi à la main en attendant les données FFTT.

**Contrôles réglementaires** (avertissements au capitaine, jamais de blocage) : joueur « brûlé », nombre de mutés et d'étrangers,
joueur déjà aligné le même jour dans une autre équipe. **Règles exactes à valider par Gabriel (JA1) sur les règlements sportifs FFTT et régionaux en vigueur**,
puis paramétrées dans une table de règles plutôt qu'écrites en dur.

**Officiels** : liste des arbitres et juges-arbitres du club ; désignation pour les rencontres à domicile si nécessaire.

**Écran** : nouvel onglet « Équipes » (mes équipes, prochaine rencontre, dispos à donner, résultats).

Décisions de Gabriel du 12/11/2026 et règles validées : `docs/plan/08-plan-lot5.md`.

**Critères** : une journée complète (dispos → compo → convocation → résultat) se fait entièrement dans l'app ; tests des contrôles réglementaires sur des cas types.

---

### Lot 6 — Tournoi interne complet

**Déjà fait (28/10)** : poules de 3-4, mini-classement FFTT, tableau avec têtes de série et exempts, qualification et passage au tour suivant automatiques, statut « terminé ».

**À ajouter**

1. **Tableau à places intégral** (option) : les perdants continuent dans des tableaux de classement (3-4, 5-8, 9-16…) ; **chaque participant obtient une place finale**.
2. **Consolante** (option) pour les non-qualifiés des poules.
3. **Formats** : simple ou double (paires) ; 3 ou 5 manches gagnantes ; tournoi **à handicap** (points d'avance selon l'écart de points, barème réglable).
4. **Gestion des tables** : file des matchs prêts (deux joueurs libres), attribution automatique de la prochaine table libre, écran « Appel des matchs » (Table 3 : A contre B), table libérée à la saisie du score, arbitre proposé (usage du club, réglable).
5. **Inscriptions** par les membres eux-mêmes jusqu'à la clôture ; invités ajoutés par l'organisateur.
6. **Scores par manche** (11-8, 9-11…) en option, pour départager aux manches puis aux points.
7. **Fin de tournoi** : classement final, publication automatique dans les annonces, palmarès et historique des tournois.
8. Un match de tableau peut être diffusé en direct (scoreboard).

**Critères** : un tournoi de 14 joueurs en mode « tous classés » donne 14 places distinctes ; tests sur 3 à 40 joueurs, avec et sans exempts.

---

### Lot 7 — Vie du club : ce qui rend l'app indispensable

Priorités proposées : **P1** = à faire dans ce lot, **P2** = ensuite, **P3** = si le temps le permet.

| Prio | Fonction | Détail |
| :---: | :--- | :--- |
| P1 | Accueil « Aujourd'hui » | Prochaine séance + bouton pointer, prochaine rencontre de mon équipe + ma dispo, annonces non lues, « à faire » (dispo à donner, convocation à confirmer) |
| P1 | Agenda du club | AG, repas, galette, stages, portes ouvertes ; réponse « je viens » (+ accompagnants) ; rappel ; export vers le calendrier du téléphone (.ics) |
| P1 | Messagerie par canaux | Canaux automatiques : Général, un par équipe, Entraîneurs, Bureau, Parents des jeunes ; messages épinglés ; mentions `@` |
| P1 | Annonces améliorées | Catégories (bureau, sportif, jeunes), épinglage, « importante » = push |
| P1 | Confidentialité et droit à l'image | Consentements, en particulier pour les photos de mineurs |
| P1 | Anonymisation des joueurs inactifs (RGPD) | Fiche d'un joueur sans licence depuis **3 saisons** anonymisée (décision de Gabriel du 09/11/2026) ; les joueurs ne sont jamais supprimés (présences, tournois) |
| P2 | Scoreboard du club | Lives enregistrés en base (plus en mémoire), liés à une rencontre ou un tournoi ; suppression des matchs WTT simulés |
| P2 | Annuaire des membres | Sur consentement : téléphone visible, pour le covoiturage |
| P2 | Documents du club | Règlement intérieur, horaires, tarifs, formulaires de licence, questionnaire de santé, autorisation parentale (liens ou PDF) |
| P2 | Suivi administratif (bureau) | Licence renouvelée, cotisation réglée, dossier complet ; rappels. Uniquement des statuts, aucun document médical stocké |
| P2 | Photos dans les annonces | Stockage externe gratuit à choisir (par exemple Cloudinary ou Supabase Storage) |
| P2 | Photos des équipes lors des rencontres de championnat | Sur la page de la rencontre, envoyées par ses joueurs, le capitaine ou le bureau, avec le contrôle du droit à l'image. → Fait à la fin du lot 7 |
| P3 | Tenue du club | Catalogue, tailles, flocage, récapitulatif de commande pour le bureau ; le créateur de maillot actuel sert d'aperçu |
| P3 | Salle et matériel | Créneaux libres, prêt de matériel, signalement (table abîmée, balles) |
| P3 | Sondages rapides | Date d'un repas, choix d'un créneau |
| P3 | Nouveautés de l'app | Écran « Quoi de neuf » après chaque mise à jour |

Réalisé les 12 et 13/11/2026 : P1, P2 (photos chez Cloudinary comprises) et P3 (tenues en modélisation seulement, sondages, signalements du matériel, salle ouverte des porteurs de clé ; ni boutique, ni prêt, ni créneaux de salle) ; décisions de Gabriel et mise en service : `docs/plan/10-plan-lot7.md`.

---

### Lot 8 — Accès iPhone et diffusion au club

- **Version web** (`npx expo export -p web`) hébergée gratuitement (site statique Render, Netlify ou GitHub Pages) : les membres sur iPhone l'utilisent dans Safari et l'ajoutent à l'écran d'accueil.
  Adaptations : stockage du jeton dans le navigateur ; notifications push limitées sur iPhone (prévoir le rappel par e-mail plus tard si besoin).
- **Diffusion Android** : lien d'installation EAS interne et QR code, avec une fiche « Installer PingMaster » (autoriser l'installation, première connexion avec le code club).
- **Lancement au club** : comptes du bureau et des entraîneurs créés en premier ; import des licenciés ; présentation en début de séance.
- Le Play Store attendra l'ouverture aux autres clubs.

Réalisé le 13/11/2026 : version web sur Render (site statique, `render.yaml`), notifications web (iPhone compris, iOS 16.4+), page publique `/installer`, APK partagé depuis Google Drive (le lien EAS expire après 14 jours), affiche A4 avec QR code ; décisions, mise en service et plan de lancement : `docs/plan/11-plan-lot8.md`.

---

### Lot 9 — Analyse vidéo de la balle (traceur)

- **But** : à partir d'une vidéo filmée au ralenti au club, mesurer la vitesse de chaque coup, estimer l'effet (lifté ou coupé, et sa force), la hauteur au-dessus du filet et les rebonds sur la table ; revoir l'échange au ralenti avec la trace de la balle.
- **Calcul sur l'appareil** : dans le navigateur du téléphone (page publique `/analyse` de la version web) ; l'application Android y renvoie. Pas de serveur, pas de nouvel APK.
- **Données** : rien n'est envoyé ni enregistré ; rappel du droit à l'image avant de filmer (pour un mineur, accord des parents).
- Plus tard : geste du joueur (pose détectée sur l'appareil), effet latéral, analyse gardée dans la fiche du joueur avec son accord.

Réalisé le 12/12/2026 : vitesse, effet estimé et rebonds, calage sur les coins de la table, rejeu avec la trace ; validé sur des vidéos de synthèse, puis réglé le 22/12/2026 sur sept vrais matchs filmés à 120 images par seconde ; reste à essayer sur une vidéo du club ; décisions, conseils de tournage, essais et limites : `docs/plan/12-plan-lot9.md`.

---

### Lot 10 — Données FFTT : socle Smartping et joueurs

- **But** : les points, le classement et les parties des joueurs viennent de l'API Smartping de la FFTT (accès accordé le 15/12/2026, valable jusqu'au 15/12/2028), plus d'un fichier.
- **Socle** : appels signés par le serveur seulement, cache de 24 h au plus, plafond d'appels, interrupteur de l'admin, source FFTT affichée.
- **Joueurs** : classement du club et fiches avec les points de la FFTT ; pages publiques sans compte « Joueurs du club » et fiche FFTT (points, rangs, points par phase, parties), limitées au club, sans numéro de licence.
- **Mode prudent** en attendant l'accord écrit de la FFTT sur le registre minimal et les usages internes : la liste des licenciés reste importée du fichier du club, sans les points ; `FFTT_REGISTRE=1` la fera tenir par l'API (décision du 22/12/2026, §6).
- Ensuite : lot 11, championnat par équipes (poules, résultats, feuilles ; usages internes à l'accord de la FFTT) ; lot 12, critérium fédéral.

Réalisé le 16/12/2026 : module Smartping et cache, classement et fiches avec les points de la FFTT, pages publiques des joueurs, interrupteur dans Admin › Club, import sans points, registre prêt mais éteint ; décisions, mise en service et essais : `docs/plan/13-plan-lot10.md`.

---

### Lot 11 — Données FFTT : championnat par équipes

- **But** : le championnat du club suit la FFTT sans ressaisie (« tout au plus simple pour les gérants », Gabriel, 16/12/2026).
- **Calendrier** : équipes, divisions, poules, dates, heures, adversaires synchronisés chaque soir et par un bouton du bureau ; convoqués prévenus d'un changement. Les compositions restent faites par le capitaine ou le président, aidés d'une **proposition** (derniers joueurs de l'équipe, brûlage, disponibilités).
- **Résultats** : le résultat officiel de la FFTT est prioritaire sur la saisie du capitaine ; feuille de match et classement de la poule affichés ; joueurs des feuilles officielles pour le brûlage. Rien de cela n'est recopié en base (cache de 24 h).
- **Pages publiques** sans compte « Équipes du club » : toutes les équipes du club (dont les autres épreuves, non reprises dans l'app), poules et feuilles.
- **Usages internes** (mutation, étranger, grades d'arbitrage) prêts mais éteints : `FFTT_INTERNE=1` à l'accord écrit de la FFTT (décision du 22/12/2026, §6).

Réalisé le 16/12/2026 : mise à jour des équipes et du calendrier, résultat officiel prioritaire, feuilles et classements, proposition de composition, pages publiques des équipes, salle de l'adversaire, usages internes prêts ; décisions, règles de lecture confirmées, mise en service et essais : `docs/plan/14-plan-lot11.md`.

---

### Lot 12 — Données FFTT : critérium fédéral

- **But** : suivre les joueurs du club au critérium fédéral sans rien saisir, d'après la FFTT.
- **Pages publiques** sans compte « Critérium fédéral » : prochain tour, joueurs du club tour par tour (division, niveau, place, points) ; page d'un tour : classement complet du groupe, joueurs du club en évidence, leurs parties.
- **Dans l'app** : section de la fiche FFTT d'un joueur, tours dans l'agenda avec un rappel la veille aux joueurs concernés, notification des résultats après chaque tour, carte d'accueil (décisions de Gabriel du 16/12/2026).
- **Appels** : repères en base (identifiants des divisions et groupes du club, dates des tours ; ni nom ni résultat) ; divisions parcourues à la première lecture de la saison, du jour d'un tour aux 3 jours suivants et chaque lundi.

Réalisé le 16/12/2026 : pages publiques du critérium, fiche FFTT, agenda, rappel et résultats, carte d'accueil ; décisions, appels, règles de lecture confirmées, mise en service et essais : `docs/plan/15-plan-lot12.md`.

### Lot 13 — Données FFTT : tout le reste de l'API

- **But** (Gabriel, 21/12/2026) : tirer de l'API tout ce que permettent l'habilitation et le dossier de demande.
- **Fiche FFTT** : parcours complet, mois, saison, rangs, performances, adversaires retrouvés, bilans par épreuve et par mois.
- **Pages publiques** : le club en chiffres, bilan individuel au championnat, prochain adversaire, classement général d'une division du critérium, calendrier de toutes les équipes.
- **Dans l'app** : points du mois (accueil et notification, aucun point gardé), tableau du brûlage, itinéraire vers la salle adverse, invité de tournoi retrouvé par sa licence, licence validée dans les dossiers.
- **Exploitation** : actualisation à la demande, rappel de fin d'habilitation, sauvegarde téléchargeable et remise en place, intégration continue (SQLite et PostgreSQL).

Réalisé le 21/12/2026 ; choix, ce qui est laissé de côté et pourquoi, règles de lecture à confirmer et essais : `docs/plan/16-plan-lot13.md`.

### Lot 14 — Refonte visuelle, analyse des matchs, messages privés

- **But** (Gabriel, 21/12/2026) : goal-average visible, accueil refait, refonte visuelle finale, toutes les fonctionnalités demandées à l'origine (« Moneyball », bête noire…), réglages optimisés.
- **Refonte** : la table et la balle (`docs/ui_design_system.md`) ; accueil, menu et réglages réécrits.
- **Championnat** : goal-average et règle qui départage les ex æquo ; feuille de rencontre à remplir.
- **Joueurs** : forme, bête noire, favori, bilan par niveau, « Prévoir un match », détail des présences.
- **Messages privés** entre adultes, sans accès du bureau ni de l'admin.
- **Tenues** qui tournent et créations gardées sur l'appareil ; **analyse vidéo** : échange rebond par rebond, fin probable du point.

Réalisé le 22/12/2026 ; audit des demandes d'origine, règles à confirmer, mise en service et essais : `docs/plan/17-plan-lot14.md`.

### Lot 15 — Premiers retours du club

Demandé par Gabriel le 22/12/2026, après l'installation chez le président et le trésorier.

- **Corrections** : premier lancement et création de compte, brûlage (une équipe par journée, exempt, forfait), liste du suivi administratif.
- **Disponibilités** : « en réserve », moments, voiture, toute la phase ; « Qui est disponible ? » et relance.
- **Équipes proposées** pour toutes les rencontres à venir ; équipes encore ouvertes à chaque joueur, partout.
- **Discussions** par match et par journée. **Installation** expliquée pas à pas : page, affiche, guides.

Réalisé le 23/12/2026 ; causes, règles à confirmer, mise en service et essais : `docs/plan/18-plan-lot15.md`.

### Lot 16 — Le club essaie l'application

Demandé par Gabriel le 24/12/2026, d'après les premiers retours des membres qui testent l'application.

- **Doubles du championnat** : bilan de la phase 1 (paires, joueurs, équipes), puis doubles conseillés pour chaque composition, d'après le niveau, les résultats ensemble, la main et le style de jeu que chacun donne dans son compte.
- **Notifications selon le rôle** : le trésorier peut ne garder que celles du bureau ; refus, équipes à compléter, calendrier, rattachements, licences et matériel signalé préviennent ceux qui s'en occupent.
- **Messagerie complète**, pour se passer de WhatsApp : envoyé, reçu, lu ; réponse à un message ; réactions ; photos ; groupes ; modifier, transférer, rechercher ; envoi repris quand le réseau revient.

Réalisé le 24/12/2026 ; choix, règles à confirmer, mise en service et essais : `docs/plan/19-plan-lot16.md`.

### Lot 17 — La vie du club, plus simple

Choisi par Gabriel le 25/12/2026 parmi des idées proposées pour le fonctionnement du club et pour les joueurs.

- **Au quotidien** : « Je viens » avant une séance ; « Qui fait quoi » les jours à domicile et pour les événements ; « Je reprends l'an prochain », sans lien de paiement.
- **Joueurs** : carnet privé, gardé sur le téléphone ; exercices dessinés sur la table, programme d'une séance.
- **Bureau** : bilan de saison pour l'assemblée ; page publique « Viens essayer ».
- **Serveur** éveillé aux heures d'entraînement.

Réalisé le 25/12/2026 ; choix, règles à confirmer, mise en service et essais : `docs/plan/20-plan-lot17.md`.

---

## 4. Qualité et exploitation (au fil des lots)

- **Intégration continue** : workflow GitHub Actions (gratuit) qui lance `tests/test_api.py`, `tsc` et `lint` à chaque push. → En place depuis le lot 13 (`.github/workflows/verifications.yml`), sur SQLite et PostgreSQL.
- **Sauvegardes** : export JSON/CSV des données du club depuis l'administration (gardé par le bureau, jamais dans Git) ; vérifier la durée de restauration offerte par l'offre gratuite de Neon. → Fait au lot 13 : Neon ne remonte que 6 heures en arrière ; fichier JSON à télécharger chaque mois (Menu › Administration › Club), remis en place par `python sauvegarde.py`.
- **Render gratuit** : mise en veille après 15 min, environ 50 s au réveil. L'appel quotidien du lot 3 réveille le serveur ; un réveil avant les créneaux d'entraînement est possible si besoin.
- **Version** affichée dans Réglages, `CHANGELOG.md` tenu à jour.
- **Docs** : `docs/architecture_bdd.md` et `docs/api_endpoints.md` mis à jour à chaque lot.

---

## 5. Ce qui disparaît de la version club

| Élément actuel | Remplacé par |
| :--- | :--- |
| Sélecteur de club, liste `DEMO`, ajout de club | Le club unique, défini côté serveur |
| `ADMIN_CODE = 'PING'`, clés `AsyncStorage` de rôle et d'identité | Compte, rôle et rattachements en base (lot 1) |
| Matchs WTT simulés | Rien tant qu'aucune source officielle libre n'existe |
| `match.tsx` (match libre qui change les points) | Écran retiré au lot 2 ; route `POST /match` retirée au lot 7 (410) |
| Valeurs par défaut « Mon Club » | Nom du club issu de la table `club` |
| `importer_joueurs.py` | Import de fichier dans l'app (lot 2) |

---

## 6. Points à trancher par Gabriel

- [x] Rattachement d'un compte à un licencié : validé par le bureau (proposé) ou automatique ? → Validé par le bureau, en service depuis le lot 1.
- [ ] Qui est bureau, entraîneur, capitaine au démarrage ?
- [x] Quel export de licenciés est disponible (SPID, tableur du secrétaire) ? → Tableur du club rempli à la main (09/11/2026) ; un export SPID sera demandé plus tard au club ou à la ligue.
- [x] Règles de brûlage, mutés et étrangers applicables aux divisions des équipes du club en 2026-2027 → validées par Gabriel (JA1) le 12/11/2026 : `docs/plan/08-plan-lot5.md`, §1.
- [ ] Groupes et créneaux d'entraînement réels du club.
- [x] Photos dans l'app dès le lot 7 ou plus tard ? → Plus tard, dans un lot à part (12/11/2026) ; le droit à l'image est recueilli dès le lot 7.
- [x] Hébergeur de la version web. → Render, site statique (13/11/2026) : `render.yaml`.
- [x] Données FFTT (si l'API est accordée) : les CGU excluent les « espaces réservés » ; décider si ces écrans restent visibles sans compte, ou faire valider le fonctionnement par la FFTT. → Décision de Gabriel du 12/12/2026 : **tous les écrans affichant des données FFTT seront consultables sans compte** (pages publiques de la version web), limités au club ; statuts muté et étranger et qualifications d'officiel réservés aux outils internes, sous réserve de l'accord de la FFTT ; demande portant sur 14 flux (licenciés et fiches, championnat par équipes, critérium fédéral) : `docs/demande-api-fftt-2026/` (hors Git).
- [ ] Accord écrit de la FFTT sur le registre minimal des licenciés et les usages internes (mutation, étranger, grades), demandé le 16/12/2026, pas encore reçu. → Mise en service décidée par Gabriel le 22/12/2026, annoncée à la FFTT et arrêtée si elle le demande : `FFTT_REGISTRE=1` (lot 10) et `FFTT_INTERNE=1` (lot 11) sur Render ; étapes dans `17-plan-lot14.md`, §5.
- [x] Type de licence `A` renvoyé par la FFTT (ni `T` ni `P`) : sens à confirmer. → Licence Dirigeant (président, trésorier, secrétaire), qui permet la compétition : classée, lue comme type inconnu (Gabriel, 16/12/2026).
- [x] Points des compositions (R10) et des têtes de série : situation mensuelle (`pointm`) ou points officiels de la phase (`point`) ? → Situation mensuelle (Gabriel, 16/12/2026).
- [x] Lecture du championnat de la FFTT (lot 11) : nationalité `E` = étranger hors UE, `C` (UE) non compté ; mutation de mai ou juin = saison suivante ; l'équipe A du calendrier reçoit ; formule d'une équipe créée déduite des feuilles de sa poule. → Confirmé par Gabriel (JA1), 16/12/2026.
- [x] Lecture du critérium fédéral de la FFTT (lot 12) : rang 999 = non classé ; points « 50E » = 50 ; joueur du club = colonne club égale au nom du club à la FFTT ; zone 05 pour la ligue 02 ; pas de rappel avant le tour 1. → Confirmé par Gabriel, 16/12/2026.
- [x] Messages privés (lot 14) : entre adultes seulement, illisibles par le bureau et l'admin, effacés après un an. → Confirmé par Gabriel, 22/12/2026.
- [ ] Règles de lecture du lot 13 (`16-plan-lot13.md`, §4) et règles du lot 14 (`17-plan-lot14.md`, §3 : ex æquo, forme, bête noire, chances de gagner) : à confirmer.
- [ ] Règles du lot 15 (`18-plan-lot15.md`, §3 et §4 : équipes proposées, discussions des matchs) : à confirmer.
- [x] Lot 16 : le bureau n'est plus notifié d'office des canaux de toutes les équipes, mais peut rallumer ceux qu'il veut ; confirmations de lecture actives au départ ; groupes entre adultes, invisibles du bureau. → Confirmé par Gabriel, 24/12/2026.
- [x] Lot 16 : ce que valent la main et le style dans les doubles (`19-plan-lot16.md`, §2). → Confirmé par Gabriel, 24/12/2026 ; l'application n'en montre rien, c'est un simple repère pour choisir qui joue ensemble.
- [ ] Lot 16 : détail de qui est prévenu de quoi (`19-plan-lot16.md`, §3) : à confirmer.
- [ ] Lot 17 : règles de `20-plan-lot17.md`, §2 (prénoms de ceux qui viennent, liste habituelle des jours à domicile, exercices à relire par un entraîneur) : à confirmer.
- [ ] Joueurs déjà alignés par le prochain adversaire (`FFTT_ADVERSAIRES=1`) : à annoncer un mois avant à la FFTT.

---

## 7. Lot de fin — Rattrapage des corrections à effectuer

Ce qui reste à voir avant de tenir la version du club pour finie. À compléter au fil des essais.

- [x] Noms des joueurs en « Prénom NOM » sur toutes les pages de la FFTT (22/12/2026, API 1.17.1).
- [ ] Essais des lots 10 à 17 sur un téléphone Android : listes dans `17-plan-lot14.md`, §6, `18-plan-lot15.md`, §6, `19-plan-lot16.md`, §6, et `20-plan-lot17.md`, §5.
- [x] Nouvel APK avant d'inviter le club : l'ancien ne permettait pas de créer un compte au premier lancement (en ligne le 23/12/2026).
- [ ] Compte de développeur vérifié par Google, demandé en 2027 pour installer un APK sans parcours spécial (`18-plan-lot15.md`, §5).
- [x] Analyse vidéo réglée sur de vrais matchs, un jeu de données public : coups, rebonds, fin du point ; environ 85 % d'avis
  justes sur une vidéo nouvelle (22/12/2026, `12-plan-lot9.md`, §6).
- [ ] Analyse vidéo sur 2 ou 3 échanges filmés au club avec un téléphone, au ralenti et de côté.
- [ ] Première sauvegarde du club (Menu › Administration › Club), puis une par mois.
- [x] Montée de version du serveur (FastAPI 0.168, Starlette 1.10), annoncée dans le dossier de demande à la FFTT
  (22/12/2026, API 1.17.3).
