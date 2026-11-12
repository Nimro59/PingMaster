# Algorithmes de gestion de tournoi

| | |
| :--- | :--- |
| **Fichier source** | `src/backend/routers/tournois.py` |
| **Routes concernées** | `/tournois/{id}/generation`, `/tournois/match`, `/tournois/{id}/cloture-poules`, `/tournois/matchs/{id}/table`, `GET /tournois/{id}` |
| **Dernière mise à jour** | 12 novembre 2026 (lot 6) |

Ce document décrit comment PingMaster automatise le déroulement d'un tournoi interne de club, des inscriptions jusqu'au classement final. Les règles s'inspirent des usages de juge-arbitrage de la FFTT : poules de 3 ou 4, têtes de série séparées, départage des égalités par les parties entre joueurs concernés, tableaux à places.

## Sommaire

1. [Vue d'ensemble](#1-vue-densemble)
2. [Nombre de poules](#2-nombre-de-poules)
3. [Répartition en poules : le serpentin](#3-répartition-en-poules--le-serpentin)
4. [Rencontres de poule : round-robin](#4-rencontres-de-poule--round-robin)
5. [Classement d'une poule](#5-classement-dune-poule)
6. [Tableau final et exempts](#6-tableau-final-et-exempts)
7. [Consolante et « tous classés »](#7-consolante-et--tous-classés-)
8. [Qualification automatique, corrections, fin du tournoi](#8-qualification-automatique-corrections-fin-du-tournoi)
9. [Appel des matchs sur les tables](#9-appel-des-matchs-sur-les-tables)
10. [Formats, saisie des scores, handicap](#10-formats-saisie-des-scores-handicap)
11. [Limites connues](#11-limites-connues)

---

## 1. Vue d'ensemble

```mermaid
flowchart LR
    A[Inscriptions<br/>membres jusqu'à la clôture,<br/>invités par l'organisateur] -->|generation| B[Poules<br/>serpentin + round-robin]
    B -->|scores, appel des matchs| B
    B -->|cloture-poules| C[Tableau final<br/>places 1 à Q]
    B -->|cloture-poules<br/>consolante ou tous classés| D[Consolante<br/>places Q+1 à N]
    C -->|scores, qualification automatique| C
    D -->|scores, qualification automatique| D
    C & D -->|tous les matchs joués| E[Terminé<br/>places, annonce, palmarès]
```

| Statut (`tournois.status`) | Ce que l'on peut faire |
| :--- | :--- |
| `inscription` | Les membres s'inscrivent (eux-mêmes, leurs enfants rattachés ; en double avec un partenaire du club) et se retirent jusqu'à la clôture ; l'organisateur inscrit aussi des invités et retire n'importe qui jusqu'au lancement. |
| `poules` | Saisir les scores des matchs de poule ; les tables appellent les matchs. |
| `tableau` | Saisir les scores des tableaux ; les tours suivants se créent automatiquement. |
| `termine` | Tous les matchs des tableaux sont joués : places enregistrées, annonce publiée. Un score dont aucun match suivant n'est joué reste corrigeable. |

---

## 2. Nombre de poules

Le nombre de poules est calculé à partir du nombre d'inscrits *N* (joueurs, ou paires en double) afin d'obtenir des poules de **3 ou 4** :

$$P = \max\left(1,\ \left\lfloor \frac{N}{3} \right\rfloor\right)$$

| Inscrits | 2 à 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 16 | 20 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Poules | 1 | 2 | 2 | 2 | 3 | 3 | 3 | 4 | 5 | 6 |
| Tailles | N | 3-3 | 4-3 | 4-4 | 3-3-3 | 4-3-3 | 4-4-3 | 3-3-3-3 | 4-3-3-3-3 | 4-4-3-3-3-3 |

En dessous de 6 inscrits, tous les joueurs sont réunis dans une poule unique.

---

## 3. Répartition en poules : le serpentin

**Objectif :** éviter que les meilleurs joueurs se retrouvent dans la même poule et obtenir des poules de niveau homogène.

1. Les inscrits sont triés par **points de départ décroissants** (à égalité, par ordre d'inscription). Une paire a la somme des points de ses deux joueurs.
2. Ils sont distribués par « chapeaux » de *P* joueurs :
   * chapeaux impairs (1er, 3e…) : de la poule **A vers la dernière poule** ;
   * chapeaux pairs (2e, 4e…) : de la **dernière poule vers la poule A**.

Exemple pour 12 joueurs répartis en 3 poules (le n° est le rang de tête de série) :

| Chapeau | Poule A | Poule B | Poule C | Sens |
| :--- | :---: | :---: | :---: | :--- |
| 1 | 1 | 2 | 3 | A → C |
| 2 | 6 | 5 | 4 | C → A |
| 3 | 7 | 8 | 9 | A → C |
| 4 | 12 | 11 | 10 | C → A |

Chaque poule reçoit ainsi une somme de rangs équivalente (A : 26, B : 26, C : 26).

---

## 4. Rencontres de poule : round-robin

Dans une poule de *n* joueurs, chacun rencontre tous les autres une fois :

$$\text{Nombre de matchs} = \frac{n(n-1)}{2} \qquad \text{(3 matchs pour une poule de 3, 6 pour une poule de 4)}$$

L'ordre des rencontres est construit par la **méthode du cercle** : le joueur n°1 reste fixe, les autres tournent d'un cran à chaque tour. Si la poule est impaire, un joueur fictif est ajouté et celui qui l'affronte est au repos pendant ce tour. Pour une poule de 4, on obtient l'ordre habituel des feuilles de poule :

| Tour | Rencontres |
| :---: | :--- |
| 1 | 1 – 4 et 2 – 3 |
| 2 | 1 – 3 et 4 – 2 |
| 3 | 1 – 2 et 3 – 4 |

Chaque match est enregistré avec le numéro de son tour (`tour = "1"`, `"2"`, `"3"`), qui sert à l'ordre d'appel des matchs (§ 9).

---

## 5. Classement d'une poule

Le classement est calculé côté serveur à partir des matchs terminés (`classer_poule`), et c'est lui qui détermine les qualifiés. Il est renvoyé tel quel à l'application (`rang`, `pp`, `victoires`, `joues`).

1. **Points-parties** : 2 par victoire, 1 par défaite, **0 par défaite par forfait**. Sans forfait et avec toutes les parties jouées, c'est l'ordre du nombre de victoires.
2. **Égalité :** mini-classement limité aux **parties ayant opposé les joueurs à égalité**, en tenant compte successivement :
   * des points-parties entre eux (pour deux joueurs, c'est le résultat de leur confrontation directe) ;
   * du **quotient manches gagnées / manches perdues** dans ces parties ;
   * du **quotient points de jeu gagnés / perdus** dans ces parties, quand le détail des manches est saisi pour toutes (§ 10).

   Dès qu'un critère sépare une partie des joueurs, le mini-classement **reprend du début** pour chaque groupe encore à égalité, sur les seules parties qui les opposent (règle FFTT et ITTF).
3. **En dernier recours :** le joueur ayant le plus de points de départ est classé devant.

Une partie gagnée par forfait compte *n* manches à 0 et 11-0 à chaque manche pour les quotients.

---

## 6. Tableau final et exempts

### Qualifiés

La route `POST /tournois/{id}/cloture-poules` n'est acceptée que lorsque **tous les matchs de poule sont joués**. Les **deux premiers de chaque poule** sont qualifiés, soit *Q* = 2 × *P* joueurs (ou 2 avec une poule unique).

### Taille du tableau et nombre d'exempts

Un tableau à élimination directe nécessite un nombre de places égal à une puissance de 2 :

$$T = 2^{\lceil \log_2 Q \rceil} \qquad B = T - Q \ \text{exempts}$$

Exemple : 3 poules → 6 qualifiés → tableau de 8 → 2 exempts.

### Placement (`_placer`)

Le placement suit la grille standard des têtes de série (`ordre_tableau`). Pour un tableau de 8 places, l'ordre des emplacements est `1, 8, 4, 5, 2, 7, 3, 6` : la tête de série n°1 rencontre la n°8, la n°4 la n°5, etc. Les n°1 et n°2 ne peuvent se croiser qu'en finale.

1. **Premiers de poule = têtes de série**, dans l'ordre des poules : A1 = n°1, B1 = n°2, C1 = n°3…
2. **Exempts** : ils occupent les derniers numéros (*Q*+1 à *T*) et sont donc opposés aux **meilleures têtes de série**.
3. **Deuxièmes de poule** : chacun est placé dans la **moitié de tableau opposée à celle du premier de sa poule**, et jamais contre lui au premier tour.

Exemple avec 4 poules (8 qualifiés, aucun exempt) :

| 1/4 de finale | Moitié |
| :--- | :--- |
| A1 – B2 | haute |
| D1 – C2 | haute |
| B1 – A2 | basse |
| C1 – D2 | basse |

### Représentation des exempts

Dans `matchs_tournoi`, un exempt est représenté par `NULL` dans `joueur1_id` ou `joueur2_id`. Le match est créé directement **terminé**, *n* manches à 0 pour le joueur présent (0-0 entre deux exempts, qui n'existent que dans les tableaux de classement). L'application affiche `"Exempté"`, grisé, et masque les matchs entre deux exempts.

---

## 7. Consolante et « tous classés »

### Deux tableaux

Avec l'option **consolante**, les joueurs non qualifiés des poules jouent un second tableau (`poule = 'Consolante'`) : les **3es de poule** y sont têtes de série (A3 = n°1, B3 = n°2…), les 4es (et le 5e d'une poule unique de 5) placés comme les deuxièmes du tableau final, avec les mêmes règles d'exempts. Ses places vont de *Q*+1 à *N*.

Avec l'option **« tous classés »**, ce second tableau existe toujours (la consolante est comprise), et **chaque participant obtient une place distincte**, de 1 à *N* : 1ers et 2es de poule jouent les places 1 à *Q*, les autres les places *Q*+1 à *N*, comme au Critérium fédéral. Avec 14 joueurs (4 poules : 3-3-4-4), le tableau final donne les places 1 à 8 et la consolante les places 9 à 14 (tableau de 8, 2 exempts).

### Sous-tableaux (`place`, `taille`)

Chaque match de tableau appartient à un **sous-tableau** : les places `place` à `place + taille - 1`, joué en `taille / 2` matchs numérotés par `ordre`. Les matchs `2k` et `2k+1` d'un sous-tableau alimentent :

* le match `k` du sous-tableau `(place, taille / 2)`, avec leurs **vainqueurs** ;
* en « tous classés », le match `k` du sous-tableau `(place + taille / 2, taille / 2)`, avec leurs **perdants**.

Jusqu'aux matchs de 2 joueurs, qui donnent deux places. Exemple pour un tableau de 8 en « tous classés » :

| Sous-tableau | Matchs | Alimenté par |
| :--- | :--- | :--- |
| Places 1-8 | 1/4 de finale (4 matchs) | placement |
| Places 1-4 | 1/2 (2 matchs) | vainqueurs des 1/4 |
| Places 5-8 | 2 matchs | perdants des 1/4 |
| Places 1-2 | Finale | vainqueurs des 1/2 |
| Places 3-4 | 1 match | perdants des 1/2 |
| Places 5-6, 7-8 | 1 match chacun | vainqueurs et perdants des places 5-8 |

Chaque joueur dispute ainsi log₂(*T*) matchs. Les exempts perdent toujours contre un joueur présent : ils finissent aux dernières places du tableau, qui ne sont attribuées à personne. La colonne `tour` porte `1/4`, `1/2`, `Finale` sur la ligne du vainqueur de chaque tableau, `Places 5-8` ailleurs.

Les tests vérifient, de 3 à 40 joueurs, avec et sans exempts dans chacun des deux tableaux, que les places obtenues sont exactement 1 à *N*.

### Places finales (`places_finales`)

* Match de 2 joueurs (`taille = 2`) joué : le vainqueur prend `place`, le perdant `place + 1`.
* Sans « tous classés », le perdant d'un tour plus grand est classé **ex aequo** juste après la moitié haute : demi-finalistes 3es, quarts de finalistes 5es, etc. ; de même dans la consolante (vainqueur *Q*+1).
* Sans consolante, les joueurs éliminés en poule n'ont pas de place : l'application les liste sous « Éliminés en poule », par rang de poule.

---

## 8. Qualification automatique, corrections, fin du tournoi

* Dès que deux matchs voisins d'un sous-tableau sont terminés, les matchs suivants sont créés (`avancer_tableau`), en cascade lorsqu'un exempt passe d'office.
* Un score peut être **corrigé** tant qu'aucun match suivant n'est réellement joué : le nouveau vainqueur (et, en « tous classés », le nouveau perdant) remplace l'ancien, y compris à travers les matchs d'exempt qui le suivent. Une correction qui garde le même vainqueur est toujours acceptée.
* Quand tous les matchs des tableaux sont joués, le tournoi passe au statut `termine` : les places sont écrites dans `participants_tournoi.place` et l'annonce « Résultats · {nom} » est publiée dans le fil (sans notification), puis mise à jour après une correction. Le palmarès (`GET /tournois/palmares`) compte titres, finales et podiums des licenciés encore au club, doubles compris.

---

## 9. Appel des matchs sur les tables

Les tables sont numérotées de 1 à `nb_tables`. Un match est **prêt** quand ses deux joueurs sont connus et **libres** : ni en train de jouer sur une table, ni à l'arbitrage d'un match en cours.

**File d'appel** (`_file`), seulement pour la phase en cours :

* en poule, tour par tour en alternant les poules (tour 1 de A, de B, de C…, puis tour 2) ;
* en tableau, tour par tour depuis le premier tour de chaque tableau (le tableau final avant la consolante), de la place la plus haute à la plus basse.

**Attribution automatique** (`attribuer`) après le lancement des poules, la génération des tableaux, chaque score, chaque remise en attente et chaque changement du nombre de tables : chaque table libre reçoit le premier match de la file dont les deux joueurs sont libres. Saisir le score **libère la table**. L'organisateur peut remettre un match en attente (la table prend le suivant) ou appeler un match sur une table libre.

**Arbitre proposé** (`arbitrage`, réglable par tournoi, « aucun » par défaut) : le perdant (ou le vainqueur) du match précédent sur la même table ; à défaut, en poule, un joueur libre de la même poule qui n'a pas lui-même un match prêt (dans une poule de 3, le joueur au repos). Un arbitre est occupé jusqu'à la fin du match qu'il arbitre.

**Notification** (catégorie « Tournois internes », activée par défaut) : « Table 3 · Léa M. — Contre Paul D. (poule B). » aux comptes des joueurs appelés (eux-mêmes et leurs parents), et « Table 3 · arbitrage » à l'arbitre ; une nouvelle notification du tournoi remplace la précédente sur le téléphone.

---

## 10. Formats, saisie des scores, handicap

* **Simple ou double** : en double, un inscrit est une paire (deux licenciés, ou un licencié et un invité ; un membre s'inscrit avec un partenaire du club). Les points de la paire sont la somme des deux.
* **Manches gagnantes** : 2, 3 (défaut, au meilleur des 5) ou 4. Un score doit donner exactement ce nombre au vainqueur.
* **Détail des manches** (option) : chaque manche est saisie (`11-8`, `9-11`…) ; elle se gagne à 11 avec 2 points d'écart (12-10, 13-11… après 10-10), la partie s'arrête dès qu'un joueur a ses manches. Le score en manches en est tiré et les points de jeu servent au départage des poules (§ 5).
* **Forfait** : le joueur forfait perd *n* manches à 0 et marque 0 point-partie.
* **Handicap** (option) : le moins bien classé part avec 1 point d'avance par tranche de `handicap_pas` points d'écart (100 par défaut), `handicap_max` au plus (7 par défaut), à chaque manche. En double : écart des moyennes des paires. L'avance est affichée à l'appel et à la saisie ; les manches se jouent toujours à 11.
* **Direct** : un match sur une table peut être diffusé dans le scoreboard (noms pré-remplis) ; à la fin, l'organisateur enregistre le score du direct dans le tournoi (avec le détail des manches s'il est complet et valide).

---

## 11. Limites connues

* Le format est fixe : 2 qualifiés par poule, poules de 3 ou 4. Un tableau direct sans poules n'est pas proposé.
* Pas de pause minimale entre deux matchs d'un même joueur : l'ordre de la file, tour par tour, en tient lieu.
* Pas de « retrait » d'un joueur en un geste : chacun de ses matchs restants se saisit par forfait.
* Les scores sont saisis par l'organisateur (entraîneur, bureau, admin) ; les joueurs consultent l'appel des matchs.
