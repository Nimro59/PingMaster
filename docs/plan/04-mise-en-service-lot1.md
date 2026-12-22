# PingMaster — Mettre en service le lot 1 (et finir la remise en ordre)

> **Terminé** : l'API et l'APK du lot 1 sont en service depuis longtemps, remplacés par ceux des lots suivants, et l'historique Git
> est purgé (vérifié le 22/12/2026). Guide gardé pour mémoire ; ce qui reste à faire : `02-specs-jso-tt.md`, §7.

Guide à suivre **dans l'ordre**, une seule fois. Toutes les commandes sont pour **PowerShell** (terminal de VS Code).
Durée : environ 1 h 30, dont 20 à 60 min d'attente pendant la fabrication de l'APK.

Ce guide remplace les étapes 1, 4.4, 5, 6, 7 et 8 de `01-remise-en-ordre.md` : les étapes 2, 3 et 4.1 à 4.3 sont déjà faites,
et `expo-updates` est déjà installé et configuré.

---

## Pourquoi cet ordre

| Partie | Effet sur les utilisateurs actuels |
| :--- | :--- |
| **A. Préparer** (GitHub privé, Firebase, APK) | Aucun : rien ne change en ligne. |
| **B. Mettre en ligne** (Render, push, première connexion) | L'ancien APK cesse de fonctionner : il ne sait pas se connecter. La base Neon est vide, aucune donnée n'est perdue. |
| **C. Purger l'historique Git** | Aucun. À faire **après** le push, sinon les commits du lot 1 seraient effacés de ton PC. |

Fais A d'un coup, puis B et C quand tu as une heure devant toi.

---

## A. Préparer (sans rien casser)

### A1. Passer le dépôt GitHub en privé (2 min)

1. Sur GitHub, ouvre le dépôt **PingMaster** → **Settings** → **General**.
2. Tout en bas, **Danger Zone** → **Change visibility** → **Make private** → confirme.
3. Vérifie que Render a toujours accès : Render → service **pingmaster-api** → **Settings** → section **Build & Deploy** → **Repository**.
   - Si le dépôt apparaît normalement (connecté par ton compte GitHub) : rien à faire.
   - S'il est indiqué comme URL publique ou en erreur : **Edit** et reconnecte-le via ton compte GitHub, en donnant accès au dépôt PingMaster.

### A2. Créer le projet Firebase et récupérer `google-services.json` (10 min)

Firebase est le service de Google qui achemine les notifications sur Android. Il est gratuit. Ce fichier doit être **dans l'APK** dès
maintenant, sinon les notifications du lot 3 demanderaient un nouvel APK.

