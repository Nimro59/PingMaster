// Bench for the ball tracker (utils/traceur): a rally simulated with a slightly different physics (spin in 3D,
// sidespin, bounce with friction), drawn frame by frame as a phone would film it from the side, then analysed.
// The measures are compared with the truth. Run from src/mobile-app, with <tmp> a temporary folder outside Git:
//   npx tsc --outDir <tmp> --module commonjs --target es2020 --skipLibCheck scripts/traceur-essai.ts
//   node <tmp>/scripts/traceur-essai.js [graine] [images/s] [neon] [t0-t1] [coups=9] [fin=gagnant|filet|dehors]
// fin: how the rally ends (left hanging when absent), compared with the opinion given by utils/traceur/echanges.
// neon: lights flickering at 100 Hz. t0-t1 (seconds): candidates and tracks of that stretch, to debug the tracking.
import { add, cross, dot, mul, norm, sub, unit, type V3 } from '../utils/traceur/algebre';
import { analyser } from '../utils/traceur/analyse';
import { calibrer, centre, COINS, duBout, proj, pxParM, TABLE, type Cam, type Pt } from '../utils/traceur/camera';
import { detecteur, planifier, type Img } from '../utils/traceur/detect';
import { choisir, pister } from '../utils/traceur/track';

declare const process: { argv: string[] } | undefined;
const args = typeof process !== 'undefined' ? process.argv.slice(2) : [];
const GRAINE = Number(args[0] ?? 7);
const FPS = Number(args[1] ?? 240);
const NEON = args.includes('neon');
const DEBUG = args.find(a => /^[\d.]+-[\d.]+$/.test(a));
const option = (k: string) => args.find(a => a.startsWith(`${k}=`))?.slice(k.length + 1);
const COUPS = Number(option('coups') ?? 9);
const FIN = option('fin');
const VW = 960;
const VH = 540;
const { L, W, r: R } = TABLE;

let seed = GRAINE;
const rng = () => {
  seed = (seed + 0x6d2b79f5) | 0;
  let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
};

// Truth: drag 0.42 instead of 0.45, another lift curve, spin as a 3D vector (sidespin included).
const KD = (1.2 * 0.42 * Math.PI * R * R) / (2 * 0.0027);
const KL = (1.2 * Math.PI * R * R) / (2 * 0.0027);
function accV(v: V3, om: V3): V3 {
  const s = norm(v);
  let a: V3 = [-KD * s * v[0], -KD * s * v[1], -KD * s * v[2] - 9.81];
  if (s > 0.2) {
    const vh = unit(v);
    const op = sub(om, mul(vh, dot(om, vh)));
    const w = norm(op);
    if (w > 1e-6) a = add(a, mul(cross(mul(op, 1 / w), v), KL * ((0.6 * R * w) / s / (1 + (R * w) / s)) * s));
  }
  return a;
}

function rebond(v: V3, om: V3) {
  const e = 0.89;
  const mu = 0.22;
  const jn = (1 + e) * Math.abs(v[2]);
  const oz = cross(om, [0, 0, 1]);
  const u: V3 = [v[0] - R * oz[0], v[1] - R * oz[1], 0];
  const un = norm(u);
  const dp = 0.4 * un <= mu * jn ? mul(u, 0.4) : mul(u, (mu * jn) / (un || 1));
  return { v: [v[0] - dp[0], v[1] - dp[1], -e * v[2]] as V3, om: add(om, mul(cross([0, 0, 1], dp), 1.5 / R)) };
}

type Echant = { t: number; p: V3 };
const DT = 2.5e-4;
const surTable = (p: V3) => p[0] >= 0 && p[0] <= L && p[1] >= 0 && p[1] <= W;

function voler(p: V3, v: V3, om: V3, t: number, stop: (p: V3, v: V3) => boolean, traj?: Echant[]) {
  for (let k = 0; k < 40000; k++) {
    const a = accV(v, om);
    const vm = add(v, mul(a, DT / 2));
    p = add(p, mul(vm, DT));
    v = add(v, mul(accV(vm, om), DT));
    t += DT;
    traj?.push({ t, p });
    if (stop(p, v)) break;
  }
  return { p, v, t };
}

type Verite = { t: number; kmh: number; tours: number; lat: number; rebond: Pt; filet: number; cote: 'g' | 'd' };

