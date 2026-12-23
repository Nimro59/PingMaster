import { StyleSheet, Text, View } from 'react-native';
import { C, gs, rad } from '@/constants/theme';
import { ouList } from '@/utils/fmt';

type Props = { peut: number[]; toutes: number[]; sienne?: number | null };

// Teams of the club side by side: lit, the player can still play in it; struck out, he no longer can. A ring marks his own.
export function Ouvertes({ peut, toutes, sienne }: Props) {
  return (
    <View
      style={[gs.row, s.row]}
      accessible
      accessibilityLabel={peut.length ? `Peut jouer en équipe ${ouList(peut)}` : 'Ne peut jouer dans aucune équipe'}
    >
      {toutes.map(n => {
        const isOn = peut.includes(n);
        return (
          <View key={n} style={[gs.center, s.box, isOn && s.on, n === sienne && s.mine]}>
            <Text style={[s.num, isOn ? s.numOn : s.numOff]}>{n}</Text>
          </View>
        );
      })}
    </View>
  );
}

const s = StyleSheet.create({
  row: { gap: 3 },
  box: { width: 25, height: 27, borderRadius: rad.xs + 2, borderWidth: 1.5, borderColor: 'transparent' },
  on: { backgroundColor: C.successMuted },
  mine: { borderColor: C.primary },
  num: { fontSize: 14, lineHeight: 18, fontWeight: '700', fontVariant: ['tabular-nums'] },
  numOn: { color: C.success },
  numOff: { color: C.textMuted, fontWeight: '500', textDecorationLine: 'line-through' },
});