1. Ouvre <https://console.firebase.google.com> avec ton compte Google.
2. **Créer un projet** (ou « Ajouter un projet ») → nom : `PingMaster` → **Continuer**.
3. Google Analytics : **désactive-le** (inutile ici) → **Créer le projet** → **Continuer**.
4. Sur la page du projet, clique sur l'icône **Android** (« Ajouter une application »).
5. **Nom du package Android** : `com.gabrielmorin.pingmaster` (exactement, c'est celui de `app.json`).
   Surnom : `PingMaster`. Laisse « Certificat de signature SHA-1 » vide. → **Enregistrer l'application**.
6. **Télécharger google-services.json**. Enregistre-le ici :
   `Documents\Gabriel\Projet Perso\PingMaster\src\mobile-app\google-services.json`
7. Les écrans suivants parlent d'ajouter le SDK Firebase : clique **Suivant** jusqu'au bout puis **Accéder à la console**. Expo s'en charge, il n'y a rien à coder.

Contrôle (le fichier doit être ignoré par Git, la commande doit afficher une ligne contenant `google-services.json`) :

```powershell
cd "$HOME\Documents\Gabriel\Projet Perso\PingMaster"
git check-ignore -v src/mobile-app/google-services.json
```

### A3. Confier le fichier à EAS (5 min)

EAS fabrique l'APK sur ses serveurs, à partir de tes fichiers **suivis par Git** : un fichier ignoré n'y est pas envoyé.
On le dépose donc dans EAS sous forme de « variable fichier » secrète.

```powershell
cd "$HOME\Documents\Gabriel\Projet Perso\PingMaster\src\mobile-app"
eas whoami
```

Si la réponse n'est pas ton adresse e-mail, lance `eas login`. Ensuite :

```powershell
eas env:create --name GOOGLE_SERVICES_JSON --type file --value ./google-services.json --visibility secret --environment preview --environment production
eas env:list --environment preview
```

La liste doit contenir `GOOGLE_SERVICES_JSON`.
Si le fichier manque malgré tout, le build s'arrêtera avec le message « google-services.json absent ». Il ne produira donc jamais d'APK sans notifications.

### A4. Fabriquer le nouvel APK (5 min + attente)

```powershell
cd "$HOME\Documents\Gabriel\Projet Perso\PingMaster\src\mobile-app"
eas build -p android --profile preview
```

- Réponds « oui » si EAS propose de réutiliser le keystore existant (c'est la clé de signature de tes APK précédents).
- L'attente dans la file gratuite varie de 10 à 60 min. Tu peux fermer le terminal : le build continue en ligne, et sa page
  s'affiche sur <https://expo.dev> → projet **pingmaster** → **Builds**.
- À la fin : un lien et un QR code de téléchargement. **N'installe pas encore l'APK** : il a besoin de l'API du lot 1 (partie B).

---

## B. Mettre en ligne

### B1. Variables Render (10 min)

Génère d'abord une clé secrète pour les jetons de connexion (elle s'affiche une fois ; copie-la) :

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Puis, sur Render → **pingmaster-api** → **Environment** :

| Variable | Valeur | Remarque |
| :--- | :--- | :--- |
| `DATABASE_URL` | déjà présente (chaîne de connexion Neon) | Vérifie qu'elle existe ; sinon recolle-la depuis Neon. |
| `JWT_SECRET` | la clé générée ci-dessus | **Ne la change plus ensuite** : la changer déconnecte tout le monde. |
| `ADMIN_EMAIL` | ton adresse e-mail | Celle avec laquelle tu t'inscriras en premier. |

Ajoute chaque variable avec **+ Add Environment Variable**, puis **Save Changes**. Si Render propose de redéployer, choisis
**Save only** (enregistrer sans redéployer) : le push de l'étape B2 s'en chargera.

Puis **Settings** → **Build & Deploy**, et vérifie :

- **Root Directory** : `src/backend`
- **Build Command** : `pip install -r requirements.txt`
- **Start Command** : remplace par `uvicorn api:app --host 0.0.0.0 --port $PORT` (sans `--reload`) → **Save Changes**.

### B2. Pousser le code (2 min)

```powershell
cd "$HOME\Documents\Gabriel\Projet Perso\PingMaster"
git status -sb
git push origin main
```

`git status -sb` doit afficher `## main...origin/main [ahead N]` et aucune autre ligne (rien en cours de modification).
Le push envoie la remise en ordre, le lot 1 et ce guide ; Render redéploie tout seul.

### B3. Vérifier le déploiement (5 min)

1. Render → **pingmaster-api** → **Logs**. Attends ces lignes :
   - `Migration 1 « socle » appliquée.` puis `Migration 2 « comptes » appliquée.`
   - `Application startup complete.`
   Si tu lis `ATTENTION : JWT_SECRET absente`, la variable n'est pas enregistrée : retourne en B1.
2. Ouvre <https://pingmaster-api.onrender.com/>. Réponse attendue :
   `{"status":"online","version":"1.2.0","base":"PostgreSQL"}`
   Si tu lis `"base":"SQLite"`, `DATABASE_URL` manque (B1).

### B4. Installer l'APK et créer ton compte admin (5 min) — **sans attendre**

Tant que ton compte n'existe pas, quiconque connaît `ADMIN_EMAIL` pourrait s'inscrire à ta place sans code club.

1. Sur le téléphone, ouvre le lien du build (A4), télécharge l'APK et installe-le par-dessus l'ancien (« Mettre à jour »).
2. Ouvre l'app → **Inscription** : prénom, nom, e-mail = **exactement** `ADMIN_EMAIL`, mot de passe (8 caractères minimum),
   **code club laissé vide**, active « J'ai lu la politique de confidentialité » → **Créer mon compte**.
3. L'écran « Qui es-tu ? » s'ouvre. La liste des licenciés est vide jusqu'au lot 2 : touche **Plus tard**.
4. **Réglages** : ton rôle doit afficher **Admin**.

### B5. Régler le club (5 min)

**Réglages** → **Administration** → onglet **Club** :

- Nom : `J.S. Ouroux TT`, n° d'affiliation FFTT (à vérifier sur ta licence ou SPID), ville, nom et adresse de la salle → **Enregistrer**.
- **Code d'invitation** : choisis un code d'au moins 6 caractères, difficile à deviner
  → **Enregistrer le code**. C'est lui que les membres saisiront à l'inscription. Tu pourras le changer à tout moment, ce qui bloque l'ancien.

### B6. Tester (10 min)

Avec une **deuxième adresse e-mail** (une autre boîte à toi), sur le même téléphone après **Mon compte → Se déconnecter**,
ou sur un autre téléphone :

- [ ] Inscription avec un **mauvais** code club → refusée ; avec le bon code → acceptée, rôle **Membre**.
- [ ] Le membre ne voit pas le bouton **+** de l'accueil, ni **Administration** dans les réglages.
- [ ] Reconnecté en admin : **Administration → Membres** affiche le compte ; passe-le **Entraîneur**. Une fois reconnecté, il voit le bouton **+**.
- [ ] **Mot de passe temporaire** sur ce compte → la connexion avec ce mot de passe oblige à le changer.
- [ ] Sur ce compte : **Mon compte → Supprimer mon compte** → il disparaît de la liste des membres.

Le rattachement aux licenciés et le pointage parent/enfants se testeront après le lot 2 (import des licenciés).

---

## C. Purger l'historique Git (20 min)

À faire **après B2** : tous tes commits doivent être sur GitHub. Vérifie d'abord :

```powershell
cd "$HOME\Documents\Gabriel\Projet Perso\PingMaster"
git fetch origin
git status -sb
```

La première ligne doit être exactement `## main...origin/main` (sans « ahead ») et aucune autre ligne ne doit suivre.

### C1. Réécrire l'historique sur une copie neuve

```powershell
cd "$HOME\Documents\Gabriel\Projet Perso"
python -m pip install git-filter-repo
git clone https://github.com/Nimro59/PingMaster.git PingMaster-purge
cd PingMaster-purge

python -m git_filter_repo --invert-paths `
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

Contrôles (les deux premières commandes ne doivent **rien** afficher) :

```powershell
git log --all --oneline -- src/backend/pingpong.db
git log --all --oneline -- src/backend/importer_joueurs.py
git count-objects -vH
git log --oneline -n 3
```

`size-pack` doit être de quelques Mo (au lieu d'environ 67 Mo). Les messages des 3 derniers commits doivent être les mêmes que
ceux affichés par `git log --oneline -n 3` dans ton dossier `PingMaster` (seuls les identifiants changent).

### C2. Remplacer l'historique sur GitHub

```powershell
git remote add origin https://github.com/Nimro59/PingMaster.git
git push origin --force --all
git push origin --force --tags
```

Render redéploie le même code : c'est normal et sans effet.

### C3. Réaligner ton dossier de travail

```powershell
cd "$HOME\Documents\Gabriel\Projet Perso\PingMaster"
git status
git fetch origin
git reset --hard origin/main
git reflog expire --expire=now --all
git gc --prune=now
```

`git status` doit indiquer « rien à valider » avant le `reset --hard` ; sinon, arrête-toi et garde le message pour la prochaine session.
Les dossiers ignorés (`node_modules`, `venv`, `google-services.json`, `donnees_locales`) ne sont pas touchés.

Ensuite, supprime le dossier `PingMaster-purge`. Garde `PingMaster-sauvegarde.git` et `PingMaster-copie-2026-11` quelques semaines,
**sur ton PC uniquement**, puis supprime-les : ils contiennent les anciennes données.

---

## Ce qui n'est PAS à faire maintenant

| Sujet | Quand |
| :--- | :--- |
| Clé de compte de service FCM v1 (`eas credentials`) | Lot 3 : elle sert à **envoyer** les notifications, pas à fabriquer l'APK. |
| `eas update` | Après le prochain lot : la mise à jour à distance remplacera les nouveaux APK. |
| `PYTHON_VERSION` sur Render | Facultatif. Ton PC teste avec Python 3.14, comme Render par défaut. |
| Vérifier l'en-tête d'adresse IP sur Render | Claude s'en charge dans un prochain lot. |
| Repasser le dépôt en public | Plus tard, si tu le souhaites, une fois l'historique purgé. |

## En cas de problème

Arrête-toi à l'étape qui coince et garde le message d'erreur exact (copie du terminal, capture des logs Render ou de l'écran du
téléphone). Donne-le en début de prochaine session.

## Récapitulatif

- [ ] A1. Dépôt GitHub privé, accès Render vérifié
- [ ] A2. Projet Firebase créé, `google-services.json` dans `src/mobile-app`
- [ ] A3. Variable EAS `GOOGLE_SERVICES_JSON` créée
- [ ] A4. APK fabriqué (pas encore installé)
- [ ] B1. `JWT_SECRET` et `ADMIN_EMAIL` sur Render, `--reload` retiré
- [ ] B2. `git push origin main`
- [ ] B3. `"version":"1.2.0","base":"PostgreSQL"` en ligne
- [ ] B4. APK installé, compte admin créé
- [ ] B5. Club réglé, code d'invitation défini
- [ ] B6. Tests avec un deuxième compte
- [ ] C1 à C3. Historique purgé, dossier réaligné
