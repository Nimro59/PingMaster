import { cross, lm, norm, polyfit, polyval, type V3 } from './algebre';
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
  // Covariance of (p0, v0, w); a start pinned on a bounce counts as exact.
  cov: number[][] | null;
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

// Runge-Kutta 4 with steps of at most 5 ms, enough for a path exact to a few micrometres; ts must be increasing,
// from t0.
const PAS = 5e-3;
export function simuler(p0: V3, v0: V3, w: number, t0: number, ts: number[]) {
  const ps: V3[] = [];
  const vs: V3[] = [];
  let p = p0;
  let v = v0;
  let t = t0;
  for (const tc of ts) {
    const n = Math.ceil((tc - t) / PAS - 1e-6);
    const h = (tc - t) / n;
    for (let k = 0; k < n; k++) {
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
    }
    t = Math.max(t, tc);
    ps.push(p);
    vs.push(v);
  }
  return { ps, vs };
}

// Longest stretch of a track that a single smooth curve explains: near a racket or the net, a few points of
// something else at one end are enough to throw the whole fit off.
function epurer(pts: Obs[], tol: number): [number, number] | null {
  const tient = (a: number, b: number) => {
    const s = pts.slice(a, b);
    const ts = s.map(o => o.t - s[0].t);
    const cx = polyfit(ts, s.map(o => o.x), 3);
    const cy = polyfit(ts, s.map(o => o.y), 3);
    return !!cx && !!cy && s.every((o, k) => Math.hypot(polyval(cx, ts[k]) - o.x, polyval(cy, ts[k]) - o.y) < tol);
  };
  for (let len = pts.length; len >= 8; len--)
    for (let a = 0; a + len <= pts.length; a++) if (tient(a, a + len)) return [a, a + len];
  return null;
}

// One camera only: the flight is found in 3D by fitting the physical model to the image points. A bounce, seen on
// the table plane, pins the start or the end in depth. A racket sends the ball back from where it arrived (coup),
// to within some ten centimetres. Without any of these, the flight is held near the middle of the table.
export function ajuster(
  seg: Seg,
  cam: Cam,
  sig: number,
  deb: Ancre | null,
  fin: Ancre | null,
  coup: V3 | null = null
): Vol | null {
  const v = estimer(seg, cam, sig, deb, fin, coup);
  if (!v || (v.rms < 2 * sig && v.obs.length > 0.7 * seg.pts.length)) return v;
  const r = epurer(seg.pts, 2 * sig);
  if (!r) return v;
  const a = r[0] === 0;
  const b = r[1] === seg.pts.length;
  const s: Seg = { pts: seg.pts.slice(r[0], r[1]), deb: a ? seg.deb : 'rupture', fin: b ? seg.fin : 'rupture' };
  return estimer(s, cam, sig, a ? deb : null, b ? fin : null, a ? coup : null) ?? v;
}

