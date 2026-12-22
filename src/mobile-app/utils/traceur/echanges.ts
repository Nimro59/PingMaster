import type { Coup } from './analyse';
import { TABLE, type Pt } from './camera';
import { chute, type Vol } from './physique';

export type Cote = Coup['cote'];
export type Fin = 'double' | 'gagnant' | 'filet' | 'dehors' | 'camp' | 'inconnue';
// cote: where it lands. de: who sent it (the service bounces first on the server's own side).
export type Rebond = Pt & { t: number; cote: Cote; de: Cote };
export type Echange = {
  n: number;
  t0: number;
  t1: number;
  coups: Coup[];
  rebonds: Rebond[];
  fin: Fin;
  gagnant: Cote | null;
  // The end is badly tracked, a bounce falls on the very edge of the table, or a lone stroke may be a ball thrown
  // back between two points: only the replay can tell.
  doute: 'suivi' | 'bord' | 'seul' | null;
};

const MILIEU = TABLE.L / 2;
const autre = (c: Cote): Cote => (c === 'g' ? 'd' : 'g');
export const bout = (v: Vol) => v.courbe[v.courbe.length - 1].p;

// One camera places the height of a ball in the net to within some fifteen centimetres.
const pres = (p: readonly number[], x: number) => Math.abs(p[0] - MILIEU) < x && p[2] < TABLE.filet + 0.15;

// A ball that turns round at the net has met the net, not a racket.
export const auFilet = (v: Vol) => v.deb === 'frappe' && pres(v.p0, 0.15);

// Dropped by the net: a slow ball that starts at its foot.
export const tombe = (v: Vol) => v.deb === 'rupture' && pres(v.p0, 0.15) && v.vDep < 4;

// A path well under the top of the net did not pass it (strokes that do pass are measured down to 4 cm too low).
export const SOUS_FILET = -0.06;
export const dansFilet = (v: Vol) => v.fiab !== 'faible' && v.filet !== null && v.filet < SOUS_FILET;

// A ball that seems to bounce at the very foot of the net has met the net.
function rebondsDe(c: Coup, vols: Vol[]): Rebond[] {
  const out: Rebond[] = [];
  const ajouter = (x: number, y: number, t: number) => {
    const der = out[out.length - 1];
    if (Math.abs(x - MILIEU) > 0.1 && (!der || t - der.t > 0.03)) out.push({ x, y, t, cote: x < MILIEU ? 'g' : 'd', de: c.cote });
  };
  for (const v of c.vols.map(i => vols[i])) {
    if (v.deb === 'rebond') ajouter(v.p0[0], v.p0[1], v.t0);
    if (v.rebond && !dansFilet(v)) ajouter(v.rebond.x, v.rebond.y, v.t1);
  }
  return out;
}

// How the rally ends, who wins it, and whether the end was worked out rather than seen.
type Avis = [Fin, Cote | null, boolean?];

// A ball lost in flight: its own path says where it comes down. An opinion only when that is clear, margins
// included: two sigmas, and what the model ignores (sidespin), which grows with the time spent out of sight.
function deviner(c: Coup, v: Vol, loin: number, duree: number): Avis {
  const adv = autre(c.cote);
  const q = v.fiab === 'faible' ? null : chute(v);
  if (!q) return ['inconnue', null];
  const dt = q.t - v.t1;
  const m = 0.05 + 0.3 * dt;
  if (loin < 0 && q.filet !== null) {
    if (q.filet < -m - 2 * q.sf) return ['filet', adv, true];
    if (q.filet < m + 2 * q.sf) return ['inconnue', null];
  }
  const portee = (c.cote === 'g' ? 1 : -1) * (q.x - MILIEU);
  if (portee < m + 2 * q.sx) return portee < -m - 2 * q.sx ? ['camp', adv, true] : ['inconnue', null];
  const bords = [
    [MILIEU - portee, q.sx],
    [q.y, q.sy],
    [TABLE.W - q.y, q.sy],
  ];
  if (bords.some(([d, s]) => d < -m - 2 * s)) return ['dehors', adv, true];
  if (bords.every(([d, s]) => d > m + 2 * s) && dt < 0.15 && duree - c.t > 1) return ['gagnant', c.cote, true];
  return ['inconnue', null];
}

// Laws of the game 2.10: the last stroke decides. It wins when it lands on the other side and does not come back,
// it loses in the net, off the table or on its own side. No opinion when the end of the ball is not seen and its
// path does not say.
function juger(c: Coup, fl: Vol[], rebonds: Rebond[], duree: number): Avis {
  const adv = autre(c.cote);
  const siens = rebonds.filter(r => r.t > c.t);
  const enFace = siens.filter(r => r.cote === adv);
  const der = fl[fl.length - 1];
  const fin = bout(der);
  const loin = (c.cote === 'g' ? 1 : -1) * (fin[0] - MILIEU);
  if (fl.some(dansFilet)) return ['filet', adv];
  const arrete = fl.some((v, k) => auFilet(v) || (k > 0 && tombe(v)) || pres(bout(v), 0.15));
  if (!enFace.length && loin < 0.15 && arrete) return ['filet', adv];
  if (siens.length > (c.service ? 1 : 0) && siens[c.service ? 1 : 0].cote === c.cote) return ['camp', adv];
  if (enFace.length > 1) return ['double', c.cote];
  if (enFace.length) return duree - enFace[0].t < 0.5 ? ['inconnue', null] : ['gagnant', c.cote];
  if (loin > MILIEU + 0.05 || (loin > 0.15 && fin[2] < -0.05)) return ['dehors', adv];
  return deviner(c, der, loin, duree);
}

// Below 50 frames per second, one opinion in three was wrong on real matches: none is given.
export function lireEchanges(coups: Coup[], vols: Vol[], duree: number, fps: number): Echange[] {
  const par = new Map<number, Coup[]>();
  for (const c of coups) par.set(c.echange, [...(par.get(c.echange) ?? []), c]);
  return [...par.values()].map((cs, k) => {
    const der = cs[cs.length - 1];
    const fl = der.vols.map(i => vols[i]);
    const rebonds = cs.flatMap(c => rebondsDe(c, vols));
    const [fin, gagnant, calcule]: Avis = fps < 50 ? ['inconnue', null] : juger(der, fl, rebonds, duree);
    const decisifs = rebonds.filter(r => r.t > der.t);
    const auBord = decisifs.some(r => Math.min(r.x, TABLE.L - r.x, r.y, TABLE.W - r.y) < 0.03);
    const seul = cs.length === 1 && gagnant === der.cote;
    return {
      n: k + 1,
      t0: cs[0].t,
      t1: fl[fl.length - 1].t1,
      coups: cs,
      rebonds,
      fin,
      gagnant,
      doute: seul ? 'seul' : auBord ? 'bord' : gagnant && (calcule || der.fiab === 'faible') ? 'suivi' : null,
    };
  });
}
