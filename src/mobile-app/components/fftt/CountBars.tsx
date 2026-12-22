import { StyleSheet, Text, View } from 'react-native';
import { C, gs, rad, sp, txt } from '@/constants/theme';

type Props = { title: string; data: { label: string; n: number }[] };

// How many players per class, in the order of the classes: one hue, bars from a shared baseline, the count at the tip.
export function CountBars({ title, data }: Props) {
  const max = Math.max(1, ...data.map(d => d.n));
  return (
    <View style={s.wrap} accessible accessibilityLabel={`${title}. ${data.map(d => `${d.label} : ${d.n}`).join(', ')}`}>
      {data.map(d => (
        <View key={d.label} style={[gs.row, s.row]}>
          <Text style={[txt.sub, txt.num, s.lab]} numberOfLines={1}>
            {d.label}
          </Text>
          <View style={[gs.fill, gs.row, s.track]}>
            <View style={[s.bar, { width: `${(100 * d.n) / max}%` }]} />
            <Text style={[txt.sub, txt.num, s.val, !d.n && s.none]}>{d.n}</Text>
          </View>
        </View>
      ))}
    </View>
  );
}

const s = StyleSheet.create({
  wrap: { gap: sp.sm },
  row: { gap: sp.md },
  lab: { width: 96, textAlign: 'right' },
  track: { gap: sp.sm, paddingRight: sp.xxl },
  bar: { height: 14, backgroundColor: C.primary, borderTopRightRadius: rad.xs, borderBottomRightRadius: rad.xs },
  val: { color: C.textMain, fontWeight: '600' },
  none: { color: C.textMuted },
});
