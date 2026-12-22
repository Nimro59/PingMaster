import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { analyser, type Resultat } from '@/utils/traceur/analyse';
import { calibrer, duBout, type Cam, type Pt } from '@/utils/traceur/camera';
import { detecteur, planifier, type Cand, type Img } from '@/utils/traceur/detect';

export type Etape = 'choix' | 'calage' | 'analyse' | 'resultat';
export type Video = { url: string; w: number; h: number; duree: number; fpsFichier: number };

// Time of the file (s) ↔ real time of the action (s): a slow motion saved at normal speed keeps every frame
// taken, only its timestamps are stretched.
export type Base = { mt0: number; dt: number; fps: number };
export const tReel = (b: Base, ct: number) => (ct - b.mt0) / b.dt / b.fps;
export const tFichier = (b: Base, t: number) => b.mt0 + t * b.fps * b.dt;

export type Analyse = Resultat & { cam: Cam; base: Base; couv: number };

export const CADENCES = [30, 60, 120, 240, 480, 960];
const RATE_MIN = 1 / 16;

const proche = (v: number, l: number[]) => l.reduce((a, b) => (Math.abs(b - v) < Math.abs(a - v) ? b : a));
const mediane = (a: number[]) => [...a].sort((u, v) => u - v)[a.length >> 1];

// Frame interval of the file: the median of the one-frame gaps only. A frame skipped by the browser leaves a gap
// of two, and taking it would halve every speed.
function pas(mts: number[]) {
  const d = mts
    .slice(1)
    .map((m, k) => m - mts[k])
    .filter(x => x > 1e-5);
  if (!d.length) return 0;
  const lo = d.reduce((a, b) => Math.min(a, b));
  return mediane(d.filter(x => x < 1.5 * lo));
}

const bloque = (e: unknown) => e instanceof DOMException && e.name === 'NotAllowedError';
const BLOQUE = 'Le navigateur a bloqué la lecture de la vidéo (mode économie d’énergie ?). Désactive-le, puis réessaie.';

function attendre(v: HTMLVideoElement, ev: 'loadedmetadata' | 'seeked') {
  return new Promise<void>((ok, ko) => {
    const fin = () => {
      v.removeEventListener(ev, bon);
      v.removeEventListener('error', mal);
    };
    const bon = () => {
      fin();
      ok();
    };
    const mal = () => {
      fin();
      ko(new Error('lecture'));
    };
    v.addEventListener(ev, bon);
    v.addEventListener('error', mal);
  });
}

export async function aller(v: HTMLVideoElement, t: number) {
  if (Math.abs(v.currentTime - t) < 1e-4 && v.readyState >= 2) return;
  const p = attendre(v, 'seeked');
  v.currentTime = t;
  await p;
}

// Plays the file and hands over each frame shown, with its timestamp (requestVideoFrameCallback). Slowed enough,
// no frame is skipped; the callback stops the reading by returning false.
function lire(v: HTMLVideoElement, rate: number, onFrame: (mt: number) => boolean | void) {
  return new Promise<void>((ok, ko) => {
    let fini = false;
    const end = () => {
      if (fini) return;
      fini = true;
      v.pause();
      v.removeEventListener('ended', end);
      ok();
    };
    const cb = (_: number, m: VideoFrameCallbackMetadata) => {
      if (fini) return;
      if (onFrame(m.mediaTime) === false) return end();
      v.requestVideoFrameCallback(cb);
    };
    v.addEventListener('ended', end);
    v.playbackRate = rate;
    v.requestVideoFrameCallback(cb);
    v.play().catch(e => {
      fini = true;
      ko(e);
    });
  });
}

