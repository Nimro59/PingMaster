import { polyfit } from './algebre';
import { pxParM, surPlan, TABLE, type Cam, type Pt } from './camera';
import type { Img, Obs } from './detect';
import { auFilet, bout, dansFilet, lireEchanges, tombe, type Echange } from './echanges';
import { ajuster, type Ancre, type Fiab, type Vol } from './physique';
import { choisir, decouper, pister, type Evt, type Seg } from './track';

export type Effet = 'lifte' | 'coupe' | 'neutre';
export type Coup = {
  n: number;
  echange: number;
  t: number;
  // Side of the player who hits: g on the left of the picture, toward increasing X.
  cote: 'g' | 'd';
  service: boolean;
  vitesse: number | null;
  tours: number | null;
  effet: Effet | null;
  force: number;
  filet: number | null;
  rebond: Pt | null;
  fiab: Fiab;
  vols: number[];
};
export type Resultat = { obs: Obs[]; vols: Vol[]; coups: Coup[]; echanges: Echange[]; alerte: string | null };

const RANG: Record<Fiab, number> = { bonne: 2, moyenne: 1, faible: 0 };
const PIRE: Fiab[] = ['faible', 'moyenne', 'bonne'];

// Topspin or backspin, with a strength from 1 (light) to 4 (very strong). Below about 8 turns per second, or
// within the uncertainty, the spin is called neutral; an estimate too loose is not given at all.
function effet(v: Vol): { tours: number | null; effet: Effet | null; force: number } {
  const tours = v.w / (2 * Math.PI);
  const st = v.sw / (2 * Math.PI);
  if (v.fiab === 'faible' || st > 25 || Math.abs(tours) > 220) return { tours: null, effet: null, force: 0 };
  if (Math.abs(tours) < Math.max(8, 1.5 * st)) return { tours, effet: 'neutre', force: 0 };
  const a = Math.abs(tours);
  return { tours, effet: tours > 0 ? 'lifte' : 'coupe', force: a < 20 ? 1 : a < 45 ? 2 : a < 80 ? 3 : 4 };
}

// The ends of a flight that are known in 3D: a bounce at either end, the racket at the start.
const auDepart = (v: Vol): Ancre | null => (v.deb === 'rebond' ? { t: v.t0, p: v.p0 } : null);
const aLArrivee = (v: Vol): Ancre | null => (v.rebond ? { t: v.t1, p: [v.rebond.x, v.rebond.y, TABLE.r] } : null);
const raquette = (av: Vol | undefined, deb: Evt, t: number) =>
  deb === 'frappe' && av?.fin === 'frappe' && av.fiab !== 'faible' && t - av.t1 < 0.03 ? bout(av) : null;

// A hole in the track or a few jittery points cut a flight in two, sometimes with a scrap of something else in
// between: the two halves are one flight when a single path explains them.
function recoller(vols: Vol[], cam: Cam, sig: number): Vol[] {
  const out = [...vols];
  for (let i = 0; i < out.length; i++)
    for (let j = i + 1; j < Math.min(out.length, i + 4) && out[i].fin === 'rupture'; j++) {
      const [a, b] = [out[i], out[j]];
      if (b.t0 - a.t1 > 0.2) break;
      if (b.deb !== 'rupture') continue;
      const s: Seg = { pts: [...a.obs, ...b.obs], deb: a.deb, fin: b.fin };
      const v = ajuster(s, cam, sig, auDepart(a), aLArrivee(b), raquette(out[i - 1], a.deb, a.t0));
      if (!v || v.fiab === 'faible' || v.obs.length < 0.9 * s.pts.length) continue;
      if (v.rms > Math.max(0.8 * sig, 1.3 * Math.min(a.rms, b.rms))) continue;
      out.splice(i, j - i + 1, v);
      j = i;
    }
  return out;
}

const sens = (v: Vol) => Math.sign(v.v0[0]);
const avance = (v: Vol) => Math.abs(bout(v)[0] - v.p0[0]);
const travers = (v: Vol) => Math.abs(bout(v)[1] - v.p0[1]);
const pxParS = (s: Obs[]) => Math.hypot(s[s.length - 1].x - s[0].x, s[s.length - 1].y - s[0].y) / (s[s.length - 1].t - s[0].t);

// Between two points of a real match, arms, shirts and rackets leave hundreds of tracks that look like short
// flights. Only the ball bounces on the table or passes over the net while it travels along the table.
const prouve = (v: Vol) =>
  v.fiab !== 'faible' &&
  (v.filet !== null || v.deb === 'rebond' || v.fin === 'rebond') &&
  avance(v) > Math.max(v.t1 - v.t0, travers(v) / 2);

