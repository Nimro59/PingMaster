# PingMaster — Remise en ordre du dépôt et de la prod

Guide à suivre **dans l'ordre**, une seule fois, avant d'attaquer la version J.S. Ouroux TT.
Toutes les commandes sont pour **PowerShell** (terminal de VS Code), depuis Windows.

> **Terminé** (vérifié le 22/12/2026) : aucun des fichiers de l'étape 6 ne reste dans l'historique et Git ne suit aucun fichier sensible. Reste à supprimer du PC les deux copies de l'ancien historique (fin de l'étape 7).

> **Mise à jour du 07/11/2026** : les étapes 2, 3 et 4.1 à 4.3 sont faites. Pour les étapes restantes (1, 4.4, 5 à 8), suivre `04-mise-en-service-lot1.md`, qui les remet dans le bon ordre avec le lot 1.

Durée estimée : 1 h 30 à 2 h, build de l'APK compris.

---

## Constat (vérifié le 04/11/2026 dans le dossier local)

| Point | Détail | Conséquence |
| :--- | :--- | :--- |
| Correctifs du 28/10 **non commités** | `api.py` (~1 000 lignes modifiées), `database.py`, 7 fichiers mobiles, `README.md`, `docs/`, et `src/backend/tests/` (jamais ajouté) | Render tourne toujours sur l'ancien code ; un incident sur le PC ferait tout perdre |
| Prod sur **SQLite**, pas sur Neon | L'ancien `api.py` redéfinissait `get_db_connection()` en SQLite (note du 28/10) | Les données de prod sont effacées à chaque redémarrage de Render |
| **Données réelles** sur un dépôt public | `src/backend/pingpong.db` (joueurs réels, licences), `src/backend/importer_joueurs.py` (8 joueurs) ; dans l'historique : `PingMaster.docx`, `PingMaster_retravaille.docx`, `formulaire-api-1484.pdf`, `~$*.docx`, `Instruction commit GitHub.png` | Données personnelles exposées, même après suppression (historique Git) |
| `node_modules` suivi par Git | 36 751 fichiers, depuis le commit `a4ee1a15` | Dépôt de 67 Mo, clones lents |
| `src/.venv` non ignoré | Le `.gitignore` ne couvre que `src/backend/venv/` | Un `git add -A` ajouterait tout un environnement Python |
| `src/.vscode` suivi | Réglages d'éditeur personnels | Bruit dans le dépôt |
| `expo-updates` absent | Ni dans `package.json`, ni dans `app.json` | `eas update` ne peut rien mettre à jour : chaque changement demande un nouvel APK |
| Aucun secret dans l'historique | Pas d'URL `postgresql://…` trouvée dans `src/`, `docs/`, `README.md` | Pas de mot de passe Neon à changer |

---

## Étape 1 — Passer le dépôt GitHub en privé (2 min)

1. GitHub → dépôt **PingMaster** → **Settings** → **General** → tout en bas, **Danger Zone** → **Change visibility** → **Make private**.
2. Vérifier que Render a toujours accès au dépôt : Render → **pingmaster-api** → **Settings** → **Build & Deploy** → **Repository**.
   - Si le dépôt est relié par ton compte GitHub (application Render), rien à faire.
   - S'il est relié par une URL publique, cliquer **Edit** et le reconnecter via le compte GitHub (donner l'accès au dépôt PingMaster).

> EAS Build envoie les fichiers **de ton PC**, pas ceux de GitHub : le passage en privé ne change rien pour l'APK.

---

## Étape 2 — Sauvegardes avant toute manipulation (5 min)

```powershell
cd "$HOME\Documents\Gabriel\Projet Perso"

# 1. Copie complète de l'historique actuel (reste sur ton PC, ne jamais la publier)
git clone --mirror https://github.com/Nimro59/PingMaster.git PingMaster-sauvegarde.git

# 2. Copie du dossier de travail avec les correctifs non commités (sans les dossiers lourds)
robocopy PingMaster PingMaster-copie-2026-11 /E /XD node_modules venv .venv .git __pycache__
```

---

## Étape 3 — Vérifier les correctifs avant de les commiter (10 min)

**Backend**

```powershell
cd "$HOME\Documents\Gabriel\Projet Perso\PingMaster\src\backend"
.\venv\Scripts\Activate.ps1      # ou ..\.venv\Scripts\Activate.ps1 si c'est celui-là que VS Code utilise
pip install -r requirements.txt httpx
python tests\test_api.py
```

