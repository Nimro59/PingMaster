import { polyder, polyfit, polyval, type V3 } from './algebre';
import { pxParM, surPlan, TABLE, type Cam } from './camera';
import type { Img, Obs } from './detect';

export type Evt = 'debut' | 'fin' | 'frappe' | 'rebond' | 'rupture';
export type Seg = { pts: Obs[]; deb: Evt; fin: Evt };
export type Point = Obs & { i: number };

function prevoir(pts: Point[], i: number, d: number, vMax: number) {
  const n = pts.length;
  const z = pts[n - 1];
  const dt = i - z.i;
  if (n === 1) return { x: z.x, y: z.y, gate: vMax * dt + d };
  const tail = pts.slice(-6);
  const ts = tail.map(q => q.i - z.i);
  const deg = tail.length >= 5 ? 2 : 1;
  const cx = polyfit(
    ts,
    tail.map(q => q.x),
    deg
  );
  const cy = polyfit(
    ts,
    tail.map(q => q.y),
    deg
  );
  if (!cx || !cy) return { x: z.x, y: z.y, gate: vMax * dt + d };
  const v = Math.hypot(polyder(cx, 0), polyder(cy, 0));
  const gate = n === 2 ? 1.5 * d + 0.5 * v * dt : d * (1 + 0.25 * dt) + 0.2 * v * dt;
  return { x: polyval(cx, dt), y: polyval(cy, dt), gate };
}

// Short tracks frame by frame: each track takes the candidate closest to its prediction, older tracks first.
// A candidate left over, or taken only loosely, also starts a new track: the selection settles it later.
export function pister(imgs: Img[], fps: number, d: number, vMax: number): Point[][] {
  const G = Math.max(2, Math.round(fps * 0.015));
  let act: Point[][] = [];
  const fin: Point[][] = [];
  for (const img of imgs) {
    const keep: Point[][] = [];
    for (const p of act) (img.i - p[p.length - 1].i > G ? fin : keep).push(p);
    act = keep;
    const t = img.i / fps;
    const paires: { a: number; c: number; e: number; k: number }[] = [];
    act.forEach((p, a) => {
      const pr = prevoir(p, img.i, d, vMax);
      img.cands.forEach((c, ci) => {
        const e = Math.hypot(c.x - pr.x, c.y - pr.y) / pr.gate;
        if (e < 1) paires.push({ a, c: ci, e, k: e + (p.length < 3 ? 1 : 0) });
      });
    });
    paires.sort((u, v) => u.k - v.k);
    const pa = new Set<number>();
    const pc = new Map<number, number>();
    for (const q of paires) {
      if (pa.has(q.a) || pc.has(q.c)) continue;
      pa.add(q.a);
      pc.set(q.c, q.e);
      const c = img.cands[q.c];
      act[q.a].push({ t, x: c.x, y: c.y, i: img.i });
    }
    img.cands.forEach((c, ci) => {
      const e = pc.get(ci);
      if (e === undefined || e > 0.5) act.push([{ t, x: c.x, y: c.y, i: img.i }]);
    });
  }
  return [...fin, ...act];
}

const med = (a: number[]) => [...a].sort((u, v) => u - v)[a.length >> 1];

// A track must stay around the table, at a ball's speed.
function plausible(p: Point[], cam: Cam) {
  const q = p.map(o => surPlan(cam, o, 1, TABLE.W / 2)).filter((v): v is V3 => !!v);
  if (q.length < p.length / 2) return false;
  const x = med(q.map(v => v[0]));
  const z = med(q.map(v => v[2]));
  if (z < -0.3 || z > 2.5 || x < -3 || x > TABLE.L + 3) return false;
  let dist = 0;
  for (let k = 3; k < q.length; k += 3) dist += Math.hypot(q[k][0] - q[k - 3][0], q[k][2] - q[k - 3][2]);
  const dur = p[p.length - 1].t - p[0].t;
  const vit = dur > 0 ? dist / dur : 0;
  return vit > 0.8 && vit < 45;
}

const etendue = (p: Point[]) => {
  const xs = p.map(q => q.x);
  const ys = p.map(q => q.y);
  return Math.hypot(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys));
};

