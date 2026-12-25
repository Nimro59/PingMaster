# Référence de l'API REST

| | |
| :--- | :--- |
| **Fichiers sources** | `src/backend/api.py` (application FastAPI), `src/backend/routers/` (un routeur par domaine), `src/backend/securite.py` (jetons, rôles, mots de passe), `src/backend/comptes.py` (profil, club, rattachements, visibilité des fiches `Regard`), `src/backend/fftt.py` (catégories, types de licence, phases, lecture des données de la FFTT), `src/backend/smartping.py` (API Smartping de la FFTT : signature, cache de 24 h, plafond, interrupteur), `src/backend/equipes_fftt.py` (championnat par équipes de la FFTT : équipes, poules, feuilles, calendrier synchronisé, résultats officiels, bilans, adversaire), `src/backend/criterium.py` (critérium fédéral), `src/backend/suivi_fftt.py` (points du mois, fin de l'habilitation, actualisation), `src/backend/canaux.py` (canaux, messages privés et groupes : membres, droits, non-lus, lectures), `src/backend/messagerie.py` (messages : réponses, réactions, photos, recherche), `src/backend/salons.py` (groupes des membres), `src/backend/direct.py` (ce qui se passe dans une conversation ouverte), `src/backend/images.py` (photos rattachées), `src/backend/qualites.py` (notifications par rôle), `src/backend/doubles.py` (bilan des doubles et paires conseillées), `src/backend/entraide.py` (« Qui fait quoi »), `src/backend/horloge.py` (réveil aux heures du club, tâches du soir), `src/backend/feuille.py` (feuille de rencontre .xlsx), `src/backend/sauvegarde.py` (sauvegarde du club et remise en place), `src/backend/import_licencies.py` (lecture des fichiers de licenciés, aperçu de l'import), `src/backend/championnat.py` (règles de qualification du championnat, points-rencontre, annonce des résultats, calendrier importé, rappels) |
| **Version** | 1.21.0 |
| **URL de production** | `https://pingmaster-api.onrender.com` (définie dans `src/mobile-app/constants/config.ts`) |
| **Documentation interactive** | `/docs` (Swagger UI) et `/redoc`, générées automatiquement par FastAPI (bouton « Authorize » pour saisir un jeton) |
| **Dernière mise à jour** | 25 décembre 2026 (lot 17) |

## Sommaire

