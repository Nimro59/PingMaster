# Référence de l'API REST

| | |
| :--- | :--- |
| **Fichier source** | `src/backend/api.py` (FastAPI) |
| **Version** | 1.1.0 |
| **URL de production** | `https://pingmaster-api.onrender.com` (définie dans `src/mobile-app/constants/config.ts`) |
| **Documentation interactive** | `/docs` (Swagger UI) et `/redoc`, générées automatiquement par FastAPI |
| **Dernière mise à jour** | 28 octobre 2026 |

## Sommaire

1. [Conventions](#1-conventions)
2. [Service](#2-service)
3. [Joueurs et classement interne](#3-joueurs-et-classement-interne)
4. [Présences et assiduité](#4-présences-et-assiduité)
5. [Vie du club : vestiaire et agenda](#5-vie-du-club--vestiaire-et-agenda)
6. [Messagerie](#6-messagerie)
7. [Tournois internes](#7-tournois-internes)
8. [Scores en direct](#8-scores-en-direct)
9. [Correspondance écrans de l'application ↔ routes](#9-correspondance-écrans-de-lapplication--routes)

---

## 1. Conventions

* **Format :** toutes les requêtes et réponses sont en JSON (`Content-Type: application/json`).
* **Erreurs :** une erreur renvoie un code HTTP et un objet `{"detail": "message lisible"}`. L'application mobile affiche directement ce message à l'utilisateur.

| Code | Signification |
| :--- | :--- |
| `400` | Requête incohérente (ex. score à égalité, inscription vide, licence déjà existante) |
| `404` | Ressource introuvable (joueur, tournoi, match) |
| `409` | Action impossible dans l'état actuel (ex. inscriptions closes, match suivant déjà joué) |
| `422` | Corps de requête invalide (champ manquant ou mauvais type) — validation automatique Pydantic |

* **Dates :** les horodatages (`date` des annonces, messages, tournois) sont en UTC au format ISO 8601. Les dates d'événements sont stockées au format `AAAA-MM-JJ` (une date saisie en `JJ-MM-AAAA` est convertie automatiquement).
* **Authentification :** aucune à ce stade (voir [Limites connues](architecture_bdd.md#6-limites-connues-et-évolutions-prévues)).

---

## 2. Service

| Méthode | Route | Description |
| :--- | :--- | :--- |
| `GET` | `/` | État du serveur. Réponse : `{"status": "online", "version": "1.1.0", "base": "PostgreSQL"}` (ou `"SQLite"` en local). Utilisée par l'application pour afficher l'indicateur de connexion. |

---

## 3. Joueurs et classement interne

| Méthode | Route | Description | Corps / paramètres |
| :--- | :--- | :--- | :--- |
| `GET` | `/joueurs` | Liste des joueurs du club, triés par points décroissants. | — |
| `GET` | `/joueur/{nom}` | Recherche d'un joueur par nom (insensible à la casse, correspondance partielle). | `nom` dans l'URL |
| `POST` | `/joueur/ajouter` | Ajoute un joueur. Le numéro de licence est facultatif mais unique. | `{"licence": "7114492", "nom": "MORIN", "prenom": "Gabriel", "points": 620, "club": "AS St-Vincent-Bragny"}` |
| `POST` | `/match` | Enregistre un match libre (amical) et met à jour le **classement interne** des deux joueurs selon le barème FFTT. | `{"nom_gagnant": "MORIN", "prenom_gagnant": "Gabriel", "nom_perdant": "MARTIN", "prenom_perdant": "Hugo"}` |
| `GET` | `/joueur/{id}/historique` | Statistiques d'un joueur à partir de ses matchs libres : bilan, taux de victoire, meilleure performance, plus grosse contre-performance et courbe de progression. | `id` dans l'URL |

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

## 4. Présences et assiduité

| Méthode | Route | Description | Corps |
| :--- | :--- | :--- | :--- |
| `POST` | `/presences` | Pointe un joueur pour une séance. Un seul pointage par joueur et par jour : un nouvel envoi met à jour le statut existant. | `{"joueur_id": 1, "date": "2026-10-28", "statut": "present"}` (`present` ou `absent`) |
| `GET` | `/stats/assiduite` | Taux de présence par joueur (séances pointées, présences, pourcentage). | — |

Exemple de réponse de `GET /stats/assiduite` :

```json
[ { "joueur_id": 1, "nom": "Gabriel MORIN", "total": 12, "present": 10, "pourcentage": 83 } ]
```

---

## 5. Vie du club : vestiaire et agenda

| Méthode | Route | Description | Corps |
| :--- | :--- | :--- | :--- |
| `GET` | `/vestiaire` | Annonces du club, de la plus récente à la plus ancienne. | — |
| `POST` | `/vestiaire` | Publie une annonce. | `{"auteur": "Coach", "titre": "Match ce week-end", "contenu": "Rendez-vous 13h30 à la salle.", "type": "info"}` |
| `GET` | `/evenements` | Agenda du club, trié par date puis heure. | — |
| `POST` | `/evenements` | Ajoute un événement. | `{"titre": "Entraînement dirigé", "date": "03-11-2026", "heure": "19:00", "type": "entrainement", "lieu": "Salle"}` |

Types d'événements utilisés par l'application : `entrainement`, `match`, `reunion`.

---

## 6. Messagerie

| Méthode | Route | Description | Corps |
| :--- | :--- | :--- | :--- |
| `POST` | `/chat` | Envoie un message dans le salon d'un club. | `{"club_id": 1, "auteur": "Gabriel MORIN", "contenu": "Table 3 libre !"}` |
| `GET` | `/chat/{club_id}` | Les **50 derniers** messages du salon, du plus ancien au plus récent. | `club_id` dans l'URL |

L'application interroge cette route toutes les 2 secondes lorsque l'écran de discussion est ouvert (`POLL.chat`).

---

## 7. Tournois internes

Cycle de vie d'un tournoi : `inscription` → `poules` → `tableau` → `termine`. Le détail des algorithmes est décrit dans [algorithme_tournoi.md](algorithme_tournoi.md).

| Méthode | Route | Description | Règles |
| :--- | :--- | :--- | :--- |
| `POST` | `/tournois` | Crée un tournoi. | `{"nom": "Tournoi d'automne", "nb_tables": 4}` — renvoie `{"id": 1, ...}` |
| `GET` | `/tournois` | Liste des tournois (le plus récent d'abord) avec leur statut. | — |
| `POST` | `/tournois/inscription` | Inscrit un membre du club **ou** un joueur invité. | `{"tournoi_id": 1, "joueur_id": 3, "points": 620}` ou `{"tournoi_id": 1, "nom_invite": "Léa D.", "points": 900}`. Refus si inscriptions closes (`409`) ou membre déjà inscrit (`409`). |
| `GET` | `/tournois/{id}/participants` | Inscrits triés par points décroissants. | — |
| `POST` | `/tournois/{id}/generation` | Répartit les inscrits en poules de 3 ou 4 (serpentin) et génère toutes les rencontres (round-robin). Statut → `poules`. | Minimum 2 inscrits. Uniquement depuis le statut `inscription`. |
| `POST` | `/tournois/match` | Enregistre le score d'un match (poule ou tableau). En tableau, le vainqueur est qualifié automatiquement pour le tour suivant. | `{"match_id": 12, "score1": 3, "score2": 1}`. Égalité refusée. Correction possible tant que le match suivant n'est pas joué. |
| `POST` | `/tournois/{id}/cloture-poules` | Clôt les poules (2 qualifiés par poule) et génère le tableau final avec exempts. Statut → `tableau`. | Tous les matchs de poule doivent être joués. |
| `GET` | `/tournois/{id}/poules` | Structure complète : poules (joueurs **classés**, matchs) et tableau final. | Clés `A`, `B`… et `Tableau` |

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

## 8. Scores en direct

| Méthode | Route | Description | Corps |
| :--- | :--- | :--- | :--- |
| `GET` | `/lives` | Matchs du club diffusés en direct (`club`) et bloc international (`wtt`). | — |
| `POST` | `/lives/update` | Crée ou met à jour un match en direct (points, sets, service). | `{"match_id": "abc", "joueur1": "Gabriel", "joueur2": "Hugo", "score1": 7, "score2": 5, "set1": 1, "set2": 0, "service": 1}` |
| `DELETE` | `/lives/{match_id}` | Arrête la diffusion d'un match. | — |

* Les directs sont conservés **en mémoire** sur le serveur : c'est volontaire (données éphémères), mais ils disparaissent au redémarrage du serveur.
* Le bloc `wtt` est **vide par défaut**. Aucune source de résultats internationaux n'est branchée ; des données de démonstration anonymes peuvent être activées en développement avec la variable d'environnement `WTT_DEMO=1`.
* L'application interroge `/lives` toutes les 3 secondes (`POLL.live`).

---

## 9. Correspondance écrans de l'application ↔ routes

| Écran / composant mobile | Hook | Routes appelées |
| :--- | :--- | :--- |
| Accueil (actualités, agenda) | `useFeed`, `usePublish` | `GET/POST /vestiaire`, `GET/POST /evenements` |
| Accueil (pointage « Je suis là ») et appel manuel | `useCheckIn`, `useAppel` | `POST /presences` |
| Stats (classement, assiduité) | `usePlayers`, `useStats` | `GET /joueurs`, `GET /stats/assiduite` |
| Profil joueur | `useHisto` | `GET /joueur/{id}/historique` |
| Saisir un match | `useMatchForm` | `GET /joueurs`, `POST /match` |
| Tournoi | `useTournois`, `useTournoi` | toutes les routes `/tournois…` |
| Discussion | `useChat` | `GET /chat/{club_id}`, `POST /chat` |
| Live & arbitrage | `useLive` | `GET /lives`, `POST /lives/update`, `DELETE /lives/{id}` |
| Indicateur serveur | `useServer` | `GET /` |
