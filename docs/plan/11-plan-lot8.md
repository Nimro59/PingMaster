# Lot 8 — Accès iPhone et diffusion au club (décisions et mise en service)

Lot réalisé le 13/11/2026. Spécification : section « Lot 8 » de `02-specs-jso-tt.md`. Référence technique :
`docs/api_endpoints.md` §14 (notifications web), `docs/architecture_bdd.md` (migration 11), `render.yaml`.

## 1. Décisions

| Sujet | Décision |
| :--- | :--- |
| Hébergeur de la version web | **Render, site statique** (Gabriel, 13/11) : même tableau de bord que l'API, gratuit, pas de mise en veille, reconstruit à chaque push sur `main` qui touche `src/mobile-app`. Décrit dans `render.yaml` (Blueprint). Adresse prévue : `https://pingmaster-web.onrender.com`. |
| Notifications sur iPhone | **Oui, notifications web** (Gabriel, 13/11) : Web Push signé VAPID, mêmes catégories et réglages qu'Android. iPhone : iOS 16.4 ou plus récent, app ajoutée à l'écran d'accueil. Marche aussi dans Chrome (Android, ordinateur), Edge et Firefox. Dépendance Python `pywebpush`. |
| Hébergement de l'APK | **Google Drive de Gabriel** (13/11) : le lien d'installation EAS expire au bout de 14 jours (l'APK 1.2.0 n'est plus téléchargeable chez Expo après le 22/11/2026). Partage « Tous les utilisateurs disposant du lien ». Nouvel APK plus tard : « Gérer les versions » dans Drive garde le même lien. |
| Supports de lancement | **Affiche A4 avec QR code** (Gabriel, 13/11) : un seul QR code, vers la page publique `/installer`, qui donne les étapes Android, iPhone ou ordinateur. Pas de diaporama : les points à dire sont au §4. |
| Code club | Jamais sur l'affiche ni sur la page `/installer` : le bureau le donne à chaque membre (il ouvre l'accès aux annonces, à la discussion et aux photos). |
| Play Store / App Store | Plus tard, à l'ouverture aux autres clubs. |

## 2. Ce que contient le lot

- **Version web** : `public/index.html` (PWA : plein écran, icône, pas de zoom quand on touche un champ),
  `public/manifest.json`, icônes, `public/sw.js` (notifications seulement, aucun cache). Sur ordinateur, l'app reste
  une colonne centrée. Barre d'onglets un peu plus haute sur le web (les libellés y étaient coupés).