// Flights of the ball: the proven ones, then those that carry on from them (a stroke into the net or off the table
// never bounces). A return needs more, since a racket swings there too: it must come over the table, more along it
// than across. Players far back leave the picture for up to half a second.
function vraisVols(vols: Vol[], sig: number): boolean[] {
  const vrai = vols.map(prouve);
  const suit = (a: Vol, b: Vol) => {
    const p = a.obs[a.obs.length - 1];
    const q = b.obs[0];
    const dt = q.t - p.t;
    const v = Math.max(pxParS(a.obs.slice(-4)), pxParS(b.obs.slice(0, 4)));
    return dt < 0.08 && Math.hypot(q.x - p.x, q.y - p.y) < 6 * sig + 1.5 * v * dt;
  };
  const stoppe = (av: Vol, v: Vol) => v.t0 - av.t1 < 0.2 && sens(av) * (bout(av)[0] - TABLE.L / 2) < 0.15 && tombe(v);
  const revient = (av: Vol, v: Vol) =>
    sens(v) !== sens(av) &&
    v.t0 - av.t1 < 0.5 &&
    !dansFilet(av) &&
    v.fiab !== 'faible' &&
    avance(v) > Math.max(0.5, travers(v)) &&
    (sens(v) > 0 ? v.p0[0] < 0.6 && bout(v)[0] > 0.1 : v.p0[0] > TABLE.L - 0.6 && bout(v)[0] < TABLE.L - 0.1);
  const colle = (a: Vol, b: Vol, v: Vol) => v.rms < 1.5 * sig && sens(a) === sens(b) && suit(a, b);
  let der: Vol | null = null;
  vols.forEach((v, k) => {
    if (der && !vrai[k] && v.rms < 1.5 * sig) vrai[k] = colle(der, v, v) || revient(der, v) || stoppe(der, v);
    if (vrai[k]) der = v;
  });
  for (let k = vols.length - 2; k >= 0; k--) if (!vrai[k] && vrai[k + 1]) vrai[k] = colle(vols[k], vols[k + 1], vols[k]);
  return vrai;
}

const auBoutDuCamp = (v: Vol) => v.filet !== null || Math.abs(bout(v)[0] - TABLE.L / 2) < 0.25;

// A service bounces first on the server's side. Players often bounce the ball by hand before it: only the last
// bounce at home before the net counts.
function ouvrir(c: Coup, vols: Vol[]) {
  const chez = (x: number) => (c.cote === 'g' ? x < TABLE.L / 2 : x > TABLE.L / 2);
  const fl = c.vols.map(k => vols[k]);
  const j = fl.findIndex(v => v.filet !== null);
  if (j > 0 && fl[j].deb === 'rebond' && chez(fl[j].p0[0])) c.vols = c.vols.slice(fl[j - 1].fin === 'rebond' ? j - 1 : j);
  const v = vols[c.vols[0]];
  c.t = v.t0;
  c.service = (v.rebond ? chez(v.rebond.x) : v.deb === 'rebond' && chez(v.p0[0])) && c.vols.some(k => auBoutDuCamp(vols[k]));
}

