import { useState } from 'react';
import { StyleSheet, Text, View, type GestureResponderEvent } from 'react-native';
import Svg, { Circle, Line, Path, Text as SvgText } from 'react-native-svg';
import { C, gs, sp, tone, txt } from '@/constants/theme';
import { progTone } from '@/hooks/useStats';
import type { PhasePoints } from '@/types';
import { deltaLabel, phaseNom, ptsLabel, saisonLabel } from '@/utils/fmt';

const H = 160;
const M = { t: 24, r: 12, b: 24, l: 40 };
const STEPS = [50, 100, 200, 500, 1000];

const at = (p: PhasePoints) => 2 * p.saison + p.numero;

// A season without a licence breaks the line instead of being drawn through.
const runs = (data: PhasePoints[]) =>
  data.reduce<PhasePoints[][]>((acc, p) => {
    const last = acc[acc.length - 1];
    if (last && at(p) - at(last[last.length - 1]) === 1) last.push(p);
    else acc.push([p]);
    return acc;
  }, []);

export const recordOf = (data: PhasePoints[]) =>
  data.reduce<PhasePoints | null>((a, b) => (a && a.points > b.points ? a : b), null);

// Official points of every phase of a career. A touch picks a phase; the latest one shows by default.
export function PtsLine({ data }: { data: PhasePoints[] }) {
  const [w, setW] = useState(0);
  const [sel, setSel] = useState<number | null>(null);
  const record = recordOf(data);
  if (!record) return null;

  const last = data.length - 1;
  const i = Math.min(sel ?? last, last);
  const cur = data[i];
  const lo = Math.min(...data.map(d => d.points));
  const step = STEPS.find(x => (record.points - lo) / x <= 3) ?? 1000;
  const y0 = Math.floor(lo / step) * step;
  const y1 = Math.max(Math.ceil(record.points / step) * step, y0 + step);
  const t0 = at(data[0]);
  const span = Math.max(1, at(data[last]) - t0);

  const X = (p: PhasePoints) => M.l + ((at(p) - t0) / span) * (w - M.l - M.r);
  const Y = (v: number) => M.t + (1 - (v - y0) / (y1 - y0)) * (H - M.t - M.b);
  const base = Y(y0);
  const ticks = Array.from({ length: Math.round((y1 - y0) / step) + 1 }, (_, k) => y0 + k * step);
  const line = (r: PhasePoints[]) => r.map((p, k) => `${k ? 'L' : 'M'}${X(p).toFixed(1)} ${Y(p.points).toFixed(1)}`).join(' ');

  const pick = (e: GestureResponderEvent) => {
    const x = e.nativeEvent.locationX;
    const gap = (p: PhasePoints) => Math.abs(X(p) - x);
    setSel(data.reduce((best, p, k) => (gap(p) < gap(data[best]) ? k : best), 0));
  };

  const rx = X(record);
  const anchor = rx < M.l + 40 ? 'start' : rx > w - 50 ? 'end' : 'middle';

  return (
    <View
      style={s.wrap}
      accessible
      accessibilityLabel={`Points officiels depuis ${saisonLabel(data[0].saison)} : record ${ptsLabel(record.points)} en ${phaseNom(record)}, ${ptsLabel(data[last].points)} aujourd’hui`}
    >
      <View style={[gs.row, s.head]}>
        <Text style={[txt.h2, txt.num]}>{ptsLabel(cur.points, true)}</Text>
        <Text style={[txt.sub, txt.num, gs.fill]}>{phaseNom(cur)}</Text>
        {cur.delta != null && <Text style={[txt.body, txt.num, { color: tone[progTone(cur.delta)].fg }]}>{deltaLabel(cur.delta)}</Text>}
      </View>
      <View style={s.plot} onLayout={e => setW(Math.round(e.nativeEvent.layout.width))}>
        {w > 0 && (
          <Svg width={w} height={H}>
            {ticks.map(v => (
              <Line key={v} x1={M.l} x2={w - M.r} y1={Y(v)} y2={Y(v)} stroke={C.border} strokeWidth={1} />
            ))}
            {ticks.map(v => (
              <SvgText key={`t${v}`} x={M.l - 8} y={Y(v) + 4} fontSize={11} fill={C.textMuted} textAnchor="end">
                {v}
              </SvgText>
            ))}
            {runs(data).map(r =>
              r.length > 1 ? (
                <Path
                  key={at(r[0])}
                  d={`${line(r)} L${X(r[r.length - 1]).toFixed(1)} ${base} L${X(r[0]).toFixed(1)} ${base} Z`}
                  fill={C.primary}
                  fillOpacity={0.1}
                />
              ) : (
                <Circle key={at(r[0])} cx={X(r[0])} cy={Y(r[0].points)} r={2} fill={C.primary} />
              ),
            )}
            {runs(data).map(r => (
              <Path
                key={`l${at(r[0])}`}
                d={line(r)}
                fill="none"
                stroke={C.primary}
                strokeWidth={2}
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            ))}
            {sel != null && <Line x1={X(cur)} x2={X(cur)} y1={M.t} y2={base} stroke={C.textMuted} strokeWidth={1} />}
            <Circle cx={rx} cy={Y(record.points)} r={3} fill={C.primary} />
            <SvgText x={rx} y={Y(record.points) - 10} fontSize={11} fontWeight="700" fill={C.textSub} textAnchor={anchor}>
              {`Record ${ptsLabel(record.points)}`}
            </SvgText>
            <Circle cx={X(cur)} cy={Y(cur.points)} r={5} fill={C.primary} stroke={C.bgCard} strokeWidth={2} />
            <SvgText x={M.l} y={H - 6} fontSize={11} fill={C.textMuted} textAnchor="start">
              {saisonLabel(data[0].saison)}
            </SvgText>
            <SvgText x={w - M.r} y={H - 6} fontSize={11} fill={C.textMuted} textAnchor="end">
              {saisonLabel(data[last].saison)}
            </SvgText>
          </Svg>
        )}
        <View
          style={StyleSheet.absoluteFill}
          onStartShouldSetResponder={() => true}
          onResponderGrant={pick}
          onResponderMove={pick}
        />
      </View>
    </View>
  );
}

const s = StyleSheet.create({
  wrap: { gap: sp.sm },
  head: { gap: sp.sm },
  plot: { height: H },
});
