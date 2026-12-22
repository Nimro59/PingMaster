import { StyleSheet, Text, View } from 'react-native';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import type { TauxPeriode } from '@/types';
import { monthShort } from '@/utils/fmt';

const H = 96;

// Attendance month by month, in % of the sessions counted: bars from zero, the value above each one.
export function MonthBars({ mois }: { mois: (TauxPeriode & { mois: string })[] }) {
  const nom = (m: string) => monthShort(new Date(`${m}-01T12:00:00`));
  return (
    <View
      style={[gs.row, s.wrap]}
      accessible
      accessibilityLabel={`Présence par mois. ${mois.map(m => `${nom(m.mois)} : ${m.pourcentage == null ? 'sans séance' : `${m.pourcentage} %`}`).join(', ')}`}
    >
      {mois.map(m => (
        <View key={m.mois} style={s.col}>
          <Text style={[txt.sub, txt.num, s.val]}>{m.pourcentage ?? '–'}</Text>
          <View style={s.track}>
            <View style={[s.bar, { height: `${m.pourcentage ?? 0}%` }]} />
          </View>
          <Text style={txt.sub}>{nom(m.mois)}</Text>
        </View>
      ))}
    </View>
  );
}

const s = StyleSheet.create({
  wrap: { gap: sp.sm, alignItems: 'flex-end' },
  col: { flex: 1, maxWidth: 64, alignItems: 'center', gap: sp.xs },
  val: { color: C.textMain, fontWeight: '600' },
  track: { alignSelf: 'stretch', height: H, justifyContent: 'flex-end', borderBottomWidth: 1, borderBottomColor: C.border },
  bar: { alignSelf: 'center', width: '64%', maxWidth: 28, backgroundColor: C.primary, borderTopLeftRadius: rad.xs, borderTopRightRadius: rad.xs },
});
