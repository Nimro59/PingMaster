import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Badge } from '@/components/ui/Badge';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import { BYE, hasBye, winSide, type Col } from '@/hooks/useTournoi';
import type { Match } from '@/types';

type Props = {
  cols: Col[];
  onMatch?: (m: Match) => void;
};

const BOX = 184;

export function BracketView({ cols, onMatch }: Props) {
  return (
    <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={s.cols}>
      {cols.map(col => (
        <View key={col.key} style={s.col}>
          <Text style={[txt.h3, s.cap]} numberOfLines={1}>
            {col.title}
          </Text>
          <View style={s.stack}>
            {col.matchs.map(m => (
              <Box key={m.id} m={m} onPress={onMatch} />
            ))}
          </View>
        </View>
      ))}
    </ScrollView>
  );
}

function Box({ m, onPress }: { m: Match; onPress?: (m: Match) => void }) {
  const win = winSide(m);
  const isBye = hasBye(m);
  const isEdit = !!onPress && !isBye;
  const lines = [
    { key: 'j1', name: m.j1, isWin: win > 0, score: m.s1 },
    { key: 'j2', name: m.j2, isWin: win < 0, score: m.s2 },
  ];

  return (
    <Pressable
      disabled={!isEdit}
      onPress={() => onPress?.(m)}
      accessibilityRole={isEdit ? 'button' : undefined}
      accessibilityLabel={`${m.j1} contre ${m.j2}${m.termine && !isBye ? `, ${m.s1} à ${m.s2}` : ''}`}
      style={({ pressed }) => [s.box, m.moi && s.mine, pressed && s.pressed]}
    >
      {lines.map(({ key, name, isWin, score }, i) => (
        <View key={key} style={[gs.row, s.line, i > 0 && s.sep]}>
          <Text style={[txt.body, gs.fill, isWin ? txt.strong : m.termine && s.lose, name === BYE && s.bye]} numberOfLines={1}>
            {name}
          </Text>
          {m.termine && !isBye && <Text style={[txt.h3, txt.num, !isWin && s.lose]}>{score}</Text>}
        </View>
      ))}
      {(!!m.table || !!m.forfait) && (
        <View style={[gs.row, s.foot]}>
          {m.table ? <Badge label={`Table ${m.table}`} tone="live" pulse /> : <Text style={txt.sub}>forfait</Text>}
        </View>
      )}
    </Pressable>
  );
}

const s = StyleSheet.create({
  cols: { gap: sp.lg, paddingHorizontal: sp.lg, paddingBottom: sp.sm },
  col: { width: BOX },
  cap: { textAlign: 'center', marginBottom: sp.md },
  stack: { flex: 1, justifyContent: 'space-around', gap: sp.md },
  box: { backgroundColor: C.bgCard, borderRadius: rad.md, borderWidth: 1, borderColor: C.border, overflow: 'hidden' },
  mine: { borderColor: C.primary },
  pressed: { borderColor: C.borderFocus },
  line: { gap: sp.sm, height: 40, paddingHorizontal: sp.md },
  sep: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: C.border },
  lose: { color: C.textSub },
  bye: { color: C.textMuted, fontStyle: 'italic' },
  foot: {
    justifyContent: 'center',
    paddingVertical: sp.xs,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: C.border,
  },
});