- **Sécurité du site** (`render.yaml`) : politique de sécurité du contenu stricte (aucun script d'ailleurs, connexions
  vers l'API seulement, images de Cloudinary), pas d'affichage dans un cadre, HTTPS forcé ; `index.html` revalidé à
  chaque ouverture, bundle gardé un an (son nom change à chaque version).
- **Page publique `/installer`** (sans compte) : Android, iPhone, Ordinateur ; bouton de téléchargement de l'APK
  (`APK_URL` dans `constants/config.ts`), « Partager ce lien ». Accessible aussi depuis Réglages → « Installer sur un
  autre appareil ».
- **Carte « Ajoute PingMaster à ton iPhone » / « Installe l'application Android »** sur l'écran de connexion et
  l'accueil, seulement dans le navigateur d'un téléphone (« Plus tard » : cachée 14 jours).
- **Notifications web** : `GET /moi/notifications/web` (clé publique), `POST /moi/appareils` avec `plateforme: "web"`,
  retrait à la déconnexion, réglages identiques. L'adresse d'envoi n'est acceptée que chez les services Web Push
  connus (Google, Apple, Mozilla, Microsoft) : le serveur n'écrit jamais à une machine choisie par le client.
- Confidentialité, « Quoi de neuf », docs techniques mis à jour. API 1.11.0, migration 11.

Vérifications : SQLite 7 311 OK, PostgreSQL 7 318 OK, mise à niveau de la base de référence → `[1 … 11]` (deux
passages), `tsc` et `lint` sans erreur, export web. Essai réel dans Chrome (taille iPhone, Android et ordinateur,
18 écrans) sans erreur de console, avec et sans la politique de sécurité ; **notification web de bout en bout** : Chrome
abonné chez Google, API locale (signature VAPID, chiffrement), notification affichée par le service worker.

## 3. Mise en service

Faite le 13/11/2026 : APK sur Drive, `VAPID_PRIVE` sur Render, site `https://pingmaster-web.onrender.com` créé par le
Blueprint, `APK_URL` renseignée, affiche régénérée, `eas update`. Étapes, pour mémoire :

1. **APK sur Google Drive** : déposer `C:\Users\morin\Downloads\PingMaster.apk` (98 Mo, téléchargé par Claude depuis
   EAS) → clic droit → Partager → Accès général : « Tous les utilisateurs disposant du lien » (Lecteur) → Copier le
   lien → le donner à Claude.
2. **Clé VAPID sur Render** (service `pingmaster-api` → Environment) : ajouter `VAPID_PRIVE` avec le contenu de
   `src/backend/donnees_locales/vapid_prive.txt` (fichier ignoré par Git, une seule ligne), puis supprimer le fichier.
   Si la clé est perdue ou changée un jour : en créer une autre, les navigateurs se réabonnent seuls à l'ouverture
   suivante de l'app.
3. **Site web** : après le push, Render → New → Blueprint → dépôt PingMaster → nom au choix → Apply. Première
   construction : environ 5 minutes. Donner à Claude l'adresse obtenue si elle n'est pas
   `https://pingmaster-web.onrender.com` (le nom peut être pris).

Puis Claude : `APK_URL` (et `WEB_URL` si besoin) dans `constants/config.ts`, affiche régénérée
(`node docs/diffusion/affiche.js C:\Users\morin\Downloads\PingMaster-affiche.pdf`), commit, push (le site se
reconstruit), `eas update --channel preview --platform android`, contrôles : `GET /` = 1.11.0,
`GET /moi/notifications/web` = 401 sans session.

## 4. Lancement au club

1. **Avant** (admin) : Réglages → Administration → Club (nom, salle, code club) ; import des licenciés ; groupes et
   créneaux ; équipes du championnat.
2. **Bureau et entraîneurs d'abord** : leur envoyer le lien `/installer` et le code club ; une fois leur compte créé,
   leur donner leur rôle (Administration → Membres). Le bureau valide ensuite les rattachements chaque jour la
   première semaine.
3. **Affiche** à la salle (A4, imprimée en couleur ou en noir et blanc : le QR code reste lisible) et message dans le
   groupe du club, par exemple :

   > PingMaster, l'application du club, est prête : séances, championnat, tournois, annonces et discussion.
   > Installe-la ici : pingmaster-web.onrender.com/installer (Android : l'application ; iPhone : Safari → Partager →
   > Sur l'écran d'accueil). Le code club t'est donné à l'entraînement.

4. **Présentation en début de séance (5 minutes)** :
   - à quoi elle sert : « je viens / je ne viens pas » aux séances, dispos et convocations du championnat, tournois
     internes, annonces importantes, discussion par canal, agenda et photos ;
   - installer : le QR code de l'affiche ; Android = télécharger puis autoriser ; iPhone = Safari puis « Sur l'écran
     d'accueil », et ouvrir l'icône ;
   - le code club (au tableau ou de vive voix, pas affiché) ; les parents : un seul compte, puis « Qui es-tu ? » (Mon compte)
     pour rattacher chaque enfant ;
   - activer les notifications et choisir les catégories ;
   - données minimales, page Confidentialité, suppression du compte à tout moment.
5. **Première semaine** : rattachements validés, questions notées, corrections dans le « Lot de fin ».

## 5. Essais sur le téléphone

- **Android (Chrome)** : ouvrir l'adresse du site → carte « Installe l'application Android » → Comment faire →
  onglet Android → « Télécharger l'application » ouvre Drive.
- **Notifications web sans iPhone** : sur l'ordinateur (Chrome ou Edge) ou dans Chrome sur Android, se connecter au
  site → Réglages → Notifications → Activer → « M'envoyer une notification d'essai ».
- **iPhone (un membre qui en a un)** : Safari → adresse du site → Partager → Sur l'écran d'accueil → ouvrir l'icône →
  se connecter → Réglages → Notifications → Activer → essai ; toucher la notification ouvre l'écran Notifications.
- **Application Android** (après `eas update`) : Réglages → « Installer sur un autre appareil » → Partager ce lien ;
  « Quoi de neuf » montre le lot 8.

## 6. Limites connues

- iPhone : notifications seulement depuis l'icône de l'écran d'accueil, iOS 16.4 ou plus récent. L'icône garde sa
  propre connexion, distincte de Safari : se connecter depuis l'icône.
- Le site web se met à jour à chaque push, l'application Android à chaque `eas update` : les deux peuvent avoir
  quelques minutes d'écart (l'API reste compatible avec les deux).
- Notification touchée alors que le site est ouvert : l'app y va sans recharger la page ; essai fait sur le
  serveur et dans Chrome pour l'envoi, pas encore sur un iPhone réel.
- Une variable Render enregistrée avec « Save only » ne vaut qu'au déploiement suivant de l'API ; un push qui ne
  touche que `src/mobile-app` ne la redéploie pas (dossier racine `src/backend`) : Manual Deploy dans ce cas.
- Render applique `Cache-Control: no-cache` au bundle aussi (la règle `/*` l'emporte) : il est revalidé à chaque
  ouverture (réponse 304 rapide) au lieu d'être gardé un an. Sans gravité.
- Render gratuit : 100 Go de trafic par mois pour le site (largement assez), minutes de construction partagées avec
  l'API (environ 4 minutes par construction du site).
