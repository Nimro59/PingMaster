import { cross, lm, norm, polyfit, type V3 } from './algebre';
import { proj, surPlan, TABLE, type Cam, type Pt } from './camera';
import type { Obs } from './detect';
import type { Evt, Seg } from './track';

export type Fiab = 'bonne' | 'moyenne' | 'faible';
export type Ancre = { t: number; p: V3 };
export type Vol = {
  deb: Evt;
  fin: Evt;
  t0: number;
  t1: number;
  obs: Obs[];
  p0: V3;
  v0: V3;
  w: number;
  sw: number;
  rms: number;
  vDep: number;
  vFin: number;
  filet: number | null;
  rebond: Pt | null;
  courbe: { t: number; p: V3 }[];
  fiab: Fiab;
};

// Ball of 40 mm and 2.7 g in still air (ITTF); drag coefficient 0.45.
const G = 9.81;
const MASSE = 0.0027;
const RHO = 1.2;
const SECTION = Math.PI * TABLE.r ** 2;
const KD = (RHO * 0.45 * SECTION) / (2 * MASSE);
const KL = (RHO * SECTION) / (2 * MASSE);

// Lift coefficient against the spin parameter S = rω/v: linear for a slow spin, saturating for a fast one.
const portance = (s: number) => (0.7 * s) / (1 + 1.4 * s);

// Gravity, drag and Magnus lift. w (rad/s) turns around the horizontal axis normal to the flight: w > 0 is
// topspin (the lift pushes down), w < 0 backspin (it holds the ball up). Sidespin is not modelled.
export function acc(v: V3, w: number): V3 {
  const s = norm(v);
  let ax = -KD * s * v[0];
  let ay = -KD * s * v[1];
  let az = -KD * s * v[2] - G;
  const hz = Math.hypot(v[0], v[1]);
  if (w && s > 0.2 && hz > 1e-6) {
    const m = cross([-v[1] / hz, v[0] / hz, 0], v);
    const k = KL * portance((TABLE.r * Math.abs(w)) / s) * s * Math.sign(w);
    ax += k * m[0];
    ay += k * m[1];
    az += k * m[2];
  }
  return [ax, ay, az];
}

const pas = (a: V3, b: V3, h: number): V3 => [a[0] + b[0] * h, a[1] + b[1] * h, a[2] + b[2] * h];

// Runge-Kutta 4 with steps of at most 1 ms; ts must be increasing, from t0.
export function simuler(p0: V3, v0: V3, w: number, t0: number, ts: number[]) {
  const ps: V3[] = [];
  const vs: V3[] = [];
  let p = p0;
  let v = v0;
  let t = t0;
  for (const tc of ts) {
    while (tc - t > 1e-9) {
      const h = Math.min(1e-3, tc - t);
      const a1 = acc(v, w);
      const v2 = pas(v, a1, h / 2);
      const a2 = acc(v2, w);
      const v3 = pas(v, a2, h / 2);
      const a3 = acc(v3, w);
      const v4 = pas(v, a3, h);
      const a4 = acc(v4, w);
      p = [
        p[0] + (h / 6) * (v[0] + 2 * v2[0] + 2 * v3[0] + v4[0]),
        p[1] + (h / 6) * (v[1] + 2 * v2[1] + 2 * v3[1] + v4[1]),
        p[2] + (h / 6) * (v[2] + 2 * v2[2] + 2 * v3[2] + v4[2]),
      ];
      v = [
        v[0] + (h / 6) * (a1[0] + 2 * a2[0] + 2 * a3[0] + a4[0]),
        v[1] + (h / 6) * (a1[1] + 2 * a2[1] + 2 * a3[1] + a4[1]),
        v[2] + (h / 6) * (a1[2] + 2 * a2[2] + 2 * a3[2] + a4[2]),
      ];
      t += h;
    }
    ps.push(p);
    vs.push(v);
  }
  return { ps, vs };
}

