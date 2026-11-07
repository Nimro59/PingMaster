# Algorithmes de gestion de tournoi

| | |
| :--- | :--- |
| **Fichier source** | `src/backend/routers/tournois.py` |
| **Routes concernées** | `/tournois/{id}/generation`, `/tournois/match`, `/tournois/{id}/cloture-poules` |
| **Dernière mise à jour** | 28 octobre 2026 |

Ce document décrit comment PingMaster automatise le déroulement d'un tournoi interne de club, de la constitution des poules jusqu'à la finale. Les règles s'inspirent des usages de juge-arbitrage de la FFTT (poules de 3 ou 4, têtes de série séparées, départage des égalités par les parties entre joueurs concernés).

## Sommaire

1. [Vue d'ensemble](#1-vue-densemble)
2. [Nombre de poules](#2-nombre-de-poules)
3. [Répartition en poules : le serpentin](#3-répartition-en-poules--le-serpentin)
4. [Rencontres de poule : round-robin](#4-rencontres-de-poule--round-robin)
5. [Classement d'une poule](#5-classement-dune-poule)
6. [Tableau final et exempts](#6-tableau-final-et-exempts)
7. [Qualification automatique et fin du tournoi](#7-qualification-automatique-et-fin-du-tournoi)
8. [Limites connues](#8-limites-connues)

---

## 1. Vue d'ensemble

```mermaid
flowchart LR
    A[Inscriptions<br/>membres et invités] -->|generation| B[Poules<br/>serpentin + round-robin]
    B -->|saisie des scores| B
    B -->|cloture-poules<br/>2 qualifiés par poule| C[Tableau final<br/>têtes de série + exempts]
    C -->|saisie des scores<br/>qualification automatique| C
    C -->|finale jouée| D[Tournoi terminé]
```

| Statut (`tournois.status`) | Ce que l'on peut faire |
| :--- | :--- |
| `inscription` | Inscrire des membres du club ou des invités, avec leurs points de départ (pour un membre : les points de sa fiche ; pour un invité : les points saisis). |
| `poules` | Saisir les scores des matchs de poule. |
| `tableau` | Saisir les scores du tableau final ; les tours suivants se créent automatiquement. |
| `termine` | La finale est jouée ; le vainqueur est affiché. Le score de la finale reste corrigeable. |

---

## 2. Nombre de poules

Le nombre de poules est calculé à partir du nombre d'inscrits *N* afin d'obtenir des poules de **3 ou 4 joueurs** :

$$P = \max\left(1,\ \left\lfloor \frac{N}{3} \right\rfloor\right)$$

| Inscrits | 2 à 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 16 | 20 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Poules | 1 | 2 | 2 | 2 | 3 | 3 | 3 | 4 | 5 | 6 |
| Tailles | N | 3-3 | 4-3 | 4-4 | 3-3-3 | 4-3-3 | 4-4-3 | 3-3-3-3 | 4-3-3-3-3 | 4-4-3-3-3-3 |

En dessous de 6 inscrits, tous les joueurs sont réunis dans une poule unique. Le nombre de tables saisi à la création du tournoi est conservé à titre d'information (il pourra servir à planifier l'occupation des tables, voir [Limites connues](#8-limites-connues)).

---

## 3. Répartition en poules : le serpentin

**Objectif :** éviter que les meilleurs joueurs se retrouvent dans la même poule et obtenir des poules de niveau homogène.

1. Les inscrits sont triés par **points de départ décroissants** (à égalité, par ordre d'inscription).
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

Chaque match est enregistré avec le numéro de son tour (`tour = "1"`, `"2"`, `"3"`), ce qui permet à l'application d'afficher les rencontres dans l'ordre où elles doivent être jouées.

---

## 5. Classement d'une poule

Le classement est calculé côté serveur à partir des matchs terminés, et c'est lui qui détermine les qualifiés. Il est aussi renvoyé (champ `rang`) par `GET /tournois/{id}/poules` pour que l'affichage soit identique.

1. **Nombre de victoires.** Quand toutes les parties sont jouées, c'est équivalent au décompte FFTT (2 points par victoire, 1 par défaite).
2. **Égalité entre plusieurs joueurs :** on établit un **mini-classement limité aux parties ayant opposé les joueurs à égalité** :
   * d'abord le nombre de victoires entre eux (pour deux joueurs, c'est simplement le résultat de leur confrontation directe) ;
   * puis le **quotient manches gagnées / manches perdues** dans ces parties.
3. **En dernier recours :** le joueur ayant le plus de points de départ est classé devant.

> Les scores étant saisis en manches (ex. 3-1), le critère FFTT suivant — le quotient des points de jeu — n'est pas disponible ; il est remplacé par les points de départ.

---

## 6. Tableau final et exempts

### Qualifiés

La route `POST /tournois/{id}/cloture-poules` n'est acceptée que lorsque **tous les matchs de poule sont joués**. Les **deux premiers de chaque poule** sont qualifiés, soit *Q* = 2 × *P* joueurs (ou 2 avec une poule unique).

### Taille du tableau et nombre d'exempts

Un tableau à élimination directe nécessite un nombre de places égal à une puissance de 2 :

$$T = 2^{\lceil \log_2 Q \rceil} \qquad B = T - Q \ \text{exempts}$$

Exemple : 3 poules → 6 qualifiés → tableau de 8 → 2 exempts.

### Placement

Le placement suit la grille standard des têtes de série. Pour un tableau de 8 places, l'ordre des emplacements est `1, 8, 4, 5, 2, 7, 3, 6` : la tête de série n°1 rencontre la n°8, la n°4 la n°5, etc. Les n°1 et n°2 ne peuvent se croiser qu'en finale.

1. **Premiers de poule = têtes de série**, dans l'ordre des poules : A1 = n°1, B1 = n°2, C1 = n°3…
2. **Exempts** : ils occupent les derniers numéros (*Q*+1 à *T*) et sont donc opposés aux **meilleures têtes de série**.
3. **Deuxièmes de poule** : chacun est placé dans la **moitié de tableau opposée à celle du premier de sa poule**. Deux joueurs d'une même poule sont ainsi placés dans des moitiés opposées dès que la configuration le permet : ils ne peuvent alors se rencontrer qu'en finale, et jamais au premier tour.

Exemple avec 4 poules (8 qualifiés, aucun exempt) :

| 1/4 de finale | Moitié |
| :--- | :--- |
| A1 – B2 | haute |
| D1 – C2 | haute |
| B1 – A2 | basse |
| C1 – D2 | basse |

### Représentation des exempts

Dans `matchs_tournoi`, un exempt est représenté par `NULL` dans `joueur1_id` ou `joueur2_id`. Le match est créé directement **terminé** avec un score de 3-0 pour le joueur présent. La route `GET /tournois/{id}/poules` remplace l'identifiant vide par le libellé `"Exempté"`, et l'application le grise.

---

## 7. Qualification automatique et fin du tournoi

Chaque match de tableau porte un numéro d'ordre (`ordre`) dans son tour. Le match n°*k* du tour suivant oppose les vainqueurs des matchs 2*k* et 2*k*+1 :

* dès que deux matchs voisins sont terminés, le match du tour suivant est créé automatiquement (y compris en cascade lorsque deux exempts se suivent) ;
* les tours sont nommés d'après leur nombre de matchs : `1/16`, `1/8`, `1/4`, `1/2`, `Finale` ;
* un score peut être **corrigé** tant que le match suivant n'a pas été joué : le nouveau vainqueur remplace alors l'ancien dans le tour suivant ;
* lorsque la finale est terminée, le tournoi passe au statut `termine`.

---

## 8. Limites connues

* Pas encore de **planification des tables** (affectation d'un match à une table libre) : le nombre de tables est enregistré mais pas exploité.
* Pas de gestion des **forfaits** (victoire par forfait, joueur retiré en cours de poule).
* Pas de **tableau de classement** (places 3 à 8) ni de consolante pour les non-qualifiés.
* Les **scores sont saisis en manches** (ex. 3-1) et non point par point : le départage ultime FFTT au quotient de points n'est pas possible.
* Le format est fixe : 2 qualifiés par poule. Un paramétrage (1 ou 3 qualifiés, tableau direct sans poules) est envisagé.
