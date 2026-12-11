import { C } from '@/constants/theme';
import type { Analyse } from '@/hooks/useTraceur';
import type { V3 } from '@/utils/traceur/algebre';
import { COINS, FILET, proj, TABLE, type Cam, type Pt } from '@/utils/traceur/camera';
import type { Cand } from '@/utils/traceur/detect';

// Canvas drawings over the video. Points are in video pixels; s turns them into screen pixels.
type Ctx = CanvasRenderingContext2D;
const { L, W } = TABLE;

function trait(ctx: Ctx, cam: Cam, s: number, a: V3, b: V3) {
  const p = proj(cam, a);
  const q = proj(cam, b);
  if (!p || !q) return;
  ctx.beginPath();
  ctx.moveTo(p.x * s, p.y * s);
  ctx.lineTo(q.x * s, q.y * s);
  ctx.stroke();
}

export function dessinerTable(ctx: Ctx, cam: Cam, s: number) {
  ctx.lineWidth = 1.5;
  ctx.strokeStyle = C.primary;
  for (let k = 0; k < 4; k++) trait(ctx, cam, s, COINS[k], COINS[(k + 1) % 4]);
  ctx.setLineDash([6, 5]);
  trait(ctx, cam, s, [0, W / 2, 0], [L, W / 2, 0]);
  ctx.setLineDash([]);
  ctx.strokeStyle = C.accent;
  ctx.lineWidth = 2;
  trait(ctx, cam, s, FILET[0], FILET[1]);
  trait(ctx, cam, s, [L / 2, FILET[0][1], 0], FILET[0]);
  trait(ctx, cam, s, [L / 2, FILET[1][1], 0], FILET[1]);
}

export function dessinerPoints(ctx: Ctx, coins: Pt[], filet: Pt | null, s: number) {
  ctx.lineWidth = 2;
  for (const p of coins) {
    ctx.beginPath();
    ctx.arc(p.x * s, p.y * s, 8, 0, 2 * Math.PI);
    ctx.fillStyle = C.overlay;
    ctx.fill();
    ctx.strokeStyle = C.white;
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(p.x * s, p.y * s, 2.5, 0, 2 * Math.PI);
    ctx.fillStyle = C.primary;
    ctx.fill();
  }
  if (filet) {
    const x = filet.x * s;
    const y = filet.y * s;
    ctx.beginPath();
    ctx.moveTo(x, y - 9);
    ctx.lineTo(x + 9, y);
    ctx.lineTo(x, y + 9);
    ctx.lineTo(x - 9, y);
    ctx.closePath();
    ctx.fillStyle = C.overlay;
    ctx.fill();
    ctx.strokeStyle = C.accent;
    ctx.stroke();
  }
}

// Magnifier above the finger while a point is moved: the finger hides the corner it is placing.
export function dessinerLoupe(ctx: Ctx, el: HTMLVideoElement, p: Pt, s: number) {
  const R = 48;
  const z = 3;
  const cx = p.x * s;
  const cy = Math.max(R + 6, p.y * s - 86);
  const src = R / (z * s);
  ctx.save();
  ctx.beginPath();
  ctx.arc(cx, cy, R, 0, 2 * Math.PI);
  ctx.clip();
  ctx.drawImage(el, p.x - src, p.y - src, 2 * src, 2 * src, cx - R, cy - R, 2 * R, 2 * R);
  ctx.restore();
  ctx.lineWidth = 2;
  ctx.strokeStyle = C.white;
  ctx.beginPath();
  ctx.arc(cx, cy, R, 0, 2 * Math.PI);
  ctx.stroke();
  ctx.strokeStyle = C.primary;
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(cx - 10, cy);
  ctx.lineTo(cx + 10, cy);
  ctx.moveTo(cx, cy - 10);
  ctx.lineTo(cx, cy + 10);
  ctx.stroke();
}