Si PowerShell refuse d'activer l'environnement : `Set-ExecutionPolicy -Scope Process Bypass`, puis relancer l'activation.

Résultat attendu, en dernière ligne : `[SQLite] 1114 vérifications OK` (le nombre peut varier légèrement).
En cas d'échec, **s'arrêter** et donner l'erreur à Claude Code avant d'aller plus loin.

**Application mobile**

```powershell
cd ..\mobile-app
npx tsc --noEmit
npm run lint
```

Aucune erreur attendue.

---

## Étape 4 — Nettoyer ce que Git suit, puis commiter (15 min)

### 4.1 Compléter le `.gitignore`

Ajouter ce bloc **à la fin** de `.gitignore` (à la racine du dépôt) :

```gitignore
# --- ENVIRONNEMENTS PYTHON (à tous les niveaux) ---
.venv/
venv/

# --- DONNÉES ET SCRIPTS LOCAUX (jamais sur GitHub) ---
src/backend/donnees_locales/
```

### 4.2 Retirer du suivi ce qui ne doit pas être sur GitHub (sans l'effacer du PC)

```powershell
cd "$HOME\Documents\Gabriel\Projet Perso\PingMaster"

git rm -r --cached --quiet src/mobile-app/node_modules
git rm -r --cached --quiet src/.vscode
git rm --cached src/backend/pingpong.db src/backend/importer_joueurs.py src/backend/scraper.py

# On range les deux scripts dans un dossier ignoré
New-Item -ItemType Directory -Force src\backend\donnees_locales | Out-Null
Move-Item src\backend\importer_joueurs.py, src\backend\scraper.py src\backend\donnees_locales\
```

`pingpong.db` reste à sa place : il est déjà ignoré par la règle `*.db`.

### 4.3 Ajouter les correctifs et vérifier avant de commiter

```powershell
git add .gitignore README.md docs CLAUDE.md src/backend src/mobile-app

# Ce qui va être commité, hors suppressions de node_modules :
git diff --cached --name-status | Select-String -NotMatch "node_modules"

# Contrôle de sécurité : cette commande ne doit RIEN afficher
git diff --cached --name-status | Select-String "^A.*(venv|\.db$|\.docx$|\.pdf$|donnees_locales)"
```

Dans la première liste, tu dois voir notamment : `M src/backend/api.py`, `M src/backend/database.py`, `A src/backend/tests/test_api.py`, `A docs/README.md`, `A CLAUDE.md`, `A docs/plan/…`, `D src/backend/pingpong.db`, `D src/backend/importer_joueurs.py`, `D src/backend/scraper.py`.

### 4.4 Commiter et pousser

```powershell
git commit -m "fix: prod sur PostgreSQL (Neon), schéma aligné, tournoi complet, tests ; retrait de node_modules et des données réelles du suivi Git"
git push origin main
```

---

## Étape 5 — Vérifier le déploiement Render (10 min)

1. Render → **pingmaster-api** → **Events** : un déploiement démarre tout seul après le push.
2. Onglet **Logs**, attendre :
   - `Base de données initialisée (PostgreSQL).`
   - `Application startup complete.`
3. Ouvrir <https://pingmaster-api.onrender.com/> dans le navigateur. Réponse attendue :
   `{"status":"online","version":"1.1.0","base":"PostgreSQL"}`
   Si tu lis `"base":"SQLite"`, la variable `DATABASE_URL` n'est pas définie dans **Environment** : la recoller (chaîne de connexion Neon).
4. **Settings** → **Start Command** : retirer `--reload` (inutile et coûteux en prod) :
   `uvicorn api:app --host 0.0.0.0 --port $PORT`
5. Facultatif : figer la version de Python (Render prend 3.14 par défaut) avec la variable d'environnement `PYTHON_VERSION` (par exemple `3.12.7`).

> La base Neon est vide : les joueurs reviendront avec l'import des licenciés (lot 2 des specs). Les données de l'ancienne prod SQLite étaient de toute façon perdues à chaque redémarrage.

---

## Étape 6 — Purger l'historique Git (20 min)

À faire **après** l'étape 4 (le dernier commit ne contient plus aucun fichier sensible).