function echange(n: number) {
  const traj: Echant[] = [];
  const vraies: Verite[] = [];
  const touche = (p: V3, v: V3) => v[2] < 0 && p[2] <= R && surTable(p);
  let pos: V3 = [-0.3, 0.6, 0.3];
  let t = 0.15;
  let dir = 1;
  let reste: { v: V3; om: V3 } | null = null;
  for (let s = 0; s < n; s++) {
    let ok = false;
    for (let essai = 0; essai < 30 && !ok; essai++) {
      const top = rng() < 0.65;
      const tours = top ? 20 + 70 * rng() : -(15 + 30 * rng());
      const lat = (rng() - 0.5) * 20;
      const vh = top ? 8 + 9 * rng() : 5 + 3.5 * rng();
      const xt = L / 2 + dir * (0.4 + rng() * (L / 2 - 0.6));
      const yt = 0.2 + rng() * (W - 0.4);
      const h = unit([xt - pos[0], yt - pos[1], 0]);
      const om = add(mul(cross([0, 0, 1], h), tours * 2 * Math.PI), [0, 0, lat * 2 * Math.PI]);
      const tir = (vz: number) => voler(pos, [h[0] * vh, h[1] * vh, vz], om, t, (p, v) => touche(p, v) || p[2] < -0.7);
      let lo = -3;
      let hi = 5;
      for (let k = 0; k < 40; k++) {
        const m = (lo + hi) / 2;
        const q = tir(m).p;
        if (dir * (q[0] - xt) < 0 || q[2] < -0.5) lo = m;
        else hi = m;
      }
      const v0: V3 = [h[0] * vh, h[1] * vh, (lo + hi) / 2];
      const vol: Echant[] = [];
      const fin = voler(pos, v0, om, t, (p, v) => touche(p, v) || p[2] < -0.7, vol);
      if (!surTable(fin.p) || dir * (fin.p[0] - L / 2) <= 0) continue;
      const k = vol.findIndex(e => dir * (e.p[0] - L / 2) >= 0);
      const filet = vol[k].p[2] - R - TABLE.filet;
      if (filet < 0.03 || filet > 0.6) continue;
      ok = true;
      traj.push(...vol);
      vraies.push({ t, kmh: norm(v0) * 3.6, tours, lat, rebond: { x: fin.p[0], y: fin.p[1] }, filet, cote: dir > 0 ? 'g' : 'd' });
      const b = rebond(fin.v, om);
      const xr = dir > 0 ? L + 0.2 + 0.4 * rng() : -0.2 - 0.4 * rng();
      const bout = dir > 0 ? L : 0;
      const apres = voler(
        fin.p,
        b.v,
        b.om,
        fin.t,
        (p, v) => touche(p, v) || (dir * (p[0] - bout) > 0 && ((p[2] < 0.3 && v[2] < 0) || dir * (p[0] - xr) > 0)),
        traj
      );
      pos = apres.p;
      t = apres.t;
      reste = { v: apres.v, om: b.om };
    }
    if (!ok) break;
    dir = -dir;
  }
  if (!FIN || !reste) return { traj, vraies, fin: t, gagnant: null };
  const sol = (p: V3) => p[2] < -0.65;
  let { v, om } = reste;
  const t0 = t;
  if (FIN !== 'gagnant') {
    // The last stroke: in the net, or landing past the end line.
    const dedans = FIN === 'filet';
    const vise = dedans ? 0.04 + 0.07 * rng() : R;
    const xt = dedans ? L / 2 : L / 2 + dir * (L / 2 + 0.25 + 0.5 * rng());
    const vh = dedans ? 7 + 5 * rng() : 10 + 5 * rng();
    const h = unit([xt - pos[0], (W / 2 - pos[1]) * 0.5, 0]);
    om = mul(cross([0, 0, 1], h), 30 * 2 * Math.PI);
    const la = (vz: number) => voler(pos, [h[0] * vh, h[1] * vh, vz], om, t, p => dir * (p[0] - xt) >= 0 || p[2] < -2).p[2];
    let lo = -4;
    let hi = 6;
    for (let k = 0; k < 40; k++) {
      const m = (lo + hi) / 2;
      if (la(m) < vise) lo = m;
      else hi = m;
    }
    v = [h[0] * vh, h[1] * vh, (lo + hi) / 2];
    if (dedans) {
      const f = voler(pos, v, om, t, p => dir * (p[0] - L / 2) >= -R, traj);
      pos = f.p;
      t = f.t;
      v = [-0.12 * f.v[0], 0.2 * f.v[1], 0.3 * f.v[2]];
      om = [0, 0, 0];
    }
  }
  for (let k = 0; k < 4 && t < t0 + 1.5; k++) {
    const f = voler(pos, v, om, t, (p, w) => touche(p, w) || sol(p) || Math.abs(p[0] - L / 2) > 3.2, traj);
    t = f.t;
    if (!touche(f.p, f.v)) break;
    pos = f.p;
    ({ v, om } = rebond(f.v, om));
  }
  const dernier = FIN === 'gagnant' ? -dir : dir;
  return { traj, vraies, fin: t + 0.7, gagnant: (FIN === 'gagnant') === dernier > 0 ? 'g' : 'd' };
}