export function dessinerVif(ctx: Ctx, cands: Cand[] | null, s: number) {
  if (!cands) return;
  cands.slice(0, 3).forEach((c, k) => {
    ctx.globalAlpha = k ? 0.35 : 0.9;
    ctx.strokeStyle = C.live;
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.arc(c.x * s, c.y * s, 10, 0, 2 * Math.PI);
    ctx.stroke();
  });
  ctx.globalAlpha = 1;
}

function pastille(ctx: Ctx, x0: number, y0: number, txt: string, larg: number) {
  ctx.font = '700 13px system-ui, sans-serif';
  const w = ctx.measureText(txt).width + 14;
  const x = Math.max(4, Math.min(x0, larg - w - 4));
  const y = Math.max(15, y0);
  ctx.fillStyle = C.overlay;
  ctx.beginPath();
  if (ctx.roundRect) ctx.roundRect(x, y - 11, w, 22, 11);
  else ctx.rect(x, y - 11, w, 22);
  ctx.fill();
  ctx.fillStyle = C.textMain;
  ctx.textBaseline = 'middle';
  ctx.fillText(txt, x + 7, y);
}

const TRAINE = 0.3;
const MARQUE = 0.8;

// Replay at real time t: the trail of the ball, the fitted path of the current flight, the bounces of the last
// moment on the table, and the speed of the stroke next to the ball.
export function dessinerRejeu(ctx: Ctx, a: Analyse, t: number, s: number) {
  const { cam, obs, vols, coups } = a;
  let lo = 0;
  let hi = obs.length;
  while (lo < hi) {
    const m = (lo + hi) >> 1;
    if (obs[m].t < t - TRAINE) lo = m + 1;
    else hi = m;
  }
  for (let k = lo; k < obs.length && obs[k].t <= t; k++) {
    const age = (t - obs[k].t) / TRAINE;
    ctx.globalAlpha = 0.85 * (1 - age);
    ctx.fillStyle = C.live;
    ctx.beginPath();
    ctx.arc(obs[k].x * s, obs[k].y * s, 1.5 + 2.5 * (1 - age), 0, 2 * Math.PI);
    ctx.fill();
  }
  ctx.globalAlpha = 1;

  for (const v of vols) {
    if (!v.rebond || t < v.t1 || t - v.t1 > MARQUE) continue;
    const age = (t - v.t1) / MARQUE;
    ctx.globalAlpha = 1 - age;
    ctx.strokeStyle = C.live;
    ctx.lineWidth = 2;
    ctx.beginPath();
    for (let k = 0; k <= 16; k++) {
      const r = 0.05 + 0.08 * age;
      const p = proj(cam, [v.rebond.x + r * Math.cos((k * Math.PI) / 8), v.rebond.y + r * Math.sin((k * Math.PI) / 8), 0]);
      if (!p) continue;
      if (k) ctx.lineTo(p.x * s, p.y * s);
      else ctx.moveTo(p.x * s, p.y * s);
    }
    ctx.stroke();
  }
  ctx.globalAlpha = 1;

  const k = vols.findIndex(v => t >= v.t0 && t <= v.t1 + 0.03);
  if (k < 0) return;
  const v = vols[k];
  ctx.strokeStyle = C.accent;
  ctx.lineWidth = 3;
  ctx.lineCap = 'round';
  ctx.shadowColor = C.accent;
  ctx.shadowBlur = 8;
  ctx.beginPath();
  let bout: Pt | null = null;
  for (const c of v.courbe) {
    if (c.t > t) break;
    const p = proj(cam, c.p);
    if (!p) continue;
    if (bout) ctx.lineTo(p.x * s, p.y * s);
    else ctx.moveTo(p.x * s, p.y * s);
    bout = p;
  }
  ctx.stroke();
  ctx.shadowBlur = 0;
  const coup = coups.find(c => c.vols.includes(k));
  if (bout && coup?.vitesse) pastille(ctx, bout.x * s + 12, bout.y * s - 16, `${Math.round(coup.vitesse)} km/h`, cam.w * s);
}
