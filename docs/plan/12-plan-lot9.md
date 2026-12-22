# Lot 9 — Analyse vidéo de la balle (décisions et mise en service)

Lot réalisé le 12/12/2026. Spécification : section « Lot 9 » de `02-specs-jso-tt.md`. Code : `src/mobile-app/utils/traceur/`
(moteur), `hooks/useTraceur.ts`, `components/traceur/`, route `app/analyse.tsx`.

## 1. Décisions

| Sujet | Décision |
| :--- | :--- |
| Où se fait l'analyse | **Dans le navigateur du téléphone** (Gabriel, 12/12) : page `/analyse` de la version web, calcul sur l'appareil. Pas de nouvel APK : l'application Android ouvre cette page dans le navigateur. Aucun serveur, aucun coût. |
| Ce qui est mesuré | **Vitesse et trace, effet estimé, rebonds** (Gabriel, 12/12). Le geste du joueur (pose détectée par IA) est reporté. |
| Ce qui est gardé | **Rien** (Gabriel, 12/12) : ni la vidéo ni les résultats ne quittent l'appareil. Pas de changement d'API ni de base. |
| Accès | Page publique, comme `/installer` : un membre Android n'a pas à se reconnecter dans Chrome. Aucune donnée du club n'y apparaît. |
| Méthode | Vision par ordinateur et physique, sans modèle d'IA à télécharger : calage sur les 4 coins de la table (position et focale de la caméra), repérage de la balle par différence entre images, suivi, détection des frappes et des rebonds, puis ajustement d'un modèle physique (gravité, frottement de l'air, effet Magnus) sur chaque trajectoire. L'effet est déduit de la courbure du vol. |

## 2. Ce que contient le lot

- **Moteur** `utils/traceur/` (TypeScript pur, sans dépendance, testable dans Node) : `camera.ts` (calage, avec le haut
  du filet en option), `detect.ts` (repérage, robuste au scintillement des néons), `track.ts` (suivi, frappes,
  rebonds), `physique.ts` (modèle et ajustement, incertitude de l'effet), `analyse.ts` (coups, service, effet,
  contrôle de la cadence par la gravité), `algebre.ts`.
- **Lecture de la vidéo** (`hooks/useTraceur.ts`) : image par image avec `requestVideoFrameCallback`. La vidéo défile
  au ralenti, et la vitesse de lecture s'adapte : plus lente si le navigateur saute des images, plus rapide après un
  passage sans saut. L'écran reste allumé pendant l'analyse quand le navigateur le permet. La cadence du fichier
  est mesurée en deux passes, pour ne pas fausser les vitesses si le navigateur saute une image sur deux.
- **Écran web** (`Traceur.web.tsx`) : choix de la vidéo, calage (toucher les 4 coins, loupe pour ajuster, haut du
  filet facultatif), choix de l'image du calage et de la cadence de tournage, analyse avec la balle repérée en direct,
  résultats (liste des coups, rebonds vus de dessus, trajectoires vues de côté) et rejeu au ralenti ×8, ×4 ou en temps
  réel avec la trace de la balle et la vitesse du coup.
- **Android** (`Traceur.tsx`) : Réglages → Outils → « Analyse vidéo » explique le principe et ouvre la page dans le
  navigateur. Guide « Bien filmer » commun aux deux.
- Les pages publiques (`/installer`, `/analyse`, `/confidentialite`) s'affichent sans attendre le réveil du serveur.
- `render.yaml` : `media-src 'self' blob:` ajouté à la politique de sécurité (lecture de la vidéo choisie).
- « Quoi de neuf » : entrée `lot9`.
- **Banc d'essai** `scripts/traceur-essai.ts` : un échange simulé avec une physique volontairement différente (effet
  latéral, rebond avec frottement), dessiné image par image puis analysé ; compare les mesures à la vérité.
- **Ajouté au lot 14** (`17-plan-lot14.md`) : `echanges.ts` range les rebonds par échange et propose qui a marqué, d'après
  les Règles du jeu (2.10) ; pas d'avis quand la fin de la balle ne se voit pas. Le banc simule aussi la fin du point
  (`coups=`, `fin=gagnant`, `fin=filet`, `fin=dehors`).

## 3. Bien filmer (à dire aux membres)

