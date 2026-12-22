import { add, cross, dot, lm, mm, mtv, mul, mv, norm, rot, solve, sub, unit, type M3, type V3 } from './algebre';

// Table frame, in metres: X along the length, Y across, Z up from the playing surface.
export const TABLE = { L: 2.74, W: 1.525, filet: 0.1525, poteau: 0.1525, r: 0.02 } as const;

export type Pt = { x: number; y: number };
export type Cam = { f: number; cx: number; cy: number; R: M3; t: V3; w: number; h: number; err: number };

const { L, W } = TABLE;
export const COINS: V3[] = [
  [0, 0, 0],
  [L, 0, 0],
  [L, W, 0],
  [0, W, 0],
];
export const FILET: [V3, V3] = [
  [L / 2, -TABLE.poteau, TABLE.filet],
  [L / 2, W + TABLE.poteau, TABLE.filet],
];

export function proj(c: Cam, p: V3): Pt | null {
  const q = add(mv(c.R, p), c.t);
  if (q[2] < 0.05) return null;
  return { x: c.cx + (c.f * q[0]) / q[2], y: c.cy + (c.f * q[1]) / q[2] };
}

export const centre = (c: Cam): V3 => mul(mtv(c.R, c.t), -1);

// Where the ray through an image point meets the plane X, Y or Z = v.
export function surPlan(c: Cam, u: Pt, axe: 0 | 1 | 2, v: number): V3 | null {
  const o = centre(c);
  const d = mtv(c.R, [(u.x - c.cx) / c.f, (u.y - c.cy) / c.f, 1]);
  if (Math.abs(d[axe]) < 1e-9) return null;
  const s = (v - o[axe]) / d[axe];
  return s > 0 ? add(o, mul(d, s)) : null;
}

// Image scale (px per metre) above the middle of the table: sets the expected size of the ball.
export function pxParM(c: Cam) {
  const a = proj(c, [L / 2, W / 2, 0.2]);
  const b = proj(c, [L / 2, W / 2, 0.4]);
  return a && b ? Math.hypot(a.x - b.x, a.y - b.y) / 0.2 : c.w / 4;
}

// Part of the image where the ball can be: around the table, up to 1.8 m above it.
export function zone(c: Cam) {
  let x0 = Infinity;
  let y0 = Infinity;
  let x1 = -Infinity;
  let y1 = -Infinity;
  for (const x of [-1.5, L + 1.5])
    for (const y of [-0.6, W + 0.6])
      for (const z of [-0.1, 1.8]) {
        const u = proj(c, [x, y, z]);
        if (!u) return { x: 0, y: 0, w: c.w, h: c.h };
        x0 = Math.min(x0, u.x);
        y0 = Math.min(y0, u.y);
        x1 = Math.max(x1, u.x);
        y1 = Math.max(y1, u.y);
      }
  const x = Math.max(0, Math.floor(x0));
  const y = Math.max(0, Math.floor(y0));
  return { x, y, w: Math.max(16, Math.min(c.w, Math.ceil(x1)) - x), h: Math.max(16, Math.min(c.h, Math.ceil(y1)) - y) };
}

type Pose = { f: number; R: M3; t: V3 };

function homographie(dst: Pt[]): number[] | null {
  const A: number[][] = [];
  const b: number[] = [];
  COINS.forEach(([X, Y], i) => {
    const { x, y } = dst[i];
    A.push([X, Y, 1, 0, 0, 0, -x * X, -x * Y]);
    b.push(x);
    A.push([0, 0, 0, X, Y, 1, -y * X, -y * Y]);
    b.push(y);
  });
  const h = solve(A, b);
  return h ? [...h, 1] : null;
}

// Focal length from the two constraints a plane homography puts on the image of the absolute conic (Zhang),
// principal point at the image centre and square pixels: least squares on 1/f².
function focale(H: number[]): number | null {
  const [a, b, , d, e, , g, h] = H;
  const a1 = a * b + d * e;
  const b1 = g * h;
  const a2 = a * a + d * d - b * b - e * e;
  const b2 = g * g - h * h;
  const x = -(a1 * b1 + a2 * b2) / (a1 * a1 + a2 * a2);
  if (!(x > 0)) return null;
  const f = 1 / Math.sqrt(x);
  return f > 0.25 && f < 5 ? f : null;
}

function depuisH(H: number[], f: number): Pose {
  const b1: V3 = [H[0] / f, H[3] / f, H[6]];
  const b2: V3 = [H[1] / f, H[4] / f, H[7]];
  const b3: V3 = [H[2] / f, H[5] / f, H[8]];
  let s = 2 / (norm(b1) + norm(b2));
  if (b3[2] * s < 0) s = -s;
  const r1 = unit(mul(b1, s));
  const r2 = unit(sub(mul(b2, s), mul(r1, dot(r1, mul(b2, s)))));
  const r3 = cross(r1, r2);
  return { f, R: [r1[0], r2[0], r3[0], r1[1], r2[1], r3[1], r1[2], r2[2], r3[2]], t: mul(b3, s) };
}

