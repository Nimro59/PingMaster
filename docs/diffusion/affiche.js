// Affiche A4 (PDF et image), guide d'installation et guide du bureau (PDF), image d'aperçu des liens (public/apercu.png) :
// node docs/diffusion/affiche.js [dossier de sortie]
// PM_CONTACT : adresse e-mail écrite dans le guide du bureau (jamais dans le dépôt). PowerShell : $env:PM_CONTACT = "…"
// Les étapes viennent de src/mobile-app/constants/installation.ts, l'adresse de constants/config.ts : à relancer si l'un des
// deux change. QR code produit par l'encodeur de qrcode-terminal (installé avec Expo), pages imprimées par Chrome sans fenêtre.
const { execFileSync } = require('child_process');
const fs = require('fs');
const path = require('path');
const { pathToFileURL } = require('url');

const ICI = __dirname;
const APP = path.join(ICI, '..', '..', 'src', 'mobile-app');
const MODULES = path.join(APP, 'node_modules');
const CHROME = [
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  '/usr/bin/google-chrome',
].find(f => fs.existsSync(f));
const SORTIE = path.resolve(process.argv[2] || ICI);

const ts = require(path.join(MODULES, 'typescript'));
const lire = nom => {
  const src = fs.readFileSync(path.join(APP, 'constants', `${nom}.ts`), 'utf8');
  const js = ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.CommonJS } }).outputText;
  const exports = {};
  new Function('exports', 'require', 'process', '__DEV__', js)(exports, () => ({}), { env: {} }, false);
  return exports;
};
const { CLUB, INSTALL_URL } = lire('config');
const { ETAPES, COMPTE, AIDE, AIDE_COMPTE } = lire('installation');
const ADRESSE = INSTALL_URL.replace('https://', '');

const QRCode = require(path.join(MODULES, 'qrcode-terminal', 'vendor', 'QRCode'));
const Niveau = require(path.join(MODULES, 'qrcode-terminal', 'vendor', 'QRCode', 'QRErrorCorrectLevel'));
const qr = new QRCode(-1, Niveau.M);
qr.addData(INSTALL_URL);
qr.make();
const n = qr.getModuleCount();
let d = '';
for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) if (qr.isDark(r, c)) d += `M${c} ${r}h1v1h-1z`;
const QR = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="-3 -3 ${n + 6} ${n + 6}" shape-rendering="crispEdges"><rect x="-3" y="-3" width="${n + 6}" height="${n + 6}" fill="#fff"/><path d="${d}" fill="#000"/></svg>`;

const VECTEURS = path.join(MODULES, '@expo', 'vector-icons', 'build', 'vendor', 'react-native-vector-icons');
const CODES = require(path.join(VECTEURS, 'glyphmaps', 'Ionicons.json'));
const url = f => pathToFileURL(f).href;
const POLICES = `
@font-face { font-family: 'Barlow Condensed'; font-weight: 600; src: url('${url(path.join(APP, 'assets/fonts/BarlowCondensed-SemiBold.ttf'))}'); }
@font-face { font-family: 'Barlow Condensed'; font-weight: 700; src: url('${url(path.join(APP, 'assets/fonts/BarlowCondensed-Bold.ttf'))}'); }
@font-face { font-family: Ionicons; src: url('${url(path.join(VECTEURS, 'Fonts', 'Ionicons.ttf'))}'); }`;
const LOGO = url(path.join(APP, 'public', 'icons', 'icon-512.png'));

const typo = s => s.replace(/« /g, '«&nbsp;').replace(/ ([»:;?!])/g, '&nbsp;$1');
const ion = nom => `<i class="ion">&#${CODES[nom]};</i>`;
const ici = html => `<span class="ici">${html}</span>`;

// Mêmes dessins que l'application (components/club/EtapeInstall.tsx).
function dessin(e) {
  if (!e) return '';
  const app = '<i class="app"></i>';
  const corps = {
    message: () =>
      `<div class="titre">${typo(e.titre)}</div>${e.texte ? `<div class="texte">${e.texte}</div>` : ''}<div class="rang choix">${e.choix
        .map((c, i) => (i === e.ici ? ici(`<span class="oui">${c}</span>`) : `<span class="non">${c}</span>`))
        .join('')}</div>`,
    barre: () => `<div class="rang barre">${e.icones.map((x, i) => (i === e.ici ? ici(ion(x)) : `<span class="non">${ion(x)}</span>`)).join('')}</div>`,
    liste: () =>
      e.lignes
        .map(({ icone, label }, i) => {
          const ligne = `<span class="plein ${i === e.ici ? 'oui' : 'non'}">${label}</span>${ion(icone)}`;
          return i === e.ici ? ici(ligne) : `<div class="rang ligne non">${ligne}</div>`;
        })
        .join(''),
    reglage: () => `<div class="rang barre"><span class="plein oui">${e.label}</span>${ici('<span class="piste"><i></i></span>')}</div>`,
    entete: () =>
      `<div class="rang barre"><span class="non">${e.gauche}</span><span class="texte">${e.titre}</span>${ici(`<span class="oui">${e.droite}</span>`)}</div>`,
    accueil: () =>
      `<div class="rang apps">${app}<div class="appli">${
        e.icone ? `<span class="app autre">${ion(e.icone)}</span>` : `<img class="app" src="${LOGO}" alt="">`
      }<div>${e.label}</div><i class="balle"></i></div>${app}</div>`,
  }[e.type];
  return `<div class="ecran ecran-${e.type}">${corps()}</div>`;
}