// Tracks that look like a flying ball, those that travel furthest first (a hand or a shirt is seen longer than the
// ball, but goes less far); each next one keeps only its stretches outside the time already taken (there is one
// ball). Near a racket, a track often starts on the hand and goes on with the ball.
export function choisir(pistes: Point[][], cam: Cam, fps: number, d: number): Point[] {
  const minLen = Math.max(4, Math.round(fps * 0.02));
  const ok = pistes
    .filter(p => p.length >= minLen)
    .map(p => ({ p, ext: etendue(p) }))
    .filter(({ p, ext }) => ext >= 2 * d && plausible(p, cam))
    .sort((a, b) => b.ext - a.ext);
  const pris: [number, number][] = [];
  const out: Point[] = [];
  for (const { p } of ok) {
    let run: Point[] = [];
    const garder = () => {
      if (run.length >= minLen) {
        out.push(...run);
        pris.push([run[0].i, run[run.length - 1].i]);
      }
      run = [];
    };
    for (const q of p) {
      if (pris.some(([a, b]) => q.i >= a && q.i <= b)) garder();
      else run.push(q);
    }
    garder();
  }
  return out.sort((a, b) => a.i - b.i);
}

// Flights between events. Around each point, the velocity just before and just after (straight fits on a few
// frames, in the vertical plane of the table's long axis); a jump marks an event: the direction along the table
// turns round (racket) or the fall turns into a rise on the table (bounce). A hole in the track cuts too, and so does
// a leap no ball can make: the next track is something else.
export function decouper(obs: Obs[], cam: Cam, fps: number): Seg[] {
  const W = Math.max(4, Math.round(fps * 0.025));
  const vMax = 45 * pxParM(cam);
  const morceaux: Obs[][] = [];
  for (const o of obs) {
    const last = morceaux[morceaux.length - 1];
    const z = last?.[last.length - 1];
    if (z && o.t - z.t <= 0.1 && Math.hypot(o.x - z.x, o.y - z.y) <= vMax * (o.t - z.t)) last.push(o);
    else morceaux.push([o]);
  }
  const segs: Seg[] = [];
  morceaux.forEach((ch, mi) => {
    const n = ch.length;
    const P = ch.map(o => surPlan(cam, o, 1, TABLE.W / 2));
    const vit = (a: number, b: number) => {
      const idx: number[] = [];
      for (let j = a; j <= b; j++) if (P[j]) idx.push(j);
      if (idx.length < 3) return null;
      const ts = idx.map(j => ch[j].t - ch[a].t);
      const cx = polyfit(
        ts,
        idx.map(j => P[j]![0]),
        1
      );
      const cz = polyfit(
        ts,
        idx.map(j => P[j]![2]),
        1
      );
      return cx && cz ? { x: cx[1], z: cz[1] } : null;
    };
    const dv = new Array<number>(n).fill(0);
    const av: ({ x: number; z: number } | null)[] = new Array(n).fill(null);
    const ap: ({ x: number; z: number } | null)[] = new Array(n).fill(null);
    for (let k = W - 1; k <= n - W; k++) {
      const a = vit(k - W + 1, k);
      const b = vit(k, k + W - 1);
      if (!a || !b) continue;
      av[k] = a;
      ap[k] = b;
      dv[k] = Math.hypot(b.x - a.x, b.z - a.z);
    }
    // A soft bounce (slow backspin, far side) changes the velocity by barely 2 m/s: a jump that looks like a
    // bounce or a racket counts from 1.2 m/s, an unexplained one only from 2.5 m/s (noise).
    const s = Math.ceil(W / 2);
    const evts: { k: number; e: Evt }[] = [];
    for (let k = 0; k < n; k++) {
      if (dv[k] < 1.2) continue;
      let top = true;
      for (let j = Math.max(0, k - s); j <= Math.min(n - 1, k + s) && top; j++)
        if (j < k ? dv[j] >= dv[k] : j > k && dv[j] > dv[k]) top = false;
      if (!top) continue;
      const a = av[k]!;
      const b = ap[k]!;
      let e: Evt = 'rupture';
      if (a.x * b.x < 0 && Math.abs(a.x) > 0.8 && Math.abs(b.x) > 0.8) e = 'frappe';
      else if (a.z < -0.3 && b.z > 0.3 && a.x * b.x > 0) {
        // The frame nearest to the bounce may be half a frame away from it: 6 cm for a smash.
        const q = surPlan(cam, ch[k], 2, TABLE.r);
        const m = 0.06 + Math.abs(a.x) / fps / 2;
        if (q && q[0] > -m && q[0] < TABLE.L + m && q[1] > -0.06 && q[1] < TABLE.W + 0.06) e = 'rebond';
      }
      if (e !== 'rupture' || dv[k] >= 2.5) evts.push({ k, e });
    }
    let from = 0;
    let deb: Evt = mi === 0 ? 'debut' : 'rupture';
    for (const ev of [...evts, { k: n - 1, e: (mi === morceaux.length - 1 ? 'fin' : 'rupture') as Evt }]) {
      if (ev.k - from >= 2) segs.push({ pts: ch.slice(from, ev.k + 1), deb, fin: ev.e });
      from = ev.k;
      deb = ev.e;
    }
  });
  return segs;
}
