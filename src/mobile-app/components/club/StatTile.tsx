import { StyleSheet, Text, View } from 'react-native';
import { Card } from '@/components/ui/Card';
import { C, sp, tone, txt, type Tone } from '@/constants/theme';

// t: only for a figure that says « good » or « bad » (gain, loss); a plain count stays white.
export type Stat = { label: string; value: string; sub?: string; t?: Tone };

// Key figures in one card, two a row; the last of an odd number takes the whole row.
export function StatGrid({ stats }: { stats: Stat[] }) {
  return (
    <Card pad={0} style={s.grid}>
      {stats.map((x, i) => (
        <View
          key={x.label}
          accessible
          accessibilityLabel={`${x.label} : ${x.value}. ${x.sub ?? ''}`}
          style={[s.cell, i % 2 === 1 && s.end, i > 1 && s.low, i % 2 === 0 && i === stats.length - 1 && s.alone]}
        >
          <Text style={txt.sub}>{x.label}</Text>
          <Text style={[txt.h1, txt.num, !!x.t && { color: tone[x.t].fg }]} numberOfLines={1} adjustsFontSizeToFit>
            {x.value}
          </Text>
          {!!x.sub && <Text style={[txt.sub, txt.num]}>{x.sub}</Text>}
        </View>
      ))}
    </Card>
  );
}

const s = StyleSheet.create({
  grid: { flexDirection: 'row', flexWrap: 'wrap', overflow: 'hidden' },
  cell: { width: '50%', padding: sp.lg, gap: sp.xxs },
  end: { borderLeftWidth: StyleSheet.hairlineWidth, borderLeftColor: C.border },
  alone: { width: '100%' },
  low: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: C.border },
});
