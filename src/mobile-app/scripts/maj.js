// Publie la mise à jour de l'application Android, sans nouvel APK : npm run maj
// Le serveur doit déjà être en ligne (push sur main) : l'app a besoin de la nouvelle API, jamais l'inverse.
const { spawnSync } = require('child_process');
const fs = require('fs');

// Message de la mise à jour : le titre de la dernière nouveauté
const [, titre] = fs.readFileSync('constants/nouveautes.ts', 'utf8').match(/titre: '([^']+)'/);

const args = ['update', '--channel', 'preview', '--platform', 'android', '--message', `"${titre}"`, '--non-interactive'];
process.exit(spawnSync('eas', args, { stdio: 'inherit', shell: true }).status ?? 1);
