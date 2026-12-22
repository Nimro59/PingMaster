import { polyfit } from './algebre';
import { pxParM, surPlan, TABLE, type Cam, type Pt } from './camera';
import type { Img, Obs } from './detect';
import { auFilet, lireEchanges, type Echange } from './echanges';
import { ajuster, type Ancre, type Fiab, type Vol } from './physique';
import { choisir, decouper, pister, type Seg } from './track';

export type Effet = 'lifte' | 'coupe' | 'neutre';
export type Coup = {
  n: number;
  echange: number;
  t: number;
  // Side of the player who hits: g toward increasing X (left of the picture when filmed from the side).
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

// A stroke runs from one racket to the next: its flights, the one over the net giving the spin, the height over
// the net and the bounce on the other side. A flight that starts without a racket seen (hidden, start of the
// video) opens a stroke when it goes the other way or after a pause.
function assembler(vols: Vol[]): Coup[] {
  const coups: Coup[] = [];
  let echange = 0;
  let fin = -Infinity;
  vols.forEach((v, k) => {
    const dir = Math.sign(v.v0[0]);
    if (v.t0 - fin > 1.2) echange++;
    const cur = coups[coups.length - 1];
    const lent = Math.abs(v.v0[0]) < 1;
    const suite =
      cur && cur.echange === echange && (auFilet(v) || (v.deb !== 'frappe' && (cur.cote === 'g' ? 1 : -1) === dir));
    fin = v.t1;
    if (suite) {
      cur.vols.push(k);
      return;
    }
    if (lent) return;
    coups.push({
      n: coups.length + 1,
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
  // The ball is fastest just off the racket (drag, then the bounce, slow it down): the speed of the stroke is the
  // highest start among its reliable flights, so a scrap of track right after the racket does not set it.
  coups.forEach((c, i) => {
    const fl = c.vols.map(k => vols[k]);
    const sures = fl.filter(v => v.fiab !== 'faible');
    const src = sures.length ? sures : fl;
    const rapide = src.reduce((a, b) => (b.vDep > a.vDep ? b : a));
    const main = src.find(v => v.filet !== null) ?? fl.find(v => v.filet !== null) ?? rapide;
    const chez = (x: number) => (c.cote === 'g' ? x < TABLE.L / 2 : x > TABLE.L / 2);
    const ouvre = coups[i - 1]?.echange !== c.echange;
    c.service = ouvre && fl[0].fin === 'rebond' && !!fl[0].rebond && chez(fl[0].rebond.x);
    c.vitesse = rapide.vDep * 3.6;
    Object.assign(c, effet(main));
    c.filet = main.filet;
    c.rebond = main.rebond && !chez(main.rebond.x) ? main.rebond : null;
    c.fiab = PIRE[Math.min(RANG[rapide.fiab], RANG[main.fiab])];
  });
  return coups;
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
  const vols: Vol[] = [];
  for (const s of segs) {
    const v = ajuster(
      s,
      cam,
      sig,
      s.deb === 'rebond' ? ancre(s.pts[0]) : null,
      s.fin === 'rebond' ? ancre(s.pts[s.pts.length - 1]) : null
    );
    if (!v) continue;
    if (fps < 100) v.fiab = v.fiab === 'bonne' ? 'moyenne' : 'faible';
    vols.push(v);
  }
  const coups = assembler(vols);
  const duree = imgs.length ? imgs[imgs.length - 1].i / fps : 0;
  return { obs, vols, coups, echanges: lireEchanges(coups, vols, duree), alerte: cadence(segs, cam, fps) };
}