function regarder(C: V3, cible: V3, f: number): Cam {
  const z = unit(sub(cible, C));
  const x = unit(cross(z, [0, 0, 1]));
  const y = cross(z, x);
  const Rm = [...x, ...y, ...z];
  const t: V3 = mul([dot(x, C), dot(y, C), dot(z, C)], -1);
  return { f, cx: VW / 2, cy: VH / 2, R: Rm, t, w: VW, h: VH, err: 0 };
}

// Drawing: a static background (hall, table and its lines, net), two players and the ball with its motion blur.
type Rgb = [number, number, number];
const img = new Uint8ClampedArray(VW * VH * 4);
const fond = new Uint8ClampedArray(VW * VH * 4);

function peindre(buf: Uint8ClampedArray, x: number, y: number, c: Rgb, a: number) {
  if (x < 0 || y < 0 || x >= VW || y >= VH || a <= 0) return;
  const q = (y * VW + x) * 4;
  const b = Math.min(1, a);
  buf[q] += (c[0] - buf[q]) * b;
  buf[q + 1] += (c[1] - buf[q + 1]) * b;
  buf[q + 2] += (c[2] - buf[q + 2]) * b;
}

function polygone(buf: Uint8ClampedArray, pts: Pt[], c: Rgb, a = 1) {
  const ys = pts.map(p => p.y);
  for (let y = Math.max(0, Math.floor(Math.min(...ys))); y <= Math.min(VH - 1, Math.ceil(Math.max(...ys))); y++) {
    const xs: number[] = [];
    pts.forEach((p, k) => {
      const q = pts[(k + 1) % pts.length];
      if ((p.y <= y + 0.5 && q.y > y + 0.5) || (q.y <= y + 0.5 && p.y > y + 0.5))
        xs.push(p.x + ((y + 0.5 - p.y) / (q.y - p.y)) * (q.x - p.x));
    });
    xs.sort((u, v) => u - v);
    for (let k = 0; k + 1 < xs.length; k += 2)
      for (let x = Math.max(0, Math.round(xs[k])); x < Math.min(VW, Math.round(xs[k + 1])); x++) peindre(buf, x, y, c, a);
  }
}

function capsule(buf: Uint8ClampedArray, a: Pt, b: Pt, r: number, c: Rgb, alpha: number) {
  const x0 = Math.floor(Math.min(a.x, b.x) - r - 1);
  const x1 = Math.ceil(Math.max(a.x, b.x) + r + 1);
  const y0 = Math.floor(Math.min(a.y, b.y) - r - 1);
  const y1 = Math.ceil(Math.max(a.y, b.y) + r + 1);
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const l2 = dx * dx + dy * dy || 1e-9;
  for (let y = y0; y <= y1; y++)
    for (let x = x0; x <= x1; x++) {
      const u = Math.max(0, Math.min(1, ((x + 0.5 - a.x) * dx + (y + 0.5 - a.y) * dy) / l2));
      const d = Math.hypot(x + 0.5 - a.x - u * dx, y + 0.5 - a.y - u * dy);
      peindre(buf, x, y, c, alpha * Math.max(0, Math.min(1, r + 0.5 - d)));
    }
}

function ellipse(buf: Uint8ClampedArray, c: Pt, rx: number, ry: number, col: Rgb) {
  for (let y = Math.floor(c.y - ry); y <= c.y + ry; y++)
    for (let x = Math.floor(c.x - rx); x <= c.x + rx; x++)
      if (((x - c.x) / rx) ** 2 + ((y - c.y) / ry) ** 2 <= 1) peindre(buf, x, y, col, 1);
}

function ligne(buf: Uint8ClampedArray, cam: Cam, a: V3, b: V3, larg: number, c: Rgb) {
  const n = 60;
  for (let k = 0; k < n; k++) {
    const p = proj(cam, add(a, mul(sub(b, a), k / n)));
    const q = proj(cam, add(a, mul(sub(b, a), (k + 1) / n)));
    if (p && q) capsule(buf, p, q, larg, c, 1);
  }
}

