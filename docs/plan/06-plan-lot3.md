# Lot 3 — Notifications push (plan final)

Plan final du 09/11/2026. Il part du plan proposé le même jour et y applique tes décisions (§14), les choix par défaut
que tu as validés et toutes les corrections de la relecture critique, chacune revérifiée dans le code.
**Tout est décidé : il ne reste aucune question ouverte.**

Sources : section « Lot 3 » de `02-specs-jso-tt.md` (l. 164-178) et précision « Lot 3 » de `03-prompts-claude-code.md` (l. 52-56).
Chemins : ceux du serveur sont relatifs à `src/backend/`, ceux de l'app à `src/mobile-app/` ; `nm/` désigne `src/mobile-app/node_modules/`.

## 0. En bref

| | |
| :--- | :--- |
| **Pas de nouvel APK** | Tout le nécessaire est dans l'APK 1.2.0 (vérifié, §1.1). Livraison par `eas update` ; l'app reste en 1.2.0. |
| **Base** | Migration 4 « notifications » : tables `appareils`, `preferences_notif`, `tickets_push` ; colonnes `posts.important`, `evenements.statut`, `motif_annulation`, `maj_le`, `auteur_id`, `messages.mentions`. Ajouts seulement. |
| **Serveur** | Service d'envoi `push.py` vers l'API Expo, sans nouvelle dépendance. Routes : appareils (enregistrement, retrait sans session), préférences, essai, membres pour les mentions, modification, annulation et suppression d'un événement, suppression d'une annonce, tâche quotidienne. API en 1.4.0. |
| **Par défaut** | Seules les **annonces importantes** sont activées. Événements, mentions et tous les messages : chacun les active dans Réglages → Notifications. |
| **Droits** | « Importante » : bureau et admin. Modifier, annuler ou supprimer un événement : son auteur, le bureau, l'admin. |
| **Mode d'essai, arrêt d'urgence** | Variable Render `PUSH_POUR` : absente = tout le monde ; `aucun` = aucun envoi ; liste d'identifiants de comptes = seulement eux. |
| **App** | Carte « Reste informé » sur l'accueil (jamais au premier lancement) ; écran Réglages → Notifications ; l'appui ouvre l'écran concerné ; formulaire d'événement complet (lieu, description, « Prévenir les membres ») ; mentions `@`. |
| **Tâche quotidienne** | Workflow GitHub chaque jour à 18 h 07 (heure de Paris) : réveil du serveur, puis `POST /taches/quotidiennes` (ménage des reçus et des appareils). |
| **Ce que tu fais** | Environ 30 minutes, plus les essais : clé FCM v1 (Firebase → expo.dev), `TASKS_TOKEN` (Render et GitHub), compte « Essai », `PUSH_POUR`, essais sur ton téléphone, retrait de `PUSH_POUR` (§11). |
| **« Moins d'une minute »** | Tenable. L'app de l'auteur réveille déjà le serveur en ouvrant l'accueil (`hooks/useFeed.ts:47-51`, `ServerStatus`). L'envoi part juste après la publication, en priorité haute ; les reçus ne sont lus qu'après. Les 32,5 s de réveil mesurées le 09/11 ne sont qu'un échantillon : un essai à froid, chronométré de « Publier » à l'affichage, est prévu (§12, essai 4). |

## 1. Ce qui existe

### 1.1 Dans l'APK 1.2.0 : rien de natif à ajouter (vérifié)

| Élément | Où |
| :--- | :--- |
| expo-notifications 0.32.17, la même version qu'au build du lot 1 (commit `82a7ebd`) | `package.json:31` |
| expo-device, expo-constants | `package.json:23`, `:22` |
| expo-application 7.0.8 : dépendance d'expo-notifications, sert à obtenir le jeton ; l'app ne l'importe pas | `package-lock.json` |
| Plugin expo-notifications : couleur `#3B82F6`, sans icône | `app.json:33-38` |
| Identifiant du projet EAS (`projectId`) | `app.json:43` |
| `runtimeVersion` = version de l'app. **La version 1.2.0 ne doit pas changer**, sinon l'`eas update` n'atteint plus les téléphones | `app.json:47-49` |
| `google-services.json` (projet Firebase `pingmaster-febaf`), injecté au build | `app.config.js:6-11` |

Contrôle de l'APK 1.2.0 fait le 09/11/2026 : les modules natifs notifications, application et device, Firebase Cloud Messaging
et la permission `POST_NOTIFICATIONS` y sont. Par prudence, chaque appel natif de l'app reste entouré d'un `try/catch` (§7.1).

### 1.2 Ce qui manque

- **La clé FCM v1 chez Expo.** Sans elle, Expo accepte l'envoi mais Google le refuse : le reçu indique `InvalidCredentials`.
  Son dépôt était prévu pour ce lot (`docs/plan/04-mise-en-service-lot1.md:247`).
- **Le code.** Il n'y en a nulle part. Dans l'app, la ligne « Notifications » des Réglages est un faux interrupteur (`app/(tabs)/settings.tsx:72`).
- **L'icône de notification** est reportée au prochain APK (§14). D'ici là, Android affiche un carré plein dans la barre d'état ;
  le titre, le texte et l'appui ne sont pas touchés.

### 1.3 Les déclencheurs dans le code actuel

| Déclencheur | Ce qui existe |
| :--- | :--- |
| Annonce importante | Aucun champ ne la marque. `posts.type` existe (`database.py:252`), mais l'app envoie toujours `'info'` (`hooks/useFeed.ts:88`). Publier : entraîneur et plus (`routers/vestiaire.py:18`). Aucune suppression. |
| Message, mention | Une seule discussion pour tout le club, sans canaux ni mentions (`routers/chat.py:17-44`). Les canaux arrivent au lot 7. |
| Événement modifié ou annulé | Seule la création existe (`routers/evenements.py:28-38`). La table n'a ni statut ni auteur (`database.py:254-262`). Type par défaut : entraînement (`routers/evenements.py:17`, `app/modal.tsx:31`). Le formulaire n'a ni lieu ni description (`app/modal.tsx:59-105`) ; l'app envoie `lieu: 'Salle'` en dur (`hooks/useFeed.ts:93`). |
| Comptes désactivés, sessions coupées | Colonnes `utilisateurs.actif` et `jeton_version` (`database.py:350-352`). `jeton_version` augmente au changement de mot de passe (`routers/auth.py:157-161`), à la réinitialisation par l'admin (`routers/club.py:108`) et à la désactivation (`routers/club.py:89`). Contrôle : `securite.py:123`. |
| Envoi HTTP | `requests` est déjà installé, sans être utilisé (`requirements.txt:20`). |

### 1.4 Écarts assumés avec la spécification

- **« Canal suivi ».** Les canaux n'arrivent qu'au lot 7. D'ici là, la discussion du club tient lieu de canal unique :
  la « suivre » revient à activer « Tous les messages ».
- **`notifier()`** reçoit en plus le club, une **catégorie** (pour appliquer les préférences), les comptes exclus (l'auteur) et un `tag`.
- **Table `appareils`** : elle gagne `version` (suivi de la session), `cree_le` et l'unicité du jeton. La table `tickets_push` suit les reçus d'envoi.
- **« Jeton invalide → actif = false »** : appliqué à `DeviceNotRegistered` et aux jetons d'un autre projet Expo (§3.4).

## 2. Base de données — migration 4 « notifications »

### 2.1 Tables et colonnes

Ajoutée à `MIGRATIONS` (`database.py:425-429`) comme les trois premières : une seule transaction, les deux moteurs
(`{pk}` = `SERIAL PRIMARY KEY` ou `INTEGER PRIMARY KEY AUTOINCREMENT`). Les dates sont écrites par le serveur en texte ISO UTC
à la seconde, par `push.maintenant()`, toujours au même format : la comparaison de deux textes suit ainsi l'ordre des dates.

```sql
CREATE TABLE IF NOT EXISTS appareils (
    id {pk},
    utilisateur_id INTEGER NOT NULL REFERENCES utilisateurs(id),
    expo_token TEXT NOT NULL UNIQUE,
    plateforme TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 0,
    actif INTEGER NOT NULL DEFAULT 1,
    cree_le TEXT NOT NULL,
    maj_le TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_appareils_utilisateur ON appareils(utilisateur_id);

CREATE TABLE IF NOT EXISTS preferences_notif (
    utilisateur_id INTEGER NOT NULL REFERENCES utilisateurs(id),
    categorie TEXT NOT NULL,
    active INTEGER NOT NULL,
    PRIMARY KEY (utilisateur_id, categorie)
);

CREATE TABLE IF NOT EXISTS tickets_push (
    id TEXT PRIMARY KEY,
    appareil_id INTEGER NOT NULL,
    cree_le TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tickets_cree ON tickets_push(cree_le);
```

| Table | Remarques |
| :--- | :--- |
| `appareils` | `version` = `jeton_version` du compte au moment de l'enregistrement. `actif` passe à 0 quand Expo signale l'appareil comme désinscrit. L'unicité de `expo_token` crée aussi son index. |
| `preferences_notif` | Seulement les choix faits par la personne. **Sans ligne, la catégorie prend la valeur par défaut du code** (§3.2) : les catégories des lots 4 et 5 ne demanderont pas de migration. |
| `tickets_push` | Identifiant du reçu Expo, appareil, date. Pas de clé étrangère (l'appareil peut être effacé avant). Aucune donnée personnelle. |

Colonnes ajoutées avec `ajouter_colonne` (`database.py:206-209`) :

| Colonne | Définition | Lignes existantes |
| :--- | :--- | :--- |
| `posts.important` | `INTEGER DEFAULT 0` | 0 |
| `evenements.statut` | `TEXT DEFAULT 'prevu'` (`prevu` ou `annule`) | `prevu` |
| `evenements.motif_annulation` | `TEXT` | vide |
| `evenements.maj_le` | `TEXT` (écrite à chaque modification ou annulation) | vide |
| `evenements.auteur_id` | `INTEGER`, sans clé étrangère, comme `posts.auteur_id` (`database.py:375`) | vide : modifiable par le bureau et l'admin seulement |
| `messages.mentions` | `TEXT` : identifiants des comptes mentionnés, séparés par des virgules (`12,15`) | vide |

`posts.type` reste libre : le lot 7 s'en servira pour les catégories d'annonces (spec l. 270).

### 2.2 Règles d'écriture

- **Jeton déjà connu.** L'enregistrer de nouveau met sa ligne à jour (`ON CONFLICT (expo_token) DO UPDATE`, syntaxe qui fonctionne déjà
  sur les deux bases, `routers/licencies.py:35-36`) : compte, plateforme, `version`, `actif = 1` et `maj_le` ; `cree_le` ne change pas.
  Si un autre compte se connecte sur le même téléphone, le jeton passe à ce compte : l'ancien ne reçoit plus rien sur ce téléphone.
- **Nombre d'appareils.** 10 au plus par compte ; au-delà, les plus anciens (`maj_le`) sont effacés avec leurs tickets.
  Les identifiants en trop sont choisis en Python (pas de `LIMIT -1`, propre à SQLite).
- **Format.** `^Expo(nent)?PushToken\[[\x21-\x5c\x5e-\x7e]{1,200}\]$` (entre les crochets : ASCII imprimable, sans espace ni `]`),
  255 caractères au plus ; plateforme `android` seulement. Un caractère de contrôle (NUL) ou un demi-caractère UTF-16 ferait échouer
  l'écriture en base (erreur 500) : il est refusé avant.
- **Discrétion.** Le jeton n'est **jamais** renvoyé par l'API ni écrit dans le journal.
- **Préférences.** `ON CONFLICT (utilisateur_id, categorie) DO UPDATE SET active = excluded.active`.

### 2.3 Conservation (RGPD)

Le jeton désigne un téléphone précis : c'est une donnée personnelle.

| Donnée | Effacée |
| :--- | :--- |
| Appareil (jeton, plateforme, dates) | **Par l'app** : à la déconnexion volontaire, et quand l'autorisation est retirée dans le téléphone (§7.2). **À la suppression du compte**, dans la même transaction que `DELETE /moi` (`routers/auth.py:244-269`). **Quand un autre compte** se connecte sur le téléphone (la ligne change de compte). **Par la tâche quotidienne**, dans trois cas : Expo l'a signalé désinscrit (`actif = 0`) ; la session a été coupée (`version` ≠ `jeton_version` : mot de passe changé ou réinitialisé, compte désactivé) ; il n'a pas été rafraîchi depuis **180 jours**. |
| Préférences | À la suppression du compte. |
| Tickets d'envoi | Dès que le reçu est lu ; sinon **entre 24 et 48 h**, par la tâche quotidienne. |
| Mentions (`messages.mentions`) | Avec le message. Un compte supprimé n'y laisse qu'un numéro qui ne désigne plus personne. |
| Compteurs anti-rafale (en mémoire) | Au bout de leur fenêtre (2 minutes à 1 heure) ou au redémarrage. |
| Journal du serveur | Rien à effacer : il ne contient que des compteurs. |
| Sur le téléphone : jeton en cache, retrait en attente, choix « Plus tard » | Stockage local de l'app. Le jeton en cache part à la déconnexion ; le retrait en attente, dès qu'il a réussi. |

**Pourquoi 180 jours ?** Un membre qui n'ouvre pas l'app en juillet-août doit tout de même recevoir l'annonce de la reprise.
L'app rafraîchit la date au plus une fois par jour, quand elle s'ouvre.

**Pas de filtre sur l'expiration de la session.** La session dure 30 jours sans renouvellement (`securite.py:28`, `:88`).
Un membre qui n'a pas rouvert l'app depuis un mois reçoit donc encore les informations du club, visibles de tous les membres.
S'il touche une notification, l'app lui demande de se reconnecter, puis ouvre l'écran prévu. C'est pourquoi l'expiration ne retire jamais l'appareil (§7.2).

## 3. Service d'envoi (`push.py`, nouveau)

### 3.1 Principe

- `push.py` est à la racine du serveur, comme `comptes.py`. Les routes vont dans `routers/notifications.py` et `routers/taches.py` (nouveaux).
- La route fait son travail (annonce, message ou événement), l'enregistre, puis répond. L'envoi part ensuite **en tâche de fond**
  (`BackgroundTasks` de FastAPI), avec sa propre connexion à la base : l'auteur n'attend pas Expo.
- **Aucune transaction ouverte pendant un appel à Expo** (jusqu'à 51 s avec les essais). Sous PostgreSQL, même la lecture des destinataires
  ou des tickets en ouvre une, et ses verrous feraient attendre une migration (nouveau déploiement), puis toutes les routes derrière elle :
  `conn.commit()` termine chaque lecture avant l'appel (`_envoyer`, `lire_recus`). Vérifié par X17.
- Sous `TestClient`, la tâche est terminée avant le retour de l'appel (vérifié par un script d'essai) : les tests restent prévisibles.
- **Toute tâche de fond est entourée d'un `try/except Exception` qui n'écrit que le nom de la classe** (`[notif] échec : ValueError`).
  Sans lui, uvicorn écrirait la trace et le message de l'erreur, qui peut contenir un jeton.
- Les compteurs en mémoire sont protégés par un verrou (les tâches tournent dans plusieurs fils) et bornés, comme ceux de `securite.py:182-187`.
- Limite acceptée : si Render redémarre pendant un envoi, cet envoi est perdu.

**Appel.** `notifier(taches, club_id, categorie, titre, corps, lien, comptes=None, sauf=(), tag=None)` :

- `comptes` : les comptes visés (essai) ; `None` = tout le club ;
- `sauf` : les comptes exclus ; l'auteur en fait toujours partie.

La discussion a sa propre fonction, `discussion(…)`, qui enchaîne mentions puis abonnés (§3.7).

### 3.2 Catégories et destinataires

| Catégorie (= canal Android) | Libellé | Par défaut |
| :--- | :--- | :--- |
| `annonces` | Annonces importantes | **activée** |
| `evenements` | Événements (création, modification, annulation) | coupée |
| `mentions` | Mentions @ | coupée |
| `messages` | Tous les messages de la discussion | coupée |
| `general` | Notification d'essai (pas d'interrupteur) | toujours envoyée |

