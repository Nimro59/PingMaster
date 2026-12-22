import { useState } from 'react';
import { StyleSheet, Text, View, type LayoutChangeEvent } from 'react-native';
import Svg, { Circle, G, Line, Polyline, Rect, Text as SvgText } from 'react-native-svg';
import { Dot } from '@/components/ui/Badge';
import { C, font, gs, sp, txt } from '@/constants/theme';
import type { Analyse } from '@/hooks/useTraceur';
import { TABLE, type Pt } from '@/utils/traceur/camera';
import type { Cote } from '@/utils/traceur/echanges';

const { L, W } = TABLE;
export const COUL = { g: C.accent, d: C.live } as const;

function useLarg() {
  const [w, setW] = useState(0);
  return [w, (e: LayoutChangeEvent) => setW(Math.round(e.nativeEvent.layout.width))] as const;
}

export const COTES = {
  cote: { g: 'depuis la gauche', d: 'depuis la droite' },
  bout: { g: 'côté caméra', d: 'côté opposé' },
} as const;
export const CAMPS = {
  cote: { g: 'à gauche', d: 'à droite' },
  bout: COTES.bout,
} as const;

export type Marque = Pt & { key: number; de: Cote; label?: string; isOn?: boolean };

function Legende({ a }: { a: Analyse }) {
  return (
    <View style={[gs.row, s.leg]}>
      {(['g', 'd'] as const).map(k => (
        <View key={k} style={[gs.row, s.legItem]}>
          <Dot color={COUL[k]} />
          <Text style={txt.sub}>Coups {COTES[a.cam.vue][k]}</Text>
        </View>
      ))}
    </View>
  );
}

// Seen from above, the camera side at the bottom: where the balls land.
export function VueDessus({ a, marques }: { a: Analyse; marques: Marque[] }) {
  const [w, onLayout] = useLarg();
  const m = 12;
  const k = (w - 2 * m) / L;
  const X = (x: number) => m + x * k;
  const Y = (y: number) => m + (W - y) * k;
  const isPick = marques.some(q => q.isOn);
  return (
    <View style={s.box} onLayout={onLayout}>
      {w > 0 && (
        <Svg width={w} height={W * k + 2 * m}>
          <Rect x={X(0)} y={Y(W)} width={L * k} height={W * k} fill={C.table} stroke={C.white} strokeWidth={2.5} />
          <Line x1={X(0)} y1={Y(W / 2)} x2={X(L)} y2={Y(W / 2)} stroke={C.tableSub} strokeWidth={1} opacity={0.7} />
          <Line x1={X(L / 2)} y1={2} x2={X(L / 2)} y2={W * k + 2 * m - 2} stroke={C.white} strokeWidth={3} />
          {marques.map(q => (
            <G key={q.key} opacity={isPick && !q.isOn ? 0.45 : 1}>
              <Circle
                cx={X(q.x)}
                cy={Y(q.y)}
                r={q.label ? 10 : q.isOn ? 8 : 6}
                fill={COUL[q.de]}
                stroke={q.isOn ? C.white : C.bgMain}
                strokeWidth={q.isOn ? 2 : 1}
              />
              {!!q.label && (
                <SvgText x={X(q.x)} y={Y(q.y) + 5} fill={C.bgMain} fontSize={15} fontFamily={font.bold} textAnchor="middle">
                  {q.label}
                </SvgText>
              )}
            </G>
          ))}
        </Svg>
      )}
      <Legende a={a} />
    </View>
  );
}

// Seen from the side, heights doubled so the arcs read: the selected stroke over the others.
export function VueCote({ a, sel }: { a: Analyse; sel: number | null }) {
  const [w, onLayout] = useLarg();
  const x0 = -0.8;
  const k = w / (L + 1.6);
  const zMax = Math.min(1.2, Math.max(0.5, ...a.vols.flatMap(v => v.courbe.map(c => c.p[2]))));
  const h = 2 * zMax * k + 16;
  const X = (x: number) => (x - x0) * k;
  const Z = (z: number) => h - 8 - 2 * z * k;
  const ligne = (n: number) =>
    a.coups
      .find(c => c.n === n)
      ?.vols.map(i =>
        a.vols[i].courbe
          .filter(c => c.p[0] > x0 && c.p[0] < L - x0 && c.p[2] < zMax)
          .map(c => `${X(c.p[0]).toFixed(1)},${Z(c.p[2]).toFixed(1)}`)
          .join(' ')
      ) ?? [];
  return (
    <View style={s.box} onLayout={onLayout}>
      {w > 0 && (
        <Svg width={w} height={h}>
          {a.coups
            .filter(c => c.n !== sel)
            .flatMap(c => ligne(c.n).map((p, i) => <Polyline key={`${c.n}-${i}`} points={p} fill="none" stroke={C.border} strokeWidth={1.2} />))}
          <Line x1={X(0)} y1={Z(0)} x2={X(L)} y2={Z(0)} stroke={C.textSub} strokeWidth={3} />
          <Line x1={X(L / 2)} y1={Z(0)} x2={X(L / 2)} y2={Z(TABLE.filet)} stroke={C.textMain} strokeWidth={2} />
          {sel !== null &&
            ligne(sel).map((p, i) => (
              <Polyline key={i} points={p} fill="none" stroke={COUL[a.coups.find(c => c.n === sel)?.cote ?? 'g']} strokeWidth={2.5} />
            ))}
        </Svg>
      )}
      <Text style={[txt.sub, s.note]}>Vue de côté, hauteurs doublées pour la lisibilité. Touche un coup dans la liste pour le voir.</Text>
    </View>
  );
}

const s = StyleSheet.create({
  box: { gap: sp.sm },
  leg: { gap: sp.lg, flexWrap: 'wrap' },
  legItem: { gap: sp.sm },
  note: { textAlign: 'center' },
});
