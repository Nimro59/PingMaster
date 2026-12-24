# Prompts prêts à coller dans Claude Code

À lancer depuis la racine du dépôt `PingMaster`. Claude Code lit `CLAUDE.md` automatiquement.
Un prompt = une session. Toujours valider le plan avant le code, et relire le diff avant le commit.

---

## 0. Accompagnement de la remise en ordre

```text
Lis docs/plan/01-remise-en-ordre.md. Accompagne-moi étape par étape, dans l'ordre.
Pour chaque étape : explique ce qu'elle fait, donne-moi les commandes, et attends que je te colle le résultat avant de passer à la suivante.
N'exécute toi-même aucune commande qui modifie l'historique Git ou pousse sur GitHub (git push, git filter-repo, git reset) : c'est moi qui les lance.
Si un test échoue à l'étape 3, on s'arrête et on corrige avant de continuer.
```

---

## Modèle pour chaque lot (remplacer N)

```text
Lis CLAUDE.md puis la section « Lot N » de docs/plan/02-specs-jso-tt.md.

1. Analyse le code existant concerné et propose-moi un plan : tables et migrations, routes, écrans et composants,
   tests à ajouter, modules natifs éventuels, et les points des specs qui te semblent flous ou risqués.
   Attends ma validation avant d'écrire du code.
2. Implémente par petites étapes (backend + tests d'abord, puis l'app).
3. À la fin : lance python tests/test_api.py, npx tsc --noEmit et npm run lint, corrige jusqu'à ce que tout passe.
4. Mets à jour docs/architecture_bdd.md et docs/api_endpoints.md, et ajoute une entrée dans CHANGELOG.md.
5. Montre-moi git diff --cached --name-status et un résumé, puis propose un message de commit. Ne pousse pas sans mon accord.
6. Termine par la liste de ce qui reste à faire ou à tester sur le téléphone.
```

---

## Précisions à ajouter selon le lot

**Lot 1**
```text
Précisions : le compte dont l'e-mail vaut la variable ADMIN_EMAIL devient admin. Installe en une fois expo-secure-store,
expo-notifications, expo-device, expo-document-picker (et expo-updates s'il manque), car ce lot doit produire le seul nouvel APK.
Supprime le sélecteur de club, la liste DEMO, ADMIN_CODE et les clés AsyncStorage de rôle et d'identité.
Ajoute JWT_SECRET et ADMIN_EMAIL à la liste des variables à créer sur Render et rappelle-les-moi à la fin.
```

**Lot 2**
```text
Précisions : je te fournis un exemple de fichier ANONYMISÉ dans src/backend/donnees_locales/exemple_import.xlsx (dossier ignoré par Git).
Le vrai fichier ne doit jamais être commité ni conservé par le serveur après l'import.
```

**Lot 3**
```text
Précisions : guide-moi pour créer le projet Firebase, récupérer la clé FCM v1 et la déposer avec eas credentials.
Crée le workflow GitHub Actions quotidien et dis-moi quels secrets ajouter (GitHub et Render).
```

**Lot 5**
```text
Précisions : les règles de brûlage, mutés et étrangers doivent être paramétrables (table de règles), pas écrites en dur.
Propose-moi d'abord les règles telles que tu les comprends, je les valide en tant que JA1 avant que tu les codes.
```

**Lot 6**
```text
Précisions : garde la logique actuelle (ordre_tableau, avancer_tableau, mini-classement) et étends-la ; ne la réécris pas.
Ajoute des tests de 3 à 40 joueurs en mode « tous classés », avec et sans exempts.
```

---

## Après chaque lot

```powershell
git push origin main                                         # l'API se redéploie sur Render
cd src\mobile-app
npm run maj                                                  # eas update ; ou eas build si le lot a ajouté un module natif
```