function decor(cam: Cam) {
  for (let y = 0; y < VH; y++)
    for (let x = 0; x < VW; x++) {
      const q = (y * VW + x) * 4;
      const g = y < VH * 0.55 ? 70 - y * 0.03 : 45;
      fond[q] = g * 0.9;
      fond[q + 1] = g;
      fond[q + 2] = g * 1.15;
      fond[q + 3] = 255;
    }
  polygone(fond, [{ x: 80, y: 60 }, { x: 200, y: 60 }, { x: 200, y: 140 }, { x: 80, y: 140 }], [235, 235, 230]);
  const top = COINS.map(c => proj(cam, c)!);
  const bas = COINS.map(c => proj(cam, [c[0], c[1], -0.03])!);
  polygone(fond, [top[0], top[1], bas[1], bas[0]], [12, 30, 70]);
  polygone(fond, top, [22, 52, 112]);
  for (let k = 0; k < 4; k++) ligne(fond, cam, COINS[k], COINS[(k + 1) % 4], 1.2, [225, 228, 230]);
  ligne(fond, cam, [0, W / 2, 0], [L, W / 2, 0], 0.4, [200, 205, 210]);
  const n0 = proj(cam, [L / 2, -0.1525, 0])!;
  const n1 = proj(cam, [L / 2, W + 0.1525, 0])!;
  const n2 = proj(cam, [L / 2, W + 0.1525, 0.1525])!;
  const n3 = proj(cam, [L / 2, -0.1525, 0.1525])!;
  polygone(fond, [n0, n1, n2, n3], [15, 15, 20], 0.55);
  ligne(fond, cam, [L / 2, -0.1525, 0.1525], [L / 2, W + 0.1525, 0.1525], 1, [230, 230, 230]);
}

function position(traj: Echant[], t: number): V3 | null {
  let lo = 0;
  let hi = traj.length - 1;
  if (t < traj[0].t || t > traj[hi].t) return null;
  while (hi - lo > 1) {
    const m = (lo + hi) >> 1;
    if (traj[m].t <= t) lo = m;
    else hi = m;
  }
  const a = traj[lo];
  const b = traj[hi];
  const u = (t - a.t) / (b.t - a.t || 1);
  return add(a.p, mul(sub(b.p, a.p), u));
}

function image(cam: Cam, traj: Echant[], vraies: Verite[], t: number, bruit: Int8Array) {
  img.set(fond);
  const bal = position(traj, t);
  const joueurs: { p: V3; col: Rgb }[] = [
    { p: [-0.6 + 0.12 * Math.sin(t * 7), (bal?.[1] ?? 0.7) * 0.6 + 0.3, 0.45], col: [35, 40, 72] },
    { p: [L + 0.6 + 0.12 * Math.sin(t * 6 + 1), (bal?.[1] ?? 0.7) * 0.6 + 0.3, 0.45], col: [214, 214, 220] },
  ];
  const corps = (j: { p: V3; col: Rgb }) => {
    const c = proj(cam, j.p);
    const e = proj(cam, add(j.p, [0, 0, 0.6]));
    if (c && e) ellipse(img, c, Math.abs(c.y - e.y) * 0.42, Math.abs(c.y - e.y), j.col);
  };
  const devant = joueurs.filter(j => !bal || j.p[1] < bal[1]);
  joueurs.filter(j => !devant.includes(j)).forEach(corps);
  if (bal) {
    const e = 1 / (2 * FPS);
    const a = proj(cam, position(traj, t - e / 2) ?? bal);
    const b = proj(cam, position(traj, t + e / 2) ?? bal);
    const c = proj(cam, bal);
    if (a && b && c) {
      const rp = (cam.f * R) / norm(sub(bal, centre(cam)));
      const len = Math.hypot(b.x - a.x, b.y - a.y);
      capsule(img, a, b, rp, [246, 246, 240], (2 * rp) / (2 * rp + len));
    }
  }
  devant.forEach(corps);
  for (const v of vraies) {
    if (Math.abs(t - v.t) > 0.07) continue;
    const j = joueurs[v.cote === 'g' ? 0 : 1];
    const p = position(traj, v.t) ?? j.p;
    const m = proj(cam, add(p, [-0.08 * (v.cote === 'g' ? 1 : -1), 0, 0.02 + (t - v.t) * 2]));
    if (m) ellipse(img, m, 6, 6, [226, 182, 150]);
  }
  const g = NEON ? 1 + 0.08 * Math.sin(2 * Math.PI * 100 * t) : 1;
  for (let p = 0, q = 0; p < VW * VH; p++, q += 4) {
    const n = bruit[p];
    img[q] = img[q] * g + n;
    img[q + 1] = img[q + 1] * g + n;
    img[q + 2] = img[q + 2] * g + n;
  }
}

