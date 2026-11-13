// Affiche A4 « Installer PingMaster » en PDF : node docs/diffusion/affiche.js [sortie.pdf]
// L'adresse vient de INSTALL_URL (src/mobile-app/constants/config.ts) ; QR code produit par l'encodeur de
// qrcode-terminal (déjà installé avec Expo), PDF imprimé par Chrome sans fenêtre. À relancer si l'adresse change.
const { execFileSync } = require('child_process');
const fs = require('fs');
const path = require('path');

const ICI = __dirname;
const APP = path.join(ICI, '..', '..', 'src', 'mobile-app');
const CHROME = [
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
].find(f => fs.existsSync(f));

const config = fs.readFileSync(path.join(APP, 'constants', 'config.ts'), 'utf8');
const web = config.match(/WEB_URL = '([^']+)'/)[1];
const url = `${web}/installer`;

const QRCode = require(path.join(APP, 'node_modules', 'qrcode-terminal', 'vendor', 'QRCode'));
const Niveau = require(path.join(APP, 'node_modules', 'qrcode-terminal', 'vendor', 'QRCode', 'QRErrorCorrectLevel'));
const qr = new QRCode(-1, Niveau.M);
qr.addData(url);
qr.make();
const n = qr.getModuleCount();
let d = '';
for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) if (qr.isDark(r, c)) d += `M${c} ${r}h1v1h-1z`;
const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="-4 -4 ${n + 8} ${n + 8}" shape-rendering="crispEdges"><rect x="-4" y="-4" width="${n + 8}" height="${n + 8}" fill="#fff"/><path d="${d}" fill="#000"/></svg>`;

const html = fs
  .readFileSync(path.join(ICI, 'affiche-installer.html'), 'utf8')
  .replace('        QR_CODE', `        ${svg}`)
  .replace('<span class="url">ADRESSE</span>', `<span class="url">${url.replace(/^https:\/\//, '')}</span>`);
const tmp = path.join(ICI, '_affiche.html');
const sortie = path.resolve(process.argv[2] || path.join(ICI, 'affiche-installer.pdf'));
fs.writeFileSync(tmp, html);
try {
  execFileSync(CHROME, ['--headless=new', '--no-pdf-header-footer', `--print-to-pdf=${sortie}`, `file:///${tmp.replace(/\\/g, '/')}`], {
    stdio: 'ignore',
  });
} finally {
  fs.unlinkSync(tmp);
}
console.log(`${sortie} (${url})`);
