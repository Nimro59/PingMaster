# Référence de l'API REST

| | |
| :--- | :--- |
| **Fichiers sources** | `src/backend/api.py` (application FastAPI), `src/backend/routers/` (un routeur par domaine), `src/backend/securite.py` (jetons, rôles, mots de passe), `src/backend/comptes.py` (profil, club, rattachements), `src/backend/fftt.py` (barème des points) |
| **Version** | 1.2.0 |
| **URL de production** | `https://pingmaster-api.onrender.com` (définie dans `src/mobile-app/constants/config.ts`) |
| **Documentation interactive** | `/docs` (Swagger UI) et `/redoc`, générées automatiquement par FastAPI (bouton « Authorize » pour saisir un jeton) |
| **Dernière mise à jour** | 7 novembre 2026 |

## Sommaire

1. [Conventions](#1-conventions)
2. [Service](#2-service)
3. [Comptes et authentification](#3-comptes-et-authentification)
4. [Club et administration](#4-club-et-administration)
5. [Joueurs et classement interne](#5-joueurs-et-classement-interne)
6. [Présences et assiduité](#6-présences-et-assiduité)
7. [Vie du club : vestiaire et agenda](#7-vie-du-club--vestiaire-et-agenda)
8. [Messagerie](#8-messagerie)
9. [Tournois internes](#9-tournois-internes)
10. [Scores en direct](#10-scores-en-direct)
11. [Correspondance écrans de l'application ↔ routes](#11-correspondance-écrans-de-lapplication--routes)

---

## 1. Conventions

### Format

Toutes les requêtes et réponses sont en JSON (`Content-Type: application/json`). Les booléens sont de vrais booléens JSON (`true` / `false`).

### Authentification

* **Routes publiques** : `GET /`, `POST /auth/inscription`, `POST /auth/connexion` (ainsi que `/docs`, `/redoc`, `/openapi.json`). **Toutes les autres routes exigent un jeton.**
* **En-tête** : `Authorization: Bearer <jeton>`.
* **Jeton** : JWT signé HS256 avec la variable d'environnement `JWT_SECRET`, valable **30 jours**. Contenu : `{"sub": "<id du compte>", "ver": <jeton_version>, "exp": <expiration>}`. Il est délivré par `POST /auth/inscription`, `POST /auth/connexion` et renouvelé par `POST /moi/mdp`.
* **Jeton refusé (401)** s'il est absent, mal formé, mal signé ou expiré, si le compte n'existe plus ou est désactivé, ou si `ver` ne correspond plus à `utilisateurs.jeton_version`. Cette version augmente lors d'un changement de mot de passe, d'un mot de passe temporaire ou d'une désactivation : toutes les sessions ouvertes du compte sont alors déconnectées.
* **Mot de passe temporaire** : tant que le compte a `doit_changer_mdp = true`, toute route authentifiée répond `403` « Change ton mot de passe temporaire avant de continuer. », sauf `GET /moi`, `POST /moi/mdp` et `GET /club`.
* L'application renvoie à l'écran de connexion sur **tout 401 en dehors de `/auth/*`**. C'est pourquoi un mauvais mot de passe saisi sur une route `/moi…` répond `400`, jamais `401`.

### Rôles

Un compte a un rôle, dans cet ordre : `membre` < `entraineur` < `bureau` < `admin`. La colonne **Rôle** des tableaux indique le rôle **minimal** requis. Un rôle insuffisant répond `403` avec `{"detail": "Action réservée : entraîneur."}` (ou `bureau.`, `admin.`). Le rôle de « capitaine » d'équipe arrivera au lot 5.

### Club

Chaque compte appartient à un club (`club_id`, toujours `1` aujourd'hui : l'application ne sert que le club J.S. Ouroux TT). Toutes les lectures sont **filtrées sur le club du compte** et toute ligne créée reçoit **son `club_id`**. Aucune route ne prend de `club_id` en paramètre.

### Erreurs

Une erreur renvoie un code HTTP et un objet `{"detail": "message lisible"}`, que l'application affiche directement.

| Code | Signification |
| :--- | :--- |
| `400` | Requête incohérente (score à égalité, licence déjà existante, code club invalide, mot de passe actuel incorrect…) |
| `401` | Uniquement : jeton absent / invalide / expiré / périmé, compte inconnu ou désactivé derrière un jeton, ou échec de connexion (`POST /auth/connexion`) |
| `403` | Rôle insuffisant ou action non autorisée (ex. pointer pour un licencié non rattaché, modifier le direct d'un autre membre), mot de passe temporaire à changer, compte désactivé à la connexion |
| `404` | Ressource introuvable (joueur, tournoi, match, compte, rattachement) — y compris une ressource d'un autre club |
| `409` | Conflit (e-mail déjà utilisé, inscriptions closes, licencié déjà rattaché, dernier administrateur, pointage déjà corrigé par l'encadrement…) |
| `422` | Corps de requête invalide (champ manquant, mauvais type, longueur) — validation automatique Pydantic |
| `429` | Trop de tentatives de connexion ou de code club (voir §3) |

### Dates

* Les horodatages historiques (`date` des annonces, messages, tournois) sont en UTC au format ISO 8601.
* Les horodatages des comptes (`cree_le`, `derniere_connexion` des comptes et des rattachements) sont renvoyés sous forme de **chaîne** (ex. `"2026-11-07 18:42:10"`, avec les microsecondes sous PostgreSQL) ou `null`.
* Les dates d'événements sont stockées au format `AAAA-MM-JJ` (une date saisie en `JJ-MM-AAAA` est convertie automatiquement).
* La date d'un pointage (`POST /presences`) doit être une date valide au format `AAAA-MM-JJ` (sinon `422`).

---

## 2. Service

| Méthode | Route | Rôle | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/` | public | État du serveur : `{"status": "online", "version": "1.2.0", "base": "PostgreSQL"}` (ou `"SQLite"` en local). Utilisée par l'application pour l'indicateur de connexion. |

---

## 3. Comptes et authentification

### Types renvoyés

```text
Club    = { id, nom, numero_affiliation: str|null, ville: str|null, salle_nom: str|null, salle_adresse: str|null }
Lien    = { id, joueur_id, nom, prenom, lien: "moi"|"enfant", statut: "en_attente"|"valide"|"refuse" }
Moi     = { id, email, prenom, nom, role, doit_changer_mdp: bool, club: Club, joueurs: Lien[], equipes: [] }
Session = { jeton: str, utilisateur: Moi }
```

Dans `Lien`, `nom` et `prenom` sont ceux du **licencié** rattaché. `equipes` reste vide jusqu'au lot 5. Aucun hash (mot de passe, code club) n'est jamais renvoyé.

### Routes

| Méthode | Route | Rôle | Corps | Réponse |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/auth/inscription` | public | `{"email": "lea@exemple.fr", "mdp": "8 caractères min.", "prenom": "Léa", "nom": "Martin", "code_club": "…", "consentement": true}` | `Session` |
| `POST` | `/auth/connexion` | public | `{"email": "lea@exemple.fr", "mdp": "…"}` | `Session` |
| `GET` | `/moi` | membre | — | `Moi` |
| `PATCH` | `/moi` | membre | `{"prenom"?: "…", "nom"?: "…"}` | `Moi` |
| `POST` | `/moi/mdp` | membre | `{"ancien": "…", "nouveau": "8 caractères min."}` | `{"jeton": "…"}` |
| `POST` | `/moi/joueurs` | membre | `{"joueurs": [{"joueur_id": 12, "lien": "moi"}, {"joueur_id": 31, "lien": "enfant"}]}` | `Moi` |
| `DELETE` | `/moi/joueurs/{lien_id}` | membre | — | `Moi` |
| `DELETE` | `/moi` | membre | `{"mdp": "…"}` | `{"status": "supprimé"}` |

**`POST /auth/inscription`** — contrôles dans cet ordre :

1. limitation des tentatives (`429`, voir plus bas) ;
2. `consentement` doit valoir `true` : sinon `400` « Tu dois accepter la politique de confidentialité. » (la date est enregistrée dans `consenti_le`) ;
3. e-mail débarrassé de ses espaces, mis en minuscules, format vérifié (`400` « Adresse e-mail invalide. ») ;
4. **code club** :
   * le club n'a pas encore de code : seul l'e-mail défini par `ADMIN_EMAIL` peut s'inscrire (démarrage), sans code, et seulement si le club n'a **aucun administrateur actif** ; tout autre cas reçoit `400` « Le club n'a pas encore ouvert les inscriptions. » ;
   * le club a un code : il est exigé de **tous**, y compris `ADMIN_EMAIL` ; un code faux reçoit `400` « Code club invalide. » et compte comme une tentative échouée. Le code est comparé sans tenir compte de la casse ni des espaces autour ;
5. e-mail déjà inscrit : `409` « Un compte existe déjà avec cet e-mail. ».

Le compte est créé dans le club 1 avec le rôle `admin` si son e-mail est `ADMIN_EMAIL` (comparaison sans casse) **et** que le club n'a encore aucun administrateur actif, `membre` dans tous les autres cas (un admin en place peut ensuite le nommer admin). Limites : `mdp` 8 à 128 caractères, `prenom` et `nom` 1 à 60 caractères (espaces autour retirés), e-mail 254 caractères au plus (au-delà : `422`).

**`POST /auth/connexion`** — e-mail inconnu ou mauvais mot de passe : `401` « E-mail ou mot de passe incorrect. » (même message, même durée de réponse) ; compte désactivé (bon mot de passe) : `403` « Ce compte est désactivé. ». La connexion met à jour `derniere_connexion`. Secours : si le club n'a plus **aucun administrateur actif**, la connexion du compte `ADMIN_EMAIL` le repasse en `admin` ; tant qu'un admin actif existe, son rôle n'est pas modifié.

**Limitation des tentatives** — deux compteurs, en mémoire du serveur (remis à zéro au redémarrage) :

* **par adresse IP** (connexion et inscription) : en-tête `True-Client-IP`, sinon `CF-Connecting-IP` (tous deux posés par Cloudflare, devant Render, et non modifiables par le client) ; à défaut (développement local), la première valeur de `X-Forwarded-For`, sinon l'adresse du client ;
* **par compte** (connexion seulement) : l'e-mail normalisé (sans espaces autour, en minuscules), qu'il existe ou non, quelle que soit l'adresse IP.

Après **10 échecs en 15 minutes** sur l'un des deux (mauvaise connexion ; mauvais code club pour l'adresse IP), `POST /auth/connexion` et `POST /auth/inscription` répondent `429` « Trop de tentatives. Réessaie dans quelques minutes. », **avant** toute vérification des identifiants. Le blocage d'un compte ne gêne ni les autres comptes ni les inscriptions. La mémoire est bornée (5 000 compteurs : les compteurs expirés sont retirés d'abord, puis les plus anciens).

**`POST /moi/mdp`** — mauvais `ancien` : `400` « Mot de passe actuel incorrect. ». En cas de succès : nouveau mot de passe enregistré, `doit_changer_mdp` remis à `false`, `jeton_version` augmentée (les autres appareils sont déconnectés) et un **nouveau jeton** est renvoyé pour l'appareil courant.

**`POST /moi/joueurs`** — demande de rattachement à un ou plusieurs licenciés (1 à 20 par demande), **tout ou rien** :

* le licencié doit exister, être actif et appartenir au club du compte : sinon `404` « Licencié introuvable. » ;
* licencié déjà rattaché au compte (lien non refusé), ou présent deux fois dans la demande : `409` ;
* lien `moi` : un seul lien `moi` non refusé par compte (`409`), et `409` « Ce licencié est déjà rattaché à un autre compte. » si un autre compte a déjà un lien `moi` **validé** vers ce licencié ;
* lien `enfant` : plusieurs parents peuvent demander le même enfant ;
* statut : `en_attente`, ou directement `valide` si le demandeur est `bureau` ou `admin` ; redemander un lien `refuse` le remet `en_attente`.

**`DELETE /moi/joueurs/{lien_id}`** — retire un rattachement du compte (`404` s'il n'appartient pas au compte).

**`DELETE /moi`** (suppression du compte, RGPD) — mauvais mot de passe : `400` ; dernier administrateur actif : `409` « Tu es le seul administrateur : nomme un autre admin avant de supprimer ton compte. ». Effets : rattachements du compte supprimés, annonces et messages du compte anonymisés (`auteur` = « Ancien membre », `auteur_id` = `null`), compte supprimé. Les fiches licenciés (`joueurs`) sont conservées. L'e-mail peut ensuite servir à une nouvelle inscription.

---

## 4. Club et administration

| Méthode | Route | Rôle | Corps / paramètres | Réponse |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/club` | membre | — | `Club` |
| `GET` | `/admin/utilisateurs` | admin | — | `Compte[]`, triés par nom puis prénom |
| `PATCH` | `/admin/utilisateurs/{id}` | admin | `{"role"?: "entraineur", "actif"?: false}` | `Compte` |
| `POST` | `/admin/utilisateurs/{id}/mdp-temporaire` | admin | — | `{"mdp_temporaire": "Ab3kPq7xYz"}` |
| `GET` | `/admin/rattachements` | bureau | `?statut=en_attente` (défaut), `valide`, `refuse` ou `tous` | `Rattachement[]` |
| `POST` | `/admin/rattachements/{id}/valider` | bureau | `{"accepte": true}` | `{"statut": "valide"}` ou `{"statut": "refuse"}` |
| `GET` | `/admin/club` | admin | — | `Club` + `{"code_defini": bool}` |
| `PUT` | `/admin/club` | admin | `{"nom": "J.S. Ouroux TT", "numero_affiliation"?: "…", "ville"?: "…", "salle_nom"?: "…", "salle_adresse"?: "…"}` | `Club` |
| `POST` | `/admin/club/code` | admin | `{"code": "6 caractères min."}` | `{"status": "ok"}` |

```text
Compte       = { id, email, prenom, nom, role, actif: bool, cree_le: str, derniere_connexion: str|null, joueurs: Lien[] }
Rattachement = { id, utilisateur_id, utilisateur: "Prénom Nom", email, joueur_id, joueur: "Prénom Nom",
                 licence: str|null, lien, statut, cree_le: str }
```

* **`PATCH /admin/utilisateurs/{id}`** : `role` parmi `membre`, `entraineur`, `bureau`, `admin` (autre valeur : `422`). Une modification qui ne laisserait **aucun administrateur actif** répond `409` « Il doit rester au moins un administrateur actif. ». Désactiver un compte augmente sa `jeton_version` (ses sessions sont fermées) ; le réactiver ne rouvre pas les anciennes sessions.
* **`POST …/mdp-temporaire`** : mot de passe de 10 caractères (lettres et chiffres, sans `0`, `O`, `1`, `l`, `I`), à transmettre au membre. Le compte passe `doit_changer_mdp = true` et ses sessions sont fermées ; jusqu'au changement (`POST /moi/mdp`), seules `GET /moi`, `POST /moi/mdp` et `GET /club` lui répondent (voir §1), et l'application lui demande de choisir un nouveau mot de passe.
* **`POST /admin/rattachements/{id}/valider`** : enregistre `valide_par` et `valide_le`. Accepter un lien `moi` répond `409` si un **autre** lien `moi` validé existe déjà pour ce licencié (« Ce licencié est déjà rattaché à un autre compte. ») ou si le compte demandeur a déjà un autre lien `moi` validé (« Ce compte est déjà rattaché à son propre licencié. », cas d'une ancienne demande refusée puis ré-acceptée).
* **`PUT /admin/club`** remplace toutes les informations : `nom` obligatoire (1 à 80 caractères), autres champs facultatifs (200 caractères au plus, chaîne vide ou absente = `null`).
* **`POST /admin/club/code`** : le code (6 à 64 caractères) est stocké **haché** (bcrypt, sans tenir compte de la casse) et n'est jamais renvoyé ; l'ancien code cesse aussitôt de fonctionner.

---

## 5. Joueurs et classement interne

| Méthode | Route | Rôle | Description | Corps / paramètres |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/joueurs` | membre | Licenciés **actifs** du club, triés par points décroissants. Champs : `id`, `licence`, `nom`, `prenom`, `points`, `club`, `sexe`, `categorie`, `type_licence`, `actif`. | — |
| `GET` | `/joueur/{nom}` | membre | Recherche d'un licencié actif du club par nom (insensible à la casse, correspondance partielle). Mêmes champs. | `nom` dans l'URL |
| `POST` | `/joueur/ajouter` | bureau | Ajoute un licencié au club. Licence facultative mais unique. `club` vaut par défaut le nom du club (table `club`). | `{"licence": "7114492", "nom": "MORIN", "prenom": "Gabriel", "points": 620, "sexe"?: "M", "categorie"?: "S", "type_licence"?: "traditionnelle"}` (`type_licence` : `traditionnelle`, `promotionnelle` ou `loisir`) |
| `POST` | `/match` | entraineur | Enregistre un match libre (amical) entre deux licenciés actifs du club et met à jour leur **classement interne** selon le barème FFTT. | `{"nom_gagnant": "MORIN", "prenom_gagnant": "Gabriel", "nom_perdant": "MARTIN", "prenom_perdant": "Hugo"}` |
| `GET` | `/joueur/{id}/historique` | membre | Statistiques d'un licencié du club à partir de ses matchs libres : bilan, taux de victoire, meilleure performance, plus grosse contre-performance et courbe de progression. | `id` dans l'URL |

> **Classement interne ≠ points officiels.** Les points modifiés par `POST /match` sont ceux de la base PingMaster. Ils servent à animer la vie du club (matchs amicaux, défis) et n'ont aucune valeur officielle : seuls les résultats de compétitions homologuées font évoluer les points FFTT d'un licencié.

**Barème appliqué** (grille FFTT, coefficient 1). Une victoire est « normale » si le vainqueur avait autant ou plus de points que le perdant, « anormale » (performance) dans le cas contraire.

| Écart de points | Victoire normale | Défaite normale | Victoire anormale | Défaite anormale |
| :--- | :---: | :---: | :---: | :---: |
| 0 à 24 | +6 | −5 | +6 | −5 |
| 25 à 49 | +5,5 | −4,5 | +7 | −6 |
| 50 à 99 | +5 | −4 | +8 | −7 |
| 100 à 149 | +4 | −3 | +10 | −8 |
| 150 à 199 | +3 | −2 | +13 | −10 |
| 200 à 299 | +2 | −1 | +17 | −12,5 |
| 300 à 399 | +1 | −0,5 | +22 | −16 |
| 400 à 499 | +0,5 | 0 | +28 | −20 |
| 500 et plus | 0 | 0 | +40 | −29 |

Exemple de réponse de `POST /match` (620 pts bat 696 pts : écart de 76, victoire anormale) :

```json
{
  "message": "Match enregistré avec succès !",
  "details": {
    "gagnant": "Gabriel MORIN (620.0 -> 628.0)",
    "perdant": "Hugo MARTIN (696.0 -> 689.0)",
    "points_echanges": 8.0,
    "points_perdus": 7.0
  }
}
```

Exemple de réponse de `GET /joueur/1/historique` :

```json
{
  "stats": { "total_matchs": 1, "victoires": 1, "defaites": 0, "ratio": 100, "best_perf": 8.0, "worst_contre": 0.0 },
  "courbe": [ { "match": "Victoire", "points": 620.0 }, { "match": "Actuel", "points": 628.0 } ]
}
```

---

## 6. Présences et assiduité

| Méthode | Route | Rôle | Description | Corps |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/presences` | membre (voir règle) | Pointe un licencié pour une séance. Un seul pointage par licencié et par jour : un nouvel envoi met à jour le statut existant. | `{"joueur_id": 1, "date": "2026-10-28", "statut": "present"}` (`statut` : `present` par défaut, ou `absent` ; autre valeur ou date invalide : `422`) |
| `GET` | `/stats/assiduite` | membre | Taux de présence par licencié du club (séances pointées, présences, pourcentage). | — |

**Règle de pointage** :

* un `membre` ne pointe que pour les licenciés rattachés à son compte avec le statut `valide` (lui-même, ses enfants) ; sinon `403` « Tu ne peux pointer que pour toi ou tes enfants rattachés. » ;
* il ne pointe que la **présence du jour** : `statut` `present` et date du jour en UTC (celle qu'envoie l'application), à un jour près pour les décalages d'horloge ; sinon `403` « Tu ne peux pointer que ta présence du jour : l'encadrement corrige le reste. » ;
* il ne remplace pas un pointage du même jour dont le statut est différent (une correction de l'encadrement) : `409` « Ce pointage a déjà été corrigé par l'encadrement. » ; renvoyer `present` sur un pointage `present` est sans effet ;
* à partir d'`entraineur`, on pointe et on corrige pour n'importe quel licencié du club, à n'importe quelle date.

Licencié inconnu du club : `404`.

Exemple de réponse de `GET /stats/assiduite` :

```json
[ { "joueur_id": 1, "nom": "Gabriel MORIN", "total": 12, "present": 10, "pourcentage": 83 } ]
```

---

## 7. Vie du club : vestiaire et agenda

| Méthode | Route | Rôle | Description | Corps |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/vestiaire` | membre | Annonces du club, de la plus récente à la plus ancienne (avec `auteur` et `auteur_id`). | — |
| `POST` | `/vestiaire` | entraineur | Publie une annonce. **L'auteur est le compte connecté** (« Prénom Nom ») : un champ `auteur` envoyé est ignoré. | `{"titre": "Match ce week-end", "contenu": "Rendez-vous 13h30 à la salle.", "type": "info"}` |
| `GET` | `/evenements` | membre | Agenda du club, trié par date puis heure. | — |
| `POST` | `/evenements` | entraineur | Ajoute un événement. | `{"titre": "Entraînement dirigé", "date": "03-11-2026", "heure": "19:00", "type": "entrainement", "lieu": "Salle"}` |

Types d'événements utilisés par l'application : `entrainement`, `match`, `reunion`.

---

## 8. Messagerie

| Méthode | Route | Rôle | Description | Corps |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/chat` | membre | Envoie un message dans le salon du club du compte. **Auteur et club viennent du compte** (champs `auteur` / `club_id` envoyés ignorés). Espaces autour retirés. | `{"contenu": "Table 3 libre !"}` (1 à 2 000 caractères) |
| `GET` | `/chat` | membre | Les **50 derniers** messages du club, du plus ancien au plus récent : `[{"id", "club_id", "auteur", "auteur_id", "contenu", "date"}]` (`auteur_id` : `null` pour un ancien membre). | — |

`GET /chat` **remplace** l'ancienne route `GET /chat/{club_id}` (supprimée, `404`). L'application interroge cette route toutes les 2 secondes lorsque l'écran de discussion est ouvert (`POLL.chat`).

---

## 9. Tournois internes

Cycle de vie d'un tournoi : `inscription` → `poules` → `tableau` → `termine`. Le détail des algorithmes est décrit dans [algorithme_tournoi.md](algorithme_tournoi.md). Un tournoi inexistant ou d'un autre club répond `404` sur toutes les routes.

| Méthode | Route | Rôle | Description | Règles |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/tournois` | entraineur | Crée un tournoi. | `{"nom": "Tournoi d'automne", "nb_tables": 4}` — renvoie `{"id": 1, ...}` |
| `GET` | `/tournois` | membre | Tournois du club (le plus récent d'abord) avec leur statut. | — |
| `POST` | `/tournois/inscription` | membre (voir règle) | Inscrit un licencié du club **ou** un joueur invité. | `{"tournoi_id": 1, "joueur_id": 3, "points": 620}` ou `{"tournoi_id": 1, "nom_invite": "Léa D.", "points": 900}`. Refus si inscriptions closes (`409`), licencié déjà inscrit (`409`) ou licencié inconnu du club (`404`). |
| `GET` | `/tournois/{id}/participants` | membre | Inscrits triés par points décroissants : `[{"id", "joueur_id", "nom", "points"}]` (`joueur_id` : `null` pour un invité). | — |
| `POST` | `/tournois/{id}/generation` | entraineur | Répartit les inscrits en poules de 3 ou 4 (serpentin) et génère toutes les rencontres (round-robin). Statut → `poules`. | Minimum 2 inscrits. Uniquement depuis le statut `inscription`. |
| `POST` | `/tournois/match` | entraineur | Enregistre le score d'un match (poule ou tableau). En tableau, le vainqueur est qualifié automatiquement pour le tour suivant. | `{"match_id": 12, "score1": 3, "score2": 1}`. Égalité refusée. Correction possible tant que le match suivant n'est pas joué. |
| `POST` | `/tournois/{id}/cloture-poules` | entraineur | Clôt les poules (2 qualifiés par poule) et génère le tableau final avec exempts. Statut → `tableau`. | Tous les matchs de poule doivent être joués. |
| `GET` | `/tournois/{id}/poules` | membre | Structure complète : poules (joueurs **classés**, matchs) et tableau final. | Clés `A`, `B`… et `Tableau` |

**Règle d'inscription** : un `membre` n'inscrit que des licenciés rattachés à son compte avec le statut `valide` (lui-même, ses enfants) et jamais d'invité ; sinon `403` « Tu ne peux inscrire que toi ou tes enfants rattachés. ». À partir d'`entraineur`, toute inscription est possible.

**Points de départ** (placement en poule et têtes de série) : pour un licencié, ce sont les points de sa fiche (`joueurs.points`, arrondis à l'entier), quel que soit le demandeur ; le champ `points` envoyé n'est utilisé que pour un invité (500 par défaut).

Exemple de réponse de `GET /tournois/1/poules` (extrait, 6 joueurs en 2 poules) :

```json
{
  "A": {
    "joueurs": [
      { "id": 1, "nom": "Invité 1", "points": 1200, "rang": 1 },
      { "id": 4, "nom": "Invité 4", "points": 700, "rang": 2 },
      { "id": 5, "nom": "Invité 5", "points": 650, "rang": 3 }
    ],
    "matchs": [
      { "id": 1, "j1": "Invité 4", "j2": "Invité 5", "s1": 3, "s2": 1, "termine": true, "tour": "1" }
    ]
  },
  "Tableau": {
    "joueurs": [],
    "matchs": [
      { "id": 7, "j1": "Invité 1", "j2": "Invité 3", "s1": 0, "s2": 0, "termine": false, "tour": "1/2" },
      { "id": 8, "j1": "Invité 2", "j2": "Invité 4", "s1": 0, "s2": 0, "termine": false, "tour": "1/2" }
    ]
  }
}
```

* `tour` vaut le numéro de tour (`"1"`, `"2"`…) pour les poules, et `1/16`, `1/8`, `1/4`, `1/2` ou `Finale` pour le tableau.
* Un adversaire absent (exempt) est affiché avec le libellé `"Exempté"` ; le match est déjà terminé (3-0) et ne peut pas être saisi.

---

## 10. Scores en direct

| Méthode | Route | Rôle | Description | Corps |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/lives` | membre | Matchs du club diffusés en direct (`club`) et bloc international (`wtt`). | — |
| `POST` | `/lives/update` | membre (voir règle) | Crée ou met à jour un match en direct (points, sets, service). | `{"match_id": "abc", "joueur1": "Gabriel", "joueur2": "Hugo", "score1": 7, "score2": 5, "set1": 1, "set2": 0, "service": 1}` (`match_id` 1 à 64 caractères, `joueur1` / `joueur2` 80 au plus, `service` 1 ou 2) |
| `DELETE` | `/lives/{match_id}` | membre (voir règle) | Arrête la diffusion d'un match. | — |

* **Règle** : le compte qui a démarré un direct le met à jour et l'arrête ; un autre `membre` reçoit `403` « Ce direct est tenu par un autre membre. ». À partir d'`entraineur`, on peut modifier ou arrêter n'importe quel direct (le direct reste à son compte d'origine). Les réponses de `GET /lives` ne contiennent pas ce compte.
* **20 directs au plus par club** : en démarrer un de plus retire celui qui a été démarré le plus tôt.
* Les directs sont conservés **en mémoire** sur le serveur, séparément pour chaque club : c'est volontaire (données éphémères), mais ils disparaissent au redémarrage du serveur.
* Le bloc `wtt` est **vide par défaut**. Aucune source de résultats internationaux n'est branchée ; des données de démonstration anonymes peuvent être activées en développement avec la variable d'environnement `WTT_DEMO=1`.
* L'application interroge `/lives` toutes les 3 secondes (`POLL.live`).

---

## 11. Correspondance écrans de l'application ↔ routes

| Écran / composant mobile | Hook | Routes appelées |
| :--- | :--- | :--- |
| Bienvenue (connexion, inscription) et session | `useSession` | `POST /auth/connexion`, `POST /auth/inscription`, `GET /moi` |
| « Qui es-tu ? » et Réglages → Mon compte | `useCompte` | `GET /joueurs`, `POST /moi/joueurs`, `DELETE /moi/joueurs/{id}`, `PATCH /moi`, `DELETE /moi` |
| Changement de mot de passe | `useMdp` | `POST /moi/mdp` |
| Réglages → Administration | `useAdmin` | `GET/PATCH /admin/utilisateurs…`, `POST …/mdp-temporaire`, `GET /admin/rattachements`, `POST …/valider`, `GET/PUT /admin/club`, `POST /admin/club/code` |
| Accueil (actualités, agenda) | `useFeed` | `GET/POST /vestiaire`, `GET/POST /evenements` |
| Accueil (pointage « Je suis là ») et appel manuel | `useCheckIn`, `useAppel` | `POST /presences` |
| Stats (classement, assiduité) | `usePlayers`, `useStats` | `GET /joueurs`, `GET /stats/assiduite` |
| Profil joueur | `useHisto` | `GET /joueur/{id}/historique` |
| Saisir un match | `useMatchForm` | `GET /joueurs`, `POST /match` |
| Tournoi | `useTournoi` | toutes les routes `/tournois…` |
| Discussion | `useChat` | `GET /chat`, `POST /chat` |
| Live & arbitrage | `useLive` | `GET /lives`, `POST /lives/update`, `DELETE /lives/{id}` |
| Indicateur serveur | `useServer` | `GET /` |

Toutes ces routes, sauf `GET /` et `/auth/*`, sont appelées avec l'en-tête `Authorization` ajouté par `useApi.ts`.
