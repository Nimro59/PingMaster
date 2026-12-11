export type V3 = [number, number, number];
export type M3 = number[];

export const add = (a: V3, b: V3): V3 => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
export const sub = (a: V3, b: V3): V3 => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
export const mul = (a: V3, k: number): V3 => [a[0] * k, a[1] * k, a[2] * k];
export const dot = (a: V3, b: V3) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
export const cross = (a: V3, b: V3): V3 => [
  a[1] * b[2] - a[2] * b[1],
  a[2] * b[0] - a[0] * b[2],
  a[0] * b[1] - a[1] * b[0],
];
export const norm = (a: V3) => Math.hypot(a[0], a[1], a[2]);
export const unit = (a: V3): V3 => mul(a, 1 / (norm(a) || 1));

export const mv = (m: M3, v: V3): V3 => [
  m[0] * v[0] + m[1] * v[1] + m[2] * v[2],
  m[3] * v[0] + m[4] * v[1] + m[5] * v[2],
  m[6] * v[0] + m[7] * v[1] + m[8] * v[2],
];

// Transposed product: the inverse for a rotation.
export const mtv = (m: M3, v: V3): V3 => [
  m[0] * v[0] + m[3] * v[1] + m[6] * v[2],
  m[1] * v[0] + m[4] * v[1] + m[7] * v[2],
  m[2] * v[0] + m[5] * v[1] + m[8] * v[2],
];

export function mm(a: M3, b: M3): M3 {
  const r = new Array<number>(9).fill(0);
  for (let i = 0; i < 3; i++)
    for (let j = 0; j < 3; j++) for (let k = 0; k < 3; k++) r[i * 3 + j] += a[i * 3 + k] * b[k * 3 + j];
  return r;
}

// Rotation of angle |w| around w (Rodrigues).
export function rot(w: V3): M3 {
  const th = norm(w);
  if (th < 1e-12) return [1, 0, 0, 0, 1, 0, 0, 0, 1];
  const [x, y, z] = mul(w, 1 / th);
  const c = Math.cos(th);
  const s = Math.sin(th);
  const k = 1 - c;
  return [
    c + x * x * k, x * y * k - z * s, x * z * k + y * s,
    y * x * k + z * s, c + y * y * k, y * z * k - x * s,
    z * x * k - y * s, z * y * k + x * s, c + z * z * k,
  ];
}

export function solve(A: number[][], b: number[]): number[] | null {
  const n = b.length;
  const M = A.map((row, i) => [...row, b[i]]);
  for (let c = 0; c < n; c++) {
    let p = c;
    for (let r = c + 1; r < n; r++) if (Math.abs(M[r][c]) > Math.abs(M[p][c])) p = r;
    if (!M[p][c]) return null;
    if (p !== c) [M[c], M[p]] = [M[p], M[c]];
    for (let r = c + 1; r < n; r++) {
      const f = M[r][c] / M[c][c];
      if (f) for (let k = c; k <= n; k++) M[r][k] -= f * M[c][k];
    }
  }
  const x = new Array<number>(n).fill(0);
  for (let r = n - 1; r >= 0; r--) {
    let s = M[r][n];
    for (let k = r + 1; k < n; k++) s -= M[r][k] * x[k];
    x[r] = s / M[r][r];
  }
  return x.every(Number.isFinite) ? x : null;
}

// Least-squares polynomial, coefficients from degree 0. Callers pass times near 0 to keep it well conditioned.
export function polyfit(ts: number[], ys: number[], deg: number): number[] | null {
  const n = deg + 1;
  if (ts.length < n) return null;
  const A = Array.from({ length: n }, () => new Array<number>(n).fill(0));
  const b = new Array<number>(n).fill(0);
  const pw = new Array<number>(2 * n - 1).fill(1);
  for (let i = 0; i < ts.length; i++) {
    for (let k = 1; k < pw.length; k++) pw[k] = pw[k - 1] * ts[i];
    for (let a = 0; a < n; a++) {
      b[a] += pw[a] * ys[i];
      for (let c = 0; c < n; c++) A[a][c] += pw[a + c];
    }
  }
  return solve(A, b);
}

export const polyval = (c: number[], t: number) => c.reduceRight((s, v) => s * t + v, 0);
export const polyder = (c: number[], t: number) => c.slice(1).reduceRight((s, v, k) => s * t + v * (k + 1), 0);

export type Fit = { p: number[]; cost: number; cov: number[][] | null };

const sq = (r: number[]) => r.reduce((s, v) => s + v * v, 0);

function normales(res: (p: number[]) => number[], p: number[], r: number[], steps: number[]) {
  const n = p.length;
  const J = r.map(() => new Array<number>(n).fill(0));
  for (let j = 0; j < n; j++) {
    const q = p.slice();
    q[j] += steps[j];
    const r2 = res(q);
    for (let i = 0; i < r.length; i++) J[i][j] = (r2[i] - r[i]) / steps[j];
  }
  const A = Array.from({ length: n }, () => new Array<number>(n).fill(0));
  const g = new Array<number>(n).fill(0);
  for (let i = 0; i < r.length; i++) {
    const row = J[i];
    for (let a = 0; a < n; a++) {
      if (!row[a]) continue;
      g[a] += row[a] * r[i];
      for (let b = a; b < n; b++) A[a][b] += row[a] * row[b];
    }
  }
  for (let a = 0; a < n; a++) for (let b = 0; b < a; b++) A[a][b] = A[b][a];
  return { A, g };
}

// Levenberg-Marquardt on a vector of weighted residuals, numerical Jacobian. The covariance is scaled by the
// reduced chi-square, so it stays meaningful when the residual weights are only approximate.
export function lm(res: (p: number[]) => number[], p0: number[], steps: number[], iters = 40): Fit {
  let p = p0.slice();
  let r = res(p);
  let cost = sq(r);
  let lam = 1e-3;
  for (let it = 0; it < iters && Number.isFinite(cost); it++) {
    const { A, g } = normales(res, p, r, steps);
    let moved = false;
    while (lam < 1e12) {
      const B = A.map((row, a) => row.map((v, b) => (a === b ? v * (1 + lam) + 1e-12 : v)));
      const d = solve(
        B,
        g.map(v => -v)
      );
      if (d) {
        const q = p.map((v, k) => v + d[k]);
        const r2 = res(q);
        const c2 = sq(r2);
        if (c2 < cost) {
          moved = cost - c2 > 1e-10 * (1 + cost);
          p = q;
          r = r2;
          cost = c2;
          lam = Math.max(lam / 4, 1e-10);
          break;
        }
      }
      lam *= 5;
    }
    if (!moved) break;
  }
  const { A } = normales(res, p, r, steps);
  const s2 = cost / Math.max(1, r.length - p.length);
  const cov: number[][] = [];
  for (let j = 0; j < p.length; j++) {
    const e = new Array<number>(p.length).fill(0);
    e[j] = 1;
    const c = solve(A, e);
    if (!c) return { p, cost, cov: null };
    cov.push(c.map(v => v * s2));
  }
  return { p, cost, cov };
}