function main() {
  const vraiCam = regarder([L / 2 + 0.25, -3.1, 0.95], [L / 2, W / 2, 0.15], 0.75 * VW);
  const { traj, vraies, fin, gagnant } = echange(COUPS);
  decor(vraiCam);
  const coins = COINS.map(c => {
    const p = proj(vraiCam, c)!;
    return { x: p.x + (rng() - 0.5) * 4, y: p.y + (rng() - 0.5) * 4 };
  });
  const t0 = performance.now();
  const cam = calibrer(coins, null, VW, VH);
  if (!cam) throw new Error('calage impossible');
  const C = centre(cam);
  const Cv = centre(vraiCam);
  console.log(
    `Calage : f ${cam.f.toFixed(0)} px (vrai ${vraiCam.f.toFixed(0)}), écart ${cam.err.toFixed(2)} px, caméra à ${norm(sub(C, Cv)).toFixed(2)} m de la vraie, ${(performance.now() - t0).toFixed(0)} ms`
  );
  const camBout = regarder([-2.8, W / 2 + 0.9, 1.5], [L / 2, W / 2, 0.15], 0.75 * VW);
  const bout = COINS.map(c => proj(camBout, c)!);
  console.log(`Vue de côté admise : ${duBout(coins, null, VW, VH) ? 'NON' : 'oui'} ; vue depuis un bout refusée : ${duBout(bout, null, VW, VH) ? 'oui' : 'NON'}`);
  const plan = planifier(cam, FPS);
  const det = detecteur(plan);
  const bruits = [0, 1, 2].map(() => {
    const b = new Int8Array(VW * VH);
    for (let k = 0; k < b.length; k++) b[k] = Math.round((rng() - 0.5) * 12);
    return b;
  });
  const crop = new Uint8ClampedArray(plan.pw * plan.ph * 4);
  const imgs: Img[] = [];
  let tDet = 0;
  const n = Math.ceil(fin * FPS);
  for (let i = 0; i < n; i++) {
    image(vraiCam, traj, vraies, i / FPS, bruits[i % 3]);
    const d0 = performance.now();
    for (let y = 0; y < plan.ph; y++)
      for (let x = 0; x < plan.pw; x++) {
        const sx = Math.min(VW - 1, Math.floor(plan.x + ((x + 0.5) * plan.w) / plan.pw));
        const sy = Math.min(VH - 1, Math.floor(plan.y + ((y + 0.5) * plan.h) / plan.ph));
        const s = (sy * VW + sx) * 4;
        const q = (y * plan.pw + x) * 4;
        crop[q] = img[s];
        crop[q + 1] = img[s + 1];
        crop[q + 2] = img[s + 2];
      }
    const r = det(crop, i);
    tDet += performance.now() - d0;
    if (r) imgs.push(r);
    const dbg = DEBUG ? DEBUG.split('-').map(Number) : null;
    if (r && dbg && r.i / FPS >= dbg[0] && r.i / FPS <= dbg[1]) {
      const b = position(traj, r.i / FPS);
      const u = b && proj(vraiCam, b);
      const near = u ? r.cands.map((c, k) => ({ k, d: Math.hypot(c.x - u.x, c.y - u.y), s: c.s })).sort((a, z) => a.d - z.d)[0] : null;
      console.log(`dbg ${(r.i / FPS).toFixed(3)} vrai ${u ? `${u.x.toFixed(0)},${u.y.toFixed(0)}` : '-'} cands ${r.cands.length} plus proche ${near ? `#${near.k} à ${near.d.toFixed(1)} px s=${near.s.toFixed(0)}` : '-'}`);
    }
  }
  if (DEBUG) {
    const [d0, d1] = DEBUG.split('-').map(Number);
    const ppm = pxParM(cam);
    const pistes = pister(imgs, FPS, 0.04 * ppm, (35 / FPS) * ppm);
    const choisis = new Set(choisir(pistes, cam, FPS, 0.04 * ppm).map(p => p.i));
    for (const p of pistes)
      if (p.length >= 4 && p[p.length - 1].t >= d0 && p[0].t <= d1)
        console.log(`piste ${p[0].t.toFixed(3)}→${p[p.length - 1].t.toFixed(3)} n=${p.length} retenus=${p.filter(q => choisis.has(q.i)).length}`);
  }
  const a0 = performance.now();
  const res = analyser(imgs, cam, FPS);
  console.log(
    `${n} images (${plan.pw}×${plan.ph}, boule ${plan.boule.toFixed(1)} px) : détection ${(tDet / n).toFixed(2)} ms/image, analyse ${(performance.now() - a0).toFixed(0)} ms`
  );
  console.log(`${res.obs.length} positions de balle, ${res.vols.length} vols, ${res.coups.length} coups${res.alerte ? ` ; alerte : ${res.alerte}` : ''}`);
  for (const v of res.vols)
    console.log(
      `  vol ${v.t0.toFixed(3)}→${v.t1.toFixed(3)} ${v.deb}/${v.fin} n=${v.obs.length} rms=${v.rms.toFixed(2)} ${(v.vDep * 3.6).toFixed(0)} km/h ${(v.w / 2 / Math.PI).toFixed(0)}±${(v.sw / 2 / Math.PI).toFixed(0)} tr/s ${v.fiab}`
    );
  const ev = { v: [] as number[], tr: [] as number[], rb: [] as number[], fi: [] as number[], sens: 0, n: 0 };
  console.log('\n  coup | vrai : km/h  tr/s  lat  filet  rebond     | mesuré : km/h  tr/s       filet  rebond     fiab');
  vraies.forEach((v, k) => {
    const c = res.coups.find(x => Math.abs(x.t - v.t) < 0.12);
    const f = (x: number | null | undefined, d = 0) => (x == null ? '   -' : x.toFixed(d).padStart(5));
    let m = '  non retrouvé';
    if (c) {
      ev.n++;
      if (c.vitesse) ev.v.push((c.vitesse - v.kmh) / v.kmh);
      if (c.tours != null) {
        ev.tr.push(c.tours - v.tours);
        if (Math.sign(c.tours) === Math.sign(v.tours)) ev.sens++;
      }
      if (c.rebond) ev.rb.push(Math.hypot(c.rebond.x - v.rebond.x, c.rebond.y - v.rebond.y));
      if (c.filet != null) ev.fi.push(c.filet - v.filet);
      const tr = c.tours == null ? '      -' : `${f(c.tours)}±${(res.vols[c.vols.find(i => res.vols[i].filet !== null) ?? c.vols[0]].sw / 2 / Math.PI).toFixed(0)}`;
      m = `${f(c.vitesse)} ${tr.padEnd(10)} ${f(c.filet == null ? null : c.filet * 100)}  ${c.rebond ? `${c.rebond.x.toFixed(2)},${c.rebond.y.toFixed(2)}` : '    -    '}  ${c.fiab} ${c.effet ?? ''}`;
    }
    console.log(
      `  ${String(k + 1).padStart(4)} | ${f(v.kmh)} ${f(v.tours)} ${f(v.lat)} ${f(v.filet * 100)}  ${v.rebond.x.toFixed(2)},${v.rebond.y.toFixed(2)} | ${m}`
    );
  });
  const moy = (a: number[]) => (a.length ? a.reduce((s, x) => s + Math.abs(x), 0) / a.length : NaN);
  console.log(
    `\nRetrouvés ${ev.n}/${vraies.length} ; vitesse : écart moyen ${(moy(ev.v) * 100).toFixed(1)} % ; effet : écart moyen ${moy(ev.tr).toFixed(1)} tr/s, bon sens ${ev.sens}/${ev.tr.length} ; rebond : ${(moy(ev.rb) * 100).toFixed(1)} cm ; filet : ${(moy(ev.fi) * 100).toFixed(1)} cm`
  );
  for (const e of res.echanges)
    console.log(
      `Échange ${e.n} : ${e.coups.length} coups, rebonds ${e.rebonds.map(r => `${r.cote} ${r.x.toFixed(2)},${r.y.toFixed(2)}`).join(' | ')} ; ${e.fin}, point ${e.gagnant ?? '?'}${e.doute ? ` (doute : ${e.doute})` : ''}`
    );
  const der = res.echanges[res.echanges.length - 1];
  if (FIN) console.log(`AVIS ${der?.gagnant === gagnant ? 'JUSTE' : der?.gagnant ? 'FAUX' : 'SANS'} : attendu ${FIN} ${gagnant}, lu ${der?.fin} ${der?.gagnant ?? '?'}`);
}

main();
