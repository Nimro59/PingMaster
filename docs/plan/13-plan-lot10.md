# Lot 10 — Données FFTT : socle Smartping et joueurs (décisions et mise en service)

Lot commencé le 16/12/2026, au lendemain de l'habilitation. Engagements pris envers la FFTT : dossier de demande
(`docs/demande-api-fftt-2026/`, hors Git), §5 à §9 et §11. Spécification de l'API : `docs/Spécifications techniques de
API Smartping 2.0.pdf` (hors Git).

## 1. Habilitation

| Élément | Valeur |
| :--- | :--- |
| Réponse de la FFTT | 15/12/2026, moins d'une demi-journée après l'envoi |
| Validité | du 15/12/2026 au **15/12/2028** ; recontacter la FFTT un mois avant (rappel dans l'agenda Google de Gabriel le 15/11/2028) |
| Identifiants | identifiant d'application, mot de passe et numéro de série : variables d'environnement `FFTT_ID`, `FFTT_MDP`, `FFTT_SERIE`, jamais dans Git. Copie locale : `src/backend/donnees_locales/fftt.env` (ignoré) |
| Numéro de série | un seul pour le serveur, initialisé le 16/12/2026 (`xml_initialisation` : `appli = 1`) |
| Adresse | `https://www.fftt.com/mobile/pxml/` : HTTPS accepté (la spécification de 2020 indique `http`) |

