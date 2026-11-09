import { StyleSheet, Text, View } from 'react-native';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import type { PhasePoints } from '@/types';
import { ptsLabel } from '@/utils/fmt';

const BAR_H = 120;
const FLOOR = 0.15;

const labelOf = (p: PhasePoints) => `${String(p.saison).slice(2)}-${p.numero}`;
const seasonOf = (p: PhasePoints) => `${p.saison}/${String(p.saison + 1).slice(2)}`;

export function PtsBars({ data }: { data: PhasePoints[] }) {
  if (!data.length) return null;
  const v = data.map(d => d.points);
  const lo = Math.min(...v);
  const span = Math.max(...v) - lo;
  const last = data[data.length - 1];
  const a11y = data.map(d => `${labelOf(d)} : ${ptsLabel(d.points, true)}`).join(', ');

  return (
    <View style={s.wrap}>
      <View style={[gs.row, s.row]} accessible accessibilityLabel={`Points par phase. ${a11y}`}>
        {data.map(d => {
          const isLast = d === last;
          // Points never start at 0: bars scale from the lowest phase, with a floor so it stays visible.
          const k = span ? FLOOR + ((1 - FLOOR) * (d.points - lo)) / span : 1;
          return (
            <View key={`${d.saison}-${d.numero}`} style={[gs.fill, s.col]}>
              <Text
                style={[txt.sub, s.val, txt.num, isLast && s.on]}
                numberOfLines={1}
                adjustsFontSizeToFit
              >
                {ptsLabel(d.points)}
              </Text>
              <View style={[s.bar, { height: k * BAR_H, backgroundColor: isLast ? C.primary : C.primaryMuted }]} />
              <Text style={[txt.sub, s.lab, txt.num, isLast && s.on]} numberOfLines={1}>
                {labelOf(d)}
              </Text>
            </View>
          );
        })}
      </View>
      <Text style={[txt.sub, s.note, txt.num]}>
        Dernière valeur connue de chaque phase · {labelOf(last)} = phase {last.numero} de la saison {seasonOf(last)}
      </Text>
    </View>
  );
}

const s = StyleSheet.create({
  wrap: { gap: sp.md },
  row: { alignItems: 'flex-end', gap: sp.sm },
  col: { alignItems: 'center', gap: sp.xs },
  val: { fontSize: 11, fontWeight: '700' },
  lab: { fontSize: 11 },
  on: { color: C.textMain },
  bar: { alignSelf: 'stretch', borderTopLeftRadius: rad.sm, borderTopRightRadius: rad.sm },
  note: { fontSize: 12, color: C.textMuted },
});
