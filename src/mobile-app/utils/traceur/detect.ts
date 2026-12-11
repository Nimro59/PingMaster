import { pxParM, TABLE, zone, type Cam } from './camera';

export type Cand = { x: number; y: number; s: number };
export type Img = { i: number; cands: Cand[] };
export type Obs = { t: number; x: number; y: number };

// Crop of the video that is analysed (video px) and its working size: about 0.5 Mpx is enough for a ball of
// 8 to 12 px and keeps each frame under a few milliseconds on a phone.
export type Plan = { x: number; y: number; w: number; h: number; pw: number; ph: number; boule: number; k: number };

const MAX_PX = 480_000;
const SEUIL = 14;
const LUM_MIN = 60;
const MAX_CANDS = 8;

export function planifier(c: Cam, fps: number): Plan {
  const z = zone(c);
  const sc = Math.min(1, Math.sqrt(MAX_PX / (z.w * z.h)));
  const pw = Math.max(16, Math.round(z.w * sc));
  const ph = Math.max(16, Math.round(z.h * sc));
  return { ...z, pw, ph, boule: 2 * TABLE.r * pxParM(c) * (pw / z.w), k: Math.max(1, Math.round(fps / 100)) };
}

// The ball is a small blob brighter than what it hides, both k frames before and k frames after: the smaller of
// the two differences keeps it where it is now, without the ghost of where it was. Frames arrive in order; each
// call returns the candidates of the frame k steps back.
export function detecteur(plan: Plan) {
  const { pw: w, ph: h, k } = plan;
  const n = w * h;
  const taille = 2 * k + 1;
  const sx = plan.w / w;
  const sy = plan.h / h;
  const aBoule = Math.PI * (plan.boule / 2) ** 2;
  const aMin = Math.max(3, 0.12 * aBoule);
  const aMax = Math.max(16, 10 * aBoule);
  const ring: { i: number; y: Uint8Array; m: number }[] = [];
  const pool: Uint8Array[] = [];
  const D = new Uint8Array(n);
  const vu = new Uint8Array(n);
  const pile = new Int32Array(n);

  return (rgba: Uint8ClampedArray, i: number): Img | null => {
    const y = pool.pop() ?? new Uint8Array(n);
    let m = 0;
    for (let p = 0, q = 0; p < n; p++, q += 4) {
      const l = (77 * rgba[q] + 150 * rgba[q + 1] + 29 * rgba[q + 2]) >> 8;
      y[p] = l;
      m += l;
    }
    ring.push({ i, y, m: m / n || 1 });
    if (ring.length < taille) return null;
    const a = ring[0].y;
    const c = ring[k].y;
    const b = ring[taille - 1].y;
    // Lights on mains power flicker at 100 Hz: in slow motion each frame is a little brighter or darker than the
    // next. The neighbours are brought to the mean brightness of the current frame first (gains in 1/256).
    const ga = Math.round((256 * ring[k].m) / ring[0].m);
    const gb = Math.round((256 * ring[k].m) / ring[taille - 1].m);
    for (let p = 0; p < n; p++) {
      const v = c[p];
      if (v < LUM_MIN) {
        D[p] = 0;
        continue;
      }
      const d1 = v - ((a[p] * ga) >> 8);
      const d2 = v - ((b[p] * gb) >> 8);
      const d = d1 < d2 ? d1 : d2;
      D[p] = d > SEUIL ? d : 0;
    }
    vu.fill(0);
    const cands: Cand[] = [];
    for (let p0 = 0; p0 < n; p0++) {
      if (!D[p0] || vu[p0]) continue;
      let top = 0;
      pile[top++] = p0;
      vu[p0] = 1;
      let cnt = 0;
      let sw = 0;
      let mx = 0;
      let my = 0;
      let mxx = 0;
      let myy = 0;
      let mxy = 0;
      while (top) {
        const p = pile[--top];
        const px = p % w;
        const py = (p - px) / w;
        const d = D[p];
        cnt++;
        sw += d;
        mx += d * px;
        my += d * py;
        mxx += d * px * px;
        myy += d * py * py;
        mxy += d * px * py;
        for (let dy = -1; dy <= 1; dy++) {
          const qy = py + dy;
          if (qy < 0 || qy >= h) continue;
          for (let dx = -1; dx <= 1; dx++) {
            const qx = px + dx;
            if (qx < 0 || qx >= w) continue;
            const q = qy * w + qx;
            if (D[q] && !vu[q]) {
              vu[q] = 1;
              pile[top++] = q;
            }
          }
        }
      }
      if (cnt < aMin || cnt > aMax) continue;
      const cx = mx / sw;
      const cy = my / sw;
      const vxx = mxx / sw - cx * cx;
      const vyy = myy / sw - cy * cy;
      const vxy = mxy / sw - cx * cy;
      const tr = vxx + vyy;
      const disc = Math.sqrt(Math.max(0, (tr * tr) / 4 - (vxx * vyy - vxy * vxy)));
      // Motion blur stretches the ball; longer than 6:1 it is an edge (arm, shirt), not a ball.
      if (tr / 2 + disc > 36 * Math.max(tr / 2 - disc, 0.08)) continue;
      cands.push({
        x: plan.x + (cx + 0.5) * sx,
        y: plan.y + (cy + 0.5) * sy,
        s: (sw / cnt) * Math.min(1, Math.sqrt(cnt / aBoule)),
      });
    }
    cands.sort((u, v) => v.s - u.s);
    const out = { i: ring[k].i, cands: cands.slice(0, MAX_CANDS) };
    const old = ring.shift();
    if (old) pool.push(old.y);
    return out;
  };
}
