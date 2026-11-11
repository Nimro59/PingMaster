# Lot 4 — Entraînements et présences (décisions et mise en service)

Lot réalisé le 11/11/2026. Spécification : section « Lot 4 » de `02-specs-jso-tt.md`. Référence technique :
`docs/api_endpoints.md` §7 et `docs/architecture_bdd.md` (migration 5).

## 1. Décisions

| Sujet | Décision |
| :--- | :--- |
| Droits | Groupes, joueurs des groupes, créneaux, fermetures : **bureau et admin**. Séances (corriger, notes, annuler, séance ponctuelle) : **entraîneur et plus** (décision de Gabriel, 11/11). |
| Taux de présence | Présences / (séances comptées − séances « blessé »). Absent prévenu et sans réponse font baisser le taux (Gabriel, 11/11). |
| Séance comptée | Commencée, non annulée, de l'un des groupes du joueur, après son entrée dans le groupe. **Une séance où personne n'a été pointé présent ou absent n'est pas comptée** (appel non fait : sinon tout le groupe tomberait à 0 %). |
| Ce que voient les membres | Les **prénoms des présents** des séances de leurs groupes (initiale du nom en cas d'homonymie), jamais les absences ni les motifs (Gabriel, 11/11). |
| Motifs | Données proches de la santé : encadrement et famille seulement ; jamais dans une notification ni dans l'export CSV. Précision libre seulement pour « Autre ». |
| Navigation | 5e onglet « Séances » (Gabriel, 11/11). Au lot 5, Tournoi et Championnat pourront se regrouper pour rester à 5 onglets. |
| Notifications | Nouvelle catégorie « Entraînements », **activée par défaut** : annulation, rétablissement, fermeture. Seuls les comptes rattachés aux joueurs des groupes concernés la reçoivent. |
| Heure | Toutes les règles suivent l'heure de Paris (paquet Python `tzdata`, sans code natif). |
| Ancienne app | `POST /presences` répond `410` « Mets l'application à jour » : la carte « Je suis là » de l'ancienne version ne marche plus jusqu'à la mise à jour (fermer puis rouvrir l'app). |
| Écarts assumés | `seances` gagne `groupe_id`, `titre`, `lieu`, `heure_fin`, `fermeture_id`, `maj_le` ; table `fermetures` en plus (une fermeture longue couvre aussi les séances générées plus tard) ; `joueur_groupes.depuis`. Un joueur retiré d'un groupe sort aussi des statistiques passées de ce groupe. |

## 2. Vérifications faites

- Tests : SQLite 2846 vérifications OK ; PostgreSQL (base neuve) 2853 OK ; mise à niveau d'une copie de la base de
  référence d'avant le lot 1 : migrations 1 à 5, anciens pointages repris.
- App : `tsc` et `lint` sans erreur ni avertissement ; exports Android et web OK.

## 3. Mise en service

1. Claude, après ton accord : `git push` (Render déploie l'API 1.5.0 : migration 5 au démarrage, installation de
   `tzdata`), contrôle de `GET /` (version 1.5.0), puis `eas update --channel preview --platform android`.
2. Toi, dans l'app (compte bureau ou admin) : Réglages → **Groupes et créneaux** → créer les groupes (« + »), choisir
   leurs joueurs, ajouter les créneaux (jour, heures, lieu, entraîneur). Les séances des 8 semaines apparaissent aussitôt.
   Ajouter les fermetures connues (vacances de Noël…).

## 4. Essais sur le téléphone

- Onglet Séances : séances de tes groupes ; un entraîneur voit toutes les séances avec les compteurs.
- Accueil : la carte montre la prochaine séance ; « Prévenir d'une absence » ouvre la séance (motif) ; le jour même,
  « Je suis là » s'active 30 min avant le début et se ferme 2 h après.
- Écran d'une séance (entraîneur) : corriger un joueur, ajouter un joueur venu en plus, notes, annuler puis rétablir
  (notification « Entraînements » reçue par un autre compte du groupe).
- Réglages → Présences : taux, motifs, export CSV (choisir le dossier Téléchargements).
- Réglages → Notifications : la catégorie « Entraînements » apparaît, activée.
