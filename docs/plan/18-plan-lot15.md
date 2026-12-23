# Lot 15 — Premiers retours du club (choix, causes et mise en service)

Lot fait les 22 et 23/12/2026, après l'installation de l'application chez le président et le trésorier.

## 1. Demandes de Gabriel (22/12/2026) et réponses

| Demande | Réponse |
| :--- | :--- |
| Confirmer le mot de passe à la création du compte | Champ demandé deux fois, écart écrit sous le champ. |
| Une messagerie par journée de match, comme dans SportEasy, en plus de celle des équipes (président) | Une discussion par **rencontre** et une par **journée** (toutes les équipes), dans Discussion et sur la page du match. |
| Les disponibilités les plus complètes possible, avec un statut « réserve » | « En réserve », moments de la journée où l'on n'est pas libre, voiture, mot ; toute la phase d'un coup ; « Qui est disponible ? » pour les capitaines, avec relance. |
| Première page buguée au premier lancement, table de choix mal faite | Causes au §2. Page d'accueil refaite, sans table. |
| Une installation claire partout, pour ceux qui s'y connaissent le moins | Page `/installer` dessinée étape par étape, affiche refaite, guide imprimable, aperçu du lien dans WhatsApp, installation sans fichier. |
| Un brûlage parfaitement calé et lisible, avec les équipes où chacun peut encore jouer ; données de la J6 fausses | Règle corrigée (§2), tableau refait, annotation reprise dans les compositions, les disponibilités et la page d'une équipe. |
| Suivi administratif : une recherche n'affiche que le fond bleu | Défaut d'Android corrigé dans toutes les listes (§2). |
| Une proposition d'équipes pour toutes les rencontres à venir | « Équipes proposées » (§3). |
| Un mail au président avec les documents utiles, un message dans le groupe WhatsApp | Textes prêts, envoyés sur accord de Gabriel, **après** la mise en ligne du nouvel APK. |

## 2. Causes trouvées

- **Premier lancement.** L'APK partagé date du 8 novembre et contient un code où toute requête échoue (« Cannot assign to
  read-only property 'NONE' », corrigé depuis par `eas update`). Au premier lancement, Android montre toujours le code de l'APK ;
  la mise à jour arrive au suivant. D'où l'ancienne page, l'inscription impossible, puis la bonne page une fois relancée.
  Aucune mise à jour ne peut réparer cet APK : il en faut un **nouveau**. À partir de lui, l'app attend la dernière version au
  premier lancement (`hooks/useMaj.ts`, 25 s au plus).
- **Brûlage de la J6.** L'équipe 3 était exempte : faute de feuille, l'app recomptait ses joueurs de la J5, même ceux qui avaient
  joué en équipe 2 ce jour-là. Un joueur ne compte plus que pour une équipe par journée. L'autre cas n'était pas une erreur de
  calcul : l'adversaire de l'équipe 4 avait déclaré forfait, et le joueur figure sur la feuille officielle sans avoir joué. Le
  règlement le compte ; l'app l'affiche désormais « inscrit, sans jouer ».
- **Fond bleu seul.** React Native 0.81 sur Android : une ligne à qui un filtre retire une bordure, dans une vue qui coupe ce
  qui dépasse, cache son contenu (largeur de bordure invalide). Toutes les bordures sont maintenant écrites, même nulles
  (`edge` dans `components/ui/Group.tsx`).

## 3. Équipes proposées : règles suivies, à confirmer par Gabriel

1. **Jamais** : indisponible, pas libre à ce moment-là, brûlé, hors des points de la division, déjà pris la même journée ou le
   même jour, licence Loisir, limites de la 2e journée, des étrangers et des mutés.
2. **D'abord compléter les équipes**, la première avant la dernière.
3. **Équipes habituelles** (par défaut) : chacun dans son équipe, temps de jeu partagé quand l'équipe a plus de joueurs que de
   places. Pour un absent en équipe 1, on préfère décaler un joueur de chaque équipe plutôt que d'y envoyer un joueur de la 5.