1. [Conventions](#1-conventions)
2. [Service](#2-service)
3. [Comptes et authentification](#3-comptes-et-authentification)
4. [Club et administration](#4-club-et-administration)
5. [Joueurs, classement et fiches](#5-joueurs-classement-et-fiches)
6. [Licenciés : import et gestion (bureau)](#6-licenciés--import-et-gestion-bureau)
7. [Entraînements, présences et assiduité](#7-entraînements-présences-et-assiduité)
8. [Championnat par équipes](#8-championnat-par-équipes)
9. [Vie du club : accueil, annonces, agenda, coups de main, documents, annuaire, dossiers, saison prochaine, visiteurs, bilan, tenues, sondages, signalements](#9-vie-du-club)
10. [Messagerie : canaux, messages privés et groupes](#10-messagerie--canaux-messages-privés-et-groupes)
11. [Tournois internes](#11-tournois-internes)
12. [Scores en direct](#12-scores-en-direct)
13. [Correspondance écrans de l'application ↔ routes](#13-correspondance-écrans-de-lapplication--routes)
14. [Notifications et tâche quotidienne](#14-notifications-et-tâche-quotidienne)
15. [Données de la FFTT](#15-données-de-la-fftt)

---

## 1. Conventions

### Format

Toutes les requêtes et réponses sont en JSON (`Content-Type: application/json`), sauf l'envoi du fichier d'import (`multipart/form-data`, §6). Les booléens sont de vrais booléens JSON (`true` / `false`). Un caractère NUL (`\u0000`, que PostgreSQL refuse) ou un demi-caractère UTF-16 isolé (`\ud800`…) qui atteint la base y est écrit « � » (U+FFFD, `database.nettoyer`) au lieu de faire échouer l'écriture ; les champs texte bornés en longueur refusent déjà le second à la validation (`422`).

### Authentification

* **Routes publiques** : `GET /`, `POST /auth/inscription`, `POST /auth/connexion` et toutes les routes `GET /public/…` (données de la FFTT, §15) (ainsi que `/docs`, `/redoc`, `/openapi.json`). **Toutes les autres routes exigent un jeton**, sauf `POST /appareils/retrait` et la tâche quotidienne (§14).
* **En-tête** : `Authorization: Bearer <jeton>`.
* **Jeton** : JWT signé HS256 avec la variable d'environnement `JWT_SECRET`, valable **30 jours**. Contenu : `{"sub": "<id du compte>", "ver": <jeton_version>, "exp": <expiration>}`. Il est délivré par `POST /auth/inscription`, `POST /auth/connexion` et renouvelé par `POST /moi/mdp` et `POST /moi/deconnexion`.
* **Jeton refusé (401)** s'il est absent, mal formé, mal signé ou expiré, si le compte n'existe plus ou est désactivé, ou si `ver` ne correspond plus à `utilisateurs.jeton_version`. Cette version augmente lors d'un changement de mot de passe, d'un mot de passe temporaire, de « Déconnecter mes autres appareils » ou d'une désactivation : toutes les sessions ouvertes du compte sont alors déconnectées. Elle n'est jamais réécrite avec une valeur relue : toujours `jeton_version = jeton_version + 1` en SQL, pour que deux actions simultanées ferment chacune les sessions.
* **Mot de passe temporaire** : tant que le compte a `doit_changer_mdp = true`, toute route authentifiée répond `403` « Change ton mot de passe temporaire avant de continuer. », sauf `GET /moi`, `POST /moi/mdp` et `GET /club`.
* **Protections communes** (`protections.py`) : en-têtes de sécurité sur toutes les réponses (CSP, `nosniff`, `DENY`, `no-store`), HSTS et refus du HTTP clair en production ; CORS limité au site web (`CORS_ORIGINS`) et au développement local, sans cookie ; débit limité par adresse IP (une adresse IPv6 compte pour son /64 ; les règles par adresse ont en plus un plafond plus large pour tout son réseau /48, qu'un même client peut posséder) et par compte (`429` « Trop de requêtes : réessaie dans un instant. » avec `Retry-After`) : une requête refusée ne prélève rien dans les autres compteurs, et un jeton révoqué est compté sur son adresse IP, pas sur le compte (après un redémarrage du serveur, tant que la dernière version de session du compte n'est pas connue, chaque version de jeton a ses propres compteurs) ; corps limité à 256 Kio hors envois de fichiers (`413`) ; envois de fichiers (photos, imports) : 3 à la fois sur le serveur et 1 par compte (juste après un redémarrage du serveur, la version de session du compte est relue avant d'accorder la place : un jeton révoqué ou d'un compte supprimé reçoit `401` avant lecture), au-delà `429` immédiat avec `Retry-After: 3` (« Serveur occupé : réessaie dans quelques secondes. » ou « Un envoi est déjà en cours : réessaie quand il sera terminé. »), sans entamer le débit du compte ; seul le second envoi simultané d'un même compte est journalisé (`limite_debit`) ; un envoi qui n'avance plus assez rend sa place : `408` « Envoi trop lent ou interrompu : réessaie avec une meilleure connexion. » après 30 s sans octet reçu, ou quand il prend plus de 30 s de retard sur un débit de 0,1 Mbit/s (une photo de 10 Mo passe en 15 minutes) ; l'envoi qui prend la dernière place libre doit finir en 2 minutes, et après un arrêt, le compte et sa source (adresse IPv4, réseau IPv6 /48) ne prennent plus cette dernière place pendant un moment : des envois lents relancés aussitôt en laissent toujours une aux autres membres ; `422` sans écho des valeurs reçues ; `500` générique « Erreur interne du serveur. », avec les en-têtes CORS et de sécurité. Documentation `/docs` et `/redoc` fermée en production.
* **Mot de passe** (inscription, changement) : 8 caractères au moins hors espaces, refusé (`400`) s'il est courant ou une suite (« Mot de passe trop courant ou trop simple… »), ou s'il est construit sur l'e-mail, le prénom ou le nom (« Mot de passe trop proche de ton e-mail, de ton prénom ou de ton nom… ») : sans eux, et sans les nombres qui restent (une année, une date, un chiffre au début ou à la fin : ils se devinent comme un prénom ; `Léa-Chat-2010a` ne laisse que `chata`), il doit encore compter 8 caractères et ne pas être courant. Les mots sont aussi coupés à la majuscule d'un mot accolé (`LeaChat` se lit `Lea-Chat`). Sont retirés les mots du mot de passe faits seulement de ces informations (`Léa-…`, `LeaLea…`), le début ou la fin d'un mot qui en est fait sur 3 caractères ou plus (`LeaChat…`, `…ChatLea`) et, où qu'elle soit, toute information de 4 caractères ou plus ; une plus courte reste dans un mot ordinaire (`Aléatoire-…` pour Léa). Une phrase de passe solide peut donc contenir un prénom (`mdp.py`). Connexion : `429` après 10 échecs en 15 min pour le même e-mail et la même adresse, 50 pour l'e-mail, 60 pour l'adresse, 100 pour un réseau IPv6 /48, sauf sur un appareil qui présente son jeton d'appareil (§3, « Limitation des tentatives »). Au plus 3 calculs de mots de passe (bcrypt) à la fois sur le serveur, répartis entre comptes prouvés et requêtes anonymes (§3, « Calculs de mots de passe ») : au-delà, `429` immédiat « Serveur occupé : réessaie dans quelques secondes. » avec `Retry-After: 2`, sans rien prélever sur le débit de la route (l'application renvoie alors la connexion ou l'inscription après `Retry-After`, puis à intervalles doublés, chacun tiré jusqu'à moitié plus long, pendant une minute au plus).
* L'application renvoie à l'écran de connexion sur **tout 401 en dehors de `/auth/*`**. C'est pourquoi un mauvais mot de passe saisi sur une route `/moi…` répond `400`, jamais `401`.

### Rôles

Un compte a un rôle, dans cet ordre : `membre` < `entraineur` < `bureau` < `admin`. La colonne **Rôle** des tableaux indique le rôle **minimal** requis. Un rôle insuffisant répond `403` avec `{"detail": "Action réservée : entraîneur."}` (ou `bureau.`, `admin.`). Être **capitaine** se règle par équipe (§8) : un compte membre peut composer et saisir les résultats de son équipe.

### Club

Chaque compte appartient à un club (`club_id`, toujours `1` aujourd'hui : l'application ne sert que le club J.S. Ouroux TT). Toutes les lectures sont **filtrées sur le club du compte** et toute ligne créée reçoit **son `club_id`**. Aucune route ne prend de `club_id` en paramètre.

### Visibilité des données des joueurs

Une seule règle, `comptes.Regard`, décide de ce qu'un compte voit des joueurs, sur **toutes** les routes qui en renvoient. Les **proches** d'un compte sont les joueurs qui lui sont rattachés avec le statut `valide` (lui-même, ses enfants).

| Donnée | Autres membres | Soi et ses enfants rattachés | Entraîneur | Bureau, admin |
| :--- | :---: | :---: | :---: | :---: |
| Nom, prénom, sexe, catégorie, points, classement, progression, tournois | ✓ | ✓ | ✓ | ✓ |
| Assiduité d'un adulte (catégorie `S` ou `V40` à `V90`) | ✓ | ✓ | ✓ | ✓ |
| Assiduité d'un mineur (`P` à `J4`) ou d'un joueur de catégorie inconnue | ✗ | ✓ | ✓ | ✓ |
| Détail des présences (`presences` : statuts, mois par mois, motifs), mineur ou adulte | ✗ | ✓ | ✓ | ✓ |
| Numéro et type de licence (`licence`, `type_licence`) | ✗ | ✓ | ✗ | ✓ |
| Fiche d'un joueur inactif | ✗ | ✓ | ✗ | ✓ |

* **Un champ masqué est une clé absente** de l'objet JSON, jamais `null`. `null` garde son sens : valeur inconnue (ex. `"assiduite": null` = jamais pointé).
* `GET /joueurs` et `GET /joueur/{nom}` : `licence` et `type_licence` absents pour les autres membres. Avant le lot 2, ces routes renvoyaient les numéros de licence à tous les comptes.
* `GET /classement` : `assiduite` absente selon la règle (cette réponse ne contient ni licence ni type).
* `GET /joueurs/{id}` : toutes ces règles ; un joueur inactif non visible répond `404`.
* `GET /stats/assiduite` : un joueur dont l'assiduité ou la fiche est masquée est **retiré de la liste**.
* Les routes réservées au bureau (`/admin/licencies…`, `/admin/rattachements`) montrent tout.

### Erreurs

Une erreur renvoie un code HTTP et un objet `{"detail": "message lisible"}`, que l'application affiche directement.

| Code | Signification |
| :--- | :--- |
| `400` | Requête incohérente (score à égalité, licence déjà existante, code club invalide, mot de passe actuel incorrect, fichier d'import refusé…) |
| `401` | Uniquement : jeton absent / invalide / expiré / périmé, compte inconnu ou désactivé derrière un jeton, ou échec de connexion (`POST /auth/connexion`) |
| `403` | Rôle insuffisant ou action non autorisée (ex. pointer pour un licencié non rattaché, modifier le direct d'un autre membre), mot de passe temporaire à changer, compte désactivé à la connexion |
| `404` | Ressource introuvable (joueur, tournoi, match, compte, rattachement) — y compris une ressource d'un autre club, ou la fiche d'un joueur inactif non visible |
| `409` | Conflit (e-mail déjà utilisé, inscriptions closes, licencié déjà rattaché, dernier administrateur, pointage déjà corrigé par l'encadrement, aperçu d'import périmé, homonyme à confirmer, match d'un joueur sans points…) |
| `411` | Import : taille de l'envoi inconnue (§6) |
| `413` | Import : fichier trop volumineux (§6) |
| `422` | Corps de requête invalide (champ manquant, mauvais type, longueur, ancienne valeur de `type_licence`) — validation automatique Pydantic |
| `429` | Trop de tentatives de connexion ou de code club (voir §3), trop de requêtes, ou serveur occupé par les calculs de mots de passe ou par d'autres envois de fichiers (§1) |
| `500` | Erreur inattendue. Import : « Import interrompu : rien n'a été modifié. » |

### Dates

* Les horodatages historiques (`date` des annonces, messages, tournois) sont en UTC au format ISO 8601.
* Les horodatages des comptes (`cree_le`, `derniere_connexion` des comptes et des rattachements) sont renvoyés sous forme de **chaîne** (ex. `"2026-11-07 18:42:10"`, avec les microsecondes sous PostgreSQL) ou `null`.
* Les dates d'événements sont stockées au format `AAAA-MM-JJ` (une date saisie en `JJ-MM-AAAA` est convertie automatiquement).
* Entraînements (§7) : dates `AAAA-MM-JJ` et heures `HH:MM` de Paris, validées par l'API (`422` sinon).

---

## 2. Service

| Méthode | Route | Rôle | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/` | public | État du serveur : `{"status": "online", "version": "1.20.1", "base": "PostgreSQL"}` (ou `"SQLite"` en local). Utilisée par l'application pour l'indicateur de connexion. |

---

## 3. Comptes et authentification

### Types renvoyés

```text
Club    = { id, nom, numero_affiliation: str|null, ville: str|null, salle_nom: str|null, salle_adresse: str|null }
Lien    = { id, joueur_id, nom, prenom, lien: "moi"|"enfant", statut: "en_attente"|"valide"|"refuse",
            main: "droitier"|"gaucher"|null, style: "attaque"|"bloc"|"defense"|"tout"|null }   // null tant que le lien n'est pas validé
Equipe  = { id, nom, numero, capitaine: bool }
Moi     = { id, email, prenom, nom, role, telephone: str|null, annuaire: bool, prive: bool, lecture: bool,
            doit_changer_mdp: bool,
            club: Club, joueurs: Lien[], equipes: Equipe[] }
Session = { jeton: str, appareil: str, utilisateur: Moi }
```

`appareil` : jeton d'appareil, à renvoyer à la connexion suivante sur cet appareil (voir « Limitation des tentatives »).

Dans `Lien`, `nom` et `prenom` sont ceux du **licencié** rattaché. `equipes` : équipes de la phase en cours dont le compte est capitaine ou où joue l'un de ses licenciés rattachés (§8). Aucun hash (mot de passe, code club) n'est jamais renvoyé.

### Routes

| Méthode | Route | Rôle | Corps | Réponse |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/auth/inscription` | public | `{"email": "lea@exemple.fr", "mdp": "8 caractères min.", "prenom": "Léa", "nom": "Martin", "code_club": "…", "consentement": true}` | `Session` |
| `POST` | `/auth/connexion` | public | `{"email": "lea@exemple.fr", "mdp": "…", "appareil"?: "jeton d'appareil"}` | `Session` |
| `GET` | `/moi` | membre | — | `Moi` |
| `PATCH` | `/moi` | membre | `{"prenom"?: "…", "nom"?: "…", "telephone"?: "06 12 34 56 78", "annuaire"?: true, "prive"?: true, "lecture"?: true}` | `Moi` |
| `POST` | `/moi/mdp` | membre | `{"ancien": "…", "nouveau": "8 caractères min."}` | `{"jeton": "…"}` |
| `POST` | `/moi/deconnexion` | membre | — | `{"jeton": "…"}` |
| `POST` | `/moi/joueurs` | membre | `{"joueurs": [{"joueur_id": 12, "lien": "moi"}, {"joueur_id": 31, "lien": "enfant"}]}` | `Moi` |
| `DELETE` | `/moi/joueurs/{lien_id}` | membre | — | `Moi` |
| `DELETE` | `/moi` | membre | `{"mdp": "…"}` | `{"status": "supprimé"}` |
| `GET` | `/moi/suivi` | membre | — | `{"saison", "licencies": SuiviLicencie[]}` (§9) |
| `PUT` | `/moi/droit-image/{joueur_id}` | membre (voir §9) | `{"autorise": true}` | `SuiviLicencie` |

**`PATCH /moi`** (téléphone et annuaire, lot 7) : `telephone` facultatif (espaces en trop retirés, 8 à 21 chiffres, espaces, points ou tirets, `+` en tête ; sinon `400` « Numéro de téléphone invalide. ») ; chaîne vide = numéro effacé, et le compte sort de l'annuaire. `annuaire: true` sans numéro : `400` « Ajoute d'abord ton numéro de téléphone. ». `prive` (lot 14, vrai par défaut) : accepte les messages privés et l'ajout à des groupes (§10). `lecture` (lot 16, vrai par défaut) : confirmations de lecture ; coupées, personne ne voit que le compte a lu un message, et il ne voit plus qui lit les siens.

**`POST /auth/inscription`** — contrôles dans cet ordre :

1. limitation des tentatives (`429`, voir plus bas) ;
2. `consentement` doit valoir `true` : sinon `400` « Tu dois accepter la politique de confidentialité. » (la date est enregistrée dans `consenti_le`) ;
3. e-mail débarrassé de ses espaces, mis en minuscules, format vérifié (`400` « Adresse e-mail invalide. ») ;
4. **code club** :
   * le club n'a pas encore de code : seul l'e-mail défini par `ADMIN_EMAIL` peut s'inscrire (démarrage), sans code, et seulement si le club n'a **aucun administrateur actif** ; tout autre cas reçoit `400` « Le club n'a pas encore ouvert les inscriptions. » ;
   * le club a un code : il est exigé de **tous**, y compris `ADMIN_EMAIL` ; un code faux reçoit `400` « Code club invalide. » et compte comme une tentative échouée. Le code est comparé sans tenir compte de la casse ni des espaces autour ;
5. e-mail déjà inscrit : `409` « Un compte existe déjà avec cet e-mail. » ;
6. quota du club : 200 comptes créés par jour au plus, décomptés seulement ici, à la création (les essais refusés plus haut n'y comptent pas ; le secours `ADMIN_EMAIL` en est exempté) : au-delà, `429` « Trop de requêtes : réessaie dans un instant. » avec `Retry-After`, journalisé (`limite_debit`).

Le compte est créé dans le club 1 avec le rôle `admin` si son e-mail est `ADMIN_EMAIL` (comparaison sans casse) **et** que le club n'a encore aucun administrateur actif, `membre` dans tous les autres cas (un admin en place peut ensuite le nommer admin). Limites : `mdp` 8 à 128 caractères, `prenom` et `nom` 1 à 60 caractères (espaces autour retirés), e-mail 254 caractères au plus (au-delà : `422`).

**`POST /auth/connexion`** — e-mail inconnu ou mauvais mot de passe : `401` « E-mail ou mot de passe incorrect. » (même message, même durée de réponse) ; compte désactivé (bon mot de passe) : `403` « Ce compte est désactivé. ». La connexion met à jour `derniere_connexion`. Secours : si le club n'a plus **aucun administrateur actif**, la connexion du compte `ADMIN_EMAIL` le repasse en `admin` ; tant qu'un admin actif existe, son rôle n'est pas modifié.

**Limitation des tentatives** — échecs des 15 dernières minutes, comptés en mémoire du serveur (remis à zéro au redémarrage) :

* **adresse** : en-tête `True-Client-IP`, sinon `CF-Connecting-IP` (tous deux posés par Cloudflare, devant Render, et non modifiables par le client) ; à défaut (développement local), la première valeur de `X-Forwarded-For`, sinon l'adresse du client. Une adresse IPv6 compte pour son préfixe /64 (un seul client le possède) et pour son réseau /48 ; une adresse IPv4 écrite en IPv6 (`::ffff:…`) compte comme IPv4 ;
* **connexion** : 10 échecs pour le même e-mail et la même adresse, 50 pour l'e-mail normalisé (sans espaces autour, en minuscules, qu'il existe ou non, quelle que soit l'adresse), 60 pour l'adresse, 100 pour le réseau /48 ;
* **inscription** : 10 mauvais codes club ou e-mails déjà inscrits par adresse, et le même plafond de 100 par réseau /48 ;
* **jeton d'appareil** (« device cookie » de l'OWASP) : chaque connexion réussie, comme l'inscription, renvoie `appareil`, un jeton signé (clé dérivée de `JWT_SECRET`, valable 365 jours) qui ne contient que le compte, un identifiant aléatoire et l'échéance. Il n'ouvre aucune session et le serveur ne stocke rien (ni adresse IP, ni liste d'appareils). L'application le garde, même après une déconnexion, et le renvoie à la connexion suivante : une tentative qui présente un jeton d'appareil valide **pour cet e-mail** n'est soumise qu'à son propre plafond (10 échecs), pas à ceux de l'e-mail, de l'adresse ni du réseau. Au-delà de ces 10 échecs, ou sans jeton valide, les plafonds ci-dessus s'appliquent. Un tiers qui accumule des échecs sur un e-mail ne bloque donc pas son titulaire sur un appareil où il s'est déjà connecté.

Au-delà d'un plafond, `POST /auth/connexion` et `POST /auth/inscription` répondent `429` « Trop de tentatives. Réessaie dans quelques minutes. », **avant** toute vérification des identifiants. La mémoire est bornée (5 000 compteurs par sorte : les compteurs expirés sont retirés d'abord, puis les moins chargés).

**Calculs de mots de passe** — au plus 3 calculs bcrypt à la fois (connexion, inscription, `POST /moi/mdp`, `DELETE /moi`, mot de passe temporaire, code du club) : au-delà, `429` immédiat « Serveur occupé : réessaie dans quelques secondes. » avec `Retry-After: 2`, sans compter d'échec ni rien prélever sur le débit de la route (seul le plafond général par adresse le compte), journalisé (`limite_debit`). Les places se répartissent ainsi :

* un **compte prouvé** (jeton d'appareil valide pour l'e-mail, session, admin) prend une place libre, une seule à la fois ; au-delà de 20 calculs en 15 minutes, il est traité comme une requête anonyme ;
* une **requête anonyme** (inscription, connexion sans jeton d'appareil) n'a droit qu'à 2 places ; la troisième reste aux comptes prouvés ;
* les **sources actives** (adresse IPv4 ou réseau IPv6 /48 qui a déjà fait plusieurs calculs anonymes récemment, réussis ou non) se partagent une seule de ces 2 places : l'autre reste aux sources discrètes (un nouveau membre, un appareil neuf), qui peuvent aussi prendre les deux (une équipe qui s'inscrit au gymnase).

Un afflux de mots de passe n'occupe donc que 3 fils de l'API, et les autres routes restent servies, plus lentement si le processeur est saturé (sur l'instance gratuite de Render, un seul calcul prend tout le processeur). Il ne bloque ni les appareils où le membre s'est déjà connecté (jeton d'appareil), ni les sessions ; une fois ses sources devenues actives, il laisse aussi passer les sources discrètes. Un afflux très distribué peut encore ralentir les inscriptions et les connexions sur un appareil neuf.

**`POST /moi/mdp`** — mauvais `ancien` : `400` « Mot de passe actuel incorrect. ». En cas de succès : nouveau mot de passe enregistré, `doit_changer_mdp` remis à `false`, `jeton_version` augmentée (les autres appareils sont déconnectés) et un **nouveau jeton** est renvoyé pour l'appareil courant.

Le nouveau mot de passe doit suivre la règle du §1 et différer de l'actuel (`400`). L'ancien mot de passe (comme celui de `DELETE /moi`) a 10 essais par 15 minutes (`429`). Si les sessions du compte ont été fermées pendant la requête (autre appareil, administrateur) : `401` « Session expirée : reconnecte-toi. », et le mot de passe n'est pas changé.

**`POST /moi/deconnexion`** — « Déconnecter mes autres appareils » : `jeton_version` augmentée, toutes les sessions fermées, un nouveau jeton renvoyé pour l'appareil courant (`401` si les sessions ont été fermées entre-temps). Comme après un changement de mot de passe, l'application réinscrit aussitôt l'appareil aux notifications avec ce nouveau jeton (§14).

**`POST /moi/joueurs`** — demande de rattachement à un ou plusieurs licenciés (1 à 20 par demande), **tout ou rien** :

* le licencié doit exister, être actif et appartenir au club du compte : sinon `404` « Licencié introuvable. » ;
* licencié déjà rattaché au compte (lien non refusé), ou présent deux fois dans la demande : `409` ;
* lien `moi` : un seul lien `moi` non refusé par compte (`409`), et `409` « Ce licencié est déjà rattaché à un autre compte. » si un autre compte a déjà un lien `moi` **validé** vers ce licencié ;
* lien `enfant` : plusieurs parents peuvent demander le même enfant ;
* statut : `en_attente`, ou directement `valide` si le demandeur est `bureau` ou `admin` ; redemander un lien `refuse` le remet `en_attente`. Le bureau est prévenu d'une demande (catégorie `affiliations`, une fois toutes les 10 min par compte), le demandeur de son acceptation.

**`DELETE /moi/joueurs/{lien_id}`** — retire un rattachement du compte (`404` s'il n'appartient pas au compte).

**`DELETE /moi`** (suppression du compte, RGPD) — mauvais mot de passe : `400` ; dernier administrateur actif : `409` « Tu es le seul administrateur : nomme un autre admin avant de supprimer ton compte. ». Effets : rattachements, lectures et suivis de canaux, réactions, réponses aux événements et directs du compte supprimés, conversations privées et blocages effacés (chez l'autre membre aussi), groupes quittés, annonces et messages des canaux et des groupes anonymisés (`auteur` = « Ancien membre », `auteur_id` = `null`), auteur de ses imports de licenciés mis à `null` (`imports.utilisateur_id`), compte supprimé. Les fiches licenciés (`joueurs`) sont conservées. L'e-mail peut ensuite servir à une nouvelle inscription.

---

## 4. Club et administration

| Méthode | Route | Rôle | Corps / paramètres | Réponse |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/club` | membre | — | `Club` |
| `GET` | `/admin/utilisateurs` | admin | — | `Compte[]`, triés par nom puis prénom |
| `PATCH` | `/admin/utilisateurs/{id}` | admin | `{"role"?: "entraineur", "actif"?: false}` | `Compte` |
| `POST` | `/admin/utilisateurs/{id}/mdp-temporaire` | admin | — | `{"mdp_temporaire": "Ab3kPq7xYz", "expire_le": "2026-12-17T09:00:00Z"}` |
| `GET` | `/admin/rattachements` | bureau | `?statut=en_attente` (défaut), `valide`, `refuse` ou `tous` | `Rattachement[]` |
| `POST` | `/admin/rattachements/{id}/valider` | bureau | `{"accepte": true}` | `{"statut": "valide"}` ou `{"statut": "refuse"}` |
| `GET` | `/admin/club` | admin | — | `Club` + `{"code_defini": bool, "sauvegarde": "AAAA-MM-JJTHH:MM:SSZ"|null}` (dernier téléchargement) |
| `PUT` | `/admin/club` | admin | `{"nom": "J.S. Ouroux TT", "numero_affiliation"?: "…", "ville"?: "…", "salle_nom"?: "…", "salle_adresse"?: "…"}` | `Club` |
| `POST` | `/admin/club/code` | admin | `{"code": "6 caractères min."}` | `{"status": "ok"}` |
| `POST` | `/admin/sauvegarde` | admin | `{"mdp": "…"}` (celui de l'admin) | Fichier `pingmaster-AAAA-MM-JJ.json` |

```text
Compte       = { id, email, prenom, nom, role, actif: bool, cree_le: str, derniere_connexion: str|null, joueurs: Lien[] }
Rattachement = { id, utilisateur_id, utilisateur: "Prénom Nom", email, joueur_id, joueur: "Prénom Nom",
                 licence: str|null, lien, statut, cree_le: str }
```

* **`PATCH /admin/utilisateurs/{id}`** : `role` parmi `membre`, `entraineur`, `bureau`, `admin` (autre valeur : `422`). Une modification qui ne laisserait **aucun administrateur actif** répond `409` « Il doit rester au moins un administrateur actif. ». Seuls les champs envoyés sont écrits. Désactiver un compte augmente sa `jeton_version` (ses sessions sont fermées) ; le réactiver ne rouvre pas les anciennes sessions.
* **`POST …/mdp-temporaire`** : mot de passe de 10 caractères (lettres et chiffres, sans `0`, `O`, `1`, `l`, `I`), à transmettre au membre, valable 72 heures (`expire_le`, date UTC que l'application montre à l'admin avec le mot de passe). Le compte passe `doit_changer_mdp = true` et ses sessions sont fermées ; jusqu'au changement (`POST /moi/mdp`), seules `GET /moi`, `POST /moi/mdp` et `GET /club` lui répondent (voir §1), et l'application lui demande de choisir un nouveau mot de passe.
* Le mot de passe temporaire est valable **72 heures** : au-delà, la connexion et ses sessions répondent `401` « Mot de passe temporaire expiré : demandes-en un nouveau à un administrateur. ».
* **`GET /admin/journal?type=&avant=`** (admin) : journal de sécurité, 50 événements du plus récent au plus ancien (`avant` = id pour la page suivante, `type` parmi `types`) : `{"evenements": [{id, le, type, libelle, alerte, compte, cible, ip, detail}], "suite", "resume": {type: nombre sur 24 h}, "types": {type: libellé}}`. Gardé 90 jours ; jamais de mot de passe ni de contenu. `compte` : le compte qui agit (celui de la session, ou celui dont le mot de passe vient d'être vérifié), absent pour une requête anonyme (ex. connexion ratée : le compte essayé est la `cible`). Plafonds par heure glissante : 60 événements anonymes par adresse (/64 en IPv6) et 300 pour le club, 100 par compte et par type, 60 par type d'alerte venu d'une requête anonyme ; un flot anonyme n'écarte donc ni les événements des comptes ni les alertes. Les événements écartés sont comptés dans une ligne `journal_plafond` par plafond atteint (« 12 événements anonymes non journalisés : plus de 60 par heure pour cette adresse. »), écrite dès le premier, mise à jour au plus une fois par minute, à chaque lecture du journal et par la tâche quotidienne. Les types d'alerte notifient les admins actifs (catégorie `securite`, que chacun peut couper), au plus une fois par heure et par type, et une fois par jour et par type quand la requête est anonyme.
* **`POST /admin/rattachements/{id}/valider`** : enregistre `valide_par` et `valide_le`. Accepter un lien `moi` répond `409` si un **autre** lien `moi` validé existe déjà pour ce licencié (« Ce licencié est déjà rattaché à un autre compte. ») ou si le compte demandeur a déjà un autre lien `moi` validé (« Ce compte est déjà rattaché à son propre licencié. », cas d'une ancienne demande refusée puis ré-acceptée).
* **`PUT /admin/club`** remplace toutes les informations : `nom` obligatoire (1 à 80 caractères), autres champs facultatifs (200 caractères au plus, chaîne vide ou absente = `null`).
* **`POST /admin/club/code`** : le code (6 à 64 caractères) est stocké **haché** (bcrypt, sans tenir compte de la casse) et n'est jamais renvoyé ; l'ancien code cesse aussitôt de fonctionner.
* **`POST /admin/sauvegarde`** (lot 13, `sauvegarde.py`) : les données du club dans un fichier JSON, toutes les tables lues au même instant. Absents du fichier : mots de passe et code du club, motifs d'absence, **messages privés** et blocages, jetons d'envoi, journal de sécurité, données de la FFTT ; un vote anonyme n'y est qu'un total. Mauvais mot de passe : `400` ; plus de 5 par heure : `429` ; base de plusieurs clubs : `409`. Chaque téléchargement est noté au journal (`sauvegarde`, alerte aux admins). **Remise en place** dans une base neuve : `python sauvegarde.py pingmaster-AAAA-MM-JJ.json` dans `src/backend` (tout ou rien ; refusée si la base contient déjà des comptes ou des licenciés ; un mot de passe temporaire de 72 h est affiché pour un admin, qui en crée pour les autres).

---

## 5. Joueurs, classement et fiches

| Méthode | Route | Rôle | Description | Corps / paramètres |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/joueurs` | membre | Joueurs **actifs** du club, par points FFTT décroissants (**sans points en dernier**), puis par nom : `Joueur[]`. | — |
| `GET` | `/joueur/{nom}` | membre | Premier joueur actif du club dont le nom contient `nom` (sans tenir compte de la casse) : `Joueur`. Aucun : `404`. | `nom` dans l'URL |
| `GET` | `/classement` | membre | Classement du club en une seule requête : joueurs actifs avec points, classement et progression de la FFTT, et assiduité. Même ordre que `GET /joueurs` (puis prénom). | — |
| `GET` | `/joueurs/{id}` | membre | Fiche d'un joueur : `Fiche`. `404` « Joueur introuvable » : autre club, ou joueur inactif non visible (§1). | `id` dans l'URL |
| `GET` | `/face-a-face?a=&b=` | membre | Parties de deux joueurs du club l'un contre l'autre dans ses tournois internes (simples, hors forfaits), vues du premier, les plus récentes d'abord : `{"parties": [{"tournoi", "date", "score": [3, 1], "victoire"}]}` ; liste vide si l'un des deux est inconnu. Complément, réservé aux membres, de `GET /public/duel` (§15). | `a`, `b` : identifiants FFTT |
| `POST` | `/joueur/ajouter` | bureau | Ajoute un joueur au club. Licence facultative mais unique (`400` « Cette licence existe déjà. ») ; vide = `null`. Pas de points (lot 10 : ceux de la FFTT, d'après la licence ; un champ `points` envoyé est ignoré). `club` vaut par défaut le nom du club (table `club`). `sexe` et `categorie` sont enregistrés tels quels, sans contrôle (contrairement à `POST /admin/licencies`, §6). | `{"licence": "1234567", "nom": "DUPONT", "prenom": "Léa", "sexe"?: "F", "categorie"?: "B2", "type_licence"?: "competition"}` (`type_licence` : `competition`, `loisir` ou `non_licencie` ; une ancienne valeur comme `traditionnelle` donne `422`) |
| `POST` | `/match` | membre | **Retirée au lot 7** : `410` « Les matchs libres ne sont plus enregistrés : les points des joueurs viennent de la FFTT. ». La table `matchs` garde les anciens matchs. | — |
| `GET` | `/joueur/{id}/historique` | membre | **Retirée au lot 7** (statistiques des matchs libres) : `410`, même message. | — |

### Types renvoyés

```text
Joueur     = { id, licence?: str|null, nom, prenom, points: float|null, club, sexe: "M"|"F"|null,
               categorie: str|null, type_licence?: "competition"|"loisir"|"non_licencie"|null, actif: bool }
Phase      = { saison: int, numero: 1|2, debut: "AAAA-MM-JJ", fin: "AAAA-MM-JJ" }
Assiduite  = { total: int, present: int, pourcentage: int }
Classe     = { id, nom, prenom, points: float|null, categorie: str|null, sexe: "M"|"F"|null, classe: bool,
               clt: int|null, progression: float|null, mois: float|null, saison: float|null, fftt_id: str|null,
               assiduite?: Assiduite|null }
Classement = { phase: Phase, maj: "AAAA-MM-JJTHH:MM:SSZ"|null, joueurs: Classe[] }
Presences  = { present, absent, absent_prevenu, blesse, sans_reponse: int,
               mois: [{ mois: "AAAA-MM", seances: int, pourcentage: int|null }], motifs: { <motif>: int } }
Fiche      = Joueur + { classe, clt, progression, mois, saison, fftt_id, rang: int|null, phase: Phase, maj,
               assiduite?: Assiduite|null, presences?: Presences|null,
               tournois: [{ id, nom, date, status, place }], equipes: [] }
```

`?` : clé absente quand le compte ne voit pas la donnée (§1).

* **Points (lot 10)** : ils viennent **uniquement de l'API de la FFTT** (§15, CGU de l'API, art. 4.1), d'après le numéro de licence, et ne sont **jamais enregistrés** dans la table `joueurs`. Un joueur sans licence, ou que la FFTT ne connaît pas, n'a pas de points.
* **`points`** : situation mensuelle de la FFTT (`pointm`), à défaut points officiels de la phase (`point`) ; `null` = non classé (non-licencié, inconnu de la FFTT, données FFTT indisponibles) ; l'application affiche « NC ». Arrondis à 2 décimales.
* **`classe`** : `true` si le joueur est actif, a des points, et n'a ni licence `loisir` ni le type `non_licencie` (type inconnu accepté). Sinon `clt`, `progression` et `rang` valent `null`. Les joueurs non classés restent dans la liste (tri par assiduité).
* **`clt`** : classement officiel, d'après les points officiels de la phase : centaines de points, 5 au minimum (`max(5, points // 100)`).
* **Phases** : phase 1 du 1er juillet au 31 décembre, phase 2 du 1er janvier au 30 juin (`fftt.DEBUT_PHASES`). `saison` = année de début (2026 pour 2026-2027). La date du jour est prise en UTC.
* **`progression`** = points mensuels − points officiels de la phase (`pointm − point`) ; **`mois`** : écart avec la situation du mois précédent ; **`saison`** : écart avec les points du début de saison ; `null` sans l'un des deux termes (ou si le point de départ est 0 : licence plus récente).
* **`fftt_id`** : identifiant FFTT du licencié (`idlicence`), qui ouvre sa fiche FFTT publique (§15) ; `null` si sa licence n'est pas validée cette saison ou s'il est inconnu de la FFTT.
* **`maj`** : réception des données de la FFTT (UTC) ; `null` si elles sont indisponibles (non configurées, coupées, en panne depuis plus de 24 h) : les points valent alors `null` et le reste de la réponse est servi.
* **`rang`** (fiche) : 1 + nombre de joueurs classés actifs ayant strictement plus de points (ex æquo au même rang).
* Les points par phase, l'historique et les parties ne sont plus dans la fiche du club : fiche FFTT publique (§15, `fftt_id`). La table `points_historique` est vidée par la migration 13.
* **`tournois`** (fiche) : tournois du club où le joueur est inscrit (seul ou en paire), du plus récent au plus ancien, avec sa `place` finale (`null` tant qu'il n'est pas classé).
* **`equipes`** (fiche) : équipes de la saison en cours, de son effectif ou en renfort dans une composition, `[{id, nom, phase, division, titulaire (null : renfort), rencontres}]` (§8).
* **`assiduite`** : `null` = jamais pointé ; clé absente = masquée (§1). **`presences`** (lot 14) : détail de la saison, pour l'encadrement, le joueur et ses parents seulement.

Exemple de réponse de `GET /classement`, vue par un membre sans lien avec ces joueurs (l'assiduité de Léa, catégorie `B2`, est masquée) :

```json
{
  "phase": { "saison": 2026, "numero": 1, "debut": "2026-07-01", "fin": "2026-12-31" },
  "maj": "2026-12-16T07:42:10Z",
  "joueurs": [
    { "id": 4, "nom": "MARTIN", "prenom": "Hugo", "points": 718.0, "categorie": "V40", "sexe": "M",
      "classe": true, "clt": 7, "progression": 18.0, "mois": 6.5, "saison": 31.0, "fftt_id": "123456",
      "assiduite": { "total": 12, "present": 10, "pourcentage": 83 } },
    { "id": 7, "nom": "DUPONT", "prenom": "Léa", "points": 612.0, "categorie": "B2", "sexe": "F",
      "classe": true, "clt": 6, "progression": 0.0, "mois": 0.0, "saison": -4.0, "fftt_id": "123789" },
    { "id": 12, "nom": "PETIT", "prenom": "Zoé", "points": null, "categorie": "S", "sexe": "F",
      "classe": false, "clt": null, "progression": null, "mois": null, "saison": null, "fftt_id": null, "assiduite": null }
  ]
}
```

Exemple de réponse de `GET /joueurs/4`, vue par le même membre (ni `licence` ni `type_licence`) :

```json
{
  "id": 4, "nom": "MARTIN", "prenom": "Hugo", "points": 718.0, "club": "J.S. Ouroux TT", "sexe": "M",
  "categorie": "V40", "actif": true,
  "classe": true, "clt": 7, "progression": 18.0, "mois": 6.5, "saison": 31.0, "fftt_id": "123456", "rang": 1,
  "phase": { "saison": 2026, "numero": 1, "debut": "2026-07-01", "fin": "2026-12-31" },
  "maj": "2026-12-16T07:42:10Z",
  "assiduite": { "total": 12, "present": 10, "pourcentage": 83 },
  "tournois": [ { "id": 2, "nom": "Tournoi d'automne", "date": "2026-10-18 14:00:00", "status": "termine", "place": 3 } ],
  "equipes": []
}
```

> **Points de la fiche.** Depuis le lot 10, les points d'un joueur sont ceux de la FFTT (API Smartping, §15), jamais ceux d'un fichier. Les matchs libres sont retirés au lot 7 ; le barème des points, inutilisé, est retiré de `fftt.py` au lot 10.

---

## 6. Licenciés : import et gestion (bureau)

Routes de `routers/licencies.py` ; lecture des fichiers et calcul de l'aperçu dans `import_licencies.py` (sans base de données). Toutes exigent le rôle `bureau` (ou `admin`).

**Depuis le lot 10, l'import ne touche plus aux points** : les colonnes de points et de classement du fichier sont reconnues puis ignorées (avertissement « Points et classement du fichier ignorés : ils viennent de la FFTT. »), et plus aucun historique de points n'est écrit. Les points affichés viennent de la FFTT (§15). Quand la variable `FFTT_REGISTRE=1` est posée, la liste des licenciés est tenue par l'API de la FFTT : synchronisation chaque jour par la tâche quotidienne (§14), et `POST /admin/licencies/import` répond `409` « La liste des licenciés est tenue par la FFTT : l'import de fichier est désactivé. ».

| Méthode | Route | Corps / paramètres | Réponse |
| :--- | :--- | :--- | :--- |
| `POST` | `/admin/licencies/import` | `multipart/form-data`, champ `fichier` ; paramètres d'URL `simulation` (`true` par défaut), `empreinte`, `refuser` (répétable : `refuser=12&refuser=15`) | `Apercu` |
| `GET` | `/admin/licencies` | — | `{ dernier_import: Import\|null, sans_categorie: int, par_fftt: bool, licencies: Licencie[] }` |
| `POST` | `/admin/licencies` | `{"nom": "DUPONT", "prenom": "Léa", "sexe"?: "F", "categorie"?: "B2", "forcer"?: false}` | `Licencie` |
| `PATCH` | `/admin/licencies/{id}` | `{"nom"?, "prenom"?, "sexe"?, "categorie"?, "actif"?: bool}` | `Licencie` |

```text
Licencie = { id, licence: str|null, nom, prenom, points: float|null (FFTT), sexe: "M"|"F"|null, categorie: str|null,
             type_licence: "competition"|"loisir"|"non_licencie"|null, actif: bool, maj_le: "AAAA-MM-JJ"|null }
Import   = { id, date, lignes, nouveaux, modifies, rapproches, reactives, desactives, erreurs, par: "Prénom Nom"|null }
Apercu   = { simulation: bool, date: "AAAA-MM-JJ", empreinte: str, fichier: Fichier, resume: Resume,
             nouveaux: Nouveau[], modifies: Maj[], rapproches: Maj[], absents: Absent[],
             erreurs: Motif[], avertissements: Motif[], import_id?: int }
Fichier  = { format: "xlsx"|"csv", encodage: str|null, separateur: ";"|","|null, ligne_entete: int, lignes: int,
             colonnes: { <champ>: "intitulé lu" }, ignorees: ["intitulé"] }
Resume   = { nouveaux, modifies, rapproches, reactives, absents, inchanges, erreurs }
Nouveau  = { ligne, licence, nom, prenom, sexe, categorie, type_licence }
Maj      = { id, ligne, nom, prenom, changements: { <champ>: [avant, après] } }
Absent   = { id, nom, prenom, licence }
Motif    = { ligne: int|null, motif: str }
```

* `ligne` : numéro de la ligne dans le fichier (celui d'Excel) ; `null` pour un avertissement qui concerne tout le fichier.
* `fichier.colonnes` : rôle reconnu → intitulé lu (ou « Colonne F » sans intitulé). Rôles : `licence`, `nom`, `prenom`, `sexe`, `categorie`, `type_licence`, `naissance`. `fichier.ignorees` : colonnes remplies **non importées**, dont les colonnes de points et de classement. `fichier.lignes` : lignes de données lues.
* `changements` : champs parmi `licence`, `nom`, `prenom`, `sexe`, `categorie`, `type_licence`, `actif`.
* `resume.reactives` : modifiés ou rapprochés qui étaient inactifs. `resume.absents` : joueurs qui passeront inactifs.
* `Import.par` : `null` si le compte auteur a été supprimé, ou pour une synchronisation faite par la FFTT (registre, tâche quotidienne : l'application affiche « Par la FFTT »).

### Import en deux temps

Le serveur ne garde aucun état entre les deux appels, et le fichier n'est jamais écrit sur disque ni conservé.

1. **Aperçu** : `POST /admin/licencies/import?simulation=true` avec le fichier. Rien n'est écrit. La réponse contient `empreinte`.
2. **Application** : le même fichier est renvoyé avec `simulation=false&empreinte=<empreinte de l'aperçu>`, et `refuser=<id>` pour chaque rapprochement refusé. L'API recalcule l'empreinte : si le fichier ou les joueurs du club ont changé depuis l'aperçu, `409` « Les licenciés ont changé depuis l'aperçu : relance l'aperçu. » et rien n'est écrit. Sinon tout est écrit en **une seule transaction** (envois groupés), une ligne est ajoutée au journal `imports`, et la réponse est l'aperçu appliqué, avec `import_id`.

L'empreinte (32 caractères hexadécimaux) condense le fichier et l'état des joueurs du club. Ni la date ni les refus n'y entrent. Sous PostgreSQL, l'application verrouille le club (`SELECT … FOR UPDATE`) : un import ou une modification simultanés attendent, puis trouvent une empreinte périmée.

### Lecture du fichier

| Règle | Détail |
| :--- | :--- |
| Formats | `.xlsx` (première feuille) et CSV, reconnus par le **contenu**, pas par l'extension. Ancien `.xls` ou classeur protégé : `400` « … enregistre-le en .xlsx (sans mot de passe) ou en CSV. » |
| CSV | UTF-8 avec ou sans BOM, sinon Windows-1252 (Excel français). Séparateur `;` ou `,` : celui qui reconnaît le plus d'intitulés (`;` à égalité). |
| Ligne d'en-tête | Cherchée dans les 15 premières lignes : celle qui reconnaît le plus d'intitulés (2 au moins). Les lignes de titre au-dessus sont ignorées. |
| Colonnes | Intitulés comparés sans accents, casse, espaces ni ponctuation : licence (`N° licence`, `Licence`, `Numéro`…), nom, prénom, sexe (`Sexe`, `Civilité`…), catégorie, type de licence (`Type`…), date de naissance. Les colonnes de points (`Points`, `Pts`, `Points mensuels`…) et de classement (`Clt`) sont reconnues, pour ne jamais être prises pour la licence, puis ignorées. **Licence, nom et prénom sont obligatoires** (`400` sinon). Une colonne « licence » remplie de `Compétition` / `Loisir` est lue comme le type. Repli : une colonne sans intitulé reconnu, dont 90 % des cases ont 5 à 9 chiffres presque tous différents, est prise pour la licence (avertissement). |
| Licence | Texte de 4 à 9 chiffres ; `0712345` et `712345` désignent le même joueur. |
| Points, classement | Ignorés depuis le lot 10 (avertissement) : seule la FFTT les donne. |
| Catégorie | Code (`B2`, `S`, `V45`…) ou libellé (`Benjamin 2`, `Vétéran 45`…), enregistrée en code court. À défaut, déduite de l'année de naissance (âge atteint dans l'année où commence la saison) ; la date de naissance n'est **jamais enregistrée**. |
| Sexe, type | Sexe `M` / `F` (depuis `H`, `Homme`, `M.`, `F`, `Femme`, `Mme`, `Mlle`…). Type : `Compétition` (ou `Traditionnelle`) → `competition`, `Loisir` (ou `Promotionnelle`) → `loisir`. |
| Valeur invalide d'un champ secondaire | Avertissement avec le numéro de ligne : **seul ce champ est ignoré**, la ligne reste importée. |
| Ligne en erreur | Licence manquante ou invalide, licence déjà présente plus haut (« Licence déjà présente ligne N. »), nom ou prénom manquant ou de plus de 100 caractères, homonymes (voir plus bas). La ligne est ignorée. |
| Avertissements généraux | Licence reconnue d'après le contenu ; points et classement du fichier ignorés ; pas de colonne de catégorie (assiduité masquée aux autres membres) ; plus de 30 % de licenciés actifs passeraient inactifs. Aucun ne bloque l'import. |
| Limites | 1 000 000 octets, 2 000 lignes de données, 60 colonnes. Classeur : 200 éléments et 1 Mo décompressé au plus, quel que soit le nom des parties, dont 250 Ko de styles, comptés pendant la lecture (anti « bombe zip » et « bombe XML » ; un export de 150 licenciés sur 60 colonnes en fait 0,6 Mo, au-delà le message conseille le CSV) ; seule la première feuille de calcul est ouverte ; compressions d'Excel seulement ; 100 000 lignes de feuille parcourues au plus, vides comprises ; XML lu avec `defusedxml`. |
| Messages | Aucun message ni journal du serveur ne reprend une valeur du fichier : numéro de ligne et motif seulement. |

### Rattachement de chaque ligne à un joueur

1. **Par numéro de licence** (seulement un vrai numéro FFTT, 4 à 9 chiffres) : le joueur est mis à jour (`modifies`) et réactivé s'il était inactif ; sans aucun changement, il compte dans `inchanges`.
2. Sinon, **par nom et prénom** (sans accents, casse ni ponctuation) avec un joueur **sans numéro FFTT** : non-licencié, essai, ancienne fiche dont la licence n'est pas un numéro FFTT. Il garde son identifiant, ses présences et ses rattachements, et reçoit la licence (`rapproches`). Refusable avec `refuser=<id>` : la ligne devient alors un nouveau joueur.
3. Sinon, **nouveau joueur** (`nouveaux`).
4. **Homonymes** (plusieurs fiches sans numéro FFTT portent ce nom, ou une seule mais plusieurs lignes du fichier, hors licences déjà connues, portent ce nom) : ligne en erreur, rien n'est rapproché. Sans aucune fiche à ce nom, des lignes homonymes deviennent simplement des nouveaux joueurs.
5. **Absents** : un joueur actif qui a une licence, hors `non_licencie`, dont la licence ne figure **nulle part** dans le fichier (lignes en erreur comprises) passe inactif, jamais supprimé. Les fiches rapprochées ou visées par une ligne d'homonymes ne le sont jamais. Les joueurs sans licence ne sont jamais touchés.
6. **Une case vide ou invalide n'efface jamais** une valeur existante : réimporter le même fichier donne 0 modification. Le nom et le prénom viennent toujours du fichier. Un `non_licencie` rapproché prend le type du fichier, sinon `null`.
7. **Registre tenu par la FFTT** (`FFTT_REGISTRE=1`) : mêmes règles, appliquées chaque jour aux licences **validées** de la saison renvoyées par la FFTT (`xml_licence_b`), sans aperçu. Rien n'est appliqué si la liste est vide ou si plus de 30 % des licenciés actifs passeraient inactifs (réponse incomplète ?) : `applique: false`.

### Erreurs propres à l'import

| Code | Cas |
| :--- | :--- |
| `400` | Fichier refusé en entier (vide, format, encodage, en-tête ou colonnes obligatoires introuvables, trop de lignes ou de colonnes, classeur trop gros une fois décompressé…) ; `empreinte` manquante avec `simulation=false`. |
| `409` | Empreinte périmée (« relance l'aperçu ») ; numéro de licence déjà utilisé au moment d'écrire (« Import annulé : … Relance l'aperçu. ») ; registre tenu par la FFTT (`FFTT_REGISTRE=1`). Rien n'est écrit. |
| `411` | En-tête `Content-Length` absent, ou `Transfer-Encoding` présent : taille de l'envoi inconnue. |
| `413` | « Fichier trop volumineux (1 Mo au maximum). » : envoi de plus de 1 Mio (1 048 576 octets), annoncé ou réellement reçu, ou fichier de plus de 1 000 000 octets. |
| `422` | Champ `fichier` absent. |
| `500` | « Import interrompu : rien n'a été modifié. » |

`411` et le `413` d'un envoi de plus de 1 Mio viennent d'un middleware (`LimiteEnvoi`) qui répond **avant** de lire le corps, donc avant la vérification du jeton : au-delà de 1 Mio, le serveur écrirait le fichier reçu dans un fichier temporaire sur disque. Un fichier de 1 000 001 octets à 1 Mio est refusé (`413`) après la vérification du jeton, à la lecture.

Exemple de réponse d'un aperçu (fichier inventé de trois lignes de données, sans colonne de catégorie) :

```json
{
  "simulation": true,
  "date": "2026-11-09",
  "empreinte": "3f9c0a7e5b2d4c18a6e1f0b9d8c7a6e5",
  "fichier": { "format": "csv", "encodage": "utf-8", "separateur": ";", "ligne_entete": 1, "lignes": 3,
               "colonnes": { "licence": "N° licence", "nom": "Nom", "prenom": "Prénom", "sexe": "Sexe" },
               "ignorees": ["Points", "Téléphone"] },
  "resume": { "nouveaux": 1, "modifies": 1, "rapproches": 0, "reactives": 0, "absents": 1, "inchanges": 0,
              "erreurs": 1 },
  "nouveaux": [ { "ligne": 2, "licence": "1234567", "nom": "DUPONT", "prenom": "Léa", "sexe": "F",
                  "categorie": null, "type_licence": null } ],
  "modifies": [ { "id": 4, "ligne": 3, "nom": "MARTIN", "prenom": "Hugo", "changements": { "sexe": [null, "M"] } } ],
  "rapproches": [],
  "absents": [ { "id": 9, "nom": "PETIT", "prenom": "Zoé", "licence": "7654321" } ],
  "erreurs": [ { "ligne": 4, "motif": "Numéro de licence manquant." } ],
  "avertissements": [
    { "ligne": null, "motif": "1 licencié passerait inactif (50 %) : vérifie que le fichier est complet et de la saison en cours." },
    { "ligne": null, "motif": "Points et classement du fichier ignorés : ils viennent de la FFTT." },
    { "ligne": null, "motif": "Pas de colonne de catégorie : l'assiduité de ces joueurs reste masquée aux autres membres." }
  ]
}
```

### Liste, ajout et modification à la main

* **`GET /admin/licencies`** : tous les joueurs du club, **inactifs compris**, triés par nom puis prénom ; `dernier_import` (`null` avant le premier) ; `sans_categorie` = nombre de joueurs actifs sans catégorie (leur assiduité reste masquée aux autres membres).
* **`POST /admin/licencies`** : ajout d'une personne sans licence (parent, essai) : `type_licence = non_licencie`, ni licence ni points. `nom` et `prenom` : 1 à 100 caractères, espaces en trop retirés. `sexe` (`F`, `M`, `Femme`…) et `categorie` (code ou libellé) sont contrôlés et normalisés, sinon `400` « Sexe non reconnu (F ou M). » ou « Catégorie inconnue (ex. B2, S, V45). ». Si un joueur du club porte déjà ce nom (sans tenir compte des accents ni de la casse) : `409` « Un joueur porte déjà ce nom : confirme pour créer un homonyme. » ; renvoyer avec `"forcer": true` pour le créer.
* **`PATCH /admin/licencies/{id}`** : seuls les champs envoyés changent. `sexe` et `categorie` sont contrôlés comme ci-dessus (`null` ou `""` les efface). `actif` désactive ou réactive le joueur. `nom` et `prenom` ne se modifient que pour un joueur sans numéro FFTT, sinon `409` « Fiche tenue par l'import : corrige le fichier puis réimporte. ». La licence et le type ne changent que par l'import. `maj_le` n'est mis à jour que si quelque chose change. Joueur d'un autre club : `404`.

---

## 7. Entraînements, présences et assiduité

Depuis le lot 4, un pointage se rattache à une **séance**. Les séances naissent des **créneaux** hebdomadaires de chaque
**groupe** (8 semaines à l'avance) ou sont créées une à une (séance ponctuelle). Toutes les heures sont celles de **Paris**
(`Europe/Paris`, heure d'été comprise) ; les dates sont au format `AAAA-MM-JJ`, les heures au format `HH:MM`.

### Groupes, créneaux, fermetures (écriture : bureau et admin)

| Méthode | Route | Rôle | Description | Corps |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/groupes` | membre | `[{id, nom, nb_joueurs, mien, creneaux: [Creneau], joueurs?}]` : créneaux actifs ; `mien` = un joueur du compte est dans le groupe ; `joueurs` (identifiants) pour l'encadrement seulement. | — |
| `POST` | `/groupes` | bureau | Crée un groupe. Nom déjà pris (casse ignorée) : `409`. | `{"nom": "Jeunes"}` |
| `PATCH` | `/groupes/{id}` | bureau | Renomme. | `{"nom": "…"}` |
| `DELETE` | `/groupes/{id}` | bureau | Supprime le groupe, ses créneaux, séances, fermetures et la liste de ses joueurs, **seulement sans aucun pointage** (`409` sinon). | — |
| `PUT` | `/groupes/{id}/joueurs` | bureau | Liste complète des joueurs (actifs du club, `404` sinon, rien n'est écrit). Un nouveau venu compte à partir d'aujourd'hui (`depuis`). | `{"joueur_ids": [1, 2]}` |
| `GET` | `/entraineurs` | bureau | Comptes actifs de l'encadrement `[{id, prenom, nom, role}]`, pour choisir l'entraîneur d'un créneau. | — |
| `POST` | `/creneaux` | bureau | Crée un créneau et ses séances des 8 semaines suivantes (`seances_creees`). `jour_semaine` : 0 = lundi … 6 = dimanche ; saison par défaut : celle d'aujourd'hui (`2026-2027`, du 1er juillet au 30 juin). Fin avant le début : `400` ; entraîneur hors encadrement : `400`. | `{"groupe_id": 1, "jour_semaine": 1, "heure_debut": "18:00", "heure_fin": "19:30", "lieu": "Salle", "entraineur_id": 3}` |
| `PATCH` | `/creneaux/{id}` | bureau | Champs absents inchangés (`entraineur_id` ou `lieu` à `null` : retirés ; `actif: false` : désactivé). Les séances **à venir après aujourd'hui** jamais retouchées suivent : même jour, mises à jour sur place (absences prévenues gardées) ; autre jour ou désactivation, effacées avec leurs pointages puis régénérées. Séances passées, du jour ou retouchées à la main : inchangées. | champs de `POST` |
| `DELETE` | `/creneaux/{id}` | bureau | Désactive et efface ses séances à venir jamais retouchées ; la ligne disparaît s'il ne garde aucune séance. | — |
| `GET` | `/fermetures` | membre | Fermetures de la saison en cours `[{id, groupe_id, groupe, du, au, motif}]`. | — |
| `POST` | `/fermetures` | bureau | Annule les séances **des créneaux** de la période (passées comprises : elles sortent des statistiques), jamais une séance ponctuelle (stage). Les séances générées plus tard dans la période naissent annulées. `groupe_id` absent : tous les groupes. Prévient les comptes des groupes concernés (catégorie `entrainements`) si la période n'est pas finie et `prevenir` (vrai par défaut). Fin avant début ou plus d'un an : `400`. Réponse : `seances_annulees`. | `{"du": "2026-12-19", "au": "2027-01-03", "motif": "Vacances de Noël", "groupe_id": null, "prevenir": true}` |
| `DELETE` | `/fermetures/{id}` | bureau | Ses séances reprennent, sauf celles couvertes par une autre fermeture. Personne n'est prévenu. | — |

`Creneau` : `{id, jour_semaine, heure_debut, heure_fin, lieu, entraineur_id, entraineur ("Prénom N."), saison}`.

### Séances et pointage

| Méthode | Route | Rôle | Description | Corps |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/seances?du=&au=` | membre | Séances de `du` (aujourd'hui) à `au` (`du` + 27 jours), 120 jours au plus (`400`). Membre : séances des groupes de ses joueurs (soi, enfants rattachés) et séances sans groupe ; encadrement : toutes. `{"seances": [Seance], "inscrit": bool}` (`inscrit` : un joueur du compte est dans un groupe). | — |
| `GET` | `/seances/{id}` | membre | Membre (séance qui le concerne, `404` sinon) : `Seance` sans compteurs + `presents` (prénoms des présents, initiale du nom si deux prénoms identiques). Encadrement : + `notes`, `effectif` (joueurs du groupe à cette date, pointés ou qui ont dit venir : `{joueur_id, prenom, nom, categorie, attendu, statut, motif, motif_texte, par_encadrement, vient}`), `visiteurs` (`[{id, prenom, age, mot, statut}]`, §9) et `precedent` (`{date, exercices}` : dernier programme du même groupe avant cette séance, ou `null`). | — |
| `PUT` | `/seances/{id}/venue` | membre | « Je viens » (lot 17), pour lui et ses enfants rattachés (`403` sinon), avant le début (`403` ensuite : « Je suis là »). Remplace une absence prévenue ; `409` si la séance est annulée ou le pointage corrigé par l'encadrement. Ce n'est pas un pointage : effacé une fois la séance passée. | `{"joueur_id": 1, "vient": true}` |
| `PUT` | `/seances/{id}/programme` | entraîneur | Ce qu'on y fera, dans l'ordre (lot 17) : 15 lignes au plus, `cle` d'un exercice de l'application (`constants/exercices.ts`) ou `null` pour une activité écrite, `nom` (80 caractères), `minutes` (1 à 120). Liste vide : effacé. Vu du groupe, sans notification. | `{"exercices": [{"cle": "le-huit", "nom": "Le huit", "minutes": 8}]}` |
| `POST` | `/seances/{id}/presences` | membre (voir règle) | Pointe un joueur ; un nouvel envoi remplace le précédent. `statut` : `present` (défaut), `absent_prevenu`, `absent`, `blesse` ; `motif` : `blessure`, `malade`, `ecole_travail`, `indisponible`, `autre` (`motif_texte`, 200 caractères, gardé seulement avec `autre`). `absent_prevenu` avec `blessure` devient `blesse`. | `{"joueur_id": 1, "statut": "absent_prevenu", "motif": "malade"}` |
| `DELETE` | `/seances/{id}/presences/{joueur_id}` | membre (voir règle) | Retour à « sans réponse ». | — |
| `POST` | `/seances` | entraîneur | Séance ponctuelle (stage…) d'un groupe, ou de tout le club sans `groupe_id`. | `{"date": "2026-11-21", "heure_debut": "10:00", "heure_fin": "16:00", "titre": "Stage", "lieu": "Salle", "groupe_id": null}` |
| `PATCH` | `/seances/{id}` | entraîneur | Notes de séance (4 000 caractères), horaire ou lieu de cette séance seulement (elle ne suit plus son créneau). Personne n'est prévenu. | `{"notes": "Service court"}` |
| `POST` | `/seances/{id}/annulation` | entraîneur | Annule (`409` si déjà annulée) ; si elle n'a pas commencé et `prevenir` (vrai par défaut), notification au groupe (catégorie `entrainements`, comptes rattachés aux joueurs du groupe ; tout le club pour une séance sans groupe). Le motif s'affiche dans l'app, jamais dans la notification. | `{"motif": "Salle prise", "prevenir": true}` (corps facultatif) |
| `POST` | `/seances/{id}/retablissement` | entraîneur | Rétablit une séance annulée (`409` sinon) ; même règle de notification. | `{"prevenir": true}` (facultatif) |
| `DELETE` | `/seances/{id}` | entraîneur | Séance ponctuelle seulement, avec ses pointages (`409` pour la séance d'un créneau : on l'annule). | — |
| `POST` | `/presences` | — | Ancien pointage par date (app d'avant le lot 4) : `410` « Mets l'application à jour… ». | — |

`Seance` : `{id, date, heure_debut, heure_fin, lieu, titre, groupe_id, groupe, creneau_id, statut ("prevue" ou "annulee"), motif_annulation, ouvre, ferme, mes, nb_presents, viennent, programme}` (`viennent` : prénoms de ceux qui ont dit venir et n'ont pas encore pointé ; `programme` : noms des exercices, lignes complètes dans le détail) ; encadrement : `nb_prevenus` (absents prévenus et blessés), `nb_attendus`. `ouvre` et `ferme` : fenêtre du pointage (ISO avec décalage, ex. `"2026-11-17T17:30:00+01:00"`). `mes` : les joueurs du compte concernés `[{joueur_id, prenom, nom, statut ou null, motif, motif_texte, par_encadrement, vient}]`.

**Règle de pointage** (membre, pour lui et ses enfants rattachés avec le statut `valide`, sinon `403`) :

* seulement aux séances de leurs groupes (à partir de leur entrée dans le groupe) ou sans groupe : `403` « Cette séance n'est pas celle de son groupe. » ;
* `present` de **30 min avant à 2 h après le début** : `403` « Le pointage ouvre 30 min avant la séance et ferme 2 h après son début. » ;
* `absent_prevenu` (motif obligatoire, `400` ; `autre` précisé, `400`) ou `blesse` **avant le début** : `403` « Une absence se signale avant le début de la séance. » ; `absent` : encadrement seulement (`403`) ;
* jamais par-dessus un pointage de l'encadrement (`par_encadrement`) : `409` « Ce pointage a déjà été corrigé par l'encadrement. » ; effacer son pointage : jusqu'à la fermeture du pointage ;
* séance annulée : `409` « Séance annulée. » ; licencié inconnu ou inactif : `404`.

À partir d'`entraineur` : tout statut, tout licencié actif du club, à toute date (séance non annulée), motif facultatif.

### Statistiques

**Règles de comptage** : une séance compte pour un joueur si elle est **commencée**, **non annulée**, **de l'un de ses groupes** et postérieure à son entrée dans le groupe (une séance sans groupe ne compte que pour les joueurs pointés) ; une séance où **personne n'a été pointé présent ou absent** n'est pas comptée (l'appel n'a pas été fait). Taux = présences / (séances comptées − séances « blessé ») ; absent prévenu et sans réponse font baisser le taux. L'export CSV fait exception : la blessure y compte comme une absence prévenue (voir `/stats/presences.csv`).

| Méthode | Route | Rôle | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/stats/presences?periode=saison` (ou `30j`)`&groupe_id=` | entraîneur | `{du, au, seances, pourcentage, joueurs: [{joueur_id, nom, prenom, categorie, groupes, seances, present, absent_prevenu, absent, blesse, sans_reponse, pourcentage, pourcentage_30j}], groupes: [{groupe_id, nom, seances, pourcentage}], mois: [{mois: "2026-11", seances, pourcentage}], motifs: {malade: 2, …}}`, joueurs du meilleur taux au moins bon. Période inconnue : `422` ; groupe inconnu : `404`. |
| `GET` | `/stats/presences.csv?periode=&groupe_id=` | bureau | Export : une ligne par joueur (nom, prénom, catégorie, groupes, séances, présent, absent prévenu, absent, sans réponse, taux, taux 30 jours), séparateur `;`, UTF-8 avec BOM, **sans aucun motif**. Une blessure (donnée de santé) n'y apparaît jamais : comptée dans « absent prévenu », et les deux taux de l'export la comptent aussi comme une absence prévenue (taux = présences / séances), sinon elle se déduirait du taux ; joueurs triés selon ce taux. Une cellule qui commence par `=`, `+`, `-`, `@` est préfixée d'une apostrophe (pas de formule). |
| `GET` | `/stats/assiduite` | membre | Ancienne route (plus appelée par l'app) : taux de la saison en cours `[{joueur_id, nom, total, present, pourcentage}]`, mêmes règles de visibilité que les fiches (§1). |

L'`assiduite` du classement et des fiches (§5) suit ces règles sur la **saison en cours** : `total` = séances comptées hors blessures.

---

## 8. Championnat par équipes

Depuis le lot 5. Une **équipe** appartient à une phase (`saison` « 2026-2027 », `phase` 1 ou 2, dates de `fftt.py`) et à un
championnat (`masculin`, ouvert aux féminines, ou `feminin`). Son **numéro** suit la hiérarchie du club (1 = la plus haute
division) : le brûlage en dépend. Le **capitaine** est un compte désigné par le bureau : il compose, publie, saisit le
résultat et le rang de **son** équipe, et change la date, l'heure, le lieu ou le report de ses rencontres (sinon `403`
« Action réservée : capitaine de l'équipe ou bureau. »). Le bureau et l'admin font tout. Une **rencontre** porte un numéro de
journée (celui du tableau de correspondance de l'échelon) ; une journée sans adversaire est une rencontre `issue = "exempt"`
(adversaire « Exempt »). Toutes les dates suivent l'heure de Paris.

**Données de la FFTT (lot 11, `equipes_fftt.py`)** : équipes, divisions, poules et calendrier suivent la FFTT
(`POST /championnat/fftt` et la tâche quotidienne) ; le **résultat officiel** de la FFTT, dès qu'il est publié, remplace celui
du capitaine à l'affichage et dans les contrôles (`officiel: true`), sans être recopié en base ; les **joueurs de la feuille
officielle** remplacent la composition pour le brûlage, la 2e journée et les autres règles (noms rapprochés de la liste des
licenciés : licence FFTT puis nom ; un homonyme ou un inconnu est ignoré). Ces lectures se font **dans le cache seul**
(rempli par la tâche du soir) : un écran de membre n'appelle jamais la FFTT, sauf la salle de l'adversaire (ci-dessous).
Seule la saison en cours est concernée ; sans cache, l'app garde les données saisies par le club.

### Lecture et disponibilités

| Méthode | Route | Rôle | Description | Corps |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/championnat?saison=&phase=` | membre | Sans précision, la **phase à jouer** (ci-dessous). `{saison, phase, courante: {saison, phase, en_cours: bool}, equipes: [EquipeVue], convocations: [Convocation], dispos_a_donner, capitaine, journees: [{journee, date}]}` ; `EquipeVue.fftt` : place dans la poule d'après la FFTT, goal-average et nombre d'équipes au même total de points (`RangFFTT` ou `null`) ; `EquipeVue.prochaine.adverse` : place de l'adversaire dans la même poule. `convocations` : rencontres à venir dont la composition publiée compte un joueur du compte ; `dispos_a_donner` : couples (joueur du compte qui joue le championnat, journée à venir) sans réponse ; `journees` : première date de chaque journée, exempts exclus. Saison mal formée : `400` ou `422`. | — |
| `GET` | `/equipes/{id}` | membre | `Equipe` + `{bilan, gere, joueurs: [{joueur_id, prenom, nom, points, categorie, titulaire, rencontres}], effectif_saisi: bool, rencontres: [Rencontre]}` ; `rencontres` d'un joueur : feuilles où il figure dans cette équipe. Statuts `etranger`, `mute`, `mutation_exceptionnelle`, `club_quitte` : bureau et capitaines de la phase seulement, avec `sexe`, `brule_en` et `peut` (numéros des équipes où il peut encore jouer ; `null` tant qu'une feuille de la phase manque au cache). `effectif_saisi: false` : le bureau n'a pas choisi d'effectif, `joueurs` donne ceux qui y jouent d'habitude. `fftt` : `RangFFTT + {classement: LignePoule[], egalites: Egalite[]}` (classement de la poule et règle qui départage les ex æquo, §15), `{cle}` seul si le classement n'est pas en cache, `null` sans équipe FFTT correspondante. | — |
| `GET` | `/rencontres/{id}` | membre | `RencontreDetail`. La composition n'est visible qu'une fois publiée (brouillon : capitaine et bureau) ; le statut de chaque convocation : capitaine, bureau, et chacun pour ses joueurs. `fftt` : `{equipe (cle de l'équipe FFTT), rencontre (identifiant FFTT de la rencontre jouée, sinon null), feuille: bool (feuille en cache)}` ou `null` ; `salle` : rencontre à venir à l'extérieur sans lieu ni adresse, salle de l'adversaire déclarée à la FFTT `{nom, adresse, lat, lon, km}` (lue à la demande, jamais le correspondant du club ; `km` : à vol d'oiseau depuis la salle du club), sinon `null` ; `places` : place des deux équipes dans la poule `{nous: RangFFTT|null, eux: {rang, pts, ga}|null}`. | — |
| `GET` | `/championnat/brulage?saison=&phase=` | capitaine, bureau | Tableau du brûlage, d'après les feuilles officielles puis les compositions : `{saison, phase, seuil, joueurs: [{joueur_id, prenom, nom, sexe, points, championnat, equipe, brule_en: int|null, reste, equipes: [Ouverture], matchs: [{journee, numero, prevu: bool, type}]}], equipes: [{id, championnat, numero, nom, division, points_min, points_max}], journees: [{journee, date, passee}], feuilles: {jouees, lues}, reconduites: [{rencontre_id, journee, numero, issue, gere}]}`. Tous les licenciés de compétition y sont. `reste` : rencontres avant d'être brûlé ; `prevu` : composition publiée d'une rencontre à venir, pas encore comptée ; `type` : `feuille` (il a joué), `forfait` ou `exempt` (inscrit sur la feuille sans jouer), `reconduite` (équipe exempte sans feuille : joueurs de la journée précédente). `reconduites` : rencontres dont la feuille reste à saisir (`PUT …/composition`). Les feuilles qui manquent au cache sont lues à la FFTT, 8 s au plus par appel : tant que `lues < jouees`, l'app redemande. | — |
| `GET` | `/dispos?saison=&phase=` | membre | `{saison, phase, encadre: bool, journees: [{journee, date, passee, creneaux: [Creneau]}], joueurs: [{joueur_id, prenom, nom, sexe, equipe, brule_en, peut, dispos: [Dispo]}]}` pour soi et ses enfants rattachés. `encadre` : capitaine ou bureau. | — |
| `PUT` | `/dispos` | membre (voir règle) | Disponibilité d'une journée : `dispo`, `reserve` (vient s'il manque quelqu'un), `incertain`, `indispo` ; `null` : retour à « pas de réponse ». `sauf` : codes des créneaux où il n'est pas libre ; `voiture` ; `commentaire` (200 caractères) : un champ absent garde sa valeur, `indispo` efface `sauf` et `voiture`. Membre : soi et ses enfants, jusqu'au jour de la journée (`409` « Journée passée. ») ; capitaine d'une équipe de la phase (ou de la phase en cours, pour préparer la suivante) ou bureau : tout joueur actif, à tout moment (réponse reçue de vive voix). `maj_par` garde l'auteur. | `{"saison": "2026-2027", "phase": 1, "joueur_id": 7, "journee": 3, "statut": "dispo", "sauf": ["sam-so"], "voiture": true, "commentaire": "J'arrive à 14 h 30"}` |
| `PUT` | `/dispos/phase` | comme `PUT /dispos` | La même réponse pour toutes les journées à venir ; `toutes: false` (défaut) : seulement celles sans réponse. Mot, créneaux et voiture déjà donnés sont gardés. Réponse : `{joueur_id, dispos}`. | `{"saison": "2026-2027", "phase": 2, "joueur_id": 7, "statut": "dispo", "toutes": false}` |
| `GET` | `/championnat/dispos?saison=&phase=` | capitaine, bureau | « Qui est disponible ? » : `{saison, phase, joueurs: [{joueur_id, prenom, nom, points, equipe (habituelle), feminin, attendu, compte, peut, dispos: {journée: Dispo}}], journees: [{journee, date, passee, creneaux, places, relance}]}`. `attendu` : joueur d'un effectif, ou qui a joué dans la phase ou la précédente ; `compte` : lui ou un parent a l'app ; `places` : joueurs qu'il faut à la journée ; `relance` : déjà envoyée aujourd'hui. | — |
| `POST` | `/championnat/dispos/relance` | capitaine, bureau | Notification à ceux qui n'ont pas répondu pour une journée à venir, une fois par jour et par journée (`409` ensuite, ou si tout le monde a répondu). `{relances, sans_compte}` : joueurs prévenus, joueurs à appeler. | `{"saison": "2026-2027", "phase": 2, "journee": 1}` |

**Phase à jouer** (`championnat.phase_a_jouer`) : la phase en cours (juillet à décembre, janvier à juin) ou, quand elle n'a
plus de rencontre à venir, la suivante dès que son calendrier est connu. C'est celle que renvoient, sans `saison` ni `phase`,
`/championnat`, `/dispos`, `/championnat/dispos` et `/championnat/brulage`.

### Équipes proposées (lot 15)

| Méthode | Route | Rôle | Description | Corps |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/championnat/prevision?saison=&phase=&mode=&garder=` | capitaine, bureau | Une composition pour chaque rencontre à venir de la phase, toutes équipes ensemble (`prevision.py`) ; **rien n'est enregistré**. `mode` : `equilibre` (défaut : équipe habituelle et temps de jeu partagé) ou `niveau` (les plus forts d'abord) ; `garder` (vrai par défaut) : les brouillons restent tels quels, une composition publiée l'est toujours. Réponse : `Prevision`. Sans rencontre à venir : `types`, équipes de départ de la phase `types_pour`. | — |
| `POST` | `/championnat/prevision/brouillons` | capitaine (ses équipes), bureau | Enregistre des compositions en brouillon, toutes ou aucune ; personne n'est prévenu. Composition déjà publiée ou rencontre passée : `409`. Réponse : `{"enregistrees": n}`. | `{"compositions": [{"rencontre_id": 12, "joueurs": [3, 8, 12, 5]}]}` |

Une journée est un problème d'affectation (algorithme hongrois) : à chaque joueur au plus une place, au coût total le plus bas.
Coûtent : un écart avec l'équipe habituelle, un niveau plus faible (davantage dans la première équipe), une réponse incertaine ou
en réserve, l'absence de réponse (davantage pour un joueur occasionnel que pour un habitué), une rencontre qui brûlerait le joueur hors de son équipe, et avoir plus joué que ses
coéquipiers. Une place vide coûte plus que tout le reste, d'abord dans la première équipe. Les journées se suivent, chacune compte
pour le brûlage des suivantes. Jamais proposés : indisponible, pas libre à ce moment-là, brûlé, hors des points de la division,
déjà pris la même journée ou le même jour, au-delà des limites de la 2e journée, des étrangers et des mutés.

### Doubles (lot 16)

| Méthode | Route | Rôle | Description | Corps |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/championnat/doubles` | capitaine, bureau | Pour chaque équipe, les joueurs de sa prochaine rencontre et ses doubles conseillés ; **rien n'est enregistré**. `{saison, phase, feuilles: {jouees, lues}, equipes: [EquipeDoubles], joueurs: [JoueurDouble]}`. `origine` des joueurs : `publiee`, `brouillon`, `proposee` (équipes proposées) ou `depart` (pas de calendrier : équipes de départ de la phase suivante, celle que donne la réponse). `joueurs` : licenciés de compétition à choisir à leur place, avec leurs doubles de la saison. | — |
| `GET` | `/championnat/doubles/conseil?equipe=&joueurs=&joueurs=` | capitaine, bureau | Les mêmes conseils pour 2 à 6 joueurs au choix : `ConseilDoubles + {joueurs: [JoueurDouble]}`. Joueur en double : `400` ; inactif : `404`. | — |
| `PUT` | `/joueurs/{id}/jeu` | le joueur, un parent rattaché, un capitaine de la phase en cours ou de la suivante, le bureau | Main et style de jeu d'un licencié. Seuls les champs envoyés changent ; `null` efface. Réponse : `{joueur_id, main, style}`. Autre membre : `403` ; joueur inactif : `404`. | `{"main"?: "droitier"\|"gaucher"\|null, "style"?: "attaque"\|"bloc"\|"defense"\|"tout"\|null}` |

Une équipe de quatre joue deux doubles et un joueur n'en dispute qu'un (règlements sportifs, I.203.3) : quatre joueurs ne
donnent que **trois façons** de former les paires, classées par le nombre de doubles qu'elles devraient gagner (`doubles.py`) :

* la force d'une paire est la moyenne des points de ses deux joueurs. Réglé sur les 59 doubles et 464 simples du club en
  phase 1 de 2026-2027 : ce calcul désigne le vainqueur de trois doubles sur quatre ;
* s'y ajoute l'**accord** des mains et des styles, une fois donnés : un gaucher et un droitier, +20 points ; attaque et bloc, ou deux
  défenses, +10 ; attaque et défense, −10. Des repères d'entraîneurs, pas une mesure. Ce poids ne sort pas de l'API et l'application n'en
  dit rien (décision de Gabriel, 24/12/2026) : `accords` nomme seulement ce qui va bien ensemble ;
* l'**entente** corrige le tout : manches gagnées ensemble au-delà, ou en deçà, de ce qu'annonçaient les points (l'effet reste
  mesuré tant que la paire a peu joué) ;
* les adversaires sont les paires déjà rencontrées cette saison dans la division ; sans elles, une équipe du même niveau.

`raison` dit ce qui distingue le premier choix du suivant : `equilibre` ou `forte` (niveaux), `jeu` (mains et styles), `entente`
(résultats ensemble), `habitude` (chances égales : les paires qui ont le plus joué ensemble), `serre` (chances égales : au
capitaine de choisir). Main et style ne sortent que dans ces routes et dans `Moi`. `/championnat/prevision` donne aussi la meilleure façon (`doubles`) de chaque rencontre et de chaque équipe
de départ. Le bilan public est au §15.

### Composition, convocations, contrôles

| Méthode | Route | Rôle | Description | Corps |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/rencontres/{id}/candidats` | capitaine, bureau | Tableau du capitaine : tous les licenciés actifs (sans les non-licenciés), joueurs habituels de l'équipe d'abord (puis par dispo et par points), avec `habituelle` (numéro de son équipe), `dispo`, `libre` (faux : pris à ce moment-là), `voiture`, `commentaire`, `brule_en`, `equipes: [Ouverture]`, `matchs` (participations antérieures), `deja` (équipe où il est déjà aligné pour la journée) et ses statuts ; plus `compo` et ses `alertes`. | — |
| `GET` | `/rencontres/{id}/suggestion` | capitaine, bureau | Composition proposée, **rien n'est enregistré** : `{joueurs: [id], alertes: [Alerte]}`. Même calcul que les équipes proposées, pour la seule journée de la rencontre : les compositions déjà enregistrées des autres équipes sont gardées. Résultat trié par points. | — |
| `POST` | `/rencontres/{id}/controle` | capitaine, bureau | Avertissements d'une composition envisagée, sans rien enregistrer : `{alertes: [Alerte]}`. | `{"joueurs": [3, 8, 12, 5]}` |
| `PUT` | `/rencontres/{id}/composition` | capitaine, bureau | Composition dans l'ordre (`nb_joueurs` au plus, `400` ; doublon `400` ; licencié inactif `404` ; rencontre jouée `409`). `publier` ou composition déjà publiée : les joueurs ajoutés reçoivent leur convocation, les joueurs retirés (sauf ceux qui avaient décliné) sont prévenus ; une réponse déjà donnée est gardée. Rencontre passée : personne n'est prévenu. Réponse : `RencontreDetail` + `alertes`. | `{"joueurs": [3, 8, 12, 5], "publier": true}` |
| `GET` | `/rencontres/{id}/feuille` | capitaine, bureau | Feuille de la rencontre à remplir (lot 14, `feuille.py`) : `{"nom": "feuille-j3-ouroux1.xlsx", "contenu": base64}`. Équipes, joueurs de la composition enregistrée (refus écartés), ordre des parties de la formule de l'équipe (règlements sportifs, I.203 : 2, 3, 4 ou 6 joueurs ; 14 ou 18 parties à 4 d'après les rencontres déjà jouées dans la poule), score calculé dans le classeur. Numéros de licence écrits pour le bureau seulement ; ni points ni classement de la FFTT. | — |
| `POST` | `/rencontres/{id}/reponse` | membre (soi, ses enfants convoqués), capitaine, bureau | `confirme` ou `decline` ; un refus prévient le capitaine et le bureau (« Refus : Ouroux 1 »). Pas de convocation publiée ou rencontre jouée : `409` ; joueur non convoqué : `404`. | `{"joueur_id": 8, "statut": "decline"}` |

**Contrôles réglementaires** (`championnat.py`, règles validées par Gabriel, JA1, le 12/11/2026, d'après les règlements FFTT
2025) : toujours des avertissements, jamais un blocage. `Alerte = {code, niveau: "alerte"|"info", joueur_id|null, message}`.
La qualification s'apprécie à la date initiale (RS II.110) : comptent les journées de numéro inférieur, jouées ou à venir
avec une composition publiée (convocations déclinées et rencontres reportées exclues).

| Code | Règle | Valeur par défaut (table `regles`) |
| :--- | :--- | :--- |
| `brulage` | R1 (RS II.112.1) : sur la feuille de 2 rencontres de la phase, un joueur ne joue plus dans une équipe de numéro supérieur à la 2e plus petite où il a joué (J1 en 1, J2 en 3 : brûlé en 3). Information « après cette rencontre, X sera brûlé en équipe 2 » quand cela l'écarte de son équipe. Remis à zéro à chaque phase. | `brulage` = 2 |
| `journee`, `meme_jour` | R2 : une seule rencontre par journée, quelle que soit la date ; le même jour aussi. « (brouillon) » quand l'autre composition n'est pas publiée. | `une_par_journee` = 1 |
| `j2` | R3 : en J2, au plus 1 joueur (équipe de 4 ou moins) ou 2 ayant joué la J1 dans une équipe de numéro inférieur. | `j2_max_4` = 1, `j2_max_6` = 2 |
| `meme_poule` | R4 : deux équipes du club dans la même division et la même poule : un joueur qui a joué pour l'une ne joue pas pour l'autre. | `meme_poule` = 1 |
| `forfait` | R5 (RS II.112.2) : forfait de l'équipe en J1, alors en J2 personne qui a joué la J1 ailleurs ; forfait à une autre journée, alors ses joueurs de la journée précédente ne jouent pas dans une équipe de numéro supérieur. Exempt ou victoire par forfait : la feuille compte (officielle, ou saisie par le capitaine) ; sans feuille au bout de 8 jours, les joueurs de la journée précédente de l'équipe, sauf ceux qui sont sur la feuille d'une autre équipe : au titre d'une journée, un joueur ne compte que pour une équipe (II.112.1). | `forfaits` = 1 |
| `etrangers` | R6 (RG II.609) : 1 étranger au plus (équipe de 4 ou moins), 2 au-delà. | `etrangers_max_4` = 1, `etrangers_max_6` = 2 |
| `mutes`, `mutation` | R7 (RG II.610) : mutés sans limite ; RG II.608.1 : mutation exceptionnelle, alerte si le club quitté figure parmi les adversaires de l'équipe dans la phase. | `mutes_max` = vide, `mutation_exceptionnelle` = 1 |
| `licence` | R8 : licence Loisir (« à requalifier en Compétition »), non-licencié ou fiche inactive. | `licence` = 1 |
| `incomplete` | R9 : moins de joueurs que la formule de l'équipe. | `incomplete` = 1 |
| `points` | R10 (RS II.112.4) : points hors des bornes d'une division (ex. CD71 : 550 au plus en D4, saisi par le bureau). | `points_min`, `points_max` par division |
| `dispo` | R11 : convoqué indisponible ou pas libre à ce moment-là (alerte), en réserve, incertain ou sans réponse (information). | `dispo` = 1 |
| `feminines` | R12 (RS II.112.3) : brûlage séparé ; une joueuse alignée la même journée dans les deux championnats, sauf dérogation et dates différentes. | `feminines_derogation` = 0 |

### Résultats et classement

| Méthode | Route | Rôle | Description | Corps |
| :--- | :--- | :--- | :--- | :--- |
| `PUT` | `/rencontres/{id}/resultat` | capitaine, bureau | Score (obligatoire sans `issue`, `400`), ou `issue` : `forfait_pour`, `forfait_contre`, `penalite` (score facultatif) ; compte rendu (2 000 caractères) ; `joueurs` : la feuille si elle diffère de la composition (remplace la composition, statut `confirme`, personne n'est prévenu). Avant la date : `400` (sauf forfait) ; exempt : `409`. Quand toutes les rencontres de la journée (hors reportées et exempts) ont leur résultat : annonce « Résultats du week-end, J3 » dans le vestiaire (`type = "resultats"`, une seule par journée grâce à `posts.cle`, mise à jour si un résultat change ; aucune notification). | `{"issue": null, "score_pour": 8, "score_contre": 6, "compte_rendu": "…"}` |
| `DELETE` | `/rencontres/{id}/resultat` | capitaine, bureau | Retour à « prévue » (erreur de saisie) ; `409` sans résultat. | — |
| `PUT` | `/equipes/{id}/rang` | capitaine, bureau | Rang dans la poule, saisi à la main (`null` : non renseigné) ; le rang de la FFTT (`fftt.rang`) passe devant à l'affichage. | `{"rang": 2}` |

**Résultat officiel** : dès que la FFTT publie le score d'une rencontre du club (cache du soir), il remplace à l'affichage,
dans le bilan et dans les contrôles celui saisi par le capitaine (`statut = "jouee"`, `officiel: true`) ; le score saisi
reste en base et seul lui sert à l'annonce « Résultats du week-end ». La saisie reste possible (compte rendu, résultat avant
la publication de la FFTT).

`bilan` = `{joues, points, victoires, nuls, defaites}` : points-rencontre RS I.201 (victoire 3, nul 2, défaite 1, pénalité ou
forfait 0 ; victoire par forfait 3).

### Gestion (bureau et admin)

| Méthode | Route | Description | Corps |
| :--- | :--- | :--- | :--- |
| `POST` | `/equipes` | Crée une équipe (phase en cours par défaut ; `nom` par défaut : nom du club et numéro ; `nb_joueurs` de 2 à 6, 4 par défaut). Numéro déjà pris dans la phase et le championnat : `409` ; capitaine qui n'est pas un compte actif du club : `400`. | `{"numero": 1, "division": "R3", "poule": "A", "capitaine_id": 12}` |
| `PATCH` | `/equipes/{id}` | Numéro, nom, division, poule, formule, capitaine (`null` : retiré). | champs de `POST` |
| `DELETE` | `/equipes/{id}` | Avec ses rencontres prévues ; `409` si une rencontre est jouée (elle compte pour le brûlage). | — |
| `PUT` | `/equipes/{id}/joueurs` | Effectif (licenciés actifs) ; un joueur ajouté quitte son ancienne équipe de la phase, dans le même championnat. | `{"joueurs": [{"joueur_id": 3, "titulaire": true}]}` |
| `POST` | `/championnat/copie` | Recopie dans une phase vide (`409` sinon) les équipes de la phase précédente : numéros, noms, divisions, poules, capitaines, effectifs actifs. | `{"saison": "2026-2027", "phase": 2}` |
| `GET` | `/championnat/comptes` | Comptes actifs `[{id, prenom, nom}]`, pour désigner les capitaines. | — |
| `POST` | `/rencontres` | Ajoute une rencontre ; même journée pour la même équipe : `409`. `exempt` (ou adversaire « Exempt ») : `issue = "exempt"`. | `{"equipe_id": 1, "journee": 3, "date": "2026-11-21", "heure": "17:00", "domicile": true, "adversaire": "TT Mâcon 2", "lieu": "Salle", "adresse": "…"}` |
| `PATCH` | `/rencontres/{id}` | Bureau : tout, dont `juge_arbitre_id` (un JA de la liste des officiels, `400` sinon) ; capitaine : `date`, `heure`, `lieu`, `adresse`, `statut` (`prevue` ou `reportee`), autre champ `403`. Rencontre jouée : seuls le JA, le lieu et l'adresse changent (`409`). Composition publiée et `prevenir` (vrai par défaut) : les convoqués sont prévenus d'un changement de date, d'heure, de lieu ou d'un report. | `{"heure": "16:00", "prevenir": true}` |
| `DELETE` | `/rencontres/{id}` | Avec sa composition et son covoiturage ; `409` si jouée. | — |
| `POST` | `/championnat/import?saison=&phase=&simulation=true` | Calendrier en CSV (`;` ou `,`, UTF-8 ou Windows-1252) ou `.xlsx`, mêmes limites que l'import des licenciés (1 Mo, `411`/`413`, classeur protégé contre les « bombes zip »). Colonnes reconnues : `Équipe` (le dernier nombre de la cellule), `Journée` (« J3 » ou 3), `Date` (JJ/MM/AAAA, JJ/MM/AA, AAAA-MM-JJ), `Dom/Ext` (D, E, Domicile, Extérieur…), `Adversaire` (obligatoires), `Heure` (17:00, 17h, 17h30), `Salle`, `Adresse`, `Championnat` (pour départager deux équipes de même numéro). Réponse : `{simulation, saison, phase, nouvelles, modifiees, inchangees, erreurs: [{ligne, motif}]}` ; une rencontre est retrouvée par équipe et journée ; une rencontre jouée n'est jamais modifiée ; les erreurs ne reprennent aucune valeur du fichier. `simulation=false` applique. | fichier `fichier` (multipart) |
| `POST` | `/championnat/fftt?simulation=true` | Équipes et calendrier de la saison en cours d'après la FFTT (championnats masculin et féminin seulement) : équipe absente créée (nom « club numéro », « F » pour le féminin ; capitaine et effectif actif de la phase précédente ; joueurs par équipe d'après le nombre de parties des rencontres de la poule : 10 au plus, 3 joueurs ; 14 ou 18, 4 ; 20, 6 ; une équipe de 4 créée à tort avec 6 joueurs avant le lot 14 est corrigée), division et poule mises à jour, rencontre absente créée, rencontre **non jouée** alignée sur la FFTT (date, heure, adversaire, domicile ; un report redevient « prévue » avec sa nouvelle date). Lieu, adresse, compositions et résultats saisis ne changent jamais. Équipe dont le calendrier sort de sa phase (autre saison) : écartée. Réponse : `{simulation, saison, equipes: [{equipe, phase, championnat, division, poule, nouvelle, modifiee}], nouvelles, modifiees: [{equipe, journee, date, heure, domicile, adversaire}], inchangees, autres: ["libellé (épreuve)"], ecartees: [libellé]}`. `simulation=false` applique ; convoqués d'une composition publiée prévenus d'un changement de date ou d'heure (« Rencontre modifiée : Ouroux 1 », « … (calendrier FFTT). »). FFTT indisponible : `503`, rien n'est écrit. | — |
| `GET` | `/championnat/joueurs` | Licenciés actifs (hors non-licenciés) et leurs statuts de la saison : `{joueur_id, prenom, nom, points, etranger, mute, mutation_exceptionnelle, club_quitte, fftt}` ; `fftt: true` quand étranger et muté viennent de la FFTT (usages internes, `FFTT_INTERNE=1`, §15). | — |
| `PATCH` | `/championnat/joueurs/{id}` | `etranger` (compte comme étranger au sens de RG II.609 : **aucune nationalité n'est enregistrée**), `mute` (pour la saison en cours), `mutation_exceptionnelle`, `club_quitte`. Avec les usages internes : `etranger` et `mute` en `409` « Statut tenu par la FFTT (usages internes) : il se corrige dans SPID. ». | `{"mute": true, "club_quitte": "Louhans"}` |
| `PUT` | `/championnat/regles` | Valeur d'une règle (`404` inconnue ; interrupteur : 0 ou 1, `400`) ; `points_min` et `points_max` : une ligne par division (`400` sans division ; même division à la casse près : remplacée). | `{"code": "points_max", "division": "D4", "valeur": 550}` |
| `DELETE` | `/championnat/regles?code=&division=` | Retire la ligne d'une division ; règle générale : retour à la valeur FFTT. | — |
| `POST` | `/officiels` | Ajoute un arbitre ou un juge-arbitre (grade de 2 à 5 lettres ou chiffres, mis en majuscules : `JA1`, `AR`…) ; même grade deux fois : `409`. | `{"joueur_id": 3, "grade": "JA1"}` |
| `DELETE` | `/officiels/{id}` | Sans autre grade de JA, le joueur n'est plus désigné sur les rencontres non jouées. | — |

Lecture pour tous : `GET /championnat/regles` (`[{code, libelle, article, nombre, defaut, valeur}]`, ou `divisions:
[{division, valeur}]` pour les règles par division).

Lecture pour le bureau seulement : `GET /officiels` (`[{id, joueur_id, grade, prenom, nom, fftt}]` ; avec les usages internes,
les grades d'arbitrage lus à la FFTT d'abord, `id: null` et `fftt: true`, non retirables ; un JA de la FFTT peut être désigné
sur une rencontre).

### Covoiturage

Visible et utilisable par les convoqués (composition publiée, convocation non déclinée), leurs parents, les conducteurs,
le capitaine et le bureau (`403` sinon), pour une rencontre à venir et non jouée (`409`). Aucun numéro de téléphone.

| Méthode | Route | Description | Corps |
| :--- | :--- | :--- | :--- |
| `POST` | `/rencontres/{id}/covoiturages` | Propose sa voiture (une par conducteur et par rencontre, `409`). | `{"places": 3, "depart_lieu": "Parking de la salle", "depart_heure": "13:30", "commentaire": "…"}` |
| `PATCH` | `/covoiturages/{id}` | Conducteur : places (jamais moins que les passagers inscrits, `400`), lieu, heure, mot. | champs de `POST` |
| `DELETE` | `/covoiturages/{id}` | Conducteur, capitaine ou bureau : la voiture et ses passagers. | — |
| `POST` | `/covoiturages/{id}/passagers` | Soi ou son enfant (le conducteur, le capitaine, le bureau : tout joueur) ; une voiture par joueur et par rencontre (`409`), dans la limite des places (`409`). | `{"joueur_id": 8}` |
| `DELETE` | `/covoiturages/{id}/passagers/{joueur_id}` | Soi ou son enfant, le conducteur, le capitaine, le bureau. | — |

### Types renvoyés

```text
Equipe          = { id, saison, phase, championnat, numero, nom, division, poule, nb_joueurs, rang,
                    capitaine: {id, nom ("Prénom N.")}|null }
EquipeVue       = Equipe + { bilan, mienne: bool, capitaine_moi: bool, derniere: Rencontre|null, fftt: RangFFTT|null,
                    prochaine: (Rencontre + { adverse: {rang, pts, ga}|null })|null }
RangFFTT        = { cle: "idequipe-poule", rang, pts, ga: int|null, egalite: int, regle: "parties"|"directe"|null, equipes: int }
                  // ga : goal-average (parties gagnées moins perdues) ; egalite : autres équipes au même total de points ;
                  // regle : ce qui les départage (voir Egalite)
Rencontre       = { id, equipe_id, journee, date, heure, domicile: bool, adversaire, lieu, statut: "prevue"|"reportee"|"jouee",
                    issue: null|"exempt"|"forfait_pour"|"forfait_contre"|"penalite", score_pour, score_contre,
                    resultat: null|"victoire"|"nul"|"defaite"|"forfait_pour"|"forfait_contre"|"penalite", publiee: bool,
                    officiel: bool (score de la FFTT) }
Dispo           = { statut: "dispo"|"reserve"|"incertain"|"indispo", sauf: [code], voiture: bool, commentaire }   // + journee
Creneau         = { code ("sam-ap", "sam-so", "dim-ma"…), date, heure, equipes: [nom] }   // moments où le club joue
Ouverture       = { numero, motif: null|"licence"|"brulage"|"meme_poule"|"points"|"mutation", apres }
                  // motif null : il peut y jouer ; apres : équipe où une rencontre de plus avec elle le brûlerait
Prevision       = { saison, phase, mode, garder, seuil, equipes: [Equipe + gere],
                    journees: [{ journee, date, rencontres: [Rencontre + { gardee: null|"brouillon"|"publiee", gere,
                      joueurs: [{joueur_id, prenom, nom, sexe, points, equipe, dispo, voiture, brule}], doubles: [[id, id]], manque,
                      remplacants, alertes }] }],
                    joueurs: [{joueur_id, prenom, nom, points, championnat, equipe, joues, brule_en, brule_fin, plan: {journée: équipe}}],
                    types: [{equipe_id, titulaires, doubles, remplacants}], types_pour: {saison, phase}|null }
EquipeDoubles   = Equipe + ConseilDoubles + { gere: bool, rencontre: Rencontre|null, origine: "publiee"|"brouillon"|"proposee"|"depart"|null, joueurs: [id] }
ConseilDoubles  = { choix: [{ gagnes: float, paires: [{ joueurs: [id, id], chance: int (%), accords: ["mains"|"attaque_bloc"|"defense_defense"],
                      victoires, defaites, manches_g, manches_p, attendues: float }] }] (3 au plus, le meilleur d'abord),
                    raison: "equilibre"|"forte"|"jeu"|"entente"|"habitude"|"serre"|null,
                    adversaires: { points: int, paires: int, division }|null }   // attendues : manches qu'annonçaient les points
JoueurDouble    = { joueur_id, prenom, nom, sexe, points, main, style, victoires, defaites }   // doubles de la saison, tous partenaires
Convocation     = Rencontre + { equipe: nom, mes: [{joueur_id, prenom, statut: "convoque"|"confirme"|"decline"}] }
RencontreDetail = Rencontre + { adresse, compte_rendu, equipe: Equipe, gere: bool, bureau: bool,
                    juge_arbitre: {joueur_id, nom}|null, compo: [{joueur_id, prenom, nom, points, position, statut?}],
                    mes: [{joueur_id, prenom, statut}], covoiturage: bool,
                    covoiturages: [{id, conducteur ("Prénom N."), moi, places, libres, depart_lieu, depart_heure,
                                    commentaire, telephone (conducteur dans l'annuaire, sinon null),
                                    passagers: [{joueur_id, nom ("Prénom N."), mien}]}],
                    fftt: {equipe, rencontre, feuille}|null, salle: {nom, adresse, lat, lon, km}|null,
                    places: {nous: RangFFTT|null, eux: {rang, pts, ga}|null} }
```

**Notifications** (catégorie `championnat`, activée par défaut ; jamais de nom complet) : convocation (« Convocation :
Ouroux 1 », « J3 contre TT Mâcon 2 (domicile), sam. 21/11 à 17:00. Confirme dans l'app. »), retrait de la composition,
rencontre modifiée ou reportée (aux convoqués), et par la tâche quotidienne : dispos à donner à J-7 puis
J-3 (joueurs attendus sans réponse pour la journée), rappel la veille (convoqués et capitaine). Catégorie `organisation`
(lot 16, capitaine de l'équipe et bureau) : refus, calendrier de la FFTT publié ou modifié, équipes à compléter à J-2 (composition
à publier, joueur manquant ; une fois par journée, jamais pour une équipe qui n'a encore publié aucune composition). Lien :
`/rencontre/{id}`, `/equipes` ou `/dispos`.

---

## 9. Vie du club

### Accueil « Aujourd'hui »

`GET /accueil` (membre) : une seule requête pour l'accueil (le serveur gratuit met une cinquantaine de secondes à se réveiller).

```text
{ a_faire: { dispos, convocations, agenda, image, dossier, sondages, signalements,
             jeu, reprise, essais },                          // nombres ; jeu : mes joueurs sans main (§8)
  convocation: Convocation|null,                              // la prochaine convocation de mes joueurs (§8)
  rencontre: Rencontre & { equipe, saison, phase, mes: [{ joueur_id, prenom, dispo: "dispo"|"reserve"|"incertain"|"indispo"|null }] }|null,
  non_lus: { annonces, messages, matchs },
  salle: { etat, annoncer, viennent },                        // viennent : joueurs annoncés ce soir (porteurs de clé, bureau)
  entraide: { jour, manque, rencontre_id | evenement_id, titre }|null,                 // « Qui fait quoi » : ce qui manque bientôt
  equipes: [{ id, nom, numero, championnat, division, mienne, fftt: RangFFTT|null,     // toutes celles du club (§8)
              prochaine: (Rencontre + { adverse })|null, derniere: Rencontre|null }],
  points: [{ joueur_id, prenom, id (fiche FFTT), points, clt, mois, progression }],   // mes joueurs classés
  criterium: { prochain: CritProchain|null,                   // §15
               dernier: { tour, joueurs: [{ nom: "Prénom N.", division, rang: int|null }] }|null }|null }
```

* `dispos` : dispos manquantes de mes joueurs (moi, mes enfants) qui jouent le championnat, pour les journées à venir de la phase à jouer (§8) ; `convocations` : convocations publiées non encore confirmées ni déclinées ; `agenda` : événements à venir, réponse demandée, sans réponse de ma part ; `image` : licenciés pour lesquels je dois répondre au droit à l'image ; `dossier` : dossiers incomplets de mes licenciés, **une fois le suivi de la saison commencé** par le bureau (au moins un dossier) ; `sondages` : sondages ouverts où je n'ai pas voté ; `signalements` : signalements ouverts (encadrement seulement, `0` pour un membre) ; `reprise` (lot 17) : réponses à donner sur la saison prochaine, tant que le bureau les demande ; `essais` : visiteurs à accueillir (encadrement).
* `entraide` (lot 17) : dans les sept jours, la prochaine liste où il manque quelqu'un : jour à domicile d'une de mes équipes, ou événement où je viens ; `null` si j'y ai déjà pris quelque chose.
* `rencontre` : prochaine rencontre (non exempte) des équipes où joue un de mes licenciés (effectif ou, à défaut, équipe habituelle) ou dont je suis capitaine ; la dispo se donne avec `PUT /dispos` (§8).
* `equipes` (lot 14) : équipes du club de la phase en cours, avec leur place et leur goal-average (`prochaine` : leur première rencontre de la phase suivante quand la leur est finie) ; `points` (lot 13) : points FFTT du mois de mes joueurs classés (moi, mes enfants). D'après le **cache seul** : `[]` ou `fftt: null` s'il est vide ou coupé.
* `criterium` : prochain tour du critérium fédéral et places des joueurs du club au dernier tour joué, d'après les repères et le **cache seul** (aucun appel à la FFTT ; sans résultat si coupé) ; `null` hors saison ou sans repères.
* `non_lus.messages` : total des non-lus de mes canaux (§10) ; `non_lus.matchs` : ceux des discussions de match qui me concernent ; `non_lus.annonces` : annonces des autres publiées depuis ma dernière lecture.

### Annonces (vestiaire)

| Méthode | Route | Rôle | Description | Corps |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/vestiaire` | membre | Annonces du club : **épinglées d'abord** (la plus récemment épinglée en tête), puis de la plus récente à la plus ancienne. Chacune avec `auteur`, `auteur_id`, `type`, `important`, `epingle` (booléen) et `nouveau` (publiée par un autre depuis ma dernière lecture ; sans lecture, depuis la création du compte). | — |
| `POST` | `/vestiaire` | entraineur | Publie une annonce. **L'auteur est le compte connecté** : un champ `auteur` envoyé est ignoré. `type` : `info` (Général, défaut), `bureau`, `sportif`, `jeunes` (autre valeur : `422`). `important: true` et la catégorie `bureau` : bureau et admin seulement (`403` « Action réservée : bureau. »). Une annonce importante notifie le club (catégorie `annonces`). Titre 120 caractères, texte 5 000. | `{"titre": "Match ce week-end", "contenu": "Rendez-vous 13h30 à la salle.", "type"?: "sportif", "important"?: false}` |
| `POST` | `/vestiaire/{id}/epingle` | auteur, bureau, admin | Épingle ou retire l'épingle (`403` « Action réservée : auteur, bureau ou admin. »). | `{"epingle": true}` |
| `POST` | `/vestiaire/lu` | membre | Annonces lues jusqu'à cet identifiant (jamais en arrière). | `{"id": 42}` |
| `DELETE` | `/vestiaire/{id}` | auteur, bureau, admin | Supprime une annonce. Personne n'est prévenu. | — |

Les annonces automatiques ont le type `resultats` (championnat) ou `tournoi` : l'application les range dans « Sportif ».

### Agenda

| Méthode | Route | Rôle | Description | Corps |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/evenements` | membre | Agenda du club, trié par date puis heure, avec `statut` (`prevu`/`annule`), `motif_annulation`, `auteur_id`, `reponse` (booléen) et, pour un événement à réponse : `ma_reponse` (`{"statut", "accompagnants"}` ou `null`), `attendus` (personnes attendues, accompagnants compris), `venants` (« Prénom N. » de ceux qui viennent) ; `reponses` (`[{"nom", "statut", "accompagnants"}]`, noms complets) pour son auteur, le bureau et l'admin seulement ; `entraide` (`{"taches", "manque"}` ou `null`, lot 17). | — |
| `POST` | `/evenements` | entraineur | Ajoute un événement. `prevenir` absent : faux pour un entraînement, vrai sinon ; seul un événement à venir est notifié (catégorie `evenements`). `reponse: true` : réponse demandée. | `{"titre": "Galette des rois", "date": "09-01-2027", "heure": "19:00", "type": "fete", "lieu": "Salle du club", "description"?: "", "reponse"?: true, "prevenir"?: false}` |
| `PUT` | `/evenements/{id}/reponse` | membre | « Je viens » (`accompagnants` 0 à 10) ou « je ne viens pas » (accompagnants ramenés à 0), modifiable jusqu'au jour de l'événement inclus. `409` : aucune réponse demandée, événement annulé ou passé. Renvoie l'événement. | `{"statut": "oui", "accompagnants"?: 2}` |
| `PATCH` | `/evenements/{id}` | auteur, bureau, admin | Modifie les champs envoyés (dont `reponse` ; les réponses déjà données restent). Un changement de date, d'heure ou de lieu d'un événement à venir prévient ceux qui viennent (catégorie `agenda`, toujours) et les autres membres si `prevenir` (catégorie `evenements`, une seule notification par personne). `409` si annulé. | mêmes champs, tous facultatifs |
| `POST` | `/evenements/{id}/annulation` | auteur, bureau, admin | Annule (l'événement reste dans l'agenda) : prévient ceux qui viennent (`agenda`) et, avec `prevenir`, les autres (`evenements`). Le motif n'apparaît jamais dans la notification. `409` si déjà annulé. | `{"motif"?: "…", "prevenir"?: true}` |
| `DELETE` | `/evenements/{id}` | auteur, bureau, admin | Supprime sans prévenir (pour prévenir : annuler), réponses comprises. | — |

Types d'événements utilisés par l'application : `entrainement`, `match`, `reunion`, `ag`, `fete` (repas, galette), `stage`, `portes` (portes ouvertes) ; la réponse est demandée par défaut pour `ag`, `fete` et `stage`. La veille d'un événement à réponse, la tâche quotidienne rappelle l'événement à ceux qui viennent (« Demain : Galette des rois », catégorie `agenda`, une seule fois). « Ajouter à mon agenda » est fait par l'application seule (Google Agenda pré-rempli sur Android, fichier `.ics` sur le web).

### Qui fait quoi (lot 17)

Ce qu'il y a à faire un jour de rencontres à domicile, ou pour un événement, et qui s'en charge. **Une seule liste par jour**, pour toutes
les équipes qui reçoivent ce jour-là : elle reprend la liste habituelle du club, que le bureau change ; vide, plus rien n'est proposé pour les
rencontres. Ouverte à tout le club jusqu'au jour même. Gérée (`gerer`) par le bureau, les capitaines qui reçoivent ce jour-là et l'auteur
de l'événement.

```text
Tache = { cle: "m3" (liste habituelle, encore personne) | "t12", libelle, places, inscrits: [{ id, nom: "Prénom N.", mot, moi }] }
Jour  = { jour, rencontres: [{ id, equipe, adversaire, heure }], gerer, taches: Tache[] }
Evt   = { id, titre, date, heure, lieu, gerer, taches: Tache[] }
```

| Méthode | Route | Rôle | Description | Corps |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/entraide` | membre | Huit semaines : `{"jours": Jour[], "evenements": Evt[], "modele"}` (`modele` : la liste habituelle, bureau seulement). Avec `?jour=` ou `?evenement_id=` : cette liste seule (`404` sans rencontre à domicile, `409` si elle est close). | — |
| `POST` | `/entraide/taches/{cle}/inscrits` | membre | S'en charger ; un gestionnaire peut inscrire un licencié (`joueur_id`), qui est prévenu. `409` : assez de monde, ou déjà inscrit. Pour un événement à réponse, vaut « je viens » si je n'avais pas répondu. Renvoie la liste. | `{"jour": "2027-01-16", "mot"?: "deux gâteaux"}` ou `{"evenement_id": 4}` |
| `PATCH`, `DELETE` | `/entraide/inscrits/{id}` | l'inscrit, un gestionnaire | Change le mot, ou se retire. | `{"mot": "un gâteau"}` |
| `POST` | `/entraide/taches` | gestionnaire | Ajoute une tâche (20 au plus par liste). | `{"jour": "…", "libelle": "Arbitrer", "places": 1}` |
| `PATCH` | `/entraide/taches/{cle}` | gestionnaire | Nom et nombre de personnes, pour ce jour ou cet événement. | `{"jour": "…", "places": 3}` |
| `POST` | `/entraide/taches/{cle}/retrait` | gestionnaire | Inutile ce jour-là ; ceux qui s'en chargeaient sont prévenus. | `{"jour": "…"}` |
| `PUT` | `/entraide/modele` | bureau | La liste habituelle, dans cet ordre ; les jours où quelqu'un s'est déjà inscrit gardent sa tâche. | `{"taches": [{"id"?: 3, "libelle": "Ouvrir la salle", "places": 1}]}` |

### Documents du club

| Méthode | Route | Rôle | Description | Corps |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/documents` | membre | `[{"id", "titre", "url", "categorie"}]`, rangés : `club`, `inscription`, `autre`, puis par titre. | — |
| `POST` | `/documents` | bureau | Ajoute un lien (aucun fichier n'est stocké). `url` : `http://` ou `https://` seulement (sinon `422`), 500 caractères ; titre 1 à 120. | `{"titre": "Règlement intérieur", "url": "https://…", "categorie"?: "club"}` |
| `PATCH` | `/documents/{id}` | bureau | Modifie les champs envoyés. | mêmes champs, facultatifs |
| `DELETE` | `/documents/{id}` | bureau | Retire le document. | — |

### Annuaire

`GET /annuaire` (membre) : comptes actifs qui ont choisi d'y figurer (Mon compte, `PATCH /moi`), avec un numéro : `[{"id" (celui du compte, pour un message privé), "prenom", "nom", "telephone", "equipes": ["Ouroux 1"]}]` (équipes de la phase en cours de leurs licenciés rattachés). Le numéro d'un conducteur figurant dans l'annuaire apparaît aussi dans le covoiturage de la rencontre (`telephone`, §8).

### Droit à l'image et suivi administratif

Une seule autorisation (décision de Gabriel du 12/11/2026) : photos du club dans l'application et sur ses supports publics ; sans réponse, aucune photo n'est publiée. L'adulte répond pour lui (rattachement `moi` validé), le parent pour son enfant **mineur** (rattachement `enfant` validé) ; le bureau enregistre une réponse papier. Dossier : **statuts seulement**, jamais de document ni de détail médical ; pas de dossier pour un non-licencié.

```text
Image          = { image: bool|null, image_source: "app"|"papier"|null, image_le: str|null }
Dossier        = { licence, cotisation, sante: bool, autorisation: bool|null (mineurs seulement), complet: bool, manque: ["cotisation", …],
                   licence_fftt: bool }   // licence validée à la FFTT cette saison (cache seul) : la pièce « licence » est alors acquise
SuiviLicencie  = Image & { joueur_id, prenom, nom, lien, mineur, repondre: bool, dossier: Dossier|null }
DossierLigne   = Image & { joueur_id, prenom, nom, categorie, mineur, type_licence, comptes, dossier: Dossier|null,
                          reprise: "oui"|"hesite"|"non"|null }   // ce qu'il avait répondu pour cette saison
```

| Méthode | Route | Rôle | Description | Corps |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/moi/suivi` | membre | Mes licenciés actifs (moi, mes enfants) : droit à l'image, `repondre` (puis-je répondre), dossier de la saison en cours (`null` tant que le bureau n'a commencé aucun dossier de la saison). | — |
| `PUT` | `/moi/droit-image/{joueur_id}` | membre | Ma réponse (`source` `app`). `404` : licencié non rattaché ; `403` « Pour un mineur, c'est un parent rattaché qui répond ; un adulte répond pour lui-même. ». | `{"autorise": false}` |
| `GET` | `/admin/dossiers` | bureau | `?saison=2027-2028` (défaut : en cours) : `{"saison", "joueurs": DossierLigne[], "resume": {"dossiers", "complets", "image_oui", "image_non", "image_sans"}}`, licenciés actifs triés par nom. | — |
| `PUT` | `/admin/dossiers/{joueur_id}` | bureau | Pièces envoyées seulement (les autres gardent leur valeur). `409` pour un non-licencié. | `{"saison"?: "2027-2028", "licence"?: true, "cotisation"?: true, "sante"?: true, "autorisation"?: true}` |
| `PUT` | `/admin/droit-image/{joueur_id}` | bureau | Réponse papier (`source` `papier`) ; `null` efface la réponse. | `{"autorise": true}` |
| `POST` | `/admin/dossiers/relance` | bureau | Notification « Dossier d'inscription » (catégorie `annonces`, lien `/compte`) aux comptes rattachés des licenciés dont le dossier de la saison est incomplet : « Léo : il manque cotisation, attestation santé. ». Une relance par licencié et par jour au plus. Réponse `{"relances", "sans_compte"}`. | `{"joueur_ids": [12, 15]}` (1 à 500) |

### Saison prochaine (lot 17)

Le bureau demande à chacun s'il reprend : une intention, pas une inscription ; ni paiement, ni montant. Saison visée : celle qui suit, de
janvier à juin ; celle qui vient de commencer, de juillet à décembre. L'adulte répond pour lui, un parent rattaché pour son enfant mineur ;
le bureau note une réponse donnée de vive voix, même après la date. Réponses vues du bureau et de l'intéressé, effacées quand cette saison
est finie.

```text
Reponse  = { choix: "oui"|"hesite"|"non", licence: "competition"|"loisir"|null, equipe: "toujours"|"parfois"|"non"|null, mot, le }
Campagne = { saison, mot, fin, ouverte_le, ouverte: bool }      // ouverte : la date n'est pas passée
```

| Méthode | Route | Rôle | Description | Corps |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/reprise` | membre | `{"campagne": Campagne|null, "joueurs": [{joueur_id, prenom, nom, type_licence, repondre, reponse: Reponse|null}]}`. | — |
| `PUT` | `/reprise/{joueur_id}` | membre | Répond, ou change d'avis, jusqu'à la date. `403` : ce n'est pas à lui de répondre ; `404` : licencié non rattaché ; `409` : rien d'ouvert, ou date passée. Qui arrête n'a ni licence ni équipe ; en loisir, pas d'équipe. | `{"choix": "oui", "licence": "competition", "equipe": "parfois", "mot"?: "un vendredi sur deux"}` |
| `GET` | `/admin/reprise` | bureau | `{"campagne", "saison", "resume": {oui, hesite, non, sans, competition, loisir, toujours, parfois}, "joueurs": […avec points FFTT, comptes], "maj"}`. | — |
| `POST` | `/admin/reprise` | bureau | Ouvre les réponses, ou change la date et le mot. `prevenir` : notification (catégorie `annonces`, lien `/reprise`) à ceux qui n'ont pas répondu. | `{"fin": "2027-06-30", "mot"?: "…", "prevenir"?: true}` |
| `PUT` | `/admin/reprise/{joueur_id}` | bureau | Réponse donnée de vive voix. | comme `PUT /reprise/{joueur_id}` |
| `POST` | `/admin/reprise/relance` | bureau | Relance ceux qui n'ont pas répondu, une fois par jour et par compte : `{"relances", "sans_compte"}`. | — |
| `POST` | `/admin/reprise/cloture` | bureau | Plus rien chez les membres ; les réponses reviennent si le bureau rouvre la même saison. | — |

### Visiteurs : « Viens essayer » (lot 17)

Page `/essayer`, ouverte sans compte quand le bureau l'allume. Un visiteur annonce sa venue à une séance ; l'entraîneur du créneau (à défaut
tous) et le bureau sont prévenus (catégories `entrainements` et `organisation`, prénom et âge seulement). Prénom, contact et mot sont effacés 30 jours
après la séance.

| Méthode | Route | Rôle | Description | Corps |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/public/essai` | **sans session** | Fermée : `{"ouvert": false, "club": {"nom"}}`. Ouverte : `texte`, `contact`, `club` (nom, ville, salle), `creneaux` de la semaine et `seances` des trois semaines, sans aucun nom de membre. | — |
| `POST` | `/public/essai` | **sans session** | Annonce une visite. `422` : prénom ou âge illisible ; `409` : page fermée, séance passée ou annulée ; `429` : 5 par heure et par adresse, 12 par séance, 30 par jour. Envoyée deux fois dans l'heure, elle n'est comptée qu'une. | `{"seance_id": 12, "prenom": "Camille", "age": "enfant"|"ado"|"adulte", "contact"?: "…", "mot"?: "…"}` |
| `GET` | `/essais` | entraîneur | Réglages de la page et `visites` : à venir, puis passées ; `annulee` : la séance l'a été, il faut le prévenir. | — |
| `PATCH`, `DELETE` | `/essais/{id}` | entraîneur | Venu, pas venu ; ou effacé à la demande du visiteur. | `{"statut": "annonce"|"venu"|"absent"}` |
| `PUT` | `/admin/essai` | bureau | Ouvre ou ferme la page, texte d'accueil et contact affichés à tous. | `{"ouvert": true, "texte"?: "…", "contact"?: "…"}` |

### Bilan de saison (lot 17)

`GET /admin/bilan?saison=` (bureau) : la saison en cours, ou la précédente si l'application la connaît. **Des totaux, aucun nom** : `entrainements`
(séances, présences, moyenne, joueurs différents, mois, groupes), `vie` (tournois internes, rendez-vous, coups de main, covoiturages,
visiteurs), `licencies` et `championnat` (résultats et place de chaque équipe, par phase). Les deux derniers viennent de la FFTT : affichés
avec leur source, l'application ne les met pas dans le texte à copier.

### Tenues du club

Modélisation et visualisation seulement (décision de Gabriel du 12/11/2026 : les tenues sont comprises dans la licence, aucune commande). L'application dessine maillot (de face et de dos, avec un flocage d'aperçu jamais enregistré) et short.

```text
Tenue  = { id, nom, periode: str|null, actuelle: bool, modele: Modele }
Modele = { maillot: { fond, manches, col, col_forme: "rond"|"v"|"polo", motif: "uni"|"bande"|"diagonale"|"rayures"|"cotes"|"epaules"|"degrade",
                      motif_couleur, texte (24 caractères), texte_couleur },
           short:   { fond, motif: "uni"|"bande"|"cotes", motif_couleur } }      // couleurs "#RRGGBB"
```

| Méthode | Route | Rôle | Description | Corps |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/tenues` | membre | Tenues actuelles d'abord, puis par période (la plus récente d'abord, sans période en dernier). | — |
| `POST` | `/tenues` | bureau | Ajoute une tenue. Dessin incomplet, couleur ou motif inconnu, champ en trop : `422`. Valeurs par défaut : `uni`, col `rond`, sans texte. | `{"nom": "Tenue 2024", "periode"?: "Depuis 2024", "actuelle"?: true, "modele": Modele}` |
| `PATCH` | `/tenues/{id}` | bureau | Champs envoyés seulement ; `periode` vide l'efface ; `nom` ou `modele` à `null` : `400`. | mêmes champs, facultatifs |
| `DELETE` | `/tenues/{id}` | bureau | Retire la tenue de la galerie. | — |

### Sondages rapides

Créés par l'encadrement ; votes nominatifs ou anonymes au choix du créateur (décision de Gabriel du 12/11/2026). Anonyme : **personne** ne voit qui a voté quoi, pas même l'auteur (seulement les totaux).

```text
Sondage = { id, question, multiple, anonyme, cloture: "AAAA-MM-JJTHH:MM"|null, ouvert, cree_le, auteur ("Prénom N."), auteur_id,
            gerer (auteur, bureau, admin), votants, a_vote,
            options: [{ id, libelle, votes, moi, noms?: ["Léa M."] (absent si anonyme) }] }
```

| Méthode | Route | Rôle | Description | Corps |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/sondages` | membre | Ouverts d'abord, puis clos ; du plus récent au plus ancien. | — |
| `POST` | `/sondages` | entraineur | Crée un sondage (2 à 10 choix, distincts sans tenir compte de la casse : sinon `400`) ; clôture à l'heure de Paris, déjà passée : `400`. `prevenir` : notification `sondages` à tout le club, sauf l'auteur (lien `/sondages`). | `{"question": "Date du repas ?", "options": ["Sam. 19 juin", "Sam. 26 juin"], "multiple"?: false, "anonyme"?: false, "cloture"?: "2027-06-01T20:00", "prevenir"?: true}` |
| `PUT` | `/sondages/{id}/vote` | membre | Remplace mon vote ; liste vide : vote retiré. Plusieurs choix sur un sondage à choix unique, ou choix d'un autre sondage : `400` ; sondage clos : `409`. Renvoie le sondage. | `{"options": [12]}` |
| `POST` | `/sondages/{id}/cloture` | auteur, bureau, admin | Clôt à la main (`409` si déjà clos). | — |
| `DELETE` | `/sondages/{id}` | auteur, bureau, admin | Supprime le sondage, ses choix et ses votes. | — |

### Photos des annonces, des rencontres et des conversations

Stockées chez Cloudinary (`nuage.py`, variable Render `CLOUDINARY_URL`), en accès « authenticated » : l'API ne renvoie que des liens signés. `Photo = { id, mini (carrée 480 px), url (1600 px au plus), largeur, hauteur, retirer }`. Les annonces de `GET /vestiaire` ont `photos: Photo[]` ; `GET /rencontres/{id}` a `photos`, `photos_ajout` (puis-je en ajouter) et, si oui, `sans_accord` (« Prénom NOM » des joueurs de la composition sans droit à l'image).

| Méthode | Route | Rôle | Description | Corps |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/photos` | annonce : son auteur, bureau ; rencontre : joueurs de la composition (leurs comptes), capitaine, bureau ; conversation : qui peut y écrire | Formulaire multipart. JPEG, PNG, WebP ou HEIC (`415` sinon), 10 Mo au plus (`413`), 4 par annonce et 30 par rencontre (`409`). `accord` doit valoir vrai : l'auteur confirme le droit à l'image des personnes reconnaissables (`400` sinon). Stockage non configuré : `503` ; Cloudinary injoignable : `502`, rien d'enregistré. L'image reste en mémoire, jamais écrite sur le disque du serveur : un envoi à la fois par compte, 3 sur le serveur (`429` immédiat avec `Retry-After: 3` ; l'application attend puis renvoie la même photo, une minute au plus) ; un envoi qui n'avance plus assez est arrêté (`408` après 30 s sans octet reçu, sous 0,1 Mbit/s en moyenne, ou après 2 minutes sur la dernière place libre du serveur ; §1, « Protections communes »). Débit : 60 photos d'affilée, puis 2 par minute. `cible=canal` (lot 16) : la photo devient un message de la conversation, avec sa légende (`legende`), la réponse à un message (`reponse_a`) et la clé de l'envoi (`cle`, §10) ; réponse `{"id"}` du message. | `fichier`, `cible` (`post`/`rencontre`/`canal`), `cible_id`, `accord`, `legende`?, `reponse_a`?, `cle`? |
| `DELETE` | `/photos/{id}` | auteur, bureau, admin | Retire la photo d'une annonce ou d'une rencontre (référence et fichier). Celle d'une conversation s'en va avec son message ; transférée, son fichier reste tant qu'un message la montre. | — |
| `GET` | `/droit-image/sans-accord` | entraineur | Licenciés actifs sans autorisation : `[{"joueur_id", "prenom", "nom", "categorie", "refus"}]` (`refus` : non explicite ; sinon pas de réponse). | — |

### Salle aujourd'hui

Un porteur de clé (désigné par le bureau) indique que la salle est ouverte, ou qu'il n'y a pas d'entraînement ; l'état vaut pour la journée (heure de Paris). Sans état : ouverte comme d'habitude. **Aucune notification** (décision de Gabriel du 13/11/2026) : l'état s'affiche sur l'accueil (`GET /accueil` : `salle: {"etat", "annoncer"}`).

| Méthode | Route | Rôle | Description | Corps |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/salle` | membre | `{"etat": {"statut", "message", "le", "par"}|null, "annoncer", "gerer"}` ; pour le bureau, `porteurs: [{"id", "prenom", "nom"}]`. | — |
| `POST` | `/salle` | porteur de clé, bureau | Remplace l'état du jour (`403` sinon). | `{"statut": "ouverte"|"fermee", "message"?: "Jusqu'à 22 h"}` |
| `DELETE` | `/salle` | porteur de clé, bureau | Retour à « comme d'habitude ». | — |
| `PUT` | `/salle/porteurs/{id}` | bureau | Donne ou retire la clé à un compte actif (`404` sinon). | `{"porte_cle": true}` |

### Signalements du matériel et de la salle

Tout membre signale ; l'encadrement est prévenu (catégorie `materiel`, lot 16 : l'objet, jamais le détail) et suit le traitement. Ni prêt de matériel ni créneaux de salle (décision de Gabriel du 12/11/2026 : la salle est ouverte à tous).

| Méthode | Route | Rôle | Description | Corps |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/signalements` | membre | Ouverts, en cours, puis résolus depuis moins d'un mois : `[{"id", "categorie", "objet", "detail", "statut", "reponse", "cree_le", "maj_le", "auteur" ("Prénom N."), "moi", "gerer"}]`. | — |
| `POST` | `/signalements` | membre | `categorie` : `table`, `filet`, `separations`, `balles`, `eclairage`, `sol`, `vestiaires`, `autre` ; `objet` 60 caractères ; `detail` 1 à 500. | `{"categorie": "filet", "objet"?: "Table 4", "detail": "Pince cassée."}` |
| `PATCH` | `/signalements/{id}` | entraineur | Statut (`ouvert`, `en_cours`, `resolu` ; `null` : `400`) et réponse (vide : effacée). | `{"statut"?: "en_cours", "reponse"?: "Pince commandée"}` |
| `DELETE` | `/signalements/{id}` | auteur (tant qu'il est `ouvert`), bureau, admin | Retire le signalement (`409` pour l'auteur une fois pris en charge). | — |

---

## 10. Messagerie : canaux, messages privés et groupes

Canaux (décisions de Gabriel du 12/11/2026) : **Général** (tout le club), **un par équipe** de la phase en cours (comptes rattachés aux joueurs de l'effectif, capitaine, bureau et admin ; il garde ses messages d'une phase à l'autre), **Parents des jeunes** (comptes rattachés à un mineur actif, encadrement), **Entraîneurs** (entraîneurs, bureau, admin), **Bureau** (bureau, admin). Chacun écrit dans les canaux qu'il voit ; un canal invisible répond `404` « Canal introuvable. ». Épingler : l'encadrement, et le capitaine dans le canal de son équipe. Supprimer un message : son auteur, le bureau et l'admin.

S'y ajoutent les discussions des matchs, les messages privés et les groupes (plus bas). Une conversation, quel que soit son type, se lit et s'écrit par les mêmes routes `/canaux/{id}/…`.

```text
Canal   = { id, code, type: "general"|"equipe"|"parents"|"entraineurs"|"bureau"|"match"|"journee", nom, non_lus, suivi: bool, epingler: bool,
            dernier: { id, auteur, contenu (120 caractères), date }|null,
            match?: { rencontre_id: id|null, journee, date, heure } }            // discussions des matchs
Prive   = Canal (type "prive", nom = l'autre membre) + { autre: id du compte, ouvert: bool, bloque: bool }
Salon   = Canal (type "salon") + { membres: int, gere: bool }                    // groupe créé par un membre
Message = { id, canal_id, auteur, auteur_id, contenu, date, mentions: [id], epingle: bool }
          // et, seulement s'ils ont quelque chose à dire (lot 16) :
          + { reponse: { id, auteur|null (supprimé), auteur_id, contenu (120 caractères), photo: lien|null },
              reactions: [{ emoji, n, moi: bool }], photo: Photo (§9), muet: true (photo sans texte : contenu vaut « 📷 Photo »),
              modifie: true, transfere: true, systeme: true (changement d'un groupe, sans auteur),
              etat: { lus, recus, sur } }                                         // mes messages seulement
```

| Méthode | Route | Rôle | Description | Corps |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/canaux?matchs=` | membre | Mes canaux, dans l'ordre : Général, équipes, Parents des jeunes, Entraîneurs, Bureau. `non_lus` : messages des autres après mon dernier lu (sans lecture : depuis la création du compte). `matchs=true` : d'abord les discussions des matchs (ci-dessous) ; sans lui, les versions précédentes de l'app ne reçoivent aucun type nouveau. Messages privés et groupes : `GET /prives`. | — |
| `GET` | `/canaux/{id}/messages` | membre du canal | `{"canal": {id, code, type, nom, suivi, epingler, moderer, photos: bool}, "messages": Message[], "epingles": Message[], "plus": bool, "vu": id|null, "version": str, "ecrivent": [prénom]}` : les 50 derniers messages (du plus ancien au plus récent), `?avant={id}` pour la page précédente (`&jusqua={id}` : remonte d'un coup jusqu'à ce message, 500 au plus) ; jusqu'à 10 messages épinglés. La dernière page marque le canal lu ; `vu` : dernier message lu avant elle. | — |
| `GET` | `/canaux/{id}/messages?si={version}` | membre du canal | Conversation ouverte, redemandée toutes les 2 s : tant que rien n'a changé depuis cette version, `{"inchange": true, "version", "ecrivent"}`, sans lire la base. Version vide à la première lecture. | — |
| `POST` | `/canaux/{id}/messages` | membre du canal | Envoie un message (1 à 2 000 caractères, espaces autour retirés). **Auteur et club viennent du compte**. `mentions` : membres actifs du canal (10 au plus, soi exclu). `reponse_a` : message de la même conversation (`400` sinon). `cle` (8 à 64 caractères) : identifiant donné par l'application ; le même envoi, répété après une coupure, ne compte qu'une fois. Réponse : `{"status", "id"}`. | `{"contenu": "RDV 13 h 30 @Léa Dupont", "mentions"?: [12], "reponse_a"?: 87, "cle"?: "m3x9k2-q7f0a1b2"}` |
| `POST` | `/photos` (`cible=canal`) | membre du canal | Une photo devient un message, avec sa légende (§9). | `multipart/form-data` |
| `POST` | `/canaux/{id}/ecrit` | membre du canal | « … écrit » chez les autres pendant 7 s (`204`). `version` : celle de sa dernière lecture, qui prouve qu'il voit le canal. Rien n'est enregistré. | `{"version": "…"}` |
| `GET` | `/canaux/{id}/membres` | membre du canal | `[{"id", "prenom", "nom"}]`, pour proposer les mentions ; dans un groupe, `gere`. | — |
| `GET` | `/canaux/{id}/photos` | membre du canal | Photos de la conversation, la plus récente d'abord (60 au plus). | — |
| `PUT` | `/canaux/{id}/suivi` | membre du canal | Notifications de cette conversation ou non (booléen strict). | `{"suivi": false}` |
| `GET` | `/messages/recherche?q=&canal=` | membre | Messages qui contiennent tous les mots (2 à 80 caractères ; accents et majuscules ignorés), dans mes conversations ou une seule : 40 au plus, les plus récents d'abord, parmi les 6 000 derniers. `Message` réduit au passage trouvé, avec `canal: {id, nom, type}`. | — |
| `GET` | `/messages/{id}/lectures` | auteur | Qui a lu mon message, qui l'a reçu sans l'ouvrir, et les autres : `{"lus", "recus", "envoyes"}`, listes de membres (`403` pour un autre que l'auteur). | — |
| `PATCH` | `/messages/{id}` | auteur | Corrige un message dans le quart d'heure qui suit l'envoi (`409` ensuite) ; il porte alors la mention « modifié ». Personne n'est prévenu. | `{"contenu": "…", "mentions"?: [12]}` |
| `POST` | `/messages/{id}/transfert` | membre du canal | Copie le message, texte et photo, dans 1 à 5 de mes conversations, avec la mention « transféré ». | `{"canaux": [4, 12]}` |
| `GET` | `/messages/{id}/reactions` | membre du canal | Qui a réagi, et comment : `[{"emoji", "id", "prenom", "nom"}]`. | — |
| `PUT` | `/messages/{id}/reaction` | membre du canal | Un emoji par personne et par message, parmi 24 (`messagerie.REACTIONS`) : le nouveau remplace l'ancien. Réponse `{"reactions"}`. Personne n'est notifié. | `{"emoji": "👍"}` |
| `DELETE` | `/messages/{id}/reaction` | membre du canal | Retire ma réaction. | — |
| `POST` | `/messages/{id}/epingle` | encadrement ; capitaine (son équipe) ; qui gère le groupe | Épingle ou retire l'épingle (`403` « Action réservée : encadrement, ou capitaine de l'équipe. »). | `{"epingle": true}` |
| `DELETE` | `/messages/{id}` | auteur ; bureau et admin (canaux du club) ; qui gère le groupe | Supprime le message, ses réactions et sa photo (`403` « Action réservée : auteur du message, bureau ou admin. »). Personne n'est prévenu. | — |
| `POST` | `/chat` | membre | Versions précédentes de l'application : envoie dans **Général**. Réponse `{"status": "envoyé"}`. | comme ci-dessus |
| `GET` | `/chat` | membre | Les 50 derniers messages de Général (`[{"id", "club_id", "auteur", "auteur_id", "contenu", "date", "mentions"}]`), qui sont ensuite lus. | — |
| `GET` | `/chat/membres` | membre | Comptes actifs du club (membres de Général). | — |

**Envoyé, reçu, lu (lot 16).** « Reçu » : l'application du destinataire s'est ouverte, ou a demandé ses conversations, depuis
l'envoi (`utilisateurs.messages_recus`) ; « lu » : il a ouvert la conversation. On ne compte que ceux que le canal concerne : dans
le canal d'une équipe, ses joueurs, leurs parents et le capitaine, pas le bureau qui peut tout lire ; un compte créé après le
message n'en est pas un destinataire. Un message lu n'apparaît que « reçu » quand l'auteur ou le lecteur a coupé les
confirmations de lecture (`PATCH /moi`, `lecture`).

**En direct** (`direct.py`) : version de chaque conversation, qui écrit et qui regarde sont en mémoire du serveur, jamais en
base ; après un redémarrage, chacun relit tout une fois. L'application relit tout, contrôle d'accès compris, une fois sur dix
(20 s) ; au bout de 60 s sans cela, le serveur l'exige : un membre retiré d'un canal n'en apprend plus rien.

### Discussions des matchs (lot 15)

Une discussion par **rencontre** (`match:{id}` : joueurs de l'équipe et convoqués venus d'ailleurs, leurs parents, le capitaine)
et une par **journée** (`journee:{saison}:{phase}:{n}` : les mêmes pour toutes les équipes, et ceux qui se sont dits disponibles).
Le bureau les lit et y écrit toutes, mais n'est notifié que de celles qui le concernent. Elles s'ouvrent à la première lecture.
Dans la liste : rencontres de J-14 à J+7, et toujours la prochaine journée ; ensuite, depuis la page de la rencontre. Épingler :
encadrement et capitaine. Rencontre supprimée : sa discussion aussi. Messages effacés au bout d'un an (tâche quotidienne).

| Méthode | Route | Rôle | Description | Corps |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/rencontres/{id}/discussions` | membre | Discussion de la rencontre puis de sa journée, à toute date, si elles me concernent (`[]` sinon). | — |

### Messages privés (lot 14)

Une conversation est un canal à deux membres (`GET /canaux` ne la montre pas). Règles (`canaux.py`) :

* **Entre adultes seulement** : une licence d'adulte à son nom ; à défaut, être parent rattaché d'un licencié ou encadrer le club. Un jeune, ou un compte dont l'âge n'est pas connu, n'écrit ni ne reçoit de message privé : on lui écrit dans les canaux, ou à ses parents.
* **Personne d'autre ne lit** la conversation, pas même un admin : ni modération, ni épingle, ni mention, ni sauvegarde. Chacun supprime ses propres messages.
* Chacun peut **couper** les messages privés (`PATCH /moi`, `prive`) ou **bloquer** un membre, qui n'en est pas averti.
* **Effacés après un an** (tâche quotidienne) et, chez les deux membres, avec l'un des deux comptes.

| Méthode | Route | Rôle | Description | Corps |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/prives` | membre | `{"disponible": bool (adulte), "actif": bool (réglage du compte), "conversations": Prive[], "salons": Salon[]}` : conversations qui ont au moins un message, et mes groupes, les plus récents d'abord. | — |
| `GET` | `/prives/contacts` | membre | Membres à qui écrire : `[{"id", "prenom", "nom", "role"}]`. | — |
| `GET` | `/prives/blocages` | membre | Membres que j'ai bloqués : `[{"id", "prenom", "nom"}]`. | — |
| `POST` | `/prives/{compte_id}` | membre | Ouvre ma conversation avec ce membre : `{"id": canal}`. `403` « Les messages privés sont réservés aux adultes du club. » ; `404` « Ce membre ne reçoit pas de message privé de ta part. » (mineur, réglage coupé, blocage : la raison n'est pas dite). | — |
| `PUT` | `/prives/{compte_id}/blocage` | membre | Bloque ou débloque : ni l'un ni l'autre ne peut plus écrire. | `{"bloque": true}` |

`GET /canaux/{id}/messages` ajoute `autre`, `ouvert` et `bloque` au canal d'une conversation ; écrire dans une conversation fermée répond `403` « Cette conversation est fermée : tu ne peux pas y écrire. ».

### Groupes (lot 16)

Une conversation à plusieurs, créée par un membre. « Salon » dans l'API : les « groupes » y sont ceux de l'entraînement (§7).

* **Entre adultes**, comme les messages privés : on n'ajoute que les membres à qui l'on peut écrire en privé (`404` sinon).
* **Seuls ses membres** le voient, ni le bureau ni l'admin ; absent de la sauvegarde. Un nouveau membre ne voit que ce qui s'écrit depuis son arrivée.
* Qui le crée le **gère** (renommer, ajouter, retirer, épingler, supprimer un message ou le groupe), et peut confier ce rôle à d'autres. Il en reste toujours au moins un ; s'il part, c'est le plus ancien membre.
* Chaque changement s'écrit dans la conversation (« Loïc G. a ajouté Karim B. », message `systeme`).
* Messages **effacés après un an** ; le groupe, avec son dernier membre.

| Méthode | Route | Rôle | Description | Corps |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/salons` | adulte du club | Crée un groupe : `{"id": canal}`. Nom de 1 à 60 caractères, 100 membres au plus. Ceux qu'on y met sont notifiés. `403` : réservé aux adultes, ou messages privés coupés dans ses réglages. | `{"nom": "Repas de fin d'année", "membres": [12, 31]}` |
| `PATCH` | `/salons/{id}` | qui le gère | Renomme. | `{"nom": "…"}` |
| `POST` | `/salons/{id}/membres` | qui le gère | Ajoute des membres (`409` au-delà de 100). | `{"membres": [44]}` |
| `PUT` | `/salons/{id}/membres/{compte_id}` | qui le gère | Confie ou retire la gestion (`409` s'il ne reste plus personne). | `{"gere": true}` |
| `DELETE` | `/salons/{id}/membres/{compte_id}` | soi ; qui le gère | Quitter le groupe, ou en retirer un membre. | — |
| `DELETE` | `/salons/{id}` | qui le gère | Efface le groupe, ses messages et ses photos, pour tous. | — |

`GET /canaux/{id}/messages` ajoute `gere` et `membres` (leur nombre) au canal d'un groupe. Une version précédente de l'application, qui lit sans `si` et ne connaît pas ce type de canal, reçoit `426` « Mets l'application à jour pour ouvrir ce groupe : ferme-la, puis rouvre-la. ».

### Notifications

Jamais le texte du message : titre = nom de la conversation (« Message privé » pour un message privé), lien `/canal/{id}`. Dans l'ordre : l'auteur du message auquel on répond (« Loïc G. t'a répondu ») et les mentionnés (catégorie `mentions`, coupée par défaut ; au plus 1 toutes les 2 min par couple auteur-destinataire, 30 par heure et par auteur), puis ceux qui **suivent** la conversation (catégorie `messages` pour les canaux, `prives` pour les messages privés et les groupes, actives par défaut).

* **Suivi par défaut** (sans choix du membre) : ses messages privés et ses groupes, les canaux qui le concernent (ceux de ses équipes et de ses rôles, tant qu'il ne les a pas coupés, §14), jamais Général. Le bureau lit les canaux de toutes les équipes sans en être notifié (lot 16).
* **Une notification par conversation** tant qu'elle n'est pas lue, puis une toutes les 10 min au plus (tag `canal-{id}`) ; aucune à qui a la conversation à l'écran.
* L'application interroge un canal ouvert toutes les 2 s (`POLL.chat`) et la liste des conversations toutes les 10 s (`POLL.canaux`), seulement au premier plan. Lire une conversation retire sa notification du téléphone.

---

## 11. Tournois internes

Cycle de vie d'un tournoi : `inscription` → `poules` → `tableau` → `termine`. Le détail des algorithmes est décrit dans [algorithme_tournoi.md](algorithme_tournoi.md). Un tournoi inexistant ou d'un autre club répond `404` sur toutes les routes. Organisateur = `entraineur`, `bureau` ou `admin`. Sous PostgreSQL, chaque écriture verrouille la ligne du tournoi le temps de sa transaction (deux scores saisis au même instant ne manquent pas la création du match suivant).

| Méthode | Route | Rôle | Description | Règles |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/tournois` | organisateur | Crée un tournoi. Renvoie `{"id", "message"}`. | `{"nom", "nb_tables"?, "jour"?, "heure"?, "cloture"?, "description"?, "double"?, "manches"?, "places"?, "consolante"?, "detail"?, "handicap_pas"?, "handicap_max"?, "arbitrage"?}` (voir **Réglages**) |
| `PATCH` | `/tournois/{id}` | organisateur | Modifie les réglages (champs envoyés seulement). Plus de tables ou autre usage d'arbitrage : les tables libres appellent aussitôt les matchs prêts. | `409` : `double` dès le premier inscrit ; `double`, `manches`, `detail` après le lancement ; `places`, `consolante` après la génération du tableau ; terminé : seuls `nom`, `jour`, `heure`, `description`. `400` : valeur `null` pour un champ obligatoire. |
| `DELETE` | `/tournois/{id}` | organisateur ; terminé : `bureau` | Efface le tournoi, ses inscrits, ses matchs et son annonce de résultats. | `403` « Tournoi terminé : suppression réservée au bureau. » |
| `GET` | `/tournois` | membre | Tournois du club, du plus récent au plus ancien : colonnes de `tournois` et `nb_inscrits`, `ouvert` (inscriptions des membres ouvertes), `inscrit` (un joueur du compte est inscrit), `podium` (`[{"place", "nom"}]`, places 1 à 3 d'un tournoi terminé). | — |
| `GET` | `/tournois/palmares` | membre | `{"tournois": [{"id", "nom", "jour", "date", "double", "podium"}], "joueurs": [{"joueur_id", "nom", "titres", "finales", "podiums"}]}` : tournois terminés ; par licencié **encore actif** (doubles compris), places 1, 2 et 1 à 3. | — |
| `GET` | `/tournois/{id}` | membre | Tout le tournoi en un appel (voir **Détail**). Rafraîchie par l'application toutes les 15 s pendant les poules et le tableau. | — |
| `POST` | `/tournois/inscription` | membre (voir règle) | Inscrit un licencié du club **ou** un invité ; en double, avec un partenaire (`partenaire_id`, ou `nom_invite2` + `points2`). | `{"tournoi_id", "joueur_id"}` ou `{"tournoi_id", "nom_invite", "points"}` (+ partenaire). `409` : inscriptions closes, joueur déjà inscrit (dans une paire comprise) ; `400` : partenaire manquant en double ou présent en simple, même joueur deux fois, points d'invité hors 0-5000 ; `404` : licencié inconnu du club. |
| `POST` | `/tournois/invite` | organisateur | Invité d'un autre club d'après son numéro de licence (4 à 10 chiffres), pour remplir son inscription : `{"nom", "club", "points": int|null, "source": "FFTT"}`. Rien n'est enregistré ; le numéro est dans le corps, jamais dans l'adresse. | `{"licence": "1234567"}`. `404` : licence inconnue de la FFTT ; `503` : FFTT indisponible ; `429` : plus de 40 recherches de suite, puis 2 par minute. |
| `DELETE` | `/tournois/{id}/participants/{pid}` | membre (voir règle) | Retire un inscrit (ou une paire). | `409` après le lancement des poules ; pour un membre, aussi après la clôture. `403` : inscrit d'un autre compte. |
| `GET` | `/tournois/{id}/participants` | membre | Inscrits triés par points décroissants : `[{"id", "joueur_id", "nom", "points"}]` (`joueur_id` : `null` pour un invité ; paire : « A / B », points additionnés). | — |
| `POST` | `/tournois/{id}/generation` | organisateur | Répartit les inscrits en poules de 3 ou 4 (serpentin), génère toutes les rencontres (round-robin) et appelle les premiers matchs sur les tables. Statut → `poules`. | Minimum 2 inscrits. Uniquement depuis le statut `inscription`. |
| `POST` | `/tournois/match` | organisateur | Score d'un match de poule ou de tableau : la table est libérée, les qualifiés (et, en « tous classés », les perdants) passent dans leurs sous-tableaux, les tables libres appellent les matchs prêts. Quand tous les matchs des tableaux sont joués : statut `termine`, places, annonce. | `{"match_id", "score1", "score2"}`, ou `{"match_id", "manches": [[11, 8], [9, 11], …]}` (exigé si `detail`), ou `{"match_id", "forfait": 1 ou 2}` (joueur forfait). `400` : égalité, score sans `manches` manches gagnantes, manche impossible (11 points, 2 d'écart ; 12-10… après 10-10), manche en trop, partie inachevée, match avec exempt. `409` : correction qui change le vainqueur alors qu'un match suivant est joué (même vainqueur, autre score : accepté). |
| `POST` | `/tournois/matchs/{mid}/table` | organisateur | `{"table": n}` : appel manuel sur une table libre (un joueur à l'arbitrage ailleurs en est déchargé) ; `{"table": null}` : remise en attente, la table prend le match suivant de la file. | `409` : table occupée, joueur en train de jouer, match joué ou hors de la phase en cours ; `400` : table au-delà de `nb_tables`. |
| `POST` | `/tournois/{id}/cloture-poules` | organisateur | Clôt les poules : 2 qualifiés par poule pour le tableau final (places 1 à Q) ; avec `consolante` ou `places`, les autres jouent la consolante (places Q+1 à N, 3es de poule en têtes de série). Statut → `tableau`. | Tous les matchs de poule doivent être joués. Renvoie `{"qualifies", "taille", "exempts"}`. |
| `GET` | `/tournois/{id}/poules` | membre | Ancienne structure (applications d'avant le lot 6) : poules (joueurs **classés**, matchs) et tableaux. | Clés `A`, `B`…, `Tableau`, `Consolante` |

**Réglages** : `jour` `AAAA-MM-JJ`, `heure` `HH:MM`, `cloture` `AAAA-MM-JJTHH:MM` (heure de Paris), `nb_tables` 1 à 40 (4), `manches` 2 à 4 (3 : au meilleur des 5), `double`, `places` (« tous classés »), `consolante`, `detail` (détail des manches exigé), `handicap_pas` 10 à 1000 et `handicap_max` 1 à 20 (7 si absent ; `null` : sans handicap), `arbitrage` `aucun` (défaut), `perdant` ou `vainqueur`.

**Règle d'inscription** : un `membre` n'inscrit que des licenciés rattachés à son compte avec le statut `valide` (lui-même, ses enfants) et jamais d'invité ; en double, la paire doit compter l'un d'eux, le partenaire étant un licencié du club ; sinon `403` « Tu ne peux inscrire que toi ou tes enfants rattachés. ». Il s'inscrit et se retire jusqu'à la clôture (`cloture`), l'organisateur jusqu'au lancement des poules.

**Points de départ** (placement en poule, têtes de série, handicap) : pour un licencié, ce sont ses points FFTT du jour de l'inscription (arrondis à l'entier ; `0` pour un joueur sans points ou si la FFTT est indisponible), quel que soit le demandeur ; le champ `points` envoyé n'est utilisé que pour un invité (500 par défaut). Une paire a la somme des deux.

**Détail** (`GET /tournois/{id}`) :

```text
{ tournoi: { …colonnes de tournois, ouvert, nb_inscrits },
  inscrits: [{ id, joueur_id, joueur2_id, nom, points, poule, place, moi }],
  poules: [{ lettre, joueurs: [{ id, nom, points, rang, moi, joues, victoires, pp, mg, mp }], matchs: [Match] }],
  tableaux: [{ cle: "Tableau"|"Consolante", debut, fin, taille, matchs: [Match] }],
  tables: [{ num, match: Match|null }],
  file: [Match],            // prêts (deux joueurs libres), dans l'ordre d'appel
  attente: 3,               // matchs à jouer dont un joueur est occupé (en jeu ou arbitre)
  classement: [{ place, id, nom, moi }] }

Match = { id, poule, tour, ordre, place, taille, j1, j2, j1_id, j2_id, s1, s2, termine, forfait,
          manches: [[11, 8], …]|null, table, appele_le, arbitre, handicap: { joueur: 1|2, points }|null, moi }
```

* `moi` : l'inscrit (ou le match) est le compte ou un de ses enfants rattachés. `pp` : points-parties FFTT (2 par victoire, 1 par défaite, 0 par forfait).
* `tour` : numéro de tour (`"1"`, `"2"`…) en poule ; `1/16` … `1/2`, `Finale` sur la ligne du vainqueur d'un tableau ; `Places 5-8` dans un sous-tableau de classement.
* `table`, `appele_le`, `arbitre` : seulement pour un match en cours sur une table. `handicap` : avance à chaque manche du moins bien classé.
* Un adversaire absent (exempt) est affiché avec le libellé `"Exempté"` ; le match est déjà terminé (n-0) et ne se saisit pas.

**Fin du tournoi** : places écrites sur les inscrits ; annonce « Résultats : {nom} » publiée dans le fil (type `tournoi`, sans notification, clé unique `tournoi:{club}:{id}`), mise à jour après une correction.

---

## 12. Scores en direct

| Méthode | Route | Rôle | Description | Corps |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/lives` | membre | Matchs du club diffusés en direct (`club`, avec `rencontre_id` pour un direct lié à une rencontre) ; `wtt` toujours vide, gardé pour les versions précédentes de l'application. | — |
| `POST` | `/lives/update` | membre (voir règle) | Crée ou met à jour un match en direct (points, sets, service). `rencontre_id` facultatif (rencontre du club, sinon `404`), gardé aux mises à jour suivantes. | `{"match_id": "abc", "joueur1": "Léa", "joueur2": "Hugo", "score1": 7, "score2": 5, "set1": 1, "set2": 0, "service": 1, "rencontre_id"?: 8}` (`match_id` 1 à 64 caractères, `joueur1` / `joueur2` 80 au plus, `service` 1 ou 2) |
| `DELETE` | `/lives/{match_id}` | membre (voir règle) | Arrête la diffusion d'un match. | — |

* **Règle** : le compte qui a démarré un direct le met à jour et l'arrête ; un autre `membre` reçoit `403` « Ce direct est tenu par un autre membre. ». À partir d'`entraineur`, on peut modifier ou arrêter n'importe quel direct (le direct reste à son compte d'origine). Les réponses de `GET /lives` ne contiennent pas ce compte.
* **20 directs au plus par club** : en démarrer un de plus retire celui qui a été démarré le plus tôt.
* Les directs sont **enregistrés en base** (table `lives`, lot 7) : un redémarrage du serveur ne les coupe plus. Un direct sans mise à jour depuis 6 heures (oubli d'« Arrêter ») est retiré à la lecture.
* Les matchs internationaux simulés (WTT) sont supprimés.
* L'application interroge `/lives` toutes les 3 secondes (`POLL.live`).

---

## 13. Correspondance écrans de l'application ↔ routes

| Écran / composant mobile | Hook | Routes appelées |
| :--- | :--- | :--- |
| Bienvenue, Me connecter, Créer mon compte, et session | `useAcces`, `useSession` | `POST /auth/connexion`, `POST /auth/inscription`, `GET /moi` |
| « Qui es-tu ? » et Mon compte (identité, main et style de jeu, téléphone et annuaire, droit à l'image, dossier) | `useCompte`, `useJeu`, `useSuivi` | `GET /joueurs`, `POST /moi/joueurs`, `DELETE /moi/joueurs/{id}`, `PATCH /moi`, `DELETE /moi`, `PUT /joueurs/{id}/jeu`, `GET /moi/suivi`, `PUT /moi/droit-image/{id}` |
| Changement de mot de passe | `useMdp` | `POST /moi/mdp` |
| Menu et Réglages (notifications par rôle, par sujet et par canal, confirmations de lecture, messages privés, compte et sécurité, vibrations, version et mise à jour) | `useNotifs`, `usePrives`, `useMaj` | `GET /moi/notifications/roles`, `PUT /moi/notifications/roles/{code}`, `PUT /moi/notifications/{categorie}`, `PUT /canaux/{id}/suivi`, `PATCH /moi`, `POST /moi/deconnexion` ; mise à jour : `expo-updates` sur Android, rechargement de la page sur le web |
| Menu → Administration (Liens, Membres, Club) | `useAdmin` | `GET/PATCH /admin/utilisateurs…`, `POST …/mdp-temporaire`, `GET /admin/rattachements`, `POST …/valider`, `GET/PUT /admin/club`, `POST /admin/club/code`, `POST /admin/sauvegarde` |
| Menu → Administration → Licenciés (liste, import, ajout, modification) | `useLicencies`, `useImport` | `GET /admin/licencies`, `POST /admin/licencies/import`, `POST /admin/licencies`, `PATCH /admin/licencies/{id}` |
| Accueil (à toi de jouer, prochaine rencontre et ma réponse, nos équipes, mes points, critérium, non-lus) | `useAccueil`, `useEquipes` | `GET /accueil`, `PUT /dispos`, `POST /rencontres/{id}/reponse` |
| Annonces et Agenda (liste, détail, réponse « je viens ») et publication ; dernières annonces à l'accueil | `useFeed`, `usePublish` | `GET/POST /vestiaire`, `POST /vestiaire/{id}/epingle`, `POST /vestiaire/lu`, `DELETE /vestiaire/{id}`, `GET/POST/PATCH/DELETE /evenements…`, `PUT /evenements/{id}/reponse` |
| Accueil (carte de la séance : « Je viens », « Je suis là », absence) | `useCheckIn`, `useSeances` | `GET /seances`, `PUT /seances/{id}/venue`, `POST /seances/{id}/presences` |
| Séances (onglet), détail d'une séance (pointage, vue entraîneur, notes, annulation) | `useSeances` | `GET /seances`, `GET /seances/{id}`, `POST`/`DELETE /seances/{id}/presences…`, `POST /seances`, `PATCH /seances/{id}`, `POST …/annulation`, `POST …/retablissement`, `DELETE /seances/{id}`, `GET /joueurs` (joueur venu en plus), `PUT /seances/{id}/programme` |
| Menu → Exercices (bibliothèque dessinée, dans l'application) et Mon carnet (sur l'appareil seulement) | `useExercices`, `useCarnet` (sans appel) | `GET /seances`, `PUT /seances/{id}/programme` (entraîneur : mettre au programme) |
| Menu → Qui fait quoi ; section d'une rencontre à domicile et d'un événement | `useEntraide` | `/entraide…` |
| Saison prochaine : ma réponse (`/reprise`), et pour le bureau (`/saison`) | `useReprise` | `GET /reprise`, `PUT /reprise/{id}`, `/admin/reprise…` |
| « Viens essayer » (page publique `/essayer`) et Menu → Visiteurs (`/essais`) | `useEssais` | `GET`/`POST /public/essai`, `/essais…`, `PUT /admin/essai` |
| Menu → Bilan de saison (bureau) | `useBilan` | `GET /admin/bilan` |
| Menu → Groupes et créneaux (bureau) | `useGroupes`, `usePlayers` | `/groupes…`, `GET /entraineurs`, `/creneaux…`, `/fermetures…`, `GET /joueurs` |
| Menu → Présences (encadrement) | `usePresences` | `GET /stats/presences`, `GET /stats/presences.csv` (bureau) |
| Stats (classement du club) | `useStats` | `GET /classement` |
| Fiche joueur | `useFiche` | `GET /joueurs/{id}` |
| Joueurs du club, fiche FFTT, « Prévoir un match », club en chiffres (pages publiques `/public/joueurs`, `/public/joueur/{id}`, `/public/duel?a=&b=`, `/public/club`, sans compte) | `useStats`, `useFiche` | `GET /public/joueurs`, `GET /public/joueurs/{id}`, `GET /public/duel` (et `GET /face-a-face` pour un membre connecté), `GET /public/club` |
| Critérium fédéral (pages publiques `/public/criterium`, `/public/criterium/{tableau}`, `/public/criterium/division/{id}`) | `useFiche` | `GET /public/criterium`, `GET /public/criterium/{tableau}`, `GET /public/criterium/divisions/{id}` |
| Équipes du club, poule, feuille de match, prochain adversaire, bilan individuel et bilan des doubles (pages publiques `/public/equipes`, `/public/equipe/{cle}`, `/public/rencontre/{renc}?e={cle}`, `/public/adversaire/{cle}?j=`, `/public/bilan`, `/public/doubles`, sans compte) | `useFiche` | `GET /public/equipes`, `GET /public/equipes/{cle}`, `GET /public/equipes/{cle}/rencontres/{renc}`, `GET /public/equipes/{cle}/adversaire/{journee}`, `GET /public/equipes/bilan`, `GET /public/equipes/doubles` |
| Menu → Administration → Club : « Données de la FFTT » (interrupteur, état, actualisation) | `useAdmin` | `GET`/`PUT /admin/fftt`, `POST /admin/fftt/actualiser` |
| Équipes (onglet), équipe, rencontre, composition du capitaine, mes disponibilités, carte de l'accueil | `useEquipes` | `GET /championnat`, `GET /equipes/{id}`, `GET /rencontres/{id}`, `GET …/candidats`, `GET …/suggestion` (« Proposer une composition »), `POST …/controle`, `PUT …/composition`, `POST …/reponse`, `PUT`/`DELETE …/resultat`, `GET …/feuille` (« Télécharger la feuille à remplir »), `PUT /equipes/{id}/rang`, `PATCH /rencontres/{id}`, covoiturage, `GET`/`PUT /dispos`, `GET /championnat/brulage` |
| Équipes → « Préparer les équipes » (capitaines, bureau) : Équipes proposées, Qui est disponible ?, Doubles conseillés, Brûlage | `useEquipes`, `useJeu` | `GET /championnat/prevision`, `GET /championnat/doubles`, `PUT /joueurs/{id}/jeu`, `GET /championnat/doubles/conseil`, `POST …/brouillons`, `GET /championnat/dispos`, `PUT /dispos`, `POST /championnat/dispos/relance`, `GET /championnat/brulage` |
| Menu → Championnat (bureau) : équipes, calendrier, règles, officiels, statuts | `useEquipes`, `usePlayers` | `/equipes…`, `/rencontres`, `POST /championnat/import`, `POST /championnat/fftt` (« Mettre à jour depuis la FFTT »), `POST /championnat/copie`, `GET /championnat/comptes`, `/championnat/regles`, `/championnat/joueurs…`, `/officiels…`, `GET /joueurs` |
| Équipes → Tournois internes (liste, palmarès, tournoi : inscrits, poules, tableaux, tables, classement) | `useTournoi`, `usePlayers` | toutes les routes `/tournois…` (dont `POST /tournois/invite`) sauf `GET /tournois/{id}/participants` et `/poules` (anciennes applications), `GET /joueurs` (ajout d'un inscrit) |
| Discussion (matchs, canaux, messages privés, groupes), une conversation et ses infos | `useConversations`, `useConversation`, `useCanaux`, `usePrives`, `useSalons` | `GET /canaux?matchs=true`, `GET /rencontres/{id}/discussions`, `/canaux/{id}/…` (messages, écrit, membres, photos, suivi), `/messages/{id}…` (modifier, transférer, réagir, lectures, épingler, supprimer), `GET /messages/recherche`, `POST /photos`, `/prives…`, `/salons…` |
| Menu → Annuaire, Documents du club | `useDocs` | `GET /annuaire`, `GET/POST/PATCH/DELETE /documents…` |
| Photos (composition d'une annonce, page d'une rencontre, visionneuse), carte « Salle aujourd'hui », porteurs de clé | `usePhotos` | `POST /photos`, `DELETE /photos/{id}`, `GET /droit-image/sans-accord`, `GET/POST/DELETE /salle`, `PUT /salle/porteurs/{id}`, `GET /chat/membres` |
| Menu → Tenues (galerie du club, mes créations gardées sur l'appareil, studio où la tenue tourne), Sondages, Matériel et salle | `useVie`, `useCreations` (sans appel) | `GET/POST/PATCH/DELETE /tenues…`, `GET/POST /sondages`, `PUT /sondages/{id}/vote`, `POST …/cloture`, `DELETE /sondages/{id}`, `GET/POST /signalements`, `PATCH`/`DELETE /signalements/{id}` |
| Menu → Suivi administratif (bureau) | `useSuivi` | `GET /admin/dossiers`, `PUT /admin/dossiers/{id}`, `PUT /admin/droit-image/{id}`, `POST /admin/dossiers/relance` |
| Live & arbitrage | `useLive`, `useTournoi` | `GET /lives`, `POST /lives/update`, `DELETE /lives/{id}` ; direct d'un match de tournoi (`tournoi-{id}`) : `POST /tournois/match` à la fin (organisateur) ; direct d'une rencontre : `rencontre_id` |
| Indicateur serveur | `useServer` | `GET /` |

Toutes ces routes, sauf `GET /`, `/auth/*` et `/public/*`, sont appelées avec l'en-tête `Authorization` ajouté par `useApi.ts` ; l'envoi du fichier d'import passe par `api.send` (`FormData`, sans `Content-Type` imposé : la plateforme ajoute la limite multipart). `POST /match` et `GET /joueur/{id}/historique` répondent `410` depuis le lot 7 ; `GET`/`POST /chat` ne servent plus qu'aux versions précédentes de l'application. Elle n'appelle plus non plus `GET /stats/assiduite` (le classement passe par `GET /classement`), qui reste disponible ; `GET /joueur/{nom}` n'est appelée par aucun écran.

---

## 14. Notifications et tâche quotidienne

Service d'envoi : `push.py`, en tâche de fond après la réponse : téléphones Android → API Expo (`exp.host`), lots de 100 ; navigateurs (version web, iPhone compris, lot 8) → protocole Web Push, un envoi par navigateur, chiffré pour lui (aes128gcm) et signé VAPID (variable Render `VAPID_PRIVE`, clé P-256 brute en base64url ; sans elle, aucun envoi web et `VAPID absente` dans les erreurs). Réponse `404`/`410` du service web : abonnement désactivé (`DeviceNotRegistered`). Destinataires : comptes actifs du club, appareil actif dont la session n'a pas été coupée (`version` = `jeton_version` ; l'application réinscrit l'appareil après chaque nouveau jeton, et après une session expirée même si elle l'avait déjà fait le jour même), catégorie reçue par le compte (ci-dessous), jamais l'auteur. Variable Render `PUSH_POUR` : absente = tout le monde ; `aucun` = aucun envoi (arrêt d'urgence) ; liste d'identifiants = seulement ces comptes (mode d'essai). Le journal ne contient que des compteurs.

| Méthode | Route | Rôle | Description | Corps |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/moi/notifications/web` | membre | Clé publique VAPID du serveur (`applicationServerKey` de l'abonnement du navigateur) : `{"cle"}`. `503` si `VAPID_PRIVE` est absente ou illisible. | — |
| `POST` | `/moi/appareils` | membre (hors mot de passe forcé) | Enregistre ou rafraîchit ce téléphone ou ce navigateur (10 appareils au plus par compte). Un appareil déjà connu passe au compte connecté. Android : jeton Expo. Web : `token` = adresse d'envoi du navigateur, acceptée seulement chez les services Web Push connus (`fcm.googleapis.com`, `updates.push.services.mozilla.com`, `web.push.apple.com`, `*.notify.windows.com`, en `https`, 1 024 caractères au plus) ; `cles` = `{"p256dh", "auth"}` d'un vrai navigateur (point P-256 de 65 octets, secret de 16 octets). `422` : « Jeton de notification invalide. », « Clés de notification invalides. » ou « Plateforme non prise en charge : android ou web. » ; jamais le corps reçu. `bandeau` (lot 16) : l'application a créé le canal Android « conversations », dont les messages s'affichent en haut de l'écran ; sans lui, le serveur garde l'ancien canal « messages ». | `{"token": "ExponentPushToken[…]", "plateforme": "android", "bandeau": true}` ou `{"token": "https://fcm.googleapis.com/fcm/send/…", "plateforme": "web", "cles": {"p256dh": "…", "auth": "…"}}` |
| `POST` | `/appareils/retrait` | **sans session** | Retire l'appareil qui détient ce jeton ou cette adresse web (déconnexion, autorisation retirée). Réponse toujours identique ; 30 par heure et par adresse IP (`429`). | `{"token": "…"}` |
| `GET` | `/moi/notifications` | membre | Catégories du compte, `[{"categorie", "libelle", "detail", "active"}]` : celles de ses rôles, et celles qui sont à tout le monde. | — |
| `PUT` | `/moi/notifications/{categorie}` | membre | Active ou coupe une catégorie (`404` si elle n'est pas de ses rôles). | `{"active": true}` |
| `GET` | `/moi/notifications/roles` | membre | Tout ce que règle l'écran Notifications (lot 16) : `{"roles": [{"code", "libelle", "detail", "active"}], "categories": […], "canaux": [{"id", "nom", "type", "suivi"}]}`. | — |
| `PUT` | `/moi/notifications/roles/{code}` | membre | Coupe ou rétablit tout ce qui vient d'un de ses rôles (`404` sinon) ; les choix précis faits pour ses catégories et ses canaux s'effacent. Réponse : les réglages à jour. | `{"active": false}` |
| `POST` | `/moi/notifications/essai` | membre | Notification d'essai à ses propres appareils (1 par minute, `429`), reçus relus 5 s après : `{"appareils", "acceptes", "ecartes", "erreurs"}` (`InvalidCredentials` : clé FCM absente chez Expo ; `VAPID absente` : notifications web pas configurées). | — |
| `POST` | `/taches/tour` | en-tête `X-Tasks-Token` | Appelée huit fois par jour par le workflow GitHub `taches-quotidiennes.yml`, que GitHub lance avec des heures de retard : l'API décide elle-même de ce qui est dû (`horloge.py`). Tâches du jour : une fois par soir à partir de 18 h 07, au réveil suivant si elle dormait, jamais entre 22 h et 8 h ; trois essais au plus. `minutes` (0 à 720) : garder l'API éveillée ce temps-là. Les jours d'entraînement (mardi jusqu'à 21 h, jeudi jusqu'à 20 h), réveillée une fois, elle le reste jusqu'à la fin. Réponse : `{"eveillee_jusqua": "14/01 21:00" ou null, "taches": compteurs, ou pourquoi rien n'est parti}`. `503`, `401` et `500` comme ci-dessous. | — |
| `POST` | `/taches/quotidiennes` | en-tête `X-Tasks-Token` | Les tâches du jour, tout de suite et sans condition d'heure : séances des 8 semaines suivantes (`seances_creees`), rappels du championnat (`rappels_dispos` : dispos à J-7 puis J-3 ; `rappels_equipes` : équipes à compléter à J-2, au bureau et à leurs capitaines ; `rappels_veille` : veille des rencontres ; chacun une seule fois, table `rappels`), rappel la veille des événements à ceux qui viennent (`rappels_agenda`), « Qui fait quoi » (`rappels_entraide` : la veille à ceux qui s'en chargent, l'avant-veille aux capitaines quand il manque du monde), anonymisation des joueurs inactifs depuis 3 saisons (`anonymises`), messages privés, groupes et discussions des matchs de plus d'un an effacés (`messages_effaces`), réponses, visiteurs et coups de main périmés (`perimes_effaces`), reçus Expo, tickets de plus de 24 h, appareils désinscrits, de session coupée ou inactifs depuis 180 jours, réponses FFTT de plus de 24 h supprimées (`fftt_purges`) et, avec `FFTT_REGISTRE=1` seulement, synchronisation des licenciés avec la FFTT (`fftt_registre` : résumé `Resume` + `applique`, ou `"indisponible"` sans faire échouer le reste) ; avec les identifiants FFTT, championnat par équipes (`fftt_championnat` : équipes et calendrier synchronisés comme `POST /championnat/fftt`, convoqués prévenus d'un changement, capitaines et bureau d'un calendrier publié ou modifié, puis cache rempli pour la journée : classement et calendrier de chaque équipe du club, feuilles des rencontres jouées depuis le début de la saison, la dernière phase d'abord ; `{equipes, rencontres, prevenus, feuilles}` ou `"indisponible"`) ; critérium fédéral (`fftt_criterium` : repères parcourus les jours utiles (§15), un événement `type: "criterium"` « Critérium fédéral, tour N » par tour à venir (créé une fois, à la première date du tour, lieu « Selon convocation » ; date et précisions suivent la FFTT tant qu'il est à venir, heure et lieu jamais touchés ; supprimé par le bureau, il ne revient pas), classements des tours joués mis en cache, rappel la veille du premier jour d'un tour aux joueurs du club de la saison et à leurs parents, places du club après un tour quand tous ses groupes sont saisis (ou 3 jours après, jamais au-delà de 7) à tout le club ; catégorie `championnat`, lien `/public/criterium`, une seule fois chacun (table `rappels`) ; `{divisions, evenements, notifications}` ou `"indisponible"`) ; nouvelle situation mensuelle (`fftt_points` : « Points FFTT du mois » à chaque joueur classé rattaché à un compte et à ses parents, quand ses points ont changé, catégorie `championnat`, lien `/joueur/{id}` ; rien à la première lecture ; les points ne sont pas gardés, seule une empreinte l'est, réglage `situation`) ; licences validées à la FFTT depuis la veille, annoncées au bureau (`fftt_licences`, catégorie `affiliations`, lien `/admin` ; rien à la première lecture de la saison ; seule une empreinte des n° est gardée, réglage `licences`) ; fin de l'habilitation de la FFTT dans 90, 30 puis 7 jours : rappel aux admins (catégorie `securite`, lien `/admin`). Pendant la tâche, toute réponse de la FFTT de plus de 6 h est relue. Réponse en compteurs, idempotente. `503` si `TASKS_TOKEN` absente ou de moins de 32 caractères ; `401` sinon (anti-force-brute). | — |

**À quel titre un compte est prévenu** (lot 16, `qualites.py`). Un compte a souvent plusieurs rôles : le trésorier joue aussi en
équipe 3. Chaque catégorie appartient à un ou plusieurs rôles ; sans choix précis, elle est reçue tant que l'un d'eux n'est pas
coupé. Un choix fait pour une catégorie ou un canal passe devant celui du rôle.

| Catégorie | Rôles | Par défaut |
| :--- | :--- | :--- |
| `annonces` (annonces importantes), `agenda` (mes inscriptions), `sondages` | membre du club | active |
| `evenements` (chaque nouveau rendez-vous) | membre du club | coupée |
| `entrainements` (séance annulée ou déplacée ; visiteur, pour l'entraîneur) | joueur ou parent, entraîneur | active |
| `championnat` (championnat et critérium), `tournois` | joueur ou parent | active |
| `organisation` (refus, équipe à compléter, calendrier modifié, coups de main qui manquent, visiteur) | capitaine, bureau | active |
| `affiliations` (rattachement à valider, licence validée à la FFTT) | bureau | active |
| `materiel` (matériel signalé) | entraîneur, bureau | active |
| `securite` (alertes du journal, §4) | administrateur | active |
| `messages` (canaux suivis), `prives` (messages privés et groupes) | tout le monde | active |
| `mentions` | tout le monde | coupée |

Rôles : `joueur` (joueur ou parent) et `membre` pour tous ; `capitaine` d'une équipe de la saison ; `entraineur` (son rôle, ou un
membre du bureau chargé d'un créneau) ; `bureau` ; `admin`. Les canaux suivent la même règle (§10).

Sur le web, le service worker de l'app (`public/sw.js`) affiche le message `{"title", "body", "lien", "categorie", "tag"?}` et, à l'appui, passe le lien à l'app déjà ouverte ou ouvre cette adresse. Liens ouverts par l'appui sur une notification : `/?tab=feed&post={id}`, `/?tab=agenda&evt={id}` (dont les notifications `agenda`), `/canal/{id}` (canaux ; `/chat` pour les anciennes notifications), `/compte` (relance d'un dossier, rattachement validé), `/signalements` (matériel signalé), `/equipes` (équipes à compléter, calendrier), `/sondages` (nouveau sondage), `/entraide` (coup de main), `/reprise` (saison prochaine), `/essais` (visiteur), `/notifications`, `/seance/{id}` (séance annulée ou rétablie), `/seances` (fermeture), `/rencontre/{id}` (convocation, refus, changement, veille), `/dispos` (rappel de dispo), `/tournoi/{id}` (appel d'un match : « Table 3 : Léa M. », aux joueurs appelés et à l'arbitre), `/joueur/{id}` (points du mois), `/public/criterium` (critérium), `/securite` et `/admin` (alertes). L'application n'ouvre que les adresses de sa liste (`utils/push.ts`, `isSafeLink`).

---

## 15. Données de la FFTT

Source : **API Smartping 2.0 de la FFTT**, accès accordé au club le 15 décembre 2026 (lot 10). Appels dans `smartping.py`, lecture des réponses dans `fftt.py` (joueurs), `equipes_fftt.py` (championnat par équipes, lot 11), `criterium.py` (critérium fédéral, lot 12) et `suivi_fftt.py` (points du mois, lot 13), routes dans `routers/fftt.py` et `routers/championnat.py` (§8). Habilitation valable jusqu'au 15 décembre 2028. Conditions de l'accès (CGU de l'API, dossier de demande) : appels **par le serveur seulement**, avec les seuls paramètres du club (son numéro d'affiliation, les licences de ses joueurs, les identifiants renvoyés par l'API) ; réponses gardées **24 h au plus** ; **source FFTT affichée** avec la date des données ; points jamais enregistrés hors du cache.

### Configuration

| Variable (Render) | Rôle |
| :--- | :--- |
| `FFTT_ID`, `FFTT_MDP`, `FFTT_SERIE` | Identifiants de l'accès : jamais dans le code, ni dans les journaux, ni dans les réponses. Sans eux : `503` « Données FFTT non configurées sur le serveur. » (et alerte au démarrage en production). |
| `FFTT_ACTIF=0` | Coupe tout, comme l'interrupteur de l'admin. |
| `FFTT_REGISTRE=1` | Registre des licenciés tenu par l'API (§6). Usage soumis à la FFTT le 16/12/2026 : `docs/plan/17-plan-lot14.md`, §5. |
| `FFTT_INTERNE=1` | Usages internes (lot 11) : mutation, nationalité (« étranger » au sens du championnat) et grades d'arbitrage lus dans `xml_licence_b` pour les seuls contrôles du championnat, jamais affichés ni enregistrés. Usage soumis à la FFTT le 16/12/2026 : `docs/plan/17-plan-lot14.md`, §5. |
| `FFTT_ADVERSAIRES=1` | Feuilles des autres rencontres des poules du club (lot 13) : joueurs déjà alignés par le prochain adversaire. À **annoncer un mois avant** à la FFTT (le dossier ne prévoit que les feuilles du club) ; sans elle, la page de l'adversaire montre sa place et ses résultats. |
| `FFTT_URL`, `FFTT_MAX_JOUR` | Adresse de l'API (`https://www.fftt.com/mobile/pxml`) et plafond d'appels par jour (1 500). |
| `FFTT_FIN` | Fin de l'habilitation (`2028-12-15` par défaut) : rappel aux admins 90, 30 et 7 jours avant. |

Le numéro d'affiliation du club (8 chiffres, Admin › Club, `PUT /admin/club`) est indispensable : sans lui, `503` « Numéro d'affiliation du club manquant ou invalide (Admin › Club). ». Un nouveau numéro de série s'initialise une fois : `python smartping.py` dans `src/backend`, avec les variables posées.

### Appels et cache

* **Signature** : `tm` = horodatage `AAAAMMJJHHMMSSmmm` (heure de Paris), `tmc` = HMAC-SHA1 de `tm` avec pour clé le MD5 hexadécimal du mot de passe ; le mot de passe ne quitte jamais le serveur.
* **Un appel à la fois** (verrou), 0,3 s au moins entre deux, délai de 10 s, réponse de 2 Mo au plus, XML lu avec `defusedxml`. Une panne (réseau, statut HTTP, XML illisible) est relancée **une fois** 2 s après, puis plus aucun appel pendant 60 s (`503` immédiat : une FFTT en panne ne bloque pas chaque écran 20 s) ; un refus de la FFTT ne l'est jamais et s'inscrit au journal de sécurité (`fftt_refus`, alerte, sans identifiants).
* **Minimisation** : de chaque réponse, seuls les champs utilisés sont gardés (ni certificat médical, ni coordonnées ; nationalité, mutation et grades seulement avec `FFTT_INTERNE=1`) :

| Flux | Paramètre | Usage | Champs gardés |
| :--- | :--- | :--- | :--- |
| `xml_licence_b` | numéro du club | Licenciés du club et leurs points | `idlicence`, `licence`, `nom`, `prenom`, `sexe`, `cat`, `type`, `validation`, `point`, `pointm`, `apointm`, `initm` |
| `xml_joueur` | licence d'un joueur du club ou d'un invité de tournoi interne | Rangs départemental, régional, national, écart mondial du mois, classement proposé ; nom, club et points d'un invité | `licence`, `nom`, `prenom`, `club`, `point`, `valcla`, `valinit`, `apoint`, `clast`, `clpro`, `clglob`, `aclglob`, `rangdep`, `rangreg`, `clnat` |
| `xml_histo_classement` | licence | Points de chaque phase | `saison`, `phase`, `point`, `echelon`, `place` |
| `xml_partie_mysql` | licence | Parties validées (points gagnés ou perdus) | `idpartie`, `date`, `advnompre`, `advclaof`, `vd`, `pointres`, `coefchamp` |
| `xml_partie` | licence | Parties de la saison (épreuve, forfait) | `idpartie`, `date`, `nom`, `classement`, `epreuve`, `victoire`, `forfait`, `coefchamp` |
| `xml_licence_b` (usages internes) | numéro du club | Étranger, muté de la saison, grades d'arbitrage (contrôles) | en plus : `mutation`, `natio`, `arb`, `ja` (`FFTT_INTERNE=1` seulement, réponse mise en cache à part) |
| `xml_equipe` | numéro du club | Équipes du club, toutes épreuves | `idequipe`, `libequipe`, `libdivision`, `liendivision`, `idepr`, `libepr` |
| `xml_result_equ` | `D1`, `cx_poule` (lus dans `liendivision`) | Calendrier et résultats d'une poule ; avec `action=classement`, son classement | `tour` : `libelle`, `equa`, `equb`, `scorea`, `scoreb`, `lien`, `dateprevue`, `datereelle`, `heurereelle` ; `classement` : `poule`, `clt`, `equipe`, `joue`, `pts`, `numero`, `vic`, `def`, `nul`, `pf`, `pg`, `pp`, `idequipe` |
| `xml_chp_renc` | paramètres du `lien` de la rencontre | Feuille d'une rencontre jouée du club (avec `FFTT_ADVERSAIRES=1` : de toute la poule) ; bilans individuels | `resultat` : `equa`, `equb`, `resa`, `resb` ; `joueur` : `xja`, `xca`, `xjb`, `xcb` ; `partie` : `ja`, `scorea`, `jb`, `scoreb`, `detail` |
| `xml_club_detail` | numéro de l'adversaire (lu dans le calendrier) ; numéro du club (critérium) | Salle de l'adversaire ; nom du club à la FFTT | `numero`, `nom`, `nomsalle`, `adressesalle1` à `3`, `codepsalle`, `villesalle`, `latitude`, `longitude` (jamais le correspondant) |
| `xml_organisme` | `type` (la FFTT renvoie tous les organismes) | Identifiants du comité, de la ligue, de la zone et de la fédération du club | `libelle`, `id`, `code` |
| `xml_epreuve` | comité, `type=I` | Critérium fédéral de la saison (type `C`, identifiant le plus récent) | `idepreuve`, `libelle`, `typepreuve` |
| `xml_division` | organisme, épreuve, `type=I` | Divisions du critérium à chaque niveau | `iddivision`, `libelle` |
| `xml_result_indiv` | épreuve, division (repères), `action` ; `cx_tableau` (repères) | Tours d'une division (`poule`), classement d'un groupe (`classement` ; sans tableau : tous les tours joués, pour repérer le club), parties (`partie`) | `tour` : `libelle`, `lien`, `date` ; `classement` : `rang`, `nom`, `prenom`, `clt`, `club`, `points` ; `partie` : `libelle`, `vain`, `perd`, `forfait` |
| `xml_res_cla` | division (repères) | Classement général d'une division du critérium, quand la FFTT le publie | `rang`, `nom`, `clt`, `club`, `points` |

* **Cache** (table `fftt_cache`, une ligne par flux et paramètres) : une réponse de moins de 23 h est servie telle quelle ; au-delà, l'API est rappelée ; si elle est en panne, la réponse gardée sert encore jusqu'à 24 h, puis `503` « Données FFTT momentanément indisponibles : réessaie plus tard. ». Plafond du jour atteint : `503` « Données FFTT : trop d'appels aujourd'hui, réessaie demain. ». La tâche quotidienne supprime les réponses de plus de 24 h (§14) et relit celles de plus de 6 h : le lendemain, aucune page n'attend la FFTT. La poule d'une équipe dont un résultat est attendu (3 jours au plus après la rencontre) est relue après 3 h.
* **Cache seul** (`smartping.en_cache`, lot 11) : les écrans des membres et les contrôles du championnat lisent les réponses de moins de 24 h sans jamais appeler la FFTT (rien si coupé) ; la tâche du soir les renouvelle. Les pages publiques, la mise à jour du calendrier et la salle de l'adversaire appellent la FFTT si besoin.
* **Lectures groupées** (`smartping.lire_lot`, lot 13) : plusieurs réponses en une seule lecture du cache, puis un appel par réponse manquante pendant quelques secondes au plus ; la réponse dit `incomplet: true` tant qu'il en reste, et l'application redemande.
* **Lecture des équipes** (`equipes_fftt.py`) : `cle` d'une équipe = `idequipe-cx_poule` (une équipe de la coupe des vétérans joue dans deux poules) ; `division` abrégée (« R3 », « D2 », « PN »…) et `poule` (lettre ou numéro) d'après `libdivision` ; numéro et phase d'après `libequipe` (« OUROUX 1 - Phase 1 ») ; championnat `masculin` ou `feminin` d'après l'épreuve (« Championnat de France par Équipes Masculin… »), sinon autre épreuve (pages publiques seulement). Rencontre jouée : deux scores donnés et non nuls ensemble ; côté du club par `equip_id1`/`equip_id2` du lien, à défaut par le nom de l'équipe (l'ordre A/B de la feuille peut différer du calendrier) ; `equa` reçoit. Manches : écarts vus du joueur A (« -05 » → « 5-11 », « 10 » → « 12-10 »). Joueurs d'une équipe créée : 3 (10 parties au plus), 4 (14 ou 18), sinon 6. **Goal-average** (`ga`) : parties gagnées moins parties perdues dans la poule (`pg − pp`). **Ex æquo** (`egalites`, règlements sportifs I.202) : `parties` quand toutes les parties d'une rencontre sont jouées (quotient des parties gagnées et perdues dans toute la poule, I.202.2), `directe` quand une rencontre s'arrête au score acquis (rencontres entre les équipes à égalité, I.202.1), `null` si aucune des deux règles ne retrouve l'ordre de la FFTT, qui fait toujours foi.
* **Critérium fédéral** (`criterium.py`, lot 12) : organismes d'après le numéro d'affiliation (2 premiers chiffres = ligue, 2 suivants = comité ; zone d'après la ligue ; `FEDE`) ; épreuve = critérium de type `C` d'identifiant le plus élevé ; une division est **au club** si un joueur du club (colonne `club` égale au nom du club à la FFTT, sans casse ni ponctuation) figure au classement d'un de ses tours joués. **Repères** (réglage `criterium`, base) : saison, épreuve, nom du club, calendrier du comité (dates des tours de sa première division), divisions du club (identifiant, libellé abrégé, niveau, tableaux : tour, groupe, date de la saison) ; ni nom de joueur ni résultat. Parcourus (≈ 50 appels) à la première lecture de la saison, du jour d'un tour aux 3 jours suivants et chaque lundi ; une seule fois par jour. Tableau « T2 Gr1 » : tour 2, groupe 1 ; rang `999` : non classé (absent) ; points « 50E » : 50 points de critérium (la lettre, barème de la division, n'est pas gardée). `xml_res_cla` (classement général d'une division) est lu pour les divisions du club : à ce jour, la FFTT ne le remplit que pour les divisions nationales ; ailleurs, rien n'est affiché.
* **Analyse d'un joueur** (`fftt._analyse`, lot 14), d'après ses parties de la saison, hors forfaits : **perf** et **contre-perf** (victoire sur un joueur mieux classé, défaite contre un moins bien classé, au classement de la phase) ; **forme** : 10 dernières parties, victoires comparées à celles attendues au vu des points (« hausse » : une de plus au moins, « baisse » : une de moins), `null` avant 3 parties ; **bête noire** (`bete`) : adversaire qui l'a battu 2 fois au moins et plus souvent que l'inverse ; **favori** : le contraire ; bilan contre les mieux classés, de même classement, moins bien classés.
* **Chances de gagner** (`fftt.chances`, `fftt.duel`) : l'écart de points donne la chance que lui prête le barème officiel (100 points de plus : 62 %) ; il est corrigé de la forme (20 points par victoire de plus qu'attendu) et des parties entre les deux joueurs (30 points par victoire d'écart), 60 points au plus pour chacune. Estimation **calculée à l'affichage, jamais enregistrée** ; aucun point à gagner ou à perdre n'est annoncé.
* **Lecture** (`fftt.licencie`) : `points` = situation mensuelle (`pointm`), à défaut points officiels (`point`) ; `officiels` = points de la phase ; `clt` d'après les points officiels ; `progression` = mensuels − officiels ; `mois` = mensuels − ceux du mois précédent (`apointm`) ; `initiaux` = points de début de saison (`initm`), `saison` = points − initiaux ; type `T` → `competition`, `P` → `loisir`, autre (dont `A`, licence Dirigeant, qui permet la compétition) → `null`, classé ; licence validée cette saison (`validation` remplie) → joueur actif des pages publiques.

### Routes

| Méthode | Route | Rôle | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/public/joueurs` | **sans compte** | Licenciés du club dont la licence est validée cette saison, par points décroissants (sans points en dernier), puis nom et prénom : `JoueursFFTT`. |
| `GET` | `/public/joueurs/{id}` | **sans compte** | Fiche FFTT d'un licencié actif du club : `FicheFFTT`. `id` = identifiant FFTT (1 à 12 chiffres, `422` sinon), **jamais le numéro de licence**. `404` « Joueur introuvable parmi les licenciés du club. » (autre club, licence non validée). |
| `GET` | `/public/club` | **sans compte** | Le club en chiffres : effectif de la saison, joueurs par classement, plus fortes progressions : `ClubFFTT`. |
| `GET` | `/public/duel?a=&b=` | **sans compte** | « Prévoir un match » : face-à-face de deux joueurs du club (`a`, `b` : identifiants FFTT), ou d'un joueur et d'un adversaire dont on donne les points (`points=` 500 à 4500, ni gardés ni envoyés à la FFTT) : `DuelFFTT`. `422` : ni l'un ni l'autre, les deux, ou le même joueur ; `404` : joueur inconnu du club. |
| `GET` | `/public/equipes` | **sans compte** | Équipes du club de la saison (championnat par équipes d'abord, puis les autres épreuves), avec leur place, leur goal-average et leurs rencontres : `EquipesFFTT`. |
| `GET` | `/public/equipes/bilan` | **sans compte** | Bilan individuel des joueurs du club au championnat par équipes, d'après les feuilles officielles : `BilanFFTT`. Feuilles manquantes lues pendant 8 s ; `incomplet` tant qu'il en reste. |
| `GET` | `/public/equipes/doubles` | **sans compte** | Bilan des doubles du club au championnat par équipes (lot 16), d'après les mêmes feuilles : `DoublesFFTT`. Un double contre un joueur seul n'en est pas un. |
| `GET` | `/public/equipes/{cle}` | **sans compte** | Poule d'une équipe du club : `PouleFFTT` (classement avec goal-average, règle qui départage les ex æquo, rencontres par journée ; `id` seulement pour les feuilles consultables). `cle` = `idequipe-poule` (`422` sinon) ; `404` « Équipe introuvable parmi celles du club. ». |
| `GET` | `/public/equipes/{cle}/rencontres/{renc}` | **sans compte** | Feuille d'une rencontre jouée de l'équipe : `FeuilleFFTT`. Seules les rencontres du club ; les paramètres de l'appel viennent du calendrier de la FFTT, jamais de la requête. `404` sinon. |
| `GET` | `/public/equipes/{cle}/adversaire/{journee}` | **sans compte** | Adversaire d'une rencontre à venir de l'équipe : `AdversaireFFTT` (place, résultats dans la poule ; joueurs déjà alignés avec `FFTT_ADVERSAIRES=1`). `404` « Pas d'adversaire à venir pour cette journée. » (jouée, exempt). |
| `GET` | `/public/criterium` | **sans compte** | Critérium fédéral de la saison : `CriteriumFFTT` (joueurs du club tour par tour, prochain tour). Première lecture de la saison : repères parcourus sur-le-champ. Tour indisponible omis (`incomplet: true`) ; `503` si aucun ne l'est. |
| `GET` | `/public/criterium/{tableau}` | **sans compte** | Un tour joué d'une division du club : `TourCritFFTT` (classement complet du groupe, parties des seuls joueurs du club). `tableau` = 1 à 9 chiffres (`422` sinon) ; seuls les tableaux des repères, déjà joués : `404` « Tour introuvable parmi ceux joués par les joueurs du club. ». |
| `GET` | `/public/criterium/divisions/{id}` | **sans compte** | Classement général d'une division du club, si la FFTT le publie : `GeneralFFTT`. `404` sinon. |
| `GET` | `/admin/fftt` | admin | État de l'accès : `EtatFFTT`. |
| `POST` | `/admin/fftt/actualiser` | admin | Relit tout de suite licenciés, équipes, calendriers, classements et critérium, en tâche de fond. `409` : accès coupé ou non configuré ; `429` : déjà fait il y a moins d'une heure. Réponse : `EtatFFTT`. |
| `PUT` | `/admin/fftt` | admin | Interrupteur `{"coupe": true}` : coupé, plus aucun appel et le cache est vidé sur-le-champ, sans redéploiement ; `false` rétablit. Journal de sécurité `fftt_coupe` (« coupées » / « rétablies »). Réponse : `EtatFFTT`. |

```text
JoueurFFTT  = { id: str, prenom, nom, points: float|null, clt: int|null, categorie: str|null, sexe: "M"|"F"|null,
                classe: bool, progression: float|null, mois: float|null, saison: float|null }
JoueursFFTT = { club: str, source: "FFTT", maj: "AAAA-MM-JJTHH:MM:SSZ", phase: Phase, joueurs: JoueurFFTT[] }
Bilan       = { victoires: int, defaites: int }
FicheFFTT   = JoueurFFTT + { type_licence, officiels: float|null, initiaux: float|null,
                propose: int|null,             // classement que la FFTT proposerait d'après la situation du mois
                rangs: { departement, region, national: int|null, mois: int|null }|null,   // mois : places gagnées au rang mondial
                phases: [{ saison, numero, points, delta: float|null }], parties: PartieFFTT[],
                bilan: Bilan, analyse: Analyse, club, source: "FFTT", maj, incomplet: bool, phase: Phase,
                criterium: CritTour[]|null }   // tours de la saison ; null : critérium pas encore lu ou indisponible
PartieFFTT  = { date: "AAAA-MM-JJ"|null, adversaire: str, classement: str, clt: int|null, epreuve: str, victoire: bool,
                forfait: bool, validee: bool, points: float|null, coefficient: float|null,
                niveau: "mieux"|"egal"|"moins"|null, perf: "perf"|"contre"|null }
Adversaire  = { nom, clt: int|null } + Bilan
Analyse     = { perfs: int, contres: int, belle: { date, adversaire, clt, epreuve }|null,   // plus belle victoire
                attente: ({ parties: int } + Bilan)|null,   // parties pas encore dans les points du mois
                forme: ({ parties: bool[] (10 au plus, de la plus ancienne à la plus récente), ecart: float,
                          suite: { victoires: bool, nombre: int }, niveau: "hausse"|"stable"|"baisse" } + Bilan)|null,
                bete: Adversaire|null, favori: Adversaire|null, niveaux: [{ niveau } + Bilan],
                adversaires: Adversaire[] (rencontrés 2 fois au moins), epreuves: [{ epreuve } + Bilan],
                mois: [{ mois: "AAAA-MM", points: float|null } + Bilan] }
DuelFFTT    = { club, source: "FFTT", maj, incomplet, a: Cote, b: Cote|null, points: int|null,
                chances: int|null (1 à 99, celles de a), facteurs: { points: int|null, forme: int, directs: int },
                directs: [{ date, epreuve, victoire }], communs: [{ nom, clt, a: Bilan, b: Bilan }] }
Cote        = { id, nom, prenom, points, clt, categorie, bilan: Bilan, forme, perfs, contres, niveaux }
ClubFFTT    = { club, source: "FFTT", maj, phase: Phase, licencies, competition, loisir, hommes, femmes: int,
                categories: [{ libelle, joueurs }], classements: [{ clt, joueurs }], moyenne: int|null, mediane: int|null,
                progressions: { mois, progression, saison: [{ id, prenom, nom, ecart }] (5 au plus) } }
EtatFFTT    = { configure: bool, coupe: bool, registre: bool, interne: bool, adversaires: bool, appels_jour: int,
                dernier_succes: str|null, derniere_erreur: str|null, reponses: int, fin: "AAAA-MM-JJ", numero: bool }
EquipeFFTT  = { cle, libelle, epreuve, division, poule: str|null, phase: int|null, numero: int|null,
                championnat: "masculin"|"feminin"|null, rang: int|null, pts: int|null, ga: int|null, egalite: int,
                regle: "parties"|"directe"|null, equipes: int, rencontres: MatchFFTT[] }
MatchFFTT   = { id: str|null, journee, date, heure, domicile: bool, adversaire, score_pour: int|null, score_contre: int|null }
EquipesFFTT = { club, source: "FFTT", maj, equipes: EquipeFFTT[] }
PouleFFTT   = { club, source: "FFTT", maj, cle, libelle, epreuve, division, poule, phase, numero,
                classement: LignePoule[], egalites: Egalite[],
                rencontres: [{ id: str|null, journee, date: "AAAA-MM-JJ"|null, heure: "HH:MM"|null, a, b,
                               score_a: int|null, score_b: int|null, club: "a"|"b"|null }] }
LignePoule  = { rang, equipe, joue, pts, vic, nul, def, pf, pg, pp, ga: int|null, club: bool }
Egalite     = { pts: int, equipes: str[], regle: "parties"|"directe"|null }   // équipes au même total de points
BilanFFTT   = { club, source: "FFTT", maj, feuilles: int, lues: int, incomplet: bool, equipes: [{ cle, libelle, … }],
                joueurs: [{ id: str|null, nom } + Compte + { equipes: [{ cle } + Compte] }] }
Compte      = { rencontres, victoires, defaites, doubles_v, doubles_d, perfs: int }
DoublesFFTT = { club, source: "FFTT", maj, feuilles: int, lues: int, incomplet: bool,
                equipes: [{ cle, libelle, … , doubles_v, doubles_d, simples_v, simples_d,
                            serrees: [{ journee, adversaire, score_pour, score_contre, gagnes, perdus }] }],   // à un double près
                paires: [{ joueurs: [{ id: str|null, nom }],
                           equipes: [{ cle, victoires, defaites, manches_g, manches_p, attendues: float }] }] }
                // attendues : manches qu'annonçaient les points des joueurs, à comparer à manches_g
AdversaireFFTT = MatchFFTT + { club, source: "FFTT", maj, equipe: {cle, …}, rang: LignePoule (sans club)|null, equipes: int,
                   nous: { rang, pts, ga }|null, resultats: MatchFFTT[], incomplet: bool,
                   joueurs: [{ nom, points: int|null, rencontres: int }]|null }   // null sans FFTT_ADVERSAIRES=1
FeuilleFFTT = { club, source: "FFTT", maj, equipe: {cle, libelle, epreuve, division, poule, phase, numero}, journee, date,
                a, b, score_a, score_b, joueurs: [{ a, a_points: int|null, b, b_points: int|null }],
                parties: [{ a, b, vainqueur: "a"|"b"|null, manches: ["11-7", "5-11", …] }] }
CritTour    = { tour: int, date: "AAAA-MM-JJ"|null, tableau: str, groupe: str|null, division: str,
                niveau: "Comité"|"Ligue"|"Zone"|"National", rang: int|null, points: int|null }   // rang null : non classé
CritProchain = { tour: int, dates: [{ niveau, date: "AAAA-MM-JJ" }] }   // par date, puis du niveau le plus haut
CriteriumFFTT = { club, source: "FFTT", maj: str|null, saison: "AAAA-AAAA", prochain: CritProchain|null, incomplet: bool,
                  joueurs: [{ id: str|null, nom, prenom, tours: CritTour[] }],   // id : fiche FFTT (licencié actif, sans homonyme)
                  generaux: [{ division: id, libelle, niveau, joueurs: [{ rang, nom, points }] }] }
GeneralFFTT = { club, source: "FFTT", maj, division, niveau,
                classement: [{ rang: int|null, nom, prenom, clt: int|null, club, points: int|null, du_club: bool, id: str|null }] }
TourCritFFTT = { club, source: "FFTT", maj, tour, groupe, date, division, niveau,
                 classement: [{ rang: int|null, nom, prenom, clt: int|null, club, points: int|null, du_club: bool, id: str|null }],
                 parties: [{ phase, vainqueur, perdant, forfait: bool, club: "vainqueur"|"perdant" }] }
```

* **`maj`** : réception de la liste des licenciés (UTC), affichée « Source : FFTT, données du … ».
* **Noms** : la FFTT envoie souvent « NOM Prénom » d'un bloc (feuilles, adversaires, parties du critérium) ; l'API répond « Prénom NOM », doubles compris (« Jean DUPONT et Anne LE GOFF »), et laisse tel quel un nom impossible à découper (`fftt.prenom_nom`).
* **`saison`** : points gagnés depuis le début de la saison (`points − initiaux`). **`phases`** : toutes les phases connues de la FFTT, avec l'écart à la précédente. **`parties`** : celles de la saison, les plus récentes d'abord ; `points` (gagnés ou perdus) une fois la partie validée par la FFTT ; le préfixe d'épreuve (`FED_`…) est retiré ; jamais l'identifiant d'un adversaire. **`bilan`** : forfaits exclus.
* **`incomplet`** : `true` si l'un des 4 flux de la fiche est indisponible (la partie concernée est vide) ; la fiche reste servie.
* Critérium : joueurs triés par leur dernier tour (le plus récent, puis le niveau, puis la place) ; `id` de fiche seulement pour un joueur du club. Dans un tour, les autres joueurs du groupe n'ont que nom, prénom, club, classement FFTT, place et points.
* Pages des équipes : `maj` = la plus ancienne réception des données affichées ; ni numéro de club, ni numéro de licence. Une page publique appelle la FFTT si son cache est vieux (23 h).
* Ces pages ne montrent que des données sportives publiques : ni numéro de licence, ni assiduité, ni coordonnées. Les limites de débit communes s'appliquent (§1).
* `503` (non configuré, coupé, en panne, plafond, numéro manquant) : `{"detail": "<message>"}`, affiché tel quel par l'application.