```powershell
cd "$HOME\Documents\Gabriel\Projet Perso"
pip install git-filter-repo

# Clone neuf, obligatoire pour git filter-repo
git clone https://github.com/Nimro59/PingMaster.git PingMaster-purge
cd PingMaster-purge

git filter-repo --invert-paths `
  --path src/mobile-app/node_modules `
  --path src/backend/pingpong.db `
  --path src/backend/importer_joueurs.py `
  --path src/backend/scraper.py `
  --path PingMaster.docx `
  --path PingMaster_retravaille.docx `
  --path formulaire-api-1484.pdf `
  --path "Instruction commit GitHub.png" `
  --path-glob '~$*'
```

Si `git filter-repo` n'est pas reconnu, remplacer `git filter-repo` par `python -m git_filter_repo`.

**Contrôles avant de pousser** (les deux premières commandes ne doivent rien afficher) :

```powershell
git log --all --oneline -- src/backend/pingpong.db
git log --all --oneline -- src/backend/importer_joueurs.py
git count-objects -vH          # size-pack doit passer de ~67 Mo à quelques Mo
git log --oneline -n 3         # le dernier commit est bien celui de l'étape 4
```

**Pousser l'historique réécrit** (`git filter-repo` retire volontairement le lien `origin`) :

```powershell
git remote add origin https://github.com/Nimro59/PingMaster.git
git push origin --force --all
git push origin --force --tags
```

---

## Étape 7 — Resynchroniser ton dossier de travail (5 min)

Ton dossier `PingMaster` a encore l'ancien historique. Son contenu est identique au nouveau dernier commit, donc on aligne simplement Git :

```powershell
cd "$HOME\Documents\Gabriel\Projet Perso\PingMaster"
git status                      # doit être propre ; sinon, s'arrêter
git fetch origin
git reset --hard origin/main
git reflog expire --expire=now --all
git gc --prune=now
```

Puis supprimer le dossier `PingMaster-purge`. Garder `PingMaster-sauvegarde.git` et `PingMaster-copie-2026-11` quelques semaines, **sur ton PC uniquement**, puis les supprimer : ils contiennent les anciennes données.

> Règle pour la suite : ne jamais lancer `git reset --hard` ou `git push -f` avec des modifications non commitées.

---

## Étape 8 — Nouvel APK, avec les mises à jour à distance activées (30 min)

```powershell
cd "$HOME\Documents\Gabriel\Projet Perso\PingMaster\src\mobile-app"
npx expo install expo-updates
eas update:configure
```

`eas update:configure` ajoute dans `app.json` l'adresse des mises à jour et la `runtimeVersion`, et un canal dans `eas.json`. Vérifier que le profil `preview` de `eas.json` contient bien `"channel": "preview"`, sinon l'ajouter.

```powershell
eas build -p android --profile preview
```

Installer le nouvel APK par-dessus l'ancien (« Mettre à jour »). Ensuite :

| Type de changement | Commande |
| :--- | :--- |
| Code de l'app (écrans, logique, styles) | `eas update --branch preview --message "…"` puis fermer/rouvrir l'app deux fois |
| Nouveau module natif, icône, `app.json`, version de l'app | nouveau `eas build -p android --profile preview` |
| API (backend) | `git push` : Render redéploie seul |

> Le lot 1 des specs ajoute plusieurs modules natifs d'un coup (connexion sécurisée, notifications, import de fichier) : il demandera **un** nouvel APK, puis tout le reste passera par `eas update`.

---

## Étape 9 — Visibilité du dépôt (facultatif)

Une fois l'historique purgé, le dépôt ne contient plus de données personnelles. Tu peux :

- le **laisser privé** pendant la phase « club unique » ;
- ou le **repasser public** (portfolio, lien dans la demande FFTT). GitHub peut garder un temps en cache les anciens commits consultés par leur identifiant ; en cas de doute, demander leur purge au support GitHub.

---

## Récapitulatif

- [ ] 1. Dépôt passé en privé, accès Render vérifié (sans objet : dépôt public, étape 9)
- [x] 2. Sauvegardes faites (`PingMaster-sauvegarde.git`, `PingMaster-copie-2026-11`)
- [x] 3. Tests backend OK, `tsc` et `lint` OK
- [x] 4. `.gitignore` complété, fichiers sensibles retirés du suivi, commit poussé
- [x] 5. Render sur PostgreSQL (`"base":"PostgreSQL"`), `--reload` retiré
- [x] 6. Historique purgé et poussé en force
- [x] 7. Dossier local resynchronisé, dossier de purge supprimé
- [x] 8. `expo-updates` installé, nouvel APK installé
- [x] 9. Visibilité du dépôt décidée : public
