import { useEffect, useRef, useState, type PointerEvent, type RefObject } from 'react';
import { C, rad } from '@/constants/theme';
import type { Video } from '@/hooks/useTraceur';
import type { Pt } from '@/utils/traceur/camera';

// Web only: the video and a canvas over it, redrawn at every screen frame. Points are given in video pixels.
type Props = {
  vid: RefObject<HTMLVideoElement | null>;
  video: Video | null;
  dessiner?: (ctx: CanvasRenderingContext2D, s: number, el: HTMLVideoElement) => void;
  onDown?: (p: Pt, s: number) => void;
  onMove?: (p: Pt) => void;
  onUp?: () => void;
};

export function Scene({ vid, video, dessiner, onDown, onMove, onUp }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const cv = useRef<HTMLCanvasElement>(null);
  const draw = useRef(dessiner);
  const [larg, setLarg] = useState(0);

  useEffect(() => {
    draw.current = dessiner;
  }, [dessiner]);

  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const ro = new ResizeObserver(e => setLarg(e[0].contentRect.width));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const s = video && larg ? Math.min(larg / video.w, (window.innerHeight * 0.6) / video.h) : 0;
  const w = video ? Math.round(video.w * s) : 0;
  const h = video ? Math.round(video.h * s) : 0;

  useEffect(() => {
    if (!w) return;
    let id = 0;
    const tick = () => {
      const c = cv.current;
      const el = vid.current;
      const ctx = c?.getContext('2d');
      if (c && el && ctx) {
        const dpr = window.devicePixelRatio || 1;
        if (c.width !== Math.round(w * dpr)) {
          c.width = Math.round(w * dpr);
          c.height = Math.round(h * dpr);
        }
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        ctx.clearRect(0, 0, w, h);
        draw.current?.(ctx, s, el);
      }
      id = requestAnimationFrame(tick);
    };
    id = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(id);
  }, [w, h, s, vid]);

  const pos = (e: PointerEvent<HTMLCanvasElement>): Pt => {
    const r = e.currentTarget.getBoundingClientRect();
    return { x: (e.clientX - r.left) / s, y: (e.clientY - r.top) / s };
  };

  return (
    <div ref={box} style={{ width: '100%', display: video ? 'flex' : 'none', justifyContent: 'center' }}>
      <div
        style={{
          position: 'relative',
          width: w,
          height: h,
          borderRadius: rad.md,
          overflow: 'hidden',
          backgroundColor: C.bgCard,
          border: `1px solid ${C.border}`,
        }}
      >
        <video ref={vid} muted playsInline preload="auto" style={{ width: '100%', height: '100%', display: 'block' }} />
        <canvas
          ref={cv}
          style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', touchAction: onDown ? 'none' : 'auto' }}
          onPointerDown={e => {
            if (!onDown) return;
            e.currentTarget.setPointerCapture(e.pointerId);
            onDown(pos(e), s);
          }}
          onPointerMove={e => onMove?.(pos(e))}
          onPointerUp={() => onUp?.()}
          onPointerCancel={() => onUp?.()}
        />
      </div>
    </div>
  );
}