export function useTraceur() {
  const vid = useRef<HTMLVideoElement | null>(null);
  const vif = useRef<Cand[] | null>(null);
  const stop = useRef(false);
  const [etape, setEtape] = useState<Etape>('choix');
  const [video, setVideo] = useState<Video | null>(null);
  const [fps, setFps] = useState(240);
  const [coins, setCoins] = useState<Pt[]>([]);
  const [filet, setFilet] = useState<Pt | null>(null);
  const [prog, setProg] = useState(0);
  const [res, setRes] = useState<Analyse | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [isLoad, setLoad] = useState(false);

  const isBout = useMemo(() => !!video && duBout(coins, filet, video.w, video.h), [video, coins, filet]);
  const cam = useMemo(
    () => (video && !isBout ? calibrer(coins, filet, video.w, video.h) : null),
    [video, coins, filet, isBout]
  );

  useEffect(() => () => {
    if (video) URL.revokeObjectURL(video.url);
  }, [video]);

  const charger = useCallback(async (f: File) => {
    const v = vid.current;
    if (!v) return;
    setErr(null);
    setRes(null);
    setCoins([]);
    setFilet(null);
    setLoad(true);
    const url = URL.createObjectURL(f);
    try {
      if (!('requestVideoFrameCallback' in v)) throw new Error('ancien');
      const p = attendre(v, 'loadedmetadata');
      v.src = url;
      await p;
      await aller(v, 0);
      const mesurer = async (rate: number, n: number) => {
        const mts: number[] = [];
        await lire(v, rate, mt => {
          mts.push(mt);
          return mts.length < n;
        });
        return pas(mts);
      };
      // A file of many frames per second is measured again, slowly enough for the browser to show every frame.
      let d = await mesurer(0.25, 8);
      if (d && d < 1 / 50) d = (await mesurer(Math.max(RATE_MIN, 8 * d), 12)) || d;
      const fpsF = d ? 1 / d : 30;
      await aller(v, Math.min(0.5, v.duration / 3));
      setVideo({ url, w: v.videoWidth, h: v.videoHeight, duree: v.duration, fpsFichier: fpsF });
      setFps(fpsF >= 90 ? proche(fpsF, [120, 240, 480, 960]) : proche(fpsF, [30, 60]));
      setEtape('calage');
    } catch (e) {
      URL.revokeObjectURL(url);
      v.removeAttribute('src');
      setErr(
        e instanceof Error && e.message === 'ancien'
          ? 'Navigateur trop ancien pour l’analyse : utilise Chrome, Safari (iOS 15.4 ou plus) ou Firefox à jour.'
          : bloque(e)
            ? BLOQUE
            : 'Cette vidéo ne peut pas être lue par ce navigateur. Essaie une vidéo filmée en MP4 ou MOV.'
      );
    } finally {
      setLoad(false);
    }
  }, []);

  const lancer = useCallback(async () => {
    const v = vid.current;
    if (!v || !video || !cam) return;
    const plan = planifier(cam, fps);
    const det = detecteur(plan);
    const cv = document.createElement('canvas');
    cv.width = plan.pw;
    cv.height = plan.ph;
    const ctx = cv.getContext('2d', { willReadFrequently: true });
    if (!ctx) return setErr('Ce navigateur ne permet pas de lire les images de la vidéo.');
    stop.current = false;
    setErr(null);
    setProg(0);
    setEtape('analyse');
    const imgs: Img[] = [];
    const mts: number[] = [];
    let ref = 1 / video.fpsFichier;
    const rate0 = Math.max(RATE_MIN, Math.min(1, 30 / video.fpsFichier));
    let rate = rate0;
    let sauts = 0;
    let calme = 0;
    let veille: WakeLockSentinel | null = null;
    try {
      veille = (await navigator.wakeLock?.request('screen')) ?? null;
    } catch {
      veille = null;
    }
    try {
      await aller(v, 0);
      let last = -1;
      await lire(v, rate, mt => {
        if (stop.current) return false;
        if (mt <= last) return;
        const d = last >= 0 ? mt - last : 0;
        if (d > 0.4 * ref && d < ref) ref = d;
        // Frames skipped by the browser: slower when skips repeat, faster again after a calm stretch.
        // A lone skip (start of playback, garbage collection) costs one position and changes nothing.
        if (d > 1.6 * ref) {
          calme = 0;
          if (++sauts >= 2) {
            sauts = 0;
            rate = Math.max(RATE_MIN, rate * 0.8);
            v.playbackRate = rate;
          }
        } else if (++calme >= 90) {
          calme = 0;
          sauts = 0;
          if (rate < rate0) {
            rate = Math.min(rate0, rate * 1.1);
            v.playbackRate = rate;
          }
        }
        last = mt;
        ctx.drawImage(v, plan.x, plan.y, plan.w, plan.h, 0, 0, plan.pw, plan.ph);
        const r = det(ctx.getImageData(0, 0, plan.pw, plan.ph).data, mts.length);
        mts.push(mt);
        if (r) {
          imgs.push(r);
          vif.current = r.cands;
        }
        if (mts.length % 8 === 0) setProg(Math.min(1, mt / video.duree));
      });
    } catch (e) {
      setErr(bloque(e) ? BLOQUE : 'La lecture de la vidéo s’est arrêtée. Garde l’écran allumé pendant l’analyse, puis réessaie.');
      setEtape('calage');
      return;
    } finally {
      vif.current = null;
      veille?.release().catch(() => undefined);
    }
    if (stop.current || mts.length < 10) {
      setEtape('calage');
      return;
    }
    const dt = pas(mts) || ref;
    for (const im of imgs) im.i = Math.round((mts[im.i] - mts[0]) / dt);
    const base = { mt0: mts[0], dt, fps };
    const couv = Math.min(1, mts.length / ((mts[mts.length - 1] - mts[0]) / dt + 1));
    setRes({ ...analyser(imgs, cam, fps), cam, base, couv });
    setEtape('resultat');
    await aller(v, mts[0]);
  }, [video, cam, fps]);

  const annuler = useCallback(() => {
    stop.current = true;
  }, []);

  const recommencer = useCallback(() => {
    const v = vid.current;
    v?.pause();
    v?.removeAttribute('src');
    v?.load();
    setVideo(null);
    setRes(null);
    setCoins([]);
    setFilet(null);
    setErr(null);
    setEtape('choix');
  }, []);

  return {
    vid,
    vif,
    etape,
    setEtape,
    video,
    fps,
    setFps,
    coins,
    setCoins,
    filet,
    setFilet,
    isBout,
    cam,
    prog,
    res,
    err,
    isLoad,
    charger,
    lancer,
    annuler,
    recommencer,
  };
}
