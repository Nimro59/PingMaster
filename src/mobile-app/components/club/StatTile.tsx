import { Ionicons } from '@expo/vector-icons';
import { StyleSheet, Text, View } from 'react-native';
import { Card } from '@/components/ui/Card';
import { C, gs, rad, sp, tone, txt, type Tone } from '@/constants/theme';
import type { IconName } from '@/types';

export type Stat = { label: string; value: string; icon: IconName; t: Tone; sub: string };

export function StatGrid({ stats }: { stats: Stat[] }) {
  return (
    <View style={s.grid}>
      {stats.map(st => (
        <StatTile key={st.label} {...st} />
      ))}
    </View>
  );
}

export function StatTile({ label, value, icon, t, sub }: Stat) {
  const { fg, bg } = tone[t];
  const color = t === 'muted' ? C.textMain : fg;
  return (
    <Card style={s.tile}>
      <View style={[gs.center, s.bubble, { backgroundColor: bg }]}>
        <Ionicons name={icon} size={16} color={fg} />
      </View>
      <Text style={txt.caption}>{label}</Text>
      <Text style={[txt.h1, s.val, txt.num, { color }]} numberOfLines={1} adjustsFontSizeToFit>
        {value}
      </Text>
      <Text style={[txt.sub, txt.num]} numberOfLines={2}>
        {sub}
      </Text>
    </Card>
  );
}

const s = StyleSheet.create({
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: sp.md },
  tile: { flexBasis: '45%', flexGrow: 1 },
  bubble: { width: 32, height: 32, borderRadius: rad.full, marginBottom: sp.md },
  val: { fontSize: 28, marginVertical: sp.xs },
});
