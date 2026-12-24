# PingMaster — contexte pour Claude Code

Application mobile de gestion de club de tennis de table, développée par Gabriel MORIN.

**Direction actuelle (depuis le 04/11/2026)** : l'application sert **uniquement le club J.S. Ouroux TT**
(Ouroux-sur-Saône, 71). Elle doit devenir complète pour la vie de ce club avant toute ouverture à d'autres clubs.
Le multi-club n'est **pas** exposé dans l'interface, mais le modèle de données reste prêt pour l'accueillir plus tard.

- Plan de travail : `docs/plan/02-specs-jso-tt.md` (specs par lots) et `docs/plan/03-prompts-claude-code.md`.
- Remise en ordre Git / prod : `docs/plan/01-remise-en-ordre.md` ; ce qu'il reste à faire à Gabriel (mise en service du lot 1, purge de l'historique) : `docs/plan/04-mise-en-service-lot1.md`.

## Structure

```text
src/backend/        API FastAPI (api.py), base (database.py), tests (tests/test_api.py)
src/mobile-app/     App Expo / React Native / TypeScript (Expo Router)
  app/              écrans ; (tabs)/ = barre d'onglets
  components/       ui/ (briques), club/, tournoi/
  hooks/            logique et appels API (useApi.ts = wrapper fetch)
  constants/        theme.ts (tokens), config.ts (API_URL)
  types/, utils/
docs/               documentation technique (alignée sur le code)
```

## Environnements

| | Développement | Production |
| :--- | :--- | :--- |
| API | `uvicorn api:app --reload --host 0.0.0.0 --port 8000` dans `src/backend` | Render, Web Service `pingmaster-api`, déployé à chaque push sur `main` |
| Base | SQLite `pingpong.db` (si `DATABASE_URL` absente) | PostgreSQL Neon (`DATABASE_URL`) |
| App | `npx expo start` dans `src/mobile-app` | APK via `eas build -p android --profile preview` ; code JS via `npm run maj` (`eas update`) |
| Web (iPhone, ordinateur) | `npx expo start --web` dans `src/mobile-app` | Render, site statique `pingmaster-web` (`render.yaml`), reconstruit à chaque push sur `main` qui touche `src/mobile-app` |

`database.py` gère les deux moteurs : requêtes écrites avec `?` (traduits en `%s` pour PostgreSQL),
`insert()` pour récupérer l'id créé, `IS_PG` pour les cas particuliers. Toute nouvelle table doit fonctionner sur **les deux**.

## Commandes de vérification (obligatoires avant de dire qu'une tâche est finie)

```powershell
# Backend (depuis src/backend, venv activé)
python tests\test_api.py          # doit finir par « N vérifications OK »

# App (depuis src/mobile-app)
npx tsc --noEmit
npm run lint
```

Chaque nouvelle route ou règle métier ajoute ses vérifications dans `tests/test_api.py`.

## Règles de code

1. Pas de commentaire évident ; un commentaire seulement pour une logique non triviale (règlement FFTT, algorithme).
2. Noms courts et lisibles, en cohérence avec l'existant (`fetchPools`, `isLoad`, `onSub`…).
3. Pas de duplication : logique et `fetch` dans `hooks/`, écrans centrés sur l'affichage.
4. Interface : uniquement les tokens de `constants/theme.ts` (couleurs, `sp`, `rad`, typo) et les composants de `components/ui/`.
5. Scores, points, classements : `fontVariant: ['tabular-nums']`.
6. TypeScript strict, aucun `any` nouveau.
7. Nouvelle dépendance native (module Expo avec code natif) : la signaler explicitement, car elle impose un nouvel APK.
8. `API_URL` uniquement dans `constants/config.ts`.

## Règles de données et de sécurité

- **Jamais de données réelles dans Git** : pas de base `.db`, pas de liste de licenciés, pas d'export SPID, pas de coordonnées.
  Les fichiers de travail locaux vont dans `src/backend/donnees_locales/` (ignoré).
- Aucun secret dans le code : `DATABASE_URL`, clés JWT, clés FFTT, identifiants push → variables d'environnement Render.
- Toute route qui écrit doit vérifier l'utilisateur connecté et son rôle (après le lot 1).
- Données personnelles minimales (RGPD) ; prévoir la suppression de compte ; attention particulière aux mineurs.
- Données FFTT (si l'API est obtenue) : appels côté serveur uniquement, cache 24 h maximum, source FFTT affichée.

## Git

- Branche `main` ; commits en français, préfixés `feat:`, `fix:`, `docs:`, `chore:`, `test:`.
- Ne jamais lancer `git push --force` ni `git reset --hard` sans demande explicite de Gabriel.
- Vérifier `git diff --cached --name-status` avant chaque commit.
