# Lot 7 — Vie du club (décisions et mise en service)

Lot réalisé le 12/11/2026. Spécification : section « Lot 7 » de `02-specs-jso-tt.md`. Référence technique :
`docs/api_endpoints.md` §9, §10 et §12, `docs/architecture_bdd.md` (migration 8).

## 1. Décisions

| Sujet | Décision |
| :--- | :--- |
| Périmètre | **P1 + P2 sans photos** (Gabriel, 12/11) : accueil « Aujourd'hui », agenda avec réponses, canaux, annonces, droit à l'image, anonymisation ; scoreboard en base, annuaire, documents (liens), suivi administratif. Photos (annonces, équipes en rencontre) et P3 : plus tard. |
| Canaux | **Tous écrivent** (Gabriel, 12/11) : Général (tout le club) ; un canal par équipe (joueurs de l'effectif, leurs parents, capitaine, bureau) ; Parents des jeunes (parents d'un mineur et encadrement) ; Entraîneurs ; Bureau. Épingler : encadrement, et le capitaine dans le canal de son équipe. Supprimer : son auteur, le bureau. |
| Notifications des canaux | **Canaux suivis par défaut** (Gabriel, 12/11) : tous sauf Général ; cloche par canal. « Messages des canaux suivis » activée par défaut ; un compte qui avait activé « Tous les messages » suit Général. |
| Droit à l'image | **Une seule autorisation** (Gabriel, 12/11) : photos du club dans l'app et sur ses supports publics. Sans réponse = refus. L'adulte répond pour lui, le parent pour son enfant mineur ; le bureau saisit un formulaire papier. |
| Calculateur de points | Retiré du lot 7 par Gabriel : `POST /match` et `GET /joueur/{id}/historique` répondent 410 (la table `matchs` garde l'historique). |
| Agenda | Réponse demandée par défaut pour AG, repas/fête et stage. Les membres voient le nombre de personnes attendues et les prénoms de ceux qui viennent (comme les présents d'une séance) ; l'organisateur et le bureau voient la liste complète. Rappel la veille et prévenance d'un changement ou d'une annulation pour ceux qui viennent, dans une nouvelle catégorie « Mes inscriptions à l'agenda » (activée par défaut). |
| Export vers le calendrier | Sans module natif : Google Agenda pré-rempli sur Android, fichier `.ics` sur le web (iPhone). |
| Non-lus | En base : dernier message lu par canal, dernière annonce lue. Un nouveau compte voit comme nouveaux les messages et annonces postérieurs à sa création. |
| Dossiers | Statuts seulement (licence, cotisation, attestation santé, autorisation parentale pour un mineur) ; réclamés aux familles une fois que le bureau a commencé le suivi de la saison. Relance : une par licencié et par jour. |
| Annuaire | Sur consentement, avec un numéro ; visible des membres connectés ; numéro du conducteur dans le covoiturage s'il y figure. |
| Anonymisation | 3 saisons sans licence, la saison de la désactivation comptant (inactif en septembre 2026 → anonymisé le 1er juillet 2029). Nom « Ancien Licencié », identité et historique effacés ; présences et résultats gardés. |
| Directs | En base, 20 par club, retirés après 6 h sans mise à jour ; liés à une rencontre depuis sa page. WTT simulé supprimé. |

## 2. Mise en service

1. Claude, après ton accord : `git push` (Render déploie l'API 1.8.0 : migration 8 au démarrage), contrôle de `GET /`
   (version 1.8.0), puis `eas update --channel preview --platform android`.
2. Rien à régler sur Render, Neon ou Expo. Le canal de notification « Mes inscriptions à l'agenda » apparaît sur un
   téléphone après la mise à jour de l'application.
3. À faire au club quand tu veux : Réglages → Documents du club (règlement, horaires, tarifs, formulaires en liens
   Drive) ; Réglages → Suivi administratif pour commencer la saison (les familles ne voient leur dossier qu'après la
   première pièce cochée).

## 3. Essais sur le téléphone

- Accueil : carte « Aujourd'hui · à faire » (dispos, convocation, réponse d'agenda, droit à l'image, dossier) ; carte
  « Prochaine rencontre » : choisir Dispo / Incertain / Indispo ; pastille sur l'icône Discussion quand un message
  attend.
- Actualités : catégorie à la publication (Bureau réservé au bureau) ; filtres Tout / Général / Bureau / Sportif /
  Jeunes ; « … » sur une annonce : épingler, supprimer ; marque « Nouveau » sur un autre compte.
- Agenda : créer un événement « Repas, fête » (réponse demandée cochée d'office) ; le toucher : Je viens,
  accompagnants, liste des réponses (organisateur) ; « Ajouter à mon agenda » ; changer l'heure : ceux qui viennent
  sont prévenus.
- Discussion : liste des canaux selon le compte (membre, parent d'un jeune, capitaine, entraîneur, bureau) ; écrire,
  mentionner un membre du canal ; appui long : épingler, supprimer ; cloche : suivre ou couper ; « Messages plus
  anciens ».
- Mon compte : téléphone + annuaire ; droit à l'image (moi, mon enfant) ; dossier d'inscription.
- Réglages → Annuaire (appeler, SMS), Documents du club, Suivi administratif (bureau : pièces, image papier, relance).
- Rencontre : icône radio → diffuser un match ; covoiturage : bouton d'appel du conducteur s'il est dans l'annuaire.

## 4. Limites connues

- Pas de photos ni de pièces jointes (lot à part : stockage externe à choisir).
- La liste des canaux se rafraîchit toutes les 10 s, un canal ouvert toutes les 2 s (pas de temps réel).
- Le canal d'une équipe n'existe que pour les équipes de la phase en cours (ou de la dernière phase saisie, l'été).
- Droit à l'image : recueilli, mais aucune photo n'est encore publiée dans l'app ; pas d'export de la liste.
- L'export vers le calendrier ajoute l'événement tel qu'il est : une modification ultérieure n'est pas reportée.

## 5. Fin du lot 7 (P3), même jour

| Sujet | Décision de Gabriel (12/11/2026) |
| :--- | :--- |
| Tenue du club | Les tenues sont comprises dans la licence : **aucune commande**. Modélisation et visualisation des tenues (t-shirt et short), l'actuelle et les anciennes. Gabriel enverra des photos : Claude les entrera comme tenues (réglages du dessin), via Réglages → Tenues du club (bureau) ou l'API. |
| Salle | **Pas de créneaux** : la salle est ouverte à tous (même d'autres clubs) quand quelqu'un qui a la clé est là. Idée pour plus tard : un bouton « salle ouverte » activé par un porteur de clé. |
| Matériel | **Pas de prêt** ; seulement le signalement du matériel classique abîmé (tables, filets…). |
| Sondages | Créés par l'encadrement ; votes visibles (prénoms) ou anonymes au choix du créateur. |
| Nouveautés | Fenêtre « Quoi de neuf » une fois après chaque mise à jour notable (`constants/nouveautes.ts`, mémorisée sur le téléphone), historique dans Réglages. |

Livré : API 1.9.0, migration 9 (tables neuves seulement), sans nouvel APK.

**Essais sur le téléphone**

- Réglages → Tenues du club : galerie vide au départ (« Essayer le studio ») ; bureau : « + », dessin (couleurs, motif,
  col, texte), nom, période, « Tenue actuelle », Enregistrer. Studio : De face / De dos, flocage NOM + N°.
- Réglages → Sondages : « + » (encadrement), choix, plusieurs choix, anonyme, clôture, Prévenir ; voter, changer,
  retirer son vote ; Clore, Supprimer. Accueil : « N sondages à répondre ».
- Réglages → Matériel et salle : Signaler (catégorie, où, quoi) ; encadrement : toucher un signalement → statut et
  réponse. Accueil de l'encadrement : « N signalements de matériel ».
- Au premier lancement après la mise à jour : fenêtre « Quoi de neuf ? » ; Réglages → Nouveautés.

## 6. Photos et salle ouverte (13/11/2026)

| Sujet | Décision de Gabriel |
| :--- | :--- |
| Stockage des photos | **Cloudinary** (offre gratuite) : photos en accès « authenticated », servies par des liens signés que seule l'API fabrique (non devinables, mais permanents) ; prestataire américain, mentionné dans Confidentialité. |
| Photos d'équipe | **Joueurs de la rencontre** (comptes des joueurs de la composition, leurs parents), capitaine, bureau. Retrait : son auteur, le bureau. |
| Photos d'annonce | L'auteur de l'annonce (encadrement), 4 au plus. |
| Droit à l'image | Avant chaque envoi : rappel, joueurs de la rencontre sans accord, liste du club pour l'encadrement ; confirmation obligatoire (vérifiée par le serveur). |
| Salle ouverte | Porteurs de clé désignés par le bureau ; état du jour sur l'accueil (ouverte / pas d'entraînement, un mot), **sans notification**. |

**Mise en service (Gabriel)** : créer un compte gratuit sur cloudinary.com ; dans le tableau de bord, copier la variable
« API environment variable » (`CLOUDINARY_URL=cloudinary://…`) ; sur Render (service `pingmaster-api` → Environment),
ajouter `CLOUDINARY_URL` avec cette valeur (sans le préfixe `CLOUDINARY_URL=`). Le service redémarre ; les photos
fonctionnent aussitôt. Désigner les porteurs de clé : Réglages → Matériel et salle (bureau).

**Essais sur le téléphone**

- Nouvelle annonce : « Ajouter des photos », case du droit à l'image, Publier (envoi photo par photo) ; fil : grille,
  toucher → plein écran, glisser, corbeille (auteur, bureau).
- Rencontre : section Photos → « Ajouter les photos de l'équipe » → joueurs sans accord affichés, confirmer, Envoyer.
- Accueil d'un porteur de clé : « J'ouvre la salle » / « Pas d'entraînement » ; toucher la carte pour ajouter un mot ou
  revenir à « comme d'habitude » ; un autre compte voit l'état ; le lendemain, il a disparu.