const etape = (cle, debut = 1) => (e, i) =>
  `<div class="etape"><div class="num">${debut + i}</div><div><h3>${typo(e.titre)}</h3><p>${typo(e[cle])}</p></div>${dessin(e.ecran)}</div>`;

const aide = (liste, cle) => typo(liste.find(a => a.cle === cle).texte);
const question = a => `<div class="question"><h3>${typo(a.titre)}</h3><p>${typo(a.texte)}</p></div>`;

const REMPLACE = {
  '/* STYLE */': POLICES + fs.readFileSync(path.join(ICI, 'style.css'), 'utf8'),
  QR_CODE: QR,
  ADRESSE,
  CLUB: CLUB.toUpperCase(),
  LOGO,
  CONTACT: process.env.PM_CONTACT ? `, ou à ${process.env.PM_CONTACT}` : '',
  ETAPES_ANDROID: ETAPES.android.map(etape('bref')).join(''),
  ETAPES_IPHONE: ETAPES.iphone.map(etape('bref')).join(''),
  GUIDE_ANDROID: ETAPES.android.map(etape('texte')).join(''),
  GUIDE_IPHONE: ETAPES.iphone.map(etape('texte')).join(''),
  GUIDE_ORDI: ETAPES.ordi.map(etape('texte')).join(''),
  GUIDE_COMPTE: COMPTE.map(etape('texte')).join(''),
  AIDE_ANDROID: AIDE.android.map(question).join(''),
  AIDE_IPHONE: AIDE.iphone.map(question).join(''),
  AIDE_COMPTE: AIDE_COMPTE.map(question).join(''),
  COMPTE: COMPTE.map((e, i) => `<div><h3>${i + 1}. ${typo(e.titre)}</h3><p>${typo(e.bref)}</p></div>`).join(''),
  AIDE: `<b>Samsung bloque l’installation&nbsp;?</b> ${aide(AIDE.android, 'samsung')} <b>Ça bloque toujours&nbsp;?</b> ${aide(AIDE.android, 'web')} <b>Rien n’y fait&nbsp;?</b> ${aide(AIDE_COMPTE, 'autre')}`,
};
const CLES = new RegExp(Object.keys(REMPLACE).map(k => k.replace(/[/*]/g, '\\$&')).sort((a, b) => b.length - a.length).join('|'), 'g');
const remplir = html => {
  const [tete, corps] = html.split('<body>');
  return `${tete}<body>${typo(corps)}`
    .replace(/VUE\((\w+)\)/g, (_, vue) => url(path.join(ICI, 'vues', `${vue}.webp`)))
    .replace(CLES, k => REMPLACE[k]);
};

const chrome = (...args) => execFileSync(CHROME, ['--headless=new', '--no-sandbox', '--allow-file-access-from-files', ...args], { stdio: 'ignore' });

const imprimer = (page, sortie) => chrome('--no-pdf-header-footer', `--print-to-pdf=${sortie}`, page);
const photographier = (page, sortie, l, h, echelle) =>
  chrome('--hide-scrollbars', `--window-size=${l},${h}`, `--force-device-scale-factor=${echelle}`, `--screenshot=${sortie}`, page);

const PAGES = {
  'affiche-installer': (page, nom) => {
    imprimer(page, path.join(SORTIE, `${nom}.pdf`));
    photographier(page, path.join(SORTIE, `${nom}.png`), 794, 1123, 2);
  },
  'guide-installation': (page, nom) => imprimer(page, path.join(SORTIE, `${nom}.pdf`)),
  'guide-bureau': (page, nom) => imprimer(page, path.join(SORTIE, `${nom}.pdf`)),
  'apercu-lien': page => photographier(page, path.join(APP, 'public', 'apercu.png'), 1200, 630, 1),
};

fs.mkdirSync(SORTIE, { recursive: true });
for (const [nom, sortir] of Object.entries(PAGES)) {
  const tmp = path.join(ICI, `_${nom}.html`);
  fs.writeFileSync(tmp, remplir(fs.readFileSync(path.join(ICI, `${nom}.html`), 'utf8')));
  try {
    sortir(url(tmp), `PingMaster-${nom}`);
  } finally {
    fs.unlinkSync(tmp);
  }
}
console.log(`${SORTIE} (${INSTALL_URL})`);