Premier contrôle sur les données du club, le 16/12/2026 (une vingtaine d'appels, réponses gardées hors du dépôt) :
68 licences pour le club, 9 équipes, poules, feuilles de rencontre, fiches, historique et parties d'un joueur,
organismes, épreuves et divisions du critérium. Réponses en XML ISO-8859-1, parfois annoncées `text/html`.

## 2. Décisions

| Sujet | Décision |
| :--- | :--- |
| Points restés sans réponse | La réponse de la FFTT donne les codes sans se prononcer sur le **registre minimal** des licenciés (dossier §7) ni sur les **usages internes** (mutation, étranger, grades d'arbitre et de JA, §6). Gabriel, 16/12 : **demander une confirmation écrite** et appliquer d'ici là la version prudente promise dans le dossier. Variable `FFTT_REGISTRE` (registre) à activer à l'accord ; les usages internes viendront au lot 11 avec leur propre variable. |
| Périmètre du lot | **Socle et joueurs** (Gabriel, 16/12). Championnat par équipes : lot 11. Critérium fédéral : lot 12. |
| Mode prudent | Le registre (`joueurs`) reste tenu à partir du fichier du club, **sans les points**. Les points, le classement, l'historique et les parties viennent seulement de l'API, au travers du cache. |
| Points affichés | `points` = points de la **situation mensuelle** (`pointm`, à défaut `point`). La fiche montre aussi les points officiels de la phase (`point`) et ceux du début de saison (`initm`). Progression de la phase = mensuels − officiels. Mêmes points pour les compositions (R10) et les têtes de série des tournois. *À confirmer par Gabriel (JA1).* |
| Points déjà en base | Ils venaient du fichier du club : effacés à la migration (`joueurs.points` et `points_historique`), puisque l'API devient la seule source (dossier §7, art. 4.1 des CGU). |
| Interrupteur | Dans l'app (Admin › Club, administrateur) : coupe tout appel et vide le cache sur-le-champ, sans redéploiement. `FFTT_ACTIF=0` sur Render coupe aussi. |
| Pages publiques | `/public/joueurs` (joueurs du club par points) et `/public/joueur/<id>` (fiche FFTT), sans compte, mention « Source : FFTT ». Identifiant = `idlicence` de la FFTT : jamais de numéro de licence en public. Les membres retrouvent le même bloc FFTT dans leur fiche joueur. |

## 3. Ce que contient le lot

- **`smartping.py`** : signature (HMAC-SHA1 du timestamp, clé MD5 du mot de passe), appels un par un et espacés,
  délai d'attente, une relance, taille de réponse bornée, XML lu avec defusedxml, champs filtrés par flux (certificat
  médical, nationalité, mutation, grades et coordonnées jamais gardés), plafond d'appels par jour.
- **Cache** : table `fftt_cache` ; renouvelé après 20 h, servi au plus 24 h (si la FFTT ne répond pas), purgé chaque
  jour par la tâche quotidienne et à chaque coupure.
- **Joueurs** : classement et fiche avec les points de l'API ; historique par phase (`xml_histo_classement`), parties
  validées (`xml_partie_mysql`) et de la saison (`xml_partie`), rangs départemental, régional et national
  (`xml_joueur`). Les mêmes points servent aux contrôles du championnat et aux têtes de série des tournois.
- **Pages publiques** : `/public/joueurs` et `/public/joueur/<id>` dans l'app (web et Android), liens depuis
  Bienvenue et depuis la fiche joueur (« Fiche FFTT »).
- **Admin › Club** : bloc « Données de la FFTT » (interrupteur, état, appels du jour, dernière erreur, registre).
- **Import** : le fichier du club ne fournit plus de points (colonnes reconnues puis ignorées, avec un avertissement) ;
  la saisie de points à la main disparaît (`POST /joueur/ajouter`).
- **Registre** (`FFTT_REGISTRE=1`, après l'accord) : effectif mis à jour chaque jour depuis `xml_licence_b` (licences
  validées, mêmes règles que l'import, rien d'appliqué si plus de 30 % passeraient inactifs) et import de fichier
  désactivé (`409`).
- **Confidentialité** : données de la FFTT, droits des licenciés orientés vers la FFTT, plus de « classement interne ».
- Nettoyage : barème `calculer_points_fftt` retiré (inutilisé depuis le lot 7).

Détail des routes, des champs et des messages : `docs/api_endpoints.md`, §15 ; tables : `docs/architecture_bdd.md`
(migration 13).

## 4. Mise en service

1. Gabriel : sur Render (`pingmaster-api` → Environment), ajouter `FFTT_ID`, `FFTT_MDP` et `FFTT_SERIE` (valeurs dans
   `src/backend/donnees_locales/fftt.env`) avec « Save and deploy ». Vérifier dans l'app (Admin › Club) que le
   **numéro d'affiliation** du club est saisi (8 chiffres) : sans lui, aucune donnée FFTT.
2. Claude, après accord : `git push` (la migration 13 efface les points enregistrés, que la FFTT redonne), contrôle de
   la version en ligne (`GET /` puis `/public/joueurs`), `eas update`.
3. Gabriel : envoyer le mail de confirmation à la FFTT (§5), puis faire les essais du §6 sur son téléphone.
4. À l'accord écrit de la FFTT (décision du 22/12/2026 : `17-plan-lot14.md`, §5) : `FFTT_REGISTRE=1` sur Render ; informer la FFTT de chaque mise en service (dossier §11).

## 5. Mail à la FFTT

Brouillon préparé le 16/12/2026 (réponse au mail des codes) : remerciements, adresse du site web, numéro de série
unique pour le serveur, confirmation écrite demandée pour le registre minimal et les usages internes, information à
chaque mise en service.

## 6. Essais

Faits avant le commit (16/12/2026) :

- `python tests\test_api.py` sur SQLite : signature (vecteur fixe), lecture XML (latin-1, entités, champs filtrés),
  cache (frais, renouvelé, servi en panne, refusé au-delà de 24 h, purge), relance unique, refus journalisé sans
  secret, plafond, cinq appels simultanés pour un seul envoi, interrupteur (droits, cache vidé, journal), pages
  publiques (champs, aucun numéro de licence, licences validées seulement, tri, fiche incomplète, `404`/`422`),
  synchronisation du registre et ses garde-fous, aucun point enregistré. Toute la suite passe.
- `npx tsc --noEmit` et `npm run lint` : sans erreur.
- PostgreSQL : non rejoué (Docker arrêté) ; la migration 13 et le cache n'emploient que du SQL commun aux deux moteurs.

À faire par Gabriel après la mise en service, sur Android et sur la version web :

1. Bienvenue (sans compte) → « Voir les joueurs du club et leurs points FFTT » : liste, recherche, « Source : FFTT ».
2. Un joueur de la liste : points, classement, progression, rangs, points par phase, parties.
3. Connecté : Stats (classement du club, date des données), fiche d'un joueur → « Fiche FFTT ».
4. Admin › Club → « Données de la FFTT » : couper (Stats affiche « momentanément indisponibles »), puis rétablir.
5. Licenciés → import d'un fichier avec une colonne de points : avertissement « ignorés », aucun point modifié.

## 7. Questions tranchées le 16/12/2026

- **Licences de la liste du club** : 68 licences renvoyées par la FFTT, dont 52 validées cette saison (le compte de
  Gabriel) : 37 de type `T`, 12 `P` et 3 `A`. Les 16 autres, non validées, n'ont ni type ni points mensuels : elles
  sont écartées des pages publiques et n'ont pas de fiche FFTT.
- **Type `A`** = licence **Dirigeant** (président, trésorier et secrétaire du club, selon Gabriel). Elle permet de
  jouer en compétition : ces licences restent classées par points (lues comme type inconnu, sans libellé).
- **Points des compositions (R10) et des têtes de série** : **situation mensuelle** (`pointm`), confirmée par Gabriel.