function estimer(seg: Seg, cam: Cam, sig: number, deb: Ancre | null, fin: Ancre | null, coup: V3 | null): Vol | null {
  if (seg.pts.length < 5) return null;
  const t0 = deb?.t ?? seg.pts[0].t;
  const yPlan = deb?.p[1] ?? fin?.p[1] ?? coup?.[1] ?? TABLE.W / 2;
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
  // Spin expected from a racket (turns/s, one sigma): almost free at first.
  let tours = 200;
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
    if (!deb && coup) out.push((p0[0] - coup[0]) / 0.1, (p0[1] - coup[1]) / 0.1, (p0[2] - coup[2]) / 0.1);
    else if (!deb && !fin) out.push((p0[1] - TABLE.W / 2) / 0.4, v0[1] / 3);
    out.push(w / (2 * Math.PI * tours));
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
  const erreur = (p: number[]) => {
    const r = residus(obs)(p);
    let e2 = 0;
    for (let k = 0; k < 2 * obs.length; k++) e2 += r[k] * r[k];
    return Math.sqrt(e2 / (2 * obs.length)) * sig;
  };
  let rms = erreur(fit.p);
  const wi = libre ? 6 : 3;
  let sw = fit.cov ? Math.sqrt(Math.max(0, fit.cov[wi][wi])) : Infinity;
  // A spin out of reach of a racket, or known to ±60 turns/s: a slow or short flight hardly bends with it. When
  // the same points accept an ordinary spin, the path is kept and only the spin stays unknown; otherwise the model
  // does not fit this flight (bounce missed, two balls mixed up).
  const vague = (w: number) => Math.abs(w) > 2 * Math.PI * 250 || sw > 2 * Math.PI * 60;
  let absurde = vague(parts(fit.p).w);
  if (absurde) {
    tours = 40;
    const f2 = lm(residus(obs), [...fit.p.slice(0, wi), 0], steps);
    const e2 = erreur(f2.p);
    if (e2 < 1.3 * rms + 0.1 * sig) {
      fit = f2;
      rms = e2;
      sw = Infinity;
      absurde = false;
    }
  }
  const { p0, v0, w } = parts(fit.p);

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
  const k0 = libre ? 0 : 3;
  const cov =
    fit.cov &&
    Array.from({ length: 7 }, (_, a) => Array.from({ length: 7 }, (__, b) => (a < k0 || b < k0 ? 0 : fit.cov![a - k0][b - k0])));
  const fiab: Fiab =
    absurde || n < 6 || n < seg.pts.length / 2 || rms > 4 * sig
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
    cov,
    rms,
    vDep,
    vFin,
    filet,
    rebond: fin ? { x: fin.p[0], y: fin.p[1] } : null,
    courbe,
    fiab,
  };
}

// Where a ball lost in flight comes down (its centre at rest height over the table plane), and how high it passes
// over the net if it had yet to do so: from its own path, with one sigma for each (m).
export type Chute = { t: number; x: number; y: number; sx: number; sy: number; filet: number | null; sf: number };

export function chute(v: Vol): Chute | null {
  const { cov } = v;
  if (!cov) return null;
  const ts = Array.from({ length: 250 }, (_, k) => v.t1 + k * 0.01);
  const tomber = (q: number[]) => {
    const { ps } = simuler([q[0], q[1], q[2]], [q[3], q[4], q[5]], q[6], v.t0, ts);
    const k = ps.findIndex(p => p[2] < TABLE.r);
    if (k < 1) return null;
    const entre = (j: number, u: number, d: number) => ps[j - 1][d] + u * (ps[j][d] - ps[j - 1][d]);
    const u = (ps[k - 1][2] - TABLE.r) / (ps[k - 1][2] - ps[k][2]);
    const j = ps.findIndex((p, i) => i > 0 && i <= k && (p[0] - TABLE.L / 2) * (ps[i - 1][0] - TABLE.L / 2) < 0);
    const f = j < 0 ? 0 : (TABLE.L / 2 - ps[j - 1][0]) / (ps[j][0] - ps[j - 1][0]);
    return {
      t: ts[k - 1] + u * 0.01,
      x: entre(k, u, 0),
      y: entre(k, u, 1),
      f: j < 0 ? null : entre(j, f, 2) - TABLE.r - TABLE.filet,
    };
  };
  const q0 = [...v.p0, ...v.v0, v.w];
  const c = tomber(q0);
  if (!c) return null;
  const J = [1e-3, 1e-3, 1e-3, 1e-2, 1e-2, 1e-2, 1].map((h, i) => {
    const d = tomber(q0.map((a, k) => (k === i ? a + h : a)));
    return d && [(d.x - c.x) / h, (d.y - c.y) / h, c.f === null || d.f === null ? 0 : (d.f - c.f) / h];
  });
  if (J.some(l => !l)) return null;
  const sd = (o: number) => {
    let s = 0;
    J.forEach((a, i) => J.forEach((b, k) => (s += a![o] * cov[i][k] * b![o])));
    return Math.sqrt(Math.max(0, s));
  };
  return { t: c.t, x: c.x, y: c.y, sx: sd(0), sy: sd(1), filet: c.f, sf: sd(2) };
}