Une seule requête, faite au moment de l'envoi, garde les appareils qui remplissent toutes ces conditions :

1. le compte appartient au club et il est **actif** (`utilisateurs.actif = 1`) ;
2. l'appareil est actif et sa `version` est égale à la `jeton_version` du compte : la session n'a pas été coupée (même contrôle que `securite.py:123`) ;
3. la catégorie est active pour ce compte : `COALESCE((SELECT p.active FROM preferences_notif p WHERE p.utilisateur_id = u.id AND p.categorie = ?), <défaut>) = 1`
   (fonctionne sur les deux moteurs) ; la catégorie `general` n'est pas filtrée ;
4. le compte ne figure pas dans `sauf` (et figure dans `comptes` si la liste est donnée) ;
5. le compte est autorisé par `PUSH_POUR` (§3.3).

Ce lot ne filtre ni par rôle ni par âge : les informations notifiées sont visibles de tout le club. Au lot 4, une fonction
`comptes_de(joueur_ids)` permettra de joindre un jeune **et** ses parents, sur le modèle de `joueurs_rattaches` (`comptes.py:66-72`).

### 3.3 `PUSH_POUR` : mode d'essai et arrêt d'urgence

Variable Render, relue à chaque envoi :

| Valeur | Effet |
| :--- | :--- |
| absente ou vide | tout le monde (fonctionnement normal) |
| `aucun` | aucun envoi, notification d'essai comprise |
| `12,57` (identifiants de comptes, espaces permis) | seulement ces comptes |
| autre chose (illisible) | aucun envoi : une faute de frappe ne doit jamais prévenir tout le club |

- Les appareils écartés sont comptés dans le journal (« 3 écartés (PUSH_POUR) »).
- La tâche quotidienne n'est pas concernée : elle n'envoie rien.
- Sur Render, un changement de variable s'applique avec « Save and deploy » (1 à 2 minutes, sans nouveau build).

### 3.4 Envoi

- `POST https://exp.host/--/api/v2/push/send`. Un message par appareil, 100 messages au plus par requête.
- En-têtes `accept: application/json`, `accept-encoding: gzip, deflate`, `content-type: application/json`.
  L'en-tête `Authorization: Bearer …` n'est ajouté que si la variable `EXPO_ACCESS_TOKEN` existe (non activée, §11).
- Délais : 5 s pour se connecter, 15 s pour la réponse.
- Erreur réseau, 429 ou 5xx : 3 essais en tout, avec une pause de 2 s puis de 4 s. Autre erreur 4xx : pas de nouvel essai, sauf le cas suivant.
- **`PUSH_TOO_MANY_EXPERIENCE_IDS`** (400). La requête mélange des jetons de plusieurs projets Expo : un membre a pu enregistrer un jeton
  d'Expo Go ou d'une autre app. Expo rejette alors **tout le lot**, donc, pour le club, toute l'annonce. Le serveur :
  1. lit `details` (les jetons rangés par projet) ;
  2. garde ceux du projet `@nimro59/pingmaster` (à défaut de cette clé, le groupe le plus nombreux) ;
  3. passe les autres en `actif = 0` ;
  4. renvoie **une seule fois** le reste.

  Le journal ne note que le nombre de jetons écartés.
- Nombre de tickets différent du nombre de messages : noté dans le journal, rien d'autre.

### 3.5 Tickets et reçus, lus après l'envoi

Expo répond d'abord par un « ticket » par message (reçu par Expo), puis met à disposition un « reçu » (transmis à Google).
Le reçu se lit environ 15 minutes après l'envoi, souvent plus tôt ; Expo l'efface au bout de 24 h.

| Réponse | Action |
| :--- | :--- |
| Ticket `ok` | Ligne dans `tickets_push`. |
| `DeviceNotRegistered`, au ticket ou au reçu | Appareil en `actif = 0`, sauf s'il s'est réenregistré depuis (`maj_le` postérieure au ticket). |
| `InvalidCredentials`, `MismatchSenderId` | Problème de clé FCM : ligne « configuration FCM » dans le journal ; les appareils restent actifs. |
| `MessageTooBig`, `MessageRateExceeded`, autre code | Compté dans le journal, rien d'autre. |
| Reçu pas encore prêt | Ticket gardé pour la lecture suivante. |

- **Ordre dans la tâche de fond : envoyer d'abord**, puis lire au plus 1 000 reçus de plus de 15 minutes, **en un seul essai**
  et avec un délai court (5 s + 10 s). L'envoi n'attend donc jamais la lecture des reçus. La tâche quotidienne lit le reste (§5.1).
- **Jamais dans le journal** : le champ `message` d'un ticket ou d'un reçu (Expo y recopie le jeton), ni `details.expoPushToken`.

### 3.6 Contenu d'un message

```json
{"to": "ExponentPushToken[…]", "title": "…", "body": "…",
 "data": {"lien": "/?tab=agenda&evt=12", "categorie": "evenements"},
 "channelId": "evenements", "sound": "default", "priority": "high", "ttl": 259200, "tag": "evt-12"}
```

- Titre de 100 caractères au plus, corps de 240 au plus, coupés avec « … » ; retours à la ligne remplacés par des espaces.
  Un message reste toujours sous la limite de 4 096 octets d'Expo (vérifié par les tests).
- `channelId` = catégorie : toujours un canal que l'app crée (§7.3).
- `priority` : `high` ou `normal` ; `ttl` : durée pendant laquelle Expo tente encore la livraison.
- **`tag`** : le plan initial le disait non documenté ; c'est faux, Expo le documente pour Android (une notification de même `tag`
  remplace celle déjà affichée). `evt-{id}` pour un événement : la modification puis l'annulation remplacent la notification de création ;
  `discussion` pour les messages. Ce n'est qu'un confort d'affichage : il remplace l'affichage, mais chaque envoi sonne.
  L'anti-rafale côté serveur ne couvre que la discussion (§3.7).