// A stroke runs from one racket to the next: its flights, the one over the net giving the spin, the height over
// the net and the bounce on the other side. A ball that turns round without having passed the net has met the net:
// it is still the same stroke. A pause ends the rally, a longer one when the ball has left the picture from above.
function assembler(vols: Vol[], vrai: boolean[]): Coup[] {
  const coups: Coup[] = [];
  let echange = 0;
  let av: Vol | null = null;
  vols.forEach((v, k) => {
    if (!vrai[k]) return;
    if (!av || v.t0 - av.t1 > (bout(av)[2] > 1 ? 1.5 : 0.75)) echange++;
    av = v;
    const cur = coups[coups.length - 1];
    const dir = sens(v);
    if (cur && cur.echange === echange) {
      const d = cur.cote === 'g' ? 1 : -1;
      const passe = cur.vols.some(i => d * (bout(vols[i])[0] - TABLE.L / 2) > 0.15);
      if (dir === d || auFilet(v) || (!passe && d * (v.p0[0] - TABLE.L / 2) < 0.15)) {
        cur.vols.push(k);
        return;
      }
    }
    coups.push({
      n: 0,
      echange,
      t: v.t0,
      cote: dir > 0 ? 'g' : 'd',
      service: false,
      vitesse: null,
      tours: null,
      effet: null,
      force: 0,
      filet: null,
      rebond: null,
      fiab: 'faible',
      vols: [k],
    });
  });
  const premiers = coups.filter((c, i) => coups[i - 1]?.echange !== c.echange);
  premiers.forEach(c => ouvrir(c, vols));
  // A rally is a service, or a ball that comes back; a lone stroke is a ball thrown back between two points.
  const revient = (c: Coup) => coups[coups.indexOf(c) + 1]?.echange === c.echange;
  const vus = new Set(premiers.filter(c => c.service || revient(c)).map(c => c.echange));
  const gardes = vus.size ? coups.filter(c => vus.has(c.echange)) : coups;
  // The ball is fastest just off the racket (drag, then the bounce, slow it down): the speed of the stroke is the
  // highest start among its reliable flights up to the first bounce, so a scrap of track right after the racket does
  // not set it. A service is fast between its two bounces as well.
  gardes.forEach((c, i) => {
    const fl = c.vols.map(k => vols[k]);
    const sures = fl.filter(v => v.fiab !== 'faible');
    const src = sures.length ? sures : fl;
    const b1 = src.findIndex(v => v.fin === 'rebond');
    const rapide = src.slice(0, b1 < 0 ? src.length : b1 + (c.service ? 2 : 1)).reduce((a, b) => (b.vDep > a.vDep ? b : a));
    const main = src.find(v => v.filet !== null) ?? fl.find(v => v.filet !== null) ?? rapide;
    const chez = (x: number) => (c.cote === 'g' ? x < TABLE.L / 2 : x > TABLE.L / 2);
    c.n = i + 1;
    c.vitesse = rapide.vDep * 3.6;
    Object.assign(c, effet(main));
    c.filet = main.filet;
    c.rebond = main.rebond && !chez(main.rebond.x) && !dansFilet(main) ? main.rebond : null;
    c.fiab = PIRE[Math.min(RANG[rapide.fiab], RANG[main.fiab])];
  });
  return gardes;
}

// A slow-motion video saved at normal speed (30 frames/s on the file, 240 at the shooting) makes the ball fall
// 64 times too slowly: gravity alone, seen on many flights, gives away a wrong frame rate.
function cadence(segs: Seg[], cam: Cam, fps: number): string | null {
  const g: number[] = [];
  for (const s of segs) {
    if (s.pts.length < 8) continue;
    const q = s.pts.map(o => ({ t: o.t - s.pts[0].t, p: surPlan(cam, o, 1, TABLE.W / 2) })).filter(a => a.p);
    const c = polyfit(
      q.map(a => a.t),
      q.map(a => a.p![2]),
      2
    );
    if (c) g.push(-2 * c[2]);
  }
  if (g.length < 3) return null;
  const r = [...g].sort((a, b) => a - b)[g.length >> 1] / 9.81;
  if (!(r > 0)) return null;
  if (r < 0.3) {
    const k = 2 ** Math.round(Math.log2(Math.sqrt(1 / r)));
    return `La balle tombe bien trop lentement pour ${fps} images/s : la vidéo est sans doute un ralenti ×${k} enregistré à vitesse normale. Refais le calage avec ${fps * k} images/s.`;
  }
  if (r > 3) {
    const k = 2 ** Math.round(Math.log2(Math.sqrt(r)));
    return `La balle tombe bien trop vite pour ${fps} images/s. Refais le calage avec ${Math.max(15, Math.round(fps / k))} images/s.`;
  }
  return null;
}

export function analyser(imgs: Img[], cam: Cam, fps: number): Resultat {
  const ppm = pxParM(cam);
  const d = 2 * TABLE.r * ppm;
  const obs = choisir(pister(imgs, fps, d, (35 / fps) * ppm), cam, fps, d);
  const segs = decouper(obs, cam, fps);
  const sig = 1.2 + 0.08 * d;
  const ancre = (o: Obs): Ancre | null => {
    const p = surPlan(cam, o, 2, TABLE.r);
    return p ? { t: o.t, p } : null;
  };
  let vols: Vol[] = [];
  for (const s of segs) {
    const v = ajuster(
      s,
      cam,
      sig,
      s.deb === 'rebond' ? ancre(s.pts[0]) : null,
      s.fin === 'rebond' ? ancre(s.pts[s.pts.length - 1]) : null,
      raquette(vols[vols.length - 1], s.deb, s.pts[0].t)
    );
    if (v) vols.push(v);
  }
  vols = recoller(vols, cam, sig);
  const vrai = vraisVols(vols, sig);
  if (fps < 100) for (const v of vols) v.fiab = v.fiab === 'bonne' ? 'moyenne' : 'faible';
  const coups = assembler(vols, vrai);
  const duree = imgs.length ? imgs[imgs.length - 1].i / fps : 0;
  return { obs, vols, coups, echanges: lireEchanges(coups, vols, duree, fps), alerte: cadence(segs, cam, fps) };
}