- **Au ralenti** : 120 ou 240 images par seconde (mode « Ralenti » de l'appareil photo). Une vidéo normale (30 i/s)
  donne une vitesse approximative et rarement l'effet.
- **Téléphone posé**, à l'horizontale, immobile (sur une chaise, un sac ou un petit trépied).
- **De côté**, un peu plus haut que la table, à 2 ou 3 m : toute la table dans l'image, si possible sans autre table
  derrière.
- **Balle bien visible** : pas de mur blanc ni de fenêtre derrière la trajectoire.
- **Courte** : 5 à 15 s d'échange.
- **Droit à l'image** : ne filmer que des joueurs d'accord, et pour un mineur avec l'accord de ses parents.

Sur iPhone, un ralenti partagé ou exporté est souvent enregistré à 30 images par seconde : la page indique la cadence
du fichier. Choisir alors la cadence du tournage (souvent 240). Si elle est oubliée, une alerte dans les résultats le
signale, car la balle tombe alors bien trop lentement.

## 4. Mise en service

Rien à faire sur Render ni sur l'API : le push sur `main` reconstruit le site `pingmaster-web` avec la nouvelle
politique de sécurité. Puis `eas update --channel preview --platform android` (ligne dans les Réglages, écran
Android, « Quoi de neuf »).

Contrôles : `https://pingmaster-web.onrender.com/analyse` s'ouvre sans compte ; l'en-tête
`Content-Security-Policy` du site contient `media-src 'self' blob:`.

## 5. Essais sur le téléphone

1. Filmer 5 à 10 s d'échange au ralenti, téléphone posé sur le côté de la table.
2. **Android** : application → Réglages → Analyse vidéo → « Ouvrir l'analyse » (Chrome) → Choisir une vidéo.
   **iPhone** : Safari → `pingmaster-web.onrender.com/analyse`.
3. Toucher les 4 coins du plateau, ajuster avec la loupe, puis placer le haut du filet (plus précis). Vérifier que le
   cadre bleu suit la table et que le trait du filet tombe sur le vrai. Vérifier la cadence.
4. Lancer l'analyse et garder l'écran allumé. Toucher ensuite un coup pour le revoir au ralenti.
5. Envoyer à Claude 2 ou 3 de ces vidéos, **hors Git** (dossier `src/backend/donnees_locales/`, ignoré), pour régler le
   repérage de la balle sur de vraies conditions.

## 6. Résultats des essais

Banc d'essai (Node, scène simulée, physique différente de celle du moteur), 7 échanges de 5 à 9 coups, à 120 et
240 i/s, avec et sans scintillement des néons : tous les coups retrouvés, vitesse à 1,2–2,6 % près, effet à
3–6 tr/s près en moyenne et toujours du bon sens, rebond à 2–3 cm, hauteur au-dessus du filet à moins de 1 cm.

Essai de bout en bout dans Chrome (taille téléphone, export web servi avec la politique de sécurité de
`render.yaml`, pilotage automatique) sur une vraie vidéo H.264 de la même scène (9 coups) :

| Vidéo | Passages | Coups | Vitesse (écart moyen) | Effet (écart moyen) | Durée d'analyse |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 240 i/s, 5,3 s | 3 avec les 4 coins, 1 avec le filet en plus | 9/9 à chaque fois | 1,1 à 2,9 % | 3,6 à 4,1 tr/s ; 2,8 avec le filet | 45 à 51 s |
| Ralenti enregistré à 30 i/s (43 s), cadence 240 choisie | 1 avec les 4 coins, 1 avec le filet en plus | 9/9 | 1,5 et 2,2 % | 4,2 tr/s ; 2,4 avec le filet | 48 s |
| Le même, cadence laissée à 30 | 1 | alerte « ralenti ×8 enregistré à vitesse normale, refais le calage avec 240 images/s » | – | – | – |

Les vitesses affichées sont arrondies au km/h, ce qui compte dans ces écarts ; le sens de l'effet est toujours le bon.
Placer le haut du filet améliore surtout l'effet. Aucun message d'erreur dans la console du navigateur.

## 7. Limites connues

- **Pas encore essayé sur une vraie vidéo du club** ni sur un vrai téléphone : flou de bougé, compression, éclairage,
  autres tables et balle sur fond clair demanderont sans doute de régler le repérage (seuils de `detect.ts`).
- Une seule caméra : la profondeur vient du calage et des rebonds. L'effet latéral n'est pas mesuré, et l'effet est une
  estimation (type et ordre de grandeur), dite incertaine quand la courbe ne suffit pas.
- Vue depuis un bout de la table : le calage marche, mais frappes et rebonds sont moins bien repérés (méthode pensée
  pour la vue de côté).
- Durée : environ 10 s d'analyse par seconde de vidéo à 240 i/s sur un ordinateur, sans doute plus sur un téléphone
  ancien. La page doit rester ouverte, écran allumé.
- Navigateurs : Chrome ou Edge, Safari iOS 15.4 ou plus récent, Firefox 132 ou plus récent. Vidéo HEVC lisible
  seulement si l'appareil la décode (presque toujours sur un téléphone récent).

## 8. Suite possible

- Régler le repérage sur les vidéos réelles du club (priorité).
- Geste du joueur : pose détectée sur l'appareil (MediaPipe), sans envoi de la vidéo.
- Enregistrer une analyse dans sa fiche joueur, avec son accord, pour suivre ses progrès.
- Effet latéral, avec une deuxième caméra ou en s'appuyant sur la déviation au rebond.