4. **Les plus forts** : les points d'abord, équipe après équipe.
5. À choix égal : dispo, puis sans réponse (les plus réguliers de l'équipe d'abord), puis incertain, puis en réserve.
6. **Brûlage** : une journée compte pour les suivantes ; un match qui écarterait un joueur de son équipe est évité, d'autant plus
   qu'il reste de journées.
7. C'est une proposition : rien n'est enregistré ni envoyé avant qu'un capitaine garde un brouillon, puis le publie.

L'équipe habituelle : l'effectif choisi par le bureau ; à défaut, l'équipe où le joueur a le plus joué dans la phase, sinon dans
la précédente.

## 4. Discussions des matchs : règles, à confirmer par Gabriel

1. D'un match : joueurs de l'équipe, convoqués venus d'ailleurs, leurs parents, le capitaine. D'une journée : tous ceux-là, pour
   toutes les équipes, et ceux qui se sont dits disponibles. Le bureau les voit toutes.
2. Dans la liste de J-14 à J+7, plus la prochaine journée ; ensuite, depuis la page du match.
3. Messages effacés au bout d'un an.

## 5. Mise en service, dans l'ordre

1. **Push sur `main`** (fait le 23/12/2026) : Render déploie l'API (migration 15) et reconstruit le site. En production, l'API ne
   donne pas sa version : `/championnat/prevision` répond 401 sans compte (404 : ancienne version).
2. **`eas update`** (fait le 23/12/2026), depuis `src/mobile-app` :
   `eas update --channel preview --platform android --message "Lot 15"`. La nouvelle app a besoin de la nouvelle API : jamais
   l'inverse. Une app pas encore mise à jour continue de marcher.
3. **Nouvel APK** (en ligne le 23/12/2026) : `eas build --profile preview --platform android`. Remplacer le fichier dans Google Drive
   par « Gérer les versions » (le lien reste le même), puis changer `APK_SHA256` dans `constants/config.ts`
   (`Get-FileHash PingMaster.apk`).
4. **Essai sur un téléphone** qui n'a jamais eu l'app (ou après l'avoir désinstallée) : lien de l'affiche, téléchargement,
   premier lancement, création d'un compte.
5. Alors seulement : mail au président, message dans le groupe, affiche à la salle.
6. Affiche et guides, si une étape change : `node docs/diffusion/affiche.js docs`.

**Développeur vérifié par Google.** L'obligation s'étend au monde entier à partir de janvier 2027 : d'abord dans les magasins
d'applications, puis en quelques mois à toute installation, fichier APK compris (blog Android Developers, 19/11/2026). Sans elle,
le membre devra passer par un parcours spécial, fait pour dissuader. À faire par Gabriel : ouvrir un compte sur l'Android Developer
Console, faire vérifier son identité et y enregistrer `com.gabrielmorin.pingmaster`. Le compte gratuit « distribution limitée »
s'arrête à 50 téléphones, sur invitation. L'installation sans fichier, depuis Chrome, n'est pas concernée.

## 6. Essais

Faits : suite de l'API sur SQLite et PostgreSQL ; toutes les pages ouvertes dans Chrome (taille téléphone) avec trois comptes, sans
erreur ; parcours d'un nouveau membre, de la première page à l'accueil ; affiche et guides relus, QR codes décodés. Avec les vraies
données du club, le 23/12/2026 : brûlage de la journée 6 (les deux joueurs signalés), équipes de départ de la phase 2.

À faire sur un téléphone :

- [ ] Premier lancement du nouvel APK, et création d'un compte sans relancer.
- [ ] Suivi administratif : chercher un joueur, cocher une case.
- [ ] Installation sur un Samsung récent (« Bloqueur automatique ») et sur un iPhone.
- [ ] Notification d'un message dans la discussion d'un match.