function distLigne(p: Pt, a: Pt, b: Pt) {
  const l = Math.hypot(b.x - a.x, b.y - a.y) || 1;
  return ((b.x - a.x) * (p.y - a.y) - (b.y - a.y) * (p.x - a.x)) / l;
}

// Pose and focal refined on the corners (and the top of the net when given), with a loose prior on the focal
// length of a phone: a table seen from far away hardly constrains it.
function affiner(p0: Pose, img: Pt[], filet: Pt | null, sig: number) {
  const pn = (f: number, R: M3, t: V3, p: V3): Pt => {
    const q = add(mv(R, p), t);
    const z = Math.max(q[2], 1e-3);
    return { x: (f * q[0]) / z, y: (f * q[1]) / z };
  };
  const pose = (q: number[]): Pose => ({ f: q[0], R: mm(rot([q[1], q[2], q[3]]), p0.R), t: [q[4], q[5], q[6]] });
  const res = (q: number[]) => {
    const { f, R, t } = pose(q);
    const out: number[] = [];
    COINS.forEach((c, i) => {
      const u = pn(f, R, t, c);
      out.push((u.x - img[i].x) / sig, (u.y - img[i].y) / sig);
    });
    if (filet) out.push(distLigne(filet, pn(f, R, t, FILET[0]), pn(f, R, t, FILET[1])) / sig);
    out.push((f - F0) / (0.35 * F0));
    return out;
  };
  const fit = lm(res, [p0.f, 0, 0, 0, ...p0.t], [1e-4, 1e-5, 1e-5, 1e-5, 1e-5, 1e-5, 1e-5], 60);
  const r = res(fit.p);
  const err = Math.sqrt(r.slice(0, 8).reduce((s, v) => s + v * v, 0) / 4) * sig;
  return { ...pose(fit.p), cost: fit.cost, err };
}

const F0 = 0.8;

// The four corners can be touched in any order: they are put back in turn around their centre, then every way
// of laying the table on them is tried. Mirror images put the camera under the table; the two placements turned
// half a turn are the same camera, the one in front of the near side (Y < 0) is kept.
export function calibrer(coins: Pt[], filet: Pt | null, w: number, h: number, vue: 'cote' | 'bout' = 'cote'): Cam | null {
  if (coins.length !== 4) return null;
  const S = Math.max(w, h);
  const cx = w / 2;
  const cy = h / 2;
  const nz = (p: Pt): Pt => ({ x: (p.x - cx) / S, y: (p.y - cy) / S });
  const m = coins.reduce((a, p) => ({ x: a.x + p.x / 4, y: a.y + p.y / 4 }), { x: 0, y: 0 });
  const tour = [...coins]
    .sort((a, b) => Math.atan2(a.y - m.y, a.x - m.x) - Math.atan2(b.y - m.y, b.x - m.x))
    .map(nz);
  const fn = filet ? nz(filet) : null;
  const sig = 3 / S;
  type Essai = Pose & { cost: number; err: number; pref: boolean };
  const ok: Essai[] = [];
  for (let s = 0; s < 4; s++)
    for (const o of [1, -1]) {
      const img = [0, 1, 2, 3].map(k => tour[(s + o * k + 8) % 4]);
      const H = homographie(img);
      if (!H) continue;
      const p = affiner(depuisH(H, focale(H) ?? F0), img, fn, sig);
      const C = mul(mtv(p.R, p.t), -1);
      if (!(C[2] > 0.1) || !(p.f > 0.2 && p.f < 6)) continue;
      const dx = Math.abs(C[0] - L / 2) - L / 2;
      const dy = Math.abs(C[1] - W / 2) - W / 2;
      if ((dy >= dx ? 'cote' : 'bout') !== vue) continue;
      ok.push({ ...p, pref: C[1] < W / 2 });
    }
  if (!ok.length) return null;
  const min = Math.min(...ok.map(e => e.cost));
  const near = ok.filter(e => e.cost <= min * 1.02 + 1e-9);
  const best = near.find(e => e.pref) ?? near[0];
  return { f: best.f * S, cx, cy, R: best.R, t: best.t, w, h, err: best.err * S };
}

// Filmed from behind one end, the ball flies along the line of sight: its speed cannot be measured. The four
// corners then fit that view far better than a view from the side.
export function duBout(coins: Pt[], filet: Pt | null, w: number, h: number) {
  const cote = calibrer(coins, filet, w, h)?.err ?? Infinity;
  const bout = calibrer(coins, filet, w, h, 'bout')?.err ?? Infinity;
  return cote > 6 && bout < cote / 3;
}