- **Risque accepté : aucune limite d'envoi pour les événements et les annonces importantes.** Un entraîneur qui modifie dix fois l'heure
  d'un événement envoie dix notifications ; le bureau, dix annonces importantes, dix aussi. Pas de limite, car elle supprimerait la
  notification qui corrige la précédente : les membres garderaient l'information fausse. Ces envois sont réservés à l'encadrement
  (auteur, bureau, admin), « Événements » est coupée par défaut, et `PUSH_POUR=aucun` (§3.3) arrête tout en cas d'abus.
  Si Expo refusait ce champ (erreur 400 visible à l'essai 8 du §12), on le retire : une ligne de `push.py`.
- `data` ne contient ni nom, ni e-mail, ni identifiant de personne.

### 3.7 Discussion : anti-rafale et limites des mentions

Pour chaque message, la tâche de fond fait, dans l'ordre :

1. **Mentions** (catégorie `mentions`) : vers les comptes mentionnés (actifs, du club, sans l'auteur). Limites :
   - une notification de mention au plus par couple auteur-destinataire toutes les **2 minutes** ;
   - **30** notifications de mention au plus par auteur et par heure.

   Une mention compte dans ces limites dès qu'elle part vers au moins un appareil. Au-delà des limites, la mention reste dans le message
   (et mise en valeur dans l'app), mais elle ne sonne pas.
2. **Tous les messages** (catégorie `messages`) : vers les abonnés, sauf l'auteur et sauf les personnes **effectivement notifiées** à l'étape 1.
   Une personne mentionnée qui a coupé « Mentions » mais suit « Tous les messages » reçoit donc « Nouveau message de … ».
   - **Au plus une notification toutes les 10 minutes par personne.** Les messages suivants de cette période restent visibles dans l'app.

Ces compteurs sont gardés en mémoire, comme l'anti-force-brute existant (`securite.py:190-205`), mais réglés sur l'horloge remplaçable
`push.maintenant()`. Un redémarrage les efface : au pire, une notification de plus.

### 3.8 Journal

Une ligne de compteurs par envoi, par exemple
`[notif] annonces : 42 appareils, 40 acceptés, 0 écarté (PUSH_POUR), erreurs {DeviceNotRegistered: 2}`.
Jamais de jeton, de titre, de texte, de nom, d'e-mail, de champ `message` d'Expo, ni le texte d'une exception (seulement sa classe).

### 3.9 Fonctions remplaçables (tests sans réseau)

Comme `aujourdhui()` au lot 2 (`routers/licencies.py:59-61`, remplacée en `tests/test_api.py:1330`), trois fonctions de `push.py`
sont remplacées dans les tests ; le code les appelle toujours par le module (`push.poster(…)`), pour que le remplacement soit vu :

- `poster(url, corps, entetes)` : le seul appel réseau (`requests.post`) ;
- `attendre(secondes)` : les pauses (entre deux essais, et avant la relecture du reçu d'essai) ;
- `maintenant()` : l'horloge UTC de **tous** les compteurs et de toutes les dates : anti-rafale, limites des mentions, limite de l'essai,
  limite du retrait, tickets (15 minutes, 24 h), appareils (180 jours), `maj_le`, « à venir » des événements.

S'y ajoute `reinitialiser()`, qui vide les compteurs en mémoire entre deux sections de tests (comme `securite.reinitialiser_limite()`, `securite.py:208-210`).

## 4. Déclencheurs

**Règles communes à tous les envois :**

- jamais vers l'auteur ;
- jamais vers un compte désactivé ou dont la session a été coupée ;
- seulement si le destinataire a laissé la catégorie active ;
- une personne est désignée par son prénom et l'initiale de son nom (« Prénom N. ») ; jamais de numéro de licence, de points ni d'âge ;
- **jamais le texte d'un message de la discussion.**

| Événement | Qui reçoit | Titre / corps | Lien à l'appui | Catégorie (défaut), priorité, durée, `tag` |
| :--- | :--- | :--- | :--- | :--- |
| Annonce publiée avec « Importante » (bureau, admin) | Tout le club | `Important : {titre}` / début du texte | `/?tab=feed&post={id}` | `annonces` (**activée**), haute, 3 jours, — |
| Message avec mention `@` | Les personnes mentionnées (10 au plus par message, limites du §3.7) | `Discussion du club` / `{Prénom N.} t'a mentionné` | `/chat` | `mentions` (coupée), haute, 1 jour, — |
| Message dans la discussion | Les abonnés, sauf les mentionnés notifiés ; une notification toutes les 10 min au plus | `Discussion du club` / `Nouveau message de {Prénom N.}` | `/chat` | `messages` (coupée), normale, 1 jour, `discussion` |
| Événement créé (à venir, « Prévenir les membres ») | Tout le club | `Nouvel événement : {titre}` / `Sam. 14/11 à 14:00 · {lieu}` | `/?tab=agenda&evt={id}` | `evenements` (coupée), haute, 3 jours, `evt-{id}` |
| Événement modifié (date, heure ou lieu changé ; à venir ; « Prévenir ») | Tout le club | `Événement modifié : {titre}` / `Désormais sam. 14/11 à 15:00 · {lieu}` | idem | idem |
| Événement annulé (à venir, « Prévenir ») | Tout le club | `Événement annulé : {titre}` / `Prévu sam. 14/11 à 14:00.`, suivi de ` Motif dans l'app.` **seulement si un motif existe** | idem | idem |
| Essai (Réglages → Notifications) | Soi-même, sur tous ses appareils | `PingMaster` / `Notification d'essai : tout fonctionne.` | `/notifications` | `general` (toujours), haute, 1 heure, — |
| Annonce ou événement supprimé | Personne | — | — | — |

Précisions :

- **« Prévenir les membres » (`prevenir`).** Si le champ est absent : **faux pour un événement de type `entrainement`, vrai sinon**.
  La règle vaut pour la création, la modification (avec le type après modification) et l'annulation. L'app suit la même règle (§7.8).
- **Modification.** Seul un changement de date, d'heure ou de lieu prévient. Corriger le titre, la description ou le type ne prévient personne.
  La comparaison porte sur ce qui s'affiche : date au format `AAAA-MM-JJ`, espaces en trop ignorés (« 14:00 » et « 14:00  » sont la même heure,
  y compris sur une ligne ancienne). L'heure et le lieu sont d'ailleurs enregistrés sans espaces en trop, à la création comme à la modification.
- **« À venir ».** La date de l'événement (la nouvelle, pour une modification) est aujourd'hui ou plus tard, comparée en UTC et sur la date seule,
  comme les présences. Conséquence acceptée : un événement du jour à 10 h, modifié à 20 h, prévient encore ; de même entre minuit et 1 ou 2 h,
  heure de Paris. Aucun fuseau à gérer, donc pas de paquet `tzdata` (indispensable à `zoneinfo` sous Windows).
- **Date illisible.** Le serveur accepte encore une date libre (`routers/evenements.py:22-25`). Un tel événement est enregistré, sans notification.
- **Jours en français, écrits en dur** (`lun.` … `dim.`) : `strftime("%a")` dépend de la langue du système, anglaise sur Render.
  Sans heure : `Sam. 14/11` ; sans lieu : pas de « · ».
- **Motif d'annulation.** Jamais dans la notification, car il peut être personnel (« X est malade ») ; il s'affiche dans l'agenda.
- **Annonce importante.** Son titre et le début de son texte apparaissent sur l'écran verrouillé ; le formulaire le dit (§7.7).
- **Mentions.** L'app envoie des **identifiants de comptes**, pas le texte « @Prénom », qui serait ambigu (homonymes, prénoms composés).
  Le serveur ne garde que des comptes actifs du club, sans l'auteur et sans doublon, et les enregistre dans `messages.mentions` pour la mise en valeur.

## 5. Tâche quotidienne

### 5.1 Route `POST /taches/quotidiennes`

- **Protection.** L'en-tête `X-Tasks-Token` est comparé à la variable `TASKS_TOKEN`, relue à chaque appel. `.strip()` s'applique aux deux
  (un espace collé par erreur). La comparaison prend toujours le même temps : `hmac.compare_digest` appliqué à des **octets**
  (sur des `str`, elle lève une erreur dès qu'un caractère n'est pas ASCII).
- **Variable absente ou trop courte (moins de 32 caractères)** : réponse **503**. Ce contrôle est indispensable, car `compare_digest(b"", b"")`
  vaut vrai : sans lui, un en-tête vide ouvrirait la route.
- **En-tête absent ou faux** : réponse **401**, avec l'anti-force-brute de la connexion (`securite.py:190`, `:198`) : 429 après 10 échecs
  en 15 minutes depuis une même adresse.
- **Contenu dans ce lot** (aucun rappel) :
  1. lecture des reçus des tickets âgés de 15 minutes à 24 h, par lots de 1 000, avec 3 essais comme l'envoi ;
  2. effacement des tickets de plus de 24 h ;
  3. effacement des appareils inutiles (§2.3) et de leurs tickets.
- **Réponse.** Elle s'affiche dans le journal GitHub, gardé 90 jours : elle ne contient donc que des compteurs.
  Exemple : `{"recus": {"ok": 12, "DeviceNotRegistered": 1}, "tickets_effaces": 13, "appareils_effaces": 2}`.
- **Idempotente.** L'appeler deux fois de suite ne change rien de plus.
- **Erreur imprévue** (base indisponible, réponse d'Expo inattendue) : réponse **500** « Échec de la tâche quotidienne. »,
  et le journal ne note que la classe de l'erreur, comme les tâches de fond (§3.1). Le workflow échoue : GitHub envoie un e-mail.
- **L'heure.** Dans ce lot, la tâche ne fait que du ménage. 18 h 07 réveille en plus le serveur avant l'entraînement du soir.

### 5.2 Workflow `.github/workflows/taches-quotidiennes.yml` (fichier complet)

```yaml
name: Tâches quotidiennes

on:
  schedule:
    - cron: "7 18 * * *"
      timezone: "Europe/Paris"
  workflow_dispatch:

permissions: {}

concurrency:
  group: taches-quotidiennes
  cancel-in-progress: false

jobs:
  taches:
    runs-on: ubuntu-latest
    timeout-minutes: 15
    env:
      API: https://pingmaster-api.onrender.com
    steps:
      - name: Réveil du serveur
        run: |
          for i in 1 2 3 4 5; do
            if curl -fsS --max-time 75 -H "Accept: application/json" "$API/" | grep -q '"online"'; then exit 0; fi
            echo "Tentative $i : serveur pas encore prêt"
            sleep 15
          done
          echo "::error::API injoignable"
          exit 1
      - name: Tâches du jour
        env:
          TASKS_TOKEN: ${{ secrets.TASKS_TOKEN }}
        run: |
          test -n "$TASKS_TOKEN" || { echo "::error::Secret TASKS_TOKEN absent"; exit 1; }
          curl -sS --fail-with-body --max-time 120 --retry 2 --retry-delay 20 \
            -X POST -H "X-Tasks-Token: $TASKS_TOKEN" "$API/taches/quotidiennes"
```

- **Horaire.** 18 h 07, heure de Paris, toute l'année, grâce au champ `timezone` que GitHub accepte depuis mars 2026.
  La minute 07 évite le début d'heure, où GitHub retarde les tâches planifiées.
- **Repli.** Si GitHub refusait le champ, on écrirait `cron: "7 17 * * *"` (heure UTC) : 18 h 07 en hiver, 19 h 07 en été.
- **Retard ou exécution sautée.** GitHub peut retarder une exécution planifiée, et parfois la **sauter**. Rien n'est perdu durablement :
  les reçus sont aussi lus après chaque envoi, un reçu manqué redonne son erreur à l'envoi suivant, et les appareils se comptent en jours.
- **Réveil d'abord.** Le workflow appelle `GET /` jusqu'à ce que le serveur réponde, puis envoie un seul `POST`
  (`--retry` ne rejoue que les erreurs passagères, jamais un 401).
- **Aucun droit.** `permissions: {}` : le workflow n'a aucun droit sur le dépôt et n'utilise aucune action tierce. Le secret passe par `env:`,
  masqué dans les journaux. L'adresse de l'API n'est pas un secret : elle figure déjà dans `constants/config.ts:3`.
- **E-mails d'échec.** GitHub les envoie au compte qui a modifié en dernier la ligne `cron` : celui qui pousse le fichier (Nimro59).
- **Coût.** Environ 31 minutes par mois, sur environ 2 000 gratuites pour un dépôt privé. La désactivation automatique après 60 jours sans
  commit ne touche que les dépôts publics (à retenir si le dépôt redevient public un jour).
- **Lancement à la main.** Bouton « Run workflow », visible une fois le fichier poussé sur `main`.

## 6. Routes

### 6.1 Tableau

| Route | Qui | Rôle |
| :--- | :--- | :--- |
| `POST /moi/appareils` | connecté (403 avec un mot de passe temporaire) | `{token, plateforme}` : enregistre ou rafraîchit l'appareil, le rattache au compte, `version` = `jeton_version`, `actif = 1`. Réponse `{"status": "enregistré"}`, sans le jeton. Jeton absent, trop long ou mal formé : 422 « Jeton de notification invalide. » (forme attendue : `ExponentPushToken[…]` ou `ExpoPushToken[…]`, avec entre les crochets 1 à 200 caractères ASCII imprimables, sans espace ni `]` ; un caractère de contrôle, NUL compris, ou non ASCII est refusé, jamais une erreur 500) ; autre plateforme : 422. Ces contrôles sont faits dans la route, pour qu'un 422 ne recopie jamais le jeton reçu. |
| `POST /appareils/retrait` | **sans session** ; 30 appels par heure et par adresse IP, puis 429 | `{token}` : efface l'appareil et ses tickets. Réponse toujours `{"status": "retiré"}` (§6.2). |
| `GET /moi/notifications` | connecté | `[{categorie, libelle, active}]` pour `annonces`, `evenements`, `mentions`, `messages`. La liste vient du serveur : l'écran affichera seul les catégories des lots 4 et 5. |
| `PUT /moi/notifications/{categorie}` | connecté | `{active}` (booléen strict, sinon 422). Catégorie inconnue, ou `general` : 404. Réponse : la catégorie modifiée. |
| `POST /moi/notifications/essai` | connecté ; une fois par minute (429) | Envoi immédiat (catégorie `general`) à ses propres appareils, puis relecture des reçus environ 5 s après : `InvalidCredentials` se voit tout de suite. Réponse `{appareils, acceptes, ecartes, erreurs}`, par exemple `"erreurs": {"InvalidCredentials": 1}`. |
| `GET /chat/membres` | connecté | `[{id, prenom, nom}]` des comptes actifs du club, pour proposer les mentions. Ni e-mail, ni rôle. |
| `POST /chat` | connecté | Accepte en plus `mentions: [id]` (10 au plus, sinon 422 ; doublons retirés). La réponse ne change pas. |
| `GET /chat` | connecté | Renvoie en plus `mentions` (liste d'identifiants, vide sans mention). |
| `POST /vestiaire` | entraîneur et plus ; **`important: true` : bureau et admin** (sinon 403 « Action réservée : bureau. », rien n'est enregistré) | Accepte en plus `important`. Titre de 1 à 120 caractères, texte de 1 à 5 000. Réponse `{message, id}` (`id` ajouté). |
| `GET /vestiaire` | connecté | Renvoie en plus `important` (vrai ou faux). |
| `DELETE /vestiaire/{id}` | entraîneur et plus s'il en est l'auteur ; bureau ; admin | Supprime l'annonce. 404 si elle n'est pas du club ; 403 « Action réservée : auteur, bureau ou admin. » sinon. Personne n'est prévenu. Réponse `{"status": "supprimé"}`. |
| `POST /evenements` | entraîneur et plus | Accepte en plus `prevenir` (défaut selon le type, §4) ; enregistre `auteur_id`. Au plus : titre 120, lieu 120, description 2 000, date 20, heure 20, type 30 caractères (sinon 422). Heure et lieu enregistrés sans espaces en trop. Réponse `{message, id}` (`id` ajouté). |
| `PATCH /evenements/{id}` | entraîneur et plus s'il en est l'auteur ; bureau ; admin. Événement sans auteur : bureau et admin | Modifie titre, date, heure, lieu, description et type, avec `prevenir`. Champ absent ou `null` : inchangé. Mêmes longueurs et même nettoyage des espaces que la création. 404 si l'événement n'est pas du club, 409 s'il est annulé. Réponse : l'événement modifié. |
| `POST /evenements/{id}/annulation` | idem | `{motif?, prevenir?}` (motif de 200 caractères au plus). **Corps facultatif** : sans corps, comme `{}` (l'app n'en envoie pas sans motif). 409 si l'événement est déjà annulé. Réponse : l'événement annulé. |
| `DELETE /evenements/{id}` | idem | Supprime l'événement. Personne n'est prévenu : pour prévenir, on annule. Réponse `{"status": "supprimé"}`. |
| `GET /evenements` | connecté | Renvoie en plus `statut`, `motif_annulation`, `auteur_id` et `maj_le`. |
| `POST /taches/quotidiennes` | en-tête `X-Tasks-Token` | §5.1. |

Les refus de rôle commencent tous par « Action réservée », comme ceux de `exiger` (`securite.py:134-142`).

### 6.2 Retrait par possession du jeton (`POST /appareils/retrait`)

- **Pourquoi sans session.** À la déconnexion, l'app efface son jeton de connexion (`hooks/useSession.tsx:57`). Un retrait signé partirait
  trop tard, et jamais si le téléphone est hors ligne : le téléphone continuerait de recevoir les notifications de l'ancien compte.
- **Aucun droit nouveau.** Le jeton Expo est déjà un secret porteur : selon la doc Expo, qui le détient peut envoyer des notifications à ce téléphone.
  Pouvoir le retirer ne donne rien de plus.
- **Rien n'est révélé.** Réponse toujours `{"status": "retiré"}` : jeton connu (quel que soit son compte), inconnu ou mal formé
  (caractère de contrôle, NUL ou non ASCII compris : aucune écriture, jamais d'erreur 500).
  Seul un corps sans `token`, ou un jeton de plus de 255 caractères, donne 422.
- **Limite.** 30 appels par heure et par adresse IP (`adresse_ip`, `securite.py:155-165`), comptés sur `push.maintenant()`.
- **`AVANT_MDP` ne change pas** (`securite.py:97`) : la route n'a pas besoin de session, elle fonctionne donc aussi depuis l'écran de mot de passe forcé (`app/mdp.tsx:78`).

### 6.3 Autres changements

- **Mot de passe temporaire.** Tant qu'il n'est pas changé, `/moi/appareils`, `/moi/notifications…` et `/chat/membres` répondent 403 (`securite.py:125`).
  C'est voulu : l'app s'enregistre après le changement de mot de passe.
- **Suppression de compte.** `DELETE /moi` efface, dans la même transaction et dans cet ordre (clés étrangères sous PostgreSQL) :
  1. les tickets des appareils du compte (`DELETE FROM tickets_push WHERE appareil_id IN (SELECT id FROM appareils WHERE utilisateur_id = ?)`) ;
  2. les appareils ;
  3. les préférences ;
  4. puis remet `evenements.auteur_id` à vide, et fait le reste comme aujourd'hui (`routers/auth.py:258-265`).
- **Au passage.** `POST /chat` referme sa connexion à la base dans un `try/finally` (`routers/chat.py:20-27`).
- **Version.** L'API passe en 1.4.0 (`api.py:22`) ; les routeurs `notifications` et `taches` s'ajoutent en `api.py:12` et `:41`.
- **Compatibilité.** L'app actuelle (lot 2) fonctionne avec l'API 1.4.0 : tous les champs nouveaux sont facultatifs.

## 7. App

### 7.1 Où les notifications fonctionnent

Seulement dans l'APK Android, sur un vrai téléphone : `Platform.OS === 'android' && Device.isDevice && !isRunningInExpoGo()`.
Partout ailleurs, l'app n'appelle rien d'expo-notifications :

- **sur le web**, `getLastNotificationResponse()` lève une exception (`nm/expo-notifications/build/NotificationsEmitter.js:107`), qui ferait planter toute l'app ;
- **dans Expo Go**, les notifications distantes ont été retirées depuis le SDK 53 ;
- **sur un émulateur**, écarté par `Device.isDevice` : il pourrait obtenir un jeton s'il a les services Google, mais il ne doit pas s'enregistrer.

Chaque appel natif est entouré d'un `try/catch` : un module absent ou en erreur ne peut pas empêcher l'app de démarrer.
L'écran Réglages → Notifications reste accessible partout, car les préférences appartiennent au **compte**.

### 7.2 Enregistrement du téléphone (`utils/push.ts`, `hooks/usePush.ts`)

**Sans autorisation, aucun jeton.** L'app lit d'abord l'autorisation (lecture locale, sans réseau). Tant qu'elle n'est pas accordée,
l'app **n'appelle jamais** `getExpoPushTokenAsync` : cette fonction envoie à Expo (États-Unis) des identifiants du téléphone et active
l'enregistrement automatique. Elle retire seulement le jeton en cache, s'il y en a un.

**Quand ?** Seulement avec une session ouverte et sans mot de passe forcé (sinon la route répondrait 403) :

| Moment | Enregistrement |
| :--- | :--- |
| Connexion, inscription | forcé |
| Changement de mot de passe (`hooks/useMdp.ts:17`) | forcé : la `version` change |
| « Activer » accordé (carte ou écran Notifications) | forcé |
| Démarrage de l'app avec une session | au plus une fois par jour (rafraîchit `maj_le`) |
| Retour dans l'app | seulement si l'autorisation a changé : accordée → enregistrement ; retirée → retrait |

- L'effet dépend de valeurs stables (`moi.id`, `doit_changer_mdp`, autorisation), pas de l'objet `moi`, rechargé à chaque retour dans l'app
  (`hooks/useSession.tsx:101-108`) : pas de `POST` à chaque retour.
- Pas d'écouteur `addPushTokenListener` : le jeton Expo reste stable, et `getExpoPushTokenAsync` active déjà la mise à jour automatique chez Expo.

**Comment ?** `getExpoPushTokenAsync({ projectId })` (identifiant de `app.json:43`, lu par expo-constants), puis
`POST /moi/appareils { token, plateforme: 'android' }`. Si la session a changé entre-temps (compteur `gen`, `hooks/useSession.tsx:48-49`),
rien n'est envoyé. En cas d'échec (hors ligne, serveur endormi), rien ne s'affiche ; l'app réessaie au démarrage suivant.

**Cache du jeton.** Le dernier jeton enregistré, le compte et le jour sont gardés en mémoire et dans le stockage local
(AsyncStorage, déjà utilisé par `utils/jeton.ts`). L'app a ainsi toujours son jeton sous la main pour le retirer, sans appel à Expo.

**Retrait** (`POST /appareils/retrait { token }`, sans session) :

- **déconnexion volontaire** (`logout`, appelée depuis `app/compte.tsx` et `app/mdp.tsx:78`) ;
- **autorisation retirée** dans le téléphone.

L'app note d'abord un **retrait en attente** dans le stockage local, puis appelle la route sans attendre la réponse : la déconnexion reste
instantanée. En cas de succès, la note est effacée ; sinon, l'app réessaie au lancement suivant, même sans session.
À la déconnexion, elle vide aussi le volet de notifications (utile sur un téléphone partagé en famille).

Les autres fins de session :

- **suppression du compte** (`logoutWith`, `hooks/useCompte.ts:65`) : le serveur a déjà tout effacé (`DELETE /moi`) ; l'app vide son cache et le volet ;
- **expiration** (`hooks/useSession.tsx:81-83`) : **aucun retrait** (§2.3).

`end` (`hooks/useSession.tsx:51-58`) sert à ces trois cas : le retrait va donc dans `logout`, et le ménage dans `logoutWith`, pas dans `end`.

**Ordre garanti.** Enregistrements et retraits passent par une seule file (une promesse chaînée) : un `POST` lancé juste avant la déconnexion
ne peut pas arriver après le retrait et réenregistrer l'appareil. Un enregistrement réussi efface le retrait en attente du même jeton :
sinon, au lancement suivant, ce retrait effacerait l'appareil qu'on vient d'enregistrer.

### 7.3 Canaux Android

Un canal regroupe un type de notifications, réglable par l'utilisateur dans son téléphone.

- L'app crée ses canaux au lancement, avant toute demande d'autorisation : Android 13 n'affiche pas la demande tant qu'aucun canal n'existe.
  L'appel est local et peut être répété sans effet.
- **Une fois un canal créé, son importance ne peut plus changer** : ce choix est définitif.

| Canal (= catégorie) | Nom dans les réglages du téléphone | Importance |
| :--- | :--- | :--- |
| `annonces` | Annonces importantes | haute (bannière) |
| `evenements` | Événements | haute |
| `mentions` | Mentions | haute |
| `messages` | Discussion | normale (pas de bannière) |
| `general` | Général | haute |

**Règle pour la suite : le serveur n'envoie jamais un `channelId` que l'app installée ne crée pas.** Le canal de repli « Miscellaneous »
(`BaseNotificationBuilder.kt:61-75`) n'est prouvé que l'app ouverte ; app fermée, c'est Firebase qui affiche la notification, et la doc Expo
dit qu'un canal inconnu n'est pas affiché. Un canal des lots 4 ou 5 arrivera donc d'abord par `eas update`, et ne servira qu'ensuite.

### 7.4 Carte d'autorisation (`components/club/NotifCard.tsx`)

- **Jamais** au premier lancement ni sur l'écran de connexion.
- **Une carte « Reste informé »** en tête de l'accueil (`ListHeaderComponent`, `app/(tabs)/index.tsx:87-106`) :
  « Les annonces importantes du club, directement sur ton téléphone. Événements, mentions et discussion : à activer dans Réglages → Notifications. »
  - « Activer » ouvre le dialogue d'Android, puis enregistre le téléphone ;
  - « Plus tard » masque la carte pendant 14 jours. Ce choix est gardé sur le téléphone.
- **Quand l'afficher.** Sur un téléphone où les notifications fonctionnent (§7.1), si l'autorisation n'est pas accordée et qu'Android peut encore la demander.
  Sur Android 13 et plus, avant toute demande, le téléphone répond « refusé, mais on peut redemander »
  (`NotificationPermissionsModule.kt:70-72`) : l'app se fie seulement à « accordée » et « peut redemander », jamais à « pas encore demandé ».
- **Deux refus au plus.** Android n'affiche son dialogue que deux fois. Ensuite, l'écran Notifications propose
  « Ouvrir les réglages du téléphone », avec `Linking.openSettings()` de React Native (aucun module natif nouveau).
- **Android 12 et avant.** L'autorisation est accordée d'office : pas de carte, enregistrement discret.

### 7.5 Réception et appui

- **App ouverte.**
  - `setNotificationHandler`, défini au niveau du module dans `utils/push.ts`, affiche bannière, liste et son. Sans lui, Android n'afficherait rien app ouverte.
  - Exception : si la notification mène à l'écran déjà affiché, elle ne s'affiche pas. Par exemple, la discussion ouverte se recharge déjà toutes les 2 s (`constants/config.ts:5`).
  - Une annonce ou un événement reçu recharge l'accueil.
- **Appui.**
  - Seuls ces liens sont acceptés : `/`, `/?tab=feed&post=N`, `/?tab=agenda&evt=N`, `/chat` et `/notifications`. Tout autre lien est ignoré.
  - Seul l'appui simple compte (`DEFAULT_ACTION_IDENTIFIER`).
- **App fermée ou en arrière-plan.**
  - Le lien vient de `getLastNotificationResponse()` ou de l'écouteur d'appui, dédoublonné par identifiant de notification.
  - Il est gardé jusqu'à ce que la session soit prête, après l'écran « Connexion au club… » (`app/_layout.tsx:60-75`), puis ouvert.
  - Ensuite, `clearLastNotificationResponse()` : sans lui, un rechargement du JavaScript (quand une mise à jour s'applique) rouvrirait le même écran.
  - Si la session a expiré, le lien attend la reconnexion. Le bouton retour ramène à l'accueil.
- **Liens lus par l'accueil.** Aujourd'hui, l'onglet est fixé en dur (`app/(tabs)/index.tsx:50`) et l'accueil ne lit aucun paramètre :
  `/?tab=agenda&evt=12` ne ferait rien de plus que `/`. Désormais :
  - `useLocalSearchParams` lit `tab`, `post` et `evt`, dans un effet qui réagit aussi quand l'accueil est **déjà** affiché
    (l'app ouvre ces liens avec `router.navigate`, qui met alors à jour les paramètres) ;
  - l'accueil change d'onglet et recharge, car le `useFocusEffect` de `hooks/useFeed.ts:47-51` ne se relance pas sur un écran déjà affiché ;
  - la liste défile jusqu'à l'élément et le met en valeur quelques secondes (bordure `C.primary`) ;
  - élément introuvable (supprimé entre-temps) : message « Cette annonce n'existe plus. » ou « Cet événement n'existe plus. » ;
  - les paramètres sont ensuite vidés (`router.setParams`).

### 7.6 Réglages → Notifications (`app/notifications.tsx`, `hooks/useNotifs.ts`)

Dans les Réglages, le faux interrupteur (`app/(tabs)/settings.tsx:72`) devient un lien vers ce nouvel écran. En dessous, l'état du téléphone :
« Activées », « Bloquées dans le téléphone » ou « Indisponibles ici » (web, Expo Go). L'écran est déclaré dans le groupe protégé (`app/_layout.tsx:79-89`).

L'écran a trois parties :

1. **Ce téléphone**
   - Il affiche l'état de l'autorisation, avec selon le cas un bouton « Activer » ou « Ouvrir les réglages du téléphone ».
   - Cet état est relu à chaque affichage et à chaque retour dans l'app (par exemple au retour des réglages du téléphone).
2. **Catégories**
   - Un interrupteur par catégorie, dans l'ordre et avec les libellés renvoyés par le serveur. Par défaut, seules les annonces importantes sont actives.
   - L'interrupteur agit immédiatement ; en cas d'échec, il revient à sa position précédente et un message s'affiche.
3. **« M'envoyer une notification d'essai »**
   - Ce bouton vérifie d'un coup la clé FCM, le canal, l'affichage et l'ouverture du lien.
   - Réponse : « Envoyée à 1 appareil », « Aucun appareil enregistré », « Envois suspendus sur le serveur » (`PUSH_POUR`),
     ou le code d'erreur d'Expo (`InvalidCredentials` : clé FCM absente ou mal déposée).

L'écran n'utilise que les briques existantes de `components/ui/` : `Group`, `Row`, `Toggle`, `Notice` et `Btn`. La logique va dans `hooks/useNotifs.ts`.

### 7.7 Annonces (`app/modal.tsx:59-66`, `hooks/useFeed.ts:86-89`, `components/club/PostCard.tsx`)

- **Interrupteur « Importante », visible du bureau et de l'admin seulement** (`can('bureau')`). Sous-titre :
  « Prévient les membres. Le titre et le début du texte apparaîtront sur les téléphones, même verrouillés. »
- **Longueurs** : `maxLength` de 120 sur le titre et de 5 000 sur le texte ; sinon le serveur répondrait 422 « Données invalides ».
- **Badge « Importante »** dans `PostCard`.
- **Suppression** : bouton « Supprimer » sur la carte, pour l'auteur, le bureau et l'admin, avec confirmation (`ask`, `utils/ask.ts`),
  puis `DELETE /vestiaire/{id}`. Personne n'est prévenu.

### 7.8 Événements (`app/modal.tsx:68-105`, `hooks/useFeed.ts:91-94`, `components/club/EventRow.tsx`)

- **Formulaire.** Titre (120), Date, Heure, Type, **Lieu** et **Description** (nouveaux), **« Prévenir les membres »** :
  - le lieu est prérempli avec la salle du club (`club.salle_nom`), sinon « Salle du club » ; 120 caractères au plus ;
    il remplace le `'Salle'` en dur (`hooks/useFeed.ts:93`) ;
  - la description est facultative, 2 000 caractères au plus.
- **« Prévenir les membres »** : décoché pour un entraînement, coché pour un match ou une réunion ; il suit le type tant qu'on ne l'a pas touché.
  Sous-titre : « Seuls les membres qui ont activé les notifications d'événements sont prévenus. »
- **Modification.** L'auteur, le bureau et l'admin (`can('entraineur')` et `auteur_id === moi.id`, ou `can('bureau')`) touchent un événement :
  le formulaire s'ouvre en modification (`/modal?kind=event&id=…`, paramètre `kind` déjà lu en `app/modal.tsx:24`), prérempli, avec :
  - « Enregistrer » (`PATCH`) ;
  - « Annuler l'événement » : motif facultatif (200 caractères), « Prévenir les membres » ;
  - « Supprimer » : confirmation ; personne n'est prévenu.

  Un événement ancien, sans auteur, n'est modifiable que par le bureau et l'admin.
- **Agenda.** Badge « Annulé », motif affiché, carte estompée. Le « prochain événement » de l'accueil saute les événements annulés (`hooks/useFeed.ts:58`).
- **`EventRow`** ne réagit à l'appui que pour ceux qui peuvent modifier (`components/club/EventRow.tsx:15`, aujourd'hui une `Card` sans `onPress`).

### 7.9 Mentions (`app/chat.tsx`, `hooks/useChat.ts`)

- La liste des membres (`GET /chat/membres`) est chargée à l'ouverture de la discussion.
- Quand on tape `@`, des suggestions (prénom et nom) s'affichent au-dessus du champ (`app/chat.tsx:53-74`) ; on ne se propose pas soi-même.
  Le choix insère « @Prénom Nom ».
- À l'envoi (`hooks/useChat.ts:41`), l'app joint `mentions` : les identifiants des personnes dont « @Prénom Nom » figure encore dans le texte, 10 au plus.
- Dans la bulle (`app/chat.tsx:80-90`), « @Prénom Nom » est mis en valeur pour les comptes de `mentions`, plus nettement si c'est moi.

### 7.10 Confidentialité (`app/confidentialite.tsx`)

À ajouter :

- **les nouvelles données** : l'identifiant de notification du téléphone (jeton Expo), sa plateforme et ses dates ; les préférences de notification ;
  les comptes mentionnés dans un message ;
- **les nouveaux prestataires** : Expo (650 Industries) et Google (Firebase Cloud Messaging), par qui passent les notifications,
  **aux États-Unis : transfert hors de l'Union européenne**. Y transitent le titre et le corps de chaque notification, jamais le texte d'un message de la discussion ;
- **la liste des membres** (prénom et nom), visible de tous les membres pour les mentions ;
- **sur le téléphone** : le jeton de notification, gardé en cache, et le choix « Plus tard » ;
- **les règles d'effacement** : à la déconnexion, quand l'autorisation est retirée, à la suppression du compte, quand la session est coupée,
  et après 6 mois sans ouverture de l'app.

La liste des hébergeurs (l. 68) et la phrase « l'application ne garde que ton jeton de connexion » (l. 70) sont corrigées en conséquence.

### 7.11 Fichiers

- **Nouveaux** : `utils/push.ts`, `hooks/usePush.ts`, `hooks/useNotifs.ts`, `app/notifications.tsx`, `components/club/NotifCard.tsx`.
- **Modifiés** : `app/_layout.tsx`, `hooks/useSession.tsx`, `hooks/useMdp.ts`, `app/(tabs)/settings.tsx`, `app/(tabs)/index.tsx`, `app/modal.tsx`,
  `hooks/useFeed.ts`, `components/club/PostCard.tsx`, `components/club/EventRow.tsx`, `app/chat.tsx`, `hooks/useChat.ts`, `app/confidentialite.tsx`,
  `types/index.ts` (`Post.important` et `auteur_id`, `Evenement.statut`, `motif_annulation` et `auteur_id`, `Message.mentions`, nouveaux types `Pref` et `Membre`).
- **Inchangés** : `app.json`, `package.json`.

## 8. Tests

Les tests vont dans `tests/test_api.py` et tournent sur SQLite, puis sur PostgreSQL (conteneur Docker `pingmaster-pg`). Ils n'ont pas besoin de réseau :

- un faux `poster` enregistre les appels (adresse, corps, en-têtes) et renvoie des réponses écrites à l'avance ;
- `attendre` ne fait aucune pause ;
- l'horloge `push.maintenant` est réglable, puis rétablie en fin de section ;
- toutes les données sont inventées : comptes `…@test.fr`, prénoms et noms de fantaisie, jetons `ExponentPushToken[test-…]`.

Chaque nouvelle section ouvre son propre `TestClient`, comme U (`:1405`) et V (`:1767`).

**En tête du fichier**, avant le premier `TestClient` :

- `TASKS_TOKEN` de test (44 caractères inventés) ; `PUSH_POUR` et `EXPO_ACCESS_TOKEN` retirés de l'environnement ;
- `import push`, puis `push.poster` remplacé par le faux et `push.attendre` par une fonction sans pause.

Ainsi les sections A à V, qui publient des annonces, des événements et des messages, ne touchent jamais le réseau ; sans appareil enregistré,
`poster` n'est même pas appelé.

**Retouches de l'existant**

| Où | Changement |
| :--- | :--- |
| Section 0 (`:130`) | `versions() == [1, 2, 3, 4]` aux deux passages ; colonnes exactes de `appareils`, `preferences_notif` et `tickets_push` ; nouvelles colonnes ; ancien post `important = 0`, ancien événement `statut = 'prevu'` et `auteur_id` vide, anciens messages sans `mentions`. |
| `PUBLIQUES` (`:261`) | Ajout de `POST /taches/quotidiennes` et `POST /appareils/retrait`, routes sans session. Sinon `tout_refuse` (`:282`, `:375-376`) et la boucle du mot de passe temporaire (`:861-865`) attendraient un 401 ou un 403 qu'elles ne reçoivent pas : le retrait répond 422 à un corps vide, la route des tâches 401 (503 sans la variable), et ces échecs d'en-tête compteraient dans l'anti-force-brute de l'adresse des tests. |
| A (`:279`) | Version 1.4.0. |
| C (`:438`) | Forme exacte d'un message : `mentions` en plus. |
| F (`:556-570`) | Membre : 403 sur `PATCH`, annulation et `DELETE` d'un événement, et sur `DELETE /vestiaire/1`. Membre et entraîneur : 403 sur `POST /vestiaire` avec `important: true`, et rien n'est enregistré. |
| Q (`:953-975`) | Avant la suppression d'« eph » (entraîneur) : un appareil, une préférence, un ticket, un événement créé. Après : plus aucune ligne d'appareil, de préférence ni de ticket pour ce compte, et `auteur_id` vide sur l'événement. |

**W. Appareils, retrait, préférences, essai**

1. `POST /moi/appareils` : jeton valide → 200, sans le jeton dans la réponse. Refusés (422) : `abc`, crochet manquant, espace, 256 caractères, autre préfixe,
   NUL, autre caractère de contrôle, DEL, demi-caractère UTF-16 isolé, lettre accentuée (jamais 500) ; plateforme autre qu'`android`.
2. Le même jeton enregistré deux fois : une seule ligne, `maj_le` avancée, `cree_le` inchangée.
3. Un jeton repris par un autre compte : ligne réattribuée, `version` = celle du nouveau compte ; l'ancien compte n'est plus visé.
4. 11 appareils enregistrés : 10 lignes, le plus ancien effacé avec ses tickets.
5. Après un changement de mot de passe, le réenregistrement met `version` à jour ; un appareil en `actif = 0` réenregistré repasse à 1.
6. Retrait : jeton connu (de n'importe quel compte) → ligne et tickets effacés ; jeton inconnu ou mal formé (les caractères du point 1
   compris) → rien d'effacé ; même réponse dans tous les cas ; fonctionne sans session et avec une session à mot de passe temporaire. 31e appel d'une même adresse dans l'heure → 429 ;
   autre adresse → 200 ; une heure plus tard (horloge) → 200.
7. Mot de passe temporaire : `POST /moi/appareils` → 403 (boucle existante).
8. Aucune réponse de ces routes ne contient `PushToken`.
9. Préférences : valeurs par défaut (seule `annonces` active), libellés et ordre ; modifier une catégorie ne change qu'elle ;
   la même valeur deux fois → une ligne ; catégorie inconnue ou `general` → 404 ; valeur non booléenne → 422.
10. Essai : un appel à `poster`, catégorie `general`, lien `/notifications`, priorité haute, vers ses seuls appareils, même si toutes ses catégories
    sont coupées ; `attendre(5)` puis lecture du reçu : `InvalidCredentials` remonte dans `erreurs` ; deuxième essai dans la minute → 429 ;
    61 s plus tard → 200 ; sans appareil → `appareils: 0` et aucun appel.

**X. Service d'envoi**

1. Aucun appareil visé : aucun appel à `poster`.
2. Filtres de destinataires :
   - catégorie coupée → absent ; réactivée → présent ;
   - **compte désactivé → absent**, même après réactivation sans réenregistrement (`version`) ; réenregistré → présent ;
   - mot de passe changé, ou réinitialisé par l'admin → anciens appareils absents ;
   - appareil en `actif = 0` → absent ;
   - compte d'un autre club (inséré par `sql`) → jamais ; auteur → jamais.
3. `PUSH_POUR` : absente ou vide → tous ; `aucun` → aucun appel, essai compris ; `"<id1>, <id2>"` → seulement eux, les autres comptés « écartés » ;
   valeur illisible → aucun appel ; changée entre deux envois → prise en compte sans redémarrage.
4. Lots : 230 appareils → 3 appels (100, 100, 30) ; chaque message fait moins de 4 096 octets en JSON ; titre de 100 et corps de 240 caractères au plus, avec « … ».
5. Tickets : `ok` → lignes `tickets_push` ; `DeviceNotRegistered` → `actif = 0` ; autre erreur → rien de changé.
   Un ticket de moins, ou de plus, que de messages (avec un `DeviceNotRegistered` parmi eux) → « tickets manquants » au journal,
   aucune ligne `tickets_push`, aucun appareil désactivé.
6. Réseau : exception réseau, ou 500 puis 200 → 2 essais ; 500 trois fois → 3 essais puis abandon ; 429 → nouvel essai ; 400 → un seul essai ;
   pauses de 2 puis 4 s ; la route répond toujours 200.
7. `PUSH_TOO_MANY_EXPERIENCE_IDS` : jetons étrangers en `actif = 0`, un seul renvoi avec les autres ; la même erreur au renvoi → pas de troisième envoi.
8. Reçus après l'envoi : dans les appels enregistrés, l'envoi précède la lecture des reçus ; seuls les tickets de plus de 15 minutes sont lus ;
   un 500 à la lecture → pas de nouvel essai, et l'envoi a bien eu lieu.
9. Exception imprévue dans la tâche de fond (le faux `poster` lève une `ValueError` dont le message contient un jeton) : la route répond 200 ;
   le journal contient `ValueError`, pas le message.
10. Journal (`contextlib.redirect_stdout`) : ni jeton, ni titre, ni texte, ni nom, ni e-mail, ni le champ `message` d'un ticket (qui contient un faux jeton) ;
    les compteurs sont présents.
11. `EXPO_ACCESS_TOKEN` présente → en-tête `Authorization: Bearer …` ; absente → pas d'en-tête.
12. à 16. Moteur de la discussion, de l'essai et de la tâche quotidienne (leurs routes sont testées en W, Y et AA). Bornes :
    ticket de 15 minutes tout juste → lu, de 14 min 59 s → non ; de 24 h tout juste → non lu, effacé ; appareil rafraîchi il y a
    180 jours tout juste → effacé, une seconde de moins → gardé.
17. Aucune transaction ouverte pendant un appel à Expo (§3.1) : connexions de `push.py` suivies pendant une annonce en deux lots,
    un message avec mention, un essai et la tâche quotidienne (5 envois, 4 lectures de reçus). Le contrôle porte sur PostgreSQL :
    sous SQLite, une lecture n'ouvre pas de transaction.

**Y. Annonces et discussion**

1. Annonces :
   - une annonce normale n'envoie rien ;
   - une annonce importante publiée par le bureau part vers tout le club sauf l'auteur : titre `Important : …`, corps coupé, lien `/?tab=feed&post={id}`,
     canal `annonces`, priorité haute, durée 3 jours ;
   - publiée par un entraîneur → 403, rien d'enregistré, aucun envoi ;
   - `GET /vestiaire` renvoie `important` en booléen ; titre de 121 caractères ou texte de 5 001 → 422.
2. Suppression d'annonce : auteur → 200 ; autre entraîneur → 403 ; bureau → 200 ; inconnue ou d'un autre club → 404 ; aucun envoi.
3. Discussion :
   - « Tous les messages » coupé par défaut → aucun appel ;
   - abonné → `Nouveau message de Prénom N.`, lien `/chat`, `tag` `discussion` ; le texte du message n'apparaît nulle part dans ce qui part chez Expo ;
   - deuxième message dans les 10 minutes → rien pour cet abonné ; 10 minutes plus tard (horloge) → envoyé.
4. Mentions :
   - « Mentions » activée → `Prénom N. t'a mentionné`, canal `mentions` ;
   - mentionné et abonné → une seule notification ;
   - « Mentions » coupée mais abonné → `Nouveau message de …` ;
   - mention de soi, d'un compte inactif, d'un autre club ou inexistant → ignorée et non enregistrée ; doublons retirés ; 11 mentions → 422.
5. Limites des mentions : même auteur et même destinataire dans les 2 minutes → une seule notification (la mention est quand même enregistrée) ;
   2 minutes plus tard → envoyée ; 31e notification de mention d'un même auteur dans l'heure → non envoyée ; une heure plus tard → envoyée.
6. `GET /chat` renvoie `mentions` ; `GET /chat/membres` : champs exacts `{id, prenom, nom}`, ni compte inactif ni compte d'un autre club.

**Z. Événements**

1. Création :
   - à venir, type `match`, sans `prevenir` → envoi `Nouvel événement : …`, corps avec le jour en français (date et horloge fixées :
     `Sam. 14/11 à 14:00 · Salle du club`), `tag` `evt-{id}`, lien `/?tab=agenda&evt={id}` ;
   - type `entrainement` sans `prevenir` → rien ; `entrainement` avec `prevenir: true` → envoi ; `match` avec `prevenir: false` → rien ;
   - date passée → rien ; date du jour → envoi ; date illisible → enregistré, rien ; sans heure → `Sam. 14/11 · …` ;
   - `auteur_id` enregistré ; heure et lieu enregistrés sans espaces en trop ;
   - date de 21, heure de 21, type de 31 caractères → 422 ; 20, 20 et 30 → acceptés.
2. Modification : heure changée → `Événement modifié : …`, corps `Désormais …` ; lieu changé → envoi ; titre ou description seuls → rien ; `prevenir: false` → rien ;
   heure et lieu qui ne diffèrent que par des espaces → enregistrés sans espaces, rien ; mêmes longueurs maximales qu'à la création (422, rien de changé).
3. Annulation : `Événement annulé : …` ; ` Motif dans l'app.` seulement avec un motif ; `statut` et `motif_annulation` dans `GET /evenements` ;
   deuxième annulation → 409 ; modification d'un événement annulé → 409 ; **sans corps** (comme l'app sans motif) → 200, `prevenir` selon le type.
4. Droits : auteur → 200 ; autre entraîneur → 403 sur la modification, l'annulation et la suppression ; bureau et admin → 200 ;
   événement ancien sans auteur : entraîneur → 403, bureau → 200 (heure et lieu enregistrés avec des espaces en trop : mêmes valeurs
   renvoyées sans espaces → rien) ; membre → 403 ; événement inconnu ou d'un autre club → 404.
5. Suppression : l'événement disparaît, aucun envoi.

**AA. Tâche quotidienne**

1. Sans en-tête, avec un mauvais en-tête ou un en-tête non ASCII → 401, jamais 500 ; bon en-tête → 200, réponse aux clés exactes ;
   en-tête ou variable entourés d'espaces → 200 (`.strip()`).
2. Variable absente → 503, même avec un en-tête vide ; variable de 31 caractères → 503 ; rétablie → 200.
3. 10 mauvais en-têtes depuis une même adresse → le 11e appel répond 429.
4. Reçus (horloge avancée) :
   - ticket de moins de 15 minutes non lu ; de plus de 15 minutes lu ; reçu `ok` → ticket effacé ;
   - `DeviceNotRegistered` → `actif = 0` ; même erreur après un réenregistrement de l'appareil → reste actif ;
   - `InvalidCredentials` → l'appareil reste actif, l'erreur est comptée ;
   - reçu pas encore prêt → ticket gardé ; 1 001 tickets → 2 lectures ; ticket de plus de 24 h → effacé sans lecture.
5. Appareils : `actif = 0` → effacé ; session coupée → effacé ; 181 jours → effacé ; 179 jours → gardé ; leurs tickets → effacés.
6. Deuxième appel aussitôt → compteurs à zéro (idempotence).
7. Fin de section : horloge, variables et compteurs rétablis, comme `rl.aujourdhui = jour_reel` (`:1915`).

**App**

- `npx tsc --noEmit` et `npm run lint`.
- Essai sur le web contre l'API locale : aucun plantage ; l'écran Notifications affiche « Indisponibles ici » et les préférences restent modifiables ;
  mentions ; formulaire d'événement (création, modification, annulation, suppression) ; interrupteur « Importante » absent pour un entraîneur.

## 9. Modules et dépendances

- **Aucun module natif nouveau, aucun nouvel APK.** Notifications, application, device, constants et Firebase sont dans l'APK 1.2.0 (§1.1).
  Ni `package.json` ni `app.json` ne changent. `Linking.openSettings()` vient de React Native ; AsyncStorage est déjà là.
- **Serveur : aucune nouvelle dépendance.** `requests` est déjà là (`requirements.txt:20`). Pas de SDK Firebase : le serveur parle à Expo,
  et Expo parle à Google. **Aucune clé Firebase ne va sur Render.** Pas de `tzdata` : dates en UTC, jours écrits en dur.
- **`.gitignore`** : ajout de `*firebase-adminsdk*.json` (clé générée par la console Firebase) et de `pingmaster-febaf-*.json`
  (même clé, et clé d'un compte de service créé dans Google Cloud, nommée `pingmaster-febaf-<12 caractères>.json`),
  pour que la clé ne puisse jamais être commitée (`.gitignore:56-57` ne couvre que `google-services.json`). Un fichier renommé
  n'est pas couvert : la clé ne va jamais dans le dossier du projet (§11, étape 1).
- **Docs, avec l'app** : `docs/architecture_bdd.md`, `docs/api_endpoints.md` et `CHANGELOG.md`.

## 10. Ordre de travail et vérifications

Serveur et tests d'abord :

1. Migration 4 ; retouches de la section 0.
2. `push.py` (destinataires, `PUSH_POUR`, lots, essais, tickets, reçus après l'envoi, anti-rafale, limites, journal) ; section X.
3. `routers/notifications.py` (appareils, retrait, préférences, essai), `DELETE /moi` ; section W, retouche Q, `PUBLIQUES`.
4. Déclencheurs : annonces (« Importante », suppression), discussion (mentions, membres), événements (auteur, modification, annulation, suppression) ;
   sections Y et Z, retouches C et F.
5. `routers/taches.py` et le workflow ; section AA.
6. API en 1.4.0 (`api.py:22`, test `:279`), `.gitignore` ; vérifications sur SQLite, PostgreSQL et mise à niveau (ci-dessous).

Puis l'app :

7. `utils/push.ts`, `usePush` (enregistrement, cache, retrait en attente, file unique), `useSession` (`logout`, `logoutWith`), `useMdp`.
8. Canaux, réception, liens lus par l'accueil, écran Notifications, ligne des Réglages, carte de l'accueil.
9. Annonces (« Importante », suppression), formulaire d'événement (lieu, description, « Prévenir », modification, annulation, suppression), mentions, Confidentialité.
10. Docs et `CHANGELOG.md` ; `tsc`, `lint`, essai sur le web contre l'API locale ; commit local `feat: lot 3 — notifications push`. Pas de push.

```powershell
# Serveur (depuis src/backend)
.\venv\Scripts\python.exe tests\test_api.py          # doit finir par « [SQLite] N vérifications OK »

# PostgreSQL : base neuve à chaque passage (conteneur Docker pingmaster-pg)
docker exec pingmaster-pg createdb -U postgres pm_lot3
$env:DATABASE_URL = "postgresql://postgres:<mot de passe du conteneur>@localhost:55432/pm_lot3"
.\venv\Scripts\python.exe tests\test_api.py          # « [PostgreSQL] N vérifications OK »
Remove-Item Env:DATABASE_URL
docker exec pingmaster-pg dropdb -U postgres pm_lot3

# Mise à niveau : copie de la base de référence (état du lot 2), puis initialiser_db() deux fois
docker exec pingmaster-pg createdb -U postgres -T pingupgrade_ref pm_maj3
#   attendu : versions [1, 2, 3, 4] aux deux passages, mêmes nombres de lignes dans chaque table ; puis :
docker exec pingmaster-pg dropdb -U postgres pm_maj3

# App (depuis src/mobile-app)
npx tsc --noEmit
npm run lint
```

## 11. Mise en service pas à pas

Claude lance tout ce qui n'exige pas ton compte. Tu t'occupes de Firebase, d'expo.dev, de Render, de GitHub et de Neon (sur leurs sites),
et tu donnes tes confirmations.

| # | Qui | Quoi | Quand |
| :--- | :--- | :--- | :--- |
| 1 | Toi | Clé FCM v1 : Firebase → expo.dev | avant l'étape 6 |
| 2 | Claude | Code, vérifications, commit local | — |
| 3 | Toi | `TASKS_TOKEN`, compte « Essai », `PUSH_POUR` | avant le push |
| 4 | Claude, après ton accord | `git push`, contrôles | — |
| 5 | Toi | Premier lancement du workflow | après le push |
| 6 | Claude, après ton accord | `eas update` | `PUSH_POUR` en place |
| 7 | Toi | Essais sur ton téléphone (§12) | — |
| 8 | Toi | Fin du mode d'essai | après les essais |

### Étape 1 — Toi : la clé FCM v1 (10 minutes)

**A. Firebase**

1. Ouvre https://console.firebase.google.com, puis le projet **pingmaster-febaf**.
2. Clique sur la roue dentée (à côté de « Vue d'ensemble du projet »), puis sur **Paramètres du projet**.
3. Onglet **Cloud Messaging** : la ligne « API Firebase Cloud Messaging (V1) » doit indiquer **Activé**.
   Sinon : menu ⋮ → « Gérer l'API dans la console Google Cloud » → **Activer**.
4. Onglet **Comptes de service** : clique sur **Générer une nouvelle clé privée**, puis sur **Générer la clé**.
   Un fichier `pingmaster-febaf-firebase-adminsdk-….json` arrive dans Téléchargements. **Ne le copie jamais dans le dossier du projet.**

**B. Expo, par le site (le plus simple)**

1. Ouvre https://expo.dev, compte **nimro59**, projet **pingmaster**, puis le menu **Credentials**.
2. Dans la partie **Android**, choisis `com.gabrielmorin.pingmaster`.
3. **Service Credentials** → **FCM V1 service account key** → **Add a service account key** → **Upload new key** → choisis le fichier → **Save**.

*Variante par le terminal (celle de la spec).* Dans `src/mobile-app`, lance `eas credentials`, puis choisis dans l'ordre :
Android, le profil `preview`, « Google Service Account », « Manage your Google Service Account Key for Push Notifications (FCM V1) »,
« Set up a Google Service Account Key for Push Notifications (FCM V1) », « Upload a new service account key ». Donne ensuite le chemin complet du fichier.

**C. Ménage**

- Supprime le fichier de Téléchargements **et** vide la corbeille : Expo garde la clé.
- **Ne supprime pas** la clé dans Firebase : cela couperait les envois.

**Sécurité.** Cette clé donne les droits d'administration du projet Firebase, qui ne sert qu'aux notifications. Si elle fuite :
dans Google Cloud, IAM → Comptes de service → `firebase-adminsdk-…` → Clés, supprime la clé, puis refais A4 et B.
*Option plus stricte, facultative* : créer dans Google Cloud un compte de service dédié, avec le seul rôle « Firebase Cloud Messaging API Admin », et déposer sa clé à la place.
Sa clé arrive sous le nom `pingmaster-febaf-<12 caractères>.json` : même règle, elle ne va jamais dans le dossier du projet
(`.gitignore` couvre les deux noms, pas un fichier renommé). Avec la variante `eas credentials`, donne le chemin du fichier dans Téléchargements.

### Étape 2 — Claude : le code

Claude suit l'ordre du §10, lance les vérifications, puis fait un commit local. Il te montre le résultat avant d'aller plus loin.

### Étape 3 — Toi : secret, compte d'essai et mode d'essai (15 minutes, avant le push)

**A. `TASKS_TOKEN`**

1. Dans ton PowerShell, lance `python -c "import secrets; print(secrets.token_urlsafe(32))"`
   (si `python` est inconnu, depuis le dossier du projet : `& ".\src\backend\venv\Scripts\python.exe" -c "import secrets; print(secrets.token_urlsafe(32))"`).
   Copie la valeur (43 caractères). Elle ne doit passer ni par Git, ni par notre conversation.
2. **Render.** https://dashboard.render.com → service **pingmaster-api** → **Environment** → **+ Add Environment Variable**.
   Key : `TASKS_TOKEN`, Value : la valeur. Clique sur **Save only** : le push de l'étape 4 redéploiera le serveur avec la variable.
3. **GitHub.** https://github.com/Nimro59/PingMaster → **Settings** → **Secrets and variables** → **Actions** → onglet **Secrets** →
   **New repository secret**. Name : `TASKS_TOKEN`, Secret : la même valeur. **Add secret**.
4. Ferme le terminal.

**B. Le compte « Essai »**

1. Dans l'app (ou sur le web), crée un compte avec une adresse e-mail à toi (un alias suffit), prénom « Essai », nom « Technique », et le code du club.
2. Avec ton compte admin : Administration → Membres → « Essai » → rôle **bureau** (il doit pouvoir publier une annonce importante).

**C. Les deux identifiants de comptes.** Console Neon → ton projet → **SQL Editor** :

```sql
SELECT id, prenom, nom FROM utilisateurs WHERE email IN ('ton-adresse@exemple.fr', 'adresse-essai@exemple.fr');
```

**D. `PUSH_POUR`.** Render → **Environment** → **+ Add Environment Variable**. Key : `PUSH_POUR`, Value : les deux identifiants séparés
par une virgule (par exemple `1,57`). **Save only**.

Aucune autre variable : ni clé Firebase, ni `EXPO_ACCESS_TOKEN` (voir « Ce qu'on n'active pas »).

### Étape 4 — Le push (Claude, après ta confirmation)

- `git push` : Render déploie la version 1.4.0 et applique la migration 4, qui ne fait qu'ajouter.
- Le fichier du workflow, dans `.github/workflows/`, ne peut être poussé que si ton identifiant GitHub a le droit `workflow`.
  Le gestionnaire d'identifiants de Git de ce PC le demande d'ordinaire ; sinon, GitHub refuse le push avec un message clair et tu te reconnectes.
- Claude vérifie ensuite :
  - `GET /` répond avec la version 1.4.0 ;
  - `POST /taches/quotidiennes` sans en-tête répond 401. Un 503 voudrait dire que `TASKS_TOKEN` manque (ou est trop courte) sur Render.
- Toi : vérifie dans Render → **Environment** que `PUSH_POUR` est bien là.

### Étape 5 — Toi : premier lancement du workflow

1. Sur GitHub, onglet **Actions** → « Tâches quotidiennes » → **Run workflow** → **Run workflow**.
2. Ouvre l'exécution : l'étape « Réveil du serveur », puis « Tâches du jour » avec une ligne de compteurs,
   par exemple `{"recus": {}, "tickets_effaces": 0, "appareils_effaces": 0}`.

Ensuite, le workflow tourne seul chaque jour à 18 h 07.

### Étape 6 — L'`eas update` (Claude, après ta confirmation)

- Seulement une fois `PUSH_POUR` en place.
- Commande : `eas update --branch preview --message "Lot 3 : notifications push"`, dans `src/mobile-app`, sans toucher à `app.json`.
- Chaque téléphone doit ouvrir l'app **deux fois**, en la fermant entre les deux : la première ouverture télécharge la mise à jour, la seconde l'utilise.

### Étape 7 — Toi : les essais

Ils sont décrits au §12. Claude lance l'app web sur ton PC ; tu suis les essais sur ton téléphone.

### Étape 8 — Toi : fin du mode d'essai

1. Ménage des contenus d'essai (§12, essai 12).
2. Render → **Environment** → supprime `PUSH_POUR` → **Save and deploy**. À partir de là, les envois visent tout le club.
3. Conseillé : une annonce normale au club, avec la FAQ ci-dessous.

### FAQ à transmettre aux membres

- Après chaque mise à jour, ouvre l'app deux fois, en la fermant entre les deux.
- Sur Xiaomi, Huawei et certains Samsung, désactive l'optimisation de batterie pour PingMaster
  (Paramètres → Applications → PingMaster → Batterie → « Aucune restriction ») : sinon les notifications arrivent en retard, ou pas du tout app fermée.
- Sur ces mêmes téléphones, balayer l'app des applis récentes peut l'arrêter comme « Forcer l'arrêt », qui bloque toutes les notifications jusqu'à la prochaine ouverture.
- Seules les annonces importantes sont activées d'office. Événements, mentions et discussion : Réglages → Notifications.

### Ce qu'on n'active pas maintenant

- **La sécurité renforcée d'Expo** (`EXPO_ACCESS_TOKEN`). Il faut peser deux risques :
  - *sans elle (choix retenu)* : quiconque détient le jeton Expo d'un téléphone peut lui envoyer une notification. Les jetons de tous les membres,
    mineurs compris, sont dans Neon : une fuite de la base permettrait d'envoyer de faux messages (hameçonnage) sur ces téléphones.
    Atténuations : le jeton n'est jamais renvoyé par l'API ni écrit dans le journal, et les appareils inutiles sont effacés (§2.3) ;
  - *avec elle* : il faudrait mettre sur Render un jeton d'accès Expo. Sur un compte personnel, ce jeton peut aussi publier des mises à jour (`eas update`) ;
    l'option « Limit access » restreint les comptes visés, pas les actions. S'il fuitait depuis Render, quelqu'un pourrait publier du code dans l'app
    de tous les membres : bien pire.

  La bonne voie viendra plus tard : une organisation Expo et un utilisateur robot aux droits limités ; le rôle minimal suffisant pour envoyer
  sera vérifié ce jour-là. Le code est prêt : il ajoute l'en-tête si la variable existe.
- **L'icône de notification** : avec le prochain APK nécessaire pour une autre raison.
- **GitHub CLI (`gh`)**, facultatif. Si tu l'installes (`winget install --id GitHub.cli -e`, puis `gh auth login` une seule fois),
  Claude pourra, aux lots suivants, lancer le workflow et lire ses journaux lui-même.

## 12. Essais sur le téléphone

Les essais se font avec ton téléphone et le compte « Essai » (rôle bureau), utilisé dans l'app web que Claude lance sur ton PC contre l'API de production.

- `PUSH_POUR` limite tous les envois à vous deux : aucun autre membre n'est prévenu, mineurs compris.
- Tous les titres commencent par « [Essai technique] ».
- Les annonces et événements d'essai se suppriment depuis l'app. Les messages de la discussion, eux, sont visibles de tous jusqu'au ménage
  (essai 12) : fais l'essai 5 tôt le matin ou tard le soir.

1. **Mise à jour.** Ouvre l'app deux fois, en la fermant entre les deux. Dans les Réglages, la date de la mise à jour installée a changé.
2. **Activation.** Sur l'accueil, carte « Reste informé » : **Activer**, puis **Autoriser**. Dans Réglages → Notifications : « Activées »,
   et seule « Annonces importantes » est active. **M'envoyer une notification d'essai** : « Envoyée à 1 appareil », sans erreur ;
   la notification arrive en quelques secondes ; un appui ouvre l'écran Notifications.
   Si l'écran affiche `InvalidCredentials` : la clé FCM est absente ou mal déposée, refais l'étape 1B.
3. **Annonce importante, serveur éveillé.** Téléphone en veille. « Essai » publie une annonce importante. Elle arrive en moins d'une minute ;
   un appui ouvre les Actualités, sur cette annonce mise en valeur.
4. **Annonce importante, serveur endormi (chronométré).**
   1. Ferme l'app web et l'app du téléphone ; téléphone en veille.
   2. Attends au moins 16 minutes. Dans Render → **Logs**, plus aucune requête depuis 15 minutes : le service s'est endormi.
   3. Ouvre l'app web avec « Essai » (note le temps de réveil), rédige l'annonce, puis chronomètre de « Publier » à l'arrivée sur le téléphone.
      Objectif : moins d'une minute.
5. **Discussion et mentions.** Sur ton compte, active « Mentions » et « Tous les messages ».
   - « Essai » écrit un message : « Nouveau message de Essai T. ». Un deuxième message dans les 10 minutes : rien.
   - « Essai » écrit un message avec « @ » et ton nom choisi dans les suggestions : « Essai T. t'a mentionné » ; un appui ouvre la discussion,
     où la mention est mise en valeur. Une deuxième mention dans les 2 minutes : pas de second « t'a mentionné ».
   - Toi sur l'écran Discussion, « Essai » te mentionne de nouveau (plus de 2 minutes après) : pas de bannière, le message apparaît dans la discussion.
     Sur l'accueil, une annonce importante affiche, elle, sa bannière.
6. **App fermée.** Balaye l'app des applis récentes (pas « Forcer l'arrêt » dans les réglages, qui bloque toutes les notifications jusqu'à
   la réouverture). « Essai » publie une annonce importante ; un appui affiche « Connexion au club… », puis la bonne annonce.
   Si rien n'arrive, voir la FAQ (optimisation de batterie).
7. **Catégorie coupée.** Coupe « Annonces importantes » : une annonce importante n'arrive plus. Réactive-la : elle arrive de nouveau.
8. **Événements.** Active « Événements ». « Essai » :
   - crée un match à une date future (« Prévenir les membres » coché d'office) : notification ;
   - change l'heure : « Événement modifié », qui remplace la précédente dans le volet ;
   - change seulement la description : rien ;
   - annule avec un motif : « Événement annulé … Motif dans l'app. », badge « Annulé » et motif dans l'agenda ;
   - crée un entraînement (« Prévenir » décoché d'office) : rien ;
   - supprime les deux : rien.
9. **Autorisation coupée dans le téléphone.** Paramètres → Applications → PingMaster → Notifications → coupe. De retour dans l'app :
   « Bloquées dans le téléphone » et « Ouvrir les réglages du téléphone » ; une annonce importante n'arrive pas. Réactive par ce bouton :
   au retour, « Activées », et l'essai arrive de nouveau.
   *N'efface pas les données de l'app* : cela supprime la mise à jour téléchargée ; l'app revient au JavaScript de l'APK 1.2.0 (celui du lot 1)
   et il faut de nouveau l'ouvrir deux fois. Le cas « deux refus » passe par le même écran : on ne le provoque pas.
10. **Déconnexion et changement de compte.**
    1. Sur ton téléphone, déconnecte-toi ; « Essai » publie une annonce importante : rien n'arrive.
    2. Connecte-toi avec « Essai » sur le téléphone ; publie une annonce importante depuis le web avec ton compte : elle arrive.
    3. Depuis le web, désactive « Essai » (Administration → Membres), puis publie une autre annonce importante : rien n'arrive.
    4. Réactive « Essai » (il faut pouvoir supprimer le compte ensuite). Sur le téléphone, reconnecte-toi avec ton compte, puis refais
       la notification d'essai de l'essai 2 : elle arrive.
11. **Tâche du soir.** Le lendemain, l'onglet Actions montre l'exécution de 18 h 07 (parfois en retard, rarement sautée).
12. **Ménage.**
    - Supprime dans l'app les annonces et événements « [Essai technique] » qui restent (bouton « Supprimer »).
    - Messages : console Neon → **SQL Editor** : `DELETE FROM messages WHERE contenu LIKE '[Essai technique]%';`
      (il faut donc commencer chaque message d'essai par « [Essai technique] »).
    - Connecte-toi avec « Essai » sur le web : Compte → Supprimer mon compte. Ses appareils et ses préférences disparaissent avec lui.
    - Puis l'étape 8 du §11 : retrait de `PUSH_POUR`.

## 13. Retour arrière et arrêt d'urgence

| Situation | Geste |
| :--- | :--- |
| **Arrêt d'urgence** : notifications indésirables (bug, rafale) | Render → Environment → `PUSH_POUR` = `aucun` → **Save and deploy** (1 à 2 minutes). Plus aucun envoi ; les routes et l'app continuent de fonctionner. Pour reprendre : supprimer la variable, **Save and deploy**. |
| Envoyer seulement à quelques comptes | `PUSH_POUR` = leurs identifiants, **Save and deploy**. |
| Bug de l'app | `eas update:republish` de la mise à jour précédente (`eas update:list --branch preview` pour la retrouver). Les téléphones l'appliquent au deuxième lancement. L'API 1.4.0 reste compatible avec l'ancienne app. |
| Bug de l'API | Render → **pingmaster-api** → **Events** → **Rollback** sur le déploiement précédent, **et** retour arrière de l'app en même temps : sinon la nouvelle app appellerait des routes absentes. Sans risque pour la base : la migration 4 ne fait qu'ajouter, et l'ancien code ignore les nouvelles tables et colonnes. |
| Tâche quotidienne | Actions → « Tâches quotidiennes » → menu ⋯ → **Disable workflow**. |
| Clé FCM | Elle peut rester chez Expo : seule, elle ne fait rien. En cas de fuite : §11, étape 1, « Sécurité ». |
| `TASKS_TOKEN` exposé | Nouvelle valeur dans Render (**Save and deploy**) et dans GitHub. |

Transition, entre le push et l'`eas update` (ou après un retour arrière de l'app) : l'ancienne app affiche un événement annulé comme prévu,
car elle n'a pas de badge. La notification, elle, dit « annulé ». C'est accepté.

## 14. Décisions de Gabriel (09/11/2026)

1. **Catégories activées par défaut** : seulement « Annonces importantes ». « Événements », « Mentions » et « Tous les messages » sont coupées ;
   chacun les active dans Réglages → Notifications. La notification d'essai part toujours.
2. **« Importante »** : bureau et admin seulement. Les entraîneurs publient des annonces normales, sans notification ;
   un entraîneur qui envoie `important: true` reçoit 403.
3. **« Prévenir les membres »** : décoché par défaut pour un entraînement, coché pour les autres types. Côté serveur, si le champ est absent :
   faux pour un entraînement, vrai sinon.
4. **Modifier, annuler ou supprimer un événement** : son auteur, le bureau et l'admin (nouvelle colonne `evenements.auteur_id`) ;
   un événement ancien, sans auteur : bureau et admin seulement.

**Choix par défaut validés**

- Jamais le texte d'un message dans une notification : « Nouveau message de Prénom N. », « Prénom N. t'a mentionné ».
- Pas de rappel la veille d'un événement : il viendra au lot 7, avec la réponse « je viens ».
- Variable Render `PUSH_POUR` (absente ou vide = tout le monde ; `aucun` = aucun envoi ; liste d'identifiants = seulement eux),
  relue à chaque envoi : mode d'essai et arrêt d'urgence.
- Routes de suppression d'une annonce et d'un événement (auteur, bureau, admin).
- Pas d'`EXPO_ACCESS_TOKEN` : le code ne l'utilise que si la variable existe.
- Icône de notification reportée au prochain APK : rien à faire dans ce lot.
- Pas de nouvel APK (vérifié : modules notifications, application, device, Firebase et `POST_NOTIFICATIONS` dans l'APK 1.2.0).

**Recommandations du plan reprises telles quelles (non contestées)**

- Un événement modifié ne prévient que si la date, l'heure ou le lieu changent.
- Tâche quotidienne à 18 h 07, heure de Paris.
- Appareils effacés après 180 jours sans rafraîchissement.
- « Tous les messages » : une notification au plus toutes les 10 minutes par personne ; mentionné et abonné : une seule notification.
- Essai : une fois par minute ; « Plus tard » : 14 jours.

**Corrections de la relecture critique, toutes retenues**

| # | Correction | Où |
| :--- | :--- | :--- |
| 1 | `PUSH_POUR`, posée avant l'`eas update`, retirée après les essais, arrêt d'urgence, testée | §3.3, §11, §13, X3 |
| 2 | Ménage des contenus d'essai, titres « [Essai technique] » | §6.1, §12 |
| 3 | `PUSH_TOO_MANY_EXPERIENCE_IDS` : jetons étrangers désactivés, un seul renvoi | §3.4, X7 |
| 4 | Reçus lus après l'envoi, en un seul essai ; argument « moins d'une minute » corrigé | §0, §3.5, X8 |
| 5 | Retrait sans session par possession du jeton (limité par adresse IP, réponse identique), cache, retrait en attente, jamais à l'expiration, file unique ; `AVANT_MDP` inchangé | §6.2, §7.2, W6 |
| 6 | Jamais de jeton demandé sans autorisation ; rafraîchissement une fois par jour au plus | §7.2 |
| 7 | Champs Lieu et Description dans le formulaire d'événement | §7.8 |
| 8 | Liens lus par l'accueil ; `clearLastNotificationResponse()` | §7.5 |
| 9 | APK vérifié ; `try/catch` autour des appels natifs | §1.1, §7.1 |
| 10 | Limites des mentions (couple auteur-destinataire, auteur par heure) ; mentions enregistrées dans `messages.mentions` | §2.1, §3.7, §7.9, Y4-Y5 |
| 11 | Les deux risques de la sécurité renforcée (décision : non activée) | §11, « Ce qu'on n'active pas » |
| 12 | Essais corrigés : « balayer » et non « Forcer l'arrêt », serveur réellement endormi et chronométré, autorisations sans effacer les données ; FAQ | §11, §12 |
| 13 | `evenements.auteur_id` dans la migration 4 | §2.1, Z4 |
| 14 | `tag` documenté par Expo ; `evt-{id}` | §3.6 |
| 15 | Canal de repli prouvé seulement app ouverte ; jamais de `channelId` inconnu de l'app | §7.3 |
| 16 | Tickets effacés entre 24 et 48 h | §2.3 |
| 17 | Jours en français écrits en dur ; « Motif dans l'app » seulement avec un motif ; abonnés moins les mentionnés **notifiés** ; « à venir » en UTC sur la date seule | §3.7, §4 |
| 18 | Longueurs maximales (titre 120, texte 5 000) côté serveur et dans les champs | §6.1, §7.7 |
| 19 | `try/except` des tâches de fond qui ne journalise que la classe ; jamais le champ `message` des tickets | §3.1, §3.5, X9-X10 |
| 20 | Essai : relecture du reçu environ 5 s après l'envoi | §6.1, W10 |
| 21 | `Linking.openSettings()` | §7.4 |
| 22 | Routes sans session dans `PUBLIQUES` ; tests manquants ; horloge remplaçable pour tous les compteurs ; ordre des effacements de `DELETE /moi` | §3.9, §6.3, §8 |
| 23 | Confidentialité : transfert hors UE, liste des membres, jeton gardé sur le téléphone | §7.10 |
| 24 | GitHub peut sauter une exécution ; destinataire des e-mails d'échec ; `.strip()` de l'en-tête et du secret | §5 |
| 25 | Questions à Gabriel | sans objet : tout est décidé |
| 26 | Détails : remplacement de `aujourdhui` en `tests/test_api.py:1330` ; phrase sur l'émulateur ; jeton en cache cité dans la confidentialité | §3.9, §7.1, §7.10 |