// One camera only: the flight is found in 3D by fitting the physical model to the image points. A bounce, seen on
// the table plane, pins the start or the end in depth; without one, the flight is held near the middle of the table.
export function ajuster(seg: Seg, cam: Cam, sig: number, deb: Ancre | null, fin: Ancre | null): Vol | null {
  if (seg.pts.length < 5) return null;
  const t0 = deb?.t ?? seg.pts[0].t;
  const yPlan = deb?.p[1] ?? fin?.p[1] ?? TABLE.W / 2;
  const pl = seg.pts
    .map(o => ({ t: o.t - t0, q: surPlan(cam, o, 1, yPlan) }))
    .filter((a): a is { t: number; q: V3 } => !!a.q);
  if (pl.length < 4) return null;
  const ts0 = pl.map(a => a.t);
  const cx = polyfit(
    ts0,
    pl.map(a => a.q[0]),
    2
  );
  const cz = polyfit(
    ts0,
    pl.map(a => a.q[2]),
    2
  );
  if (!cx || !cz) return null;
  const libre = !deb;
  const parts = (p: number[]) =>
    deb
      ? { p0: deb.p, v0: [p[0], p[1], p[2]] as V3, w: p[3] }
      : { p0: [p[0], p[1], p[2]] as V3, v0: [p[3], p[4], p[5]] as V3, w: p[6] };
  const residus = (obs: Obs[]) => (p: number[]) => {
    const { p0, v0, w } = parts(p);
    const { ps } = simuler(
      p0,
      v0,
      w,
      t0,
      fin ? [...obs.map(o => o.t), fin.t] : obs.map(o => o.t)
    );
    const out: number[] = [];
    obs.forEach((o, k) => {
      const u = proj(cam, ps[k]);
      if (u) out.push((u.x - o.x) / sig, (u.y - o.y) / sig);
      else out.push(1e3, 1e3);
    });
    if (fin) {
      const q = ps[ps.length - 1];
      out.push((q[0] - fin.p[0]) / 0.03, (q[1] - fin.p[1]) / 0.03, (q[2] - fin.p[2]) / 0.01);
    }
    if (!deb && !fin) out.push((p0[1] - TABLE.W / 2) / 0.4, v0[1] / 3);
    out.push(w / (2 * Math.PI * 200));
    return out;
  };
  const v0i = [cx[1], 0, cz[1]];
  const start = libre ? [cx[0], yPlan, cz[0], ...v0i, 0] : [...v0i, 0];
  const steps = libre ? [1e-4, 1e-4, 1e-4, 1e-3, 1e-3, 1e-3, 0.5] : [1e-3, 1e-3, 1e-3, 0.5];
  let obs = seg.pts;
  let fit = lm(residus(obs), start, steps);
  const r0 = residus(obs)(fit.p);
  const bad = obs.map((_, k) => Math.hypot(r0[2 * k], r0[2 * k + 1]) > 4);
  const nBad = bad.filter(Boolean).length;
  if (nBad && obs.length - nBad >= 5) {
    obs = obs.filter((_, k) => !bad[k]);
    fit = lm(residus(obs), fit.p, steps);
  }
  const { p0, v0, w } = parts(fit.p);
  const r = residus(obs)(fit.p);
  let e2 = 0;
  for (let k = 0; k < 2 * obs.length; k++) e2 += r[k] * r[k];
  const rms = Math.sqrt(e2 / (2 * obs.length)) * sig;
  const wi = libre ? 6 : 3;
  const sw = fit.cov ? Math.sqrt(Math.max(0, fit.cov[wi][wi])) : Infinity;

  const t1 = Math.max(fin?.t ?? 0, obs[obs.length - 1].t);
  const tc: number[] = [];
  for (let t = t0; t < t1; t += 0.004) tc.push(t);
  tc.push(t1);
  const sim = simuler(p0, v0, w, t0, tc);
  const courbe = tc.map((t, k) => ({ t, p: sim.ps[k] }));
  const k1 = tc.findIndex(t => t >= obs[0].t);
  const vDep = norm(sim.vs[Math.max(0, k1)]);
  const vFin = norm(sim.vs[sim.vs.length - 1]);
  let filet: number | null = null;
  for (let k = 1; k < courbe.length && filet === null; k++) {
    const a = courbe[k - 1].p;
    const b = courbe[k].p;
    const da = a[0] - TABLE.L / 2;
    const db = b[0] - TABLE.L / 2;
    if (da * db > 0 || da === db) continue;
    const u = da / (da - db);
    const y = a[1] + u * (b[1] - a[1]);
    const z = a[2] + u * (b[2] - a[2]);
    if (Math.abs(y - TABLE.W / 2) < TABLE.W / 2 + 0.3) filet = z - TABLE.r - TABLE.filet;
  }
  const n = obs.length;
  const ancre = !!(deb || fin);
  // A spin out of reach of a racket, or known to ±60 turns/s, means the model does not fit this flight
  // (bounce missed, two balls mixed up).
  const absurde = Math.abs(w) > 2 * Math.PI * 250 || sw > 2 * Math.PI * 60;
  const fiab: Fiab =
    absurde || n < 6 || rms > 4 * sig
      ? 'faible'
      : n >= 10 && rms <= 2.5 * sig && sw <= 2 * Math.PI * 15 && ancre
        ? 'bonne'
        : 'moyenne';
  return {
    deb: seg.deb,
    fin: seg.fin,
    t0,
    t1,
    obs,
    p0,
    v0,
    w,
    sw,
    rms,
    vDep,
    vFin,
    filet,
    rebond: fin ? { x: fin.p[0], y: fin.p[1] } : null,
    courbe,
    fiab,
  };
}
