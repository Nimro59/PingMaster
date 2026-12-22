import type { Coup } from './analyse';
import { TABLE, type Pt } from './camera';
import type { Vol } from './physique';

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
  // The end is badly tracked, or a bounce falls on the very edge of the table: only the replay can tell.
  doute: 'suivi' | 'bord' | null;
};

const MILIEU = TABLE.L / 2;
const autre = (c: Cote): Cote => (c === 'g' ? 'd' : 'g');
const bout = (v: Vol) => v.courbe[v.courbe.length - 1].p;

// One camera places the height of a ball in the net to within some fifteen centimetres.
const pres = (p: readonly number[], x: number) => Math.abs(p[0] - MILIEU) < x && p[2] < TABLE.filet + 0.15;

// A ball that turns round at the net has met the net, not a racket.
export const auFilet = (v: Vol) => v.deb === 'frappe' && pres(v.p0, 0.15);

function rebondsDe(c: Coup, vols: Vol[]): Rebond[] {
  const out: Rebond[] = [];
  const ajouter = (x: number, y: number, t: number) => {
    const der = out[out.length - 1];
    if (!der || t - der.t > 0.03) out.push({ x, y, t, cote: x < MILIEU ? 'g' : 'd', de: c.cote });
  };
  for (const v of c.vols.map(i => vols[i])) {
    if (v.deb === 'rebond') ajouter(v.p0[0], v.p0[1], v.t0);
    if (v.rebond) ajouter(v.rebond.x, v.rebond.y, v.t1);
  }
  return out;
}

// Laws of the game 2.10: the last stroke decides. It wins when it lands on the other side and does not come back,
// it loses in the net, off the table or on its own side. No opinion when the end of the ball is not seen.
function juger(c: Coup, fl: Vol[], rebonds: Rebond[], duree: number): [Fin, Cote | null] {
  const adv = autre(c.cote);
  const siens = rebonds.filter(r => r.t > c.t);
  const enFace = siens.filter(r => r.cote === adv);
  const fin = bout(fl[fl.length - 1]);
  const loin = (c.cote === 'g' ? 1 : -1) * (fin[0] - MILIEU);
  if (!enFace.length && loin < 0.15 && fl.some(v => auFilet(v) || pres(bout(v), 0.15))) return ['filet', adv];
  if (siens.length > (c.service ? 1 : 0) && siens[c.service ? 1 : 0].cote === c.cote) return ['camp', adv];
  if (enFace.length > 1) return ['double', c.cote];
  if (enFace.length) return duree - enFace[0].t < 0.5 ? ['inconnue', null] : ['gagnant', c.cote];
  return loin > MILIEU + 0.05 || (loin > 0.15 && fin[2] < -0.05) ? ['dehors', adv] : ['inconnue', null];
}

export function lireEchanges(coups: Coup[], vols: Vol[], duree: number): Echange[] {
  const par = new Map<number, Coup[]>();
  for (const c of coups) par.set(c.echange, [...(par.get(c.echange) ?? []), c]);
  return [...par.values()].map((cs, k) => {
    const der = cs[cs.length - 1];
    const fl = der.vols.map(i => vols[i]);
    const rebonds = cs.flatMap(c => rebondsDe(c, vols));
    const [fin, gagnant] = juger(der, fl, rebonds, duree);
    const decisifs = rebonds.filter(r => r.t > der.t);
    const auBord = decisifs.some(r => Math.min(r.x, TABLE.L - r.x, r.y, TABLE.W - r.y) < 0.03);
    return {
      n: k + 1,
      t0: cs[0].t,
      t1: fl[fl.length - 1].t1,
      coups: cs,
      rebonds,
      fin,
      gagnant,
      doute: auBord ? 'bord' : gagnant && der.fiab === 'faible' ? 'suivi' : null,
    };
  });
}
