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
          <Text style={[txt.caption, s.cap]} numberOfLines={1}>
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
  const isEdit = !!onPress && !hasBye(m);
  const mark = (other: string) => (other === BYE ? 'V' : '-');
  const lines = [
    { key: 'j1', name: m.j1, isWin: win > 0, score: hasBye(m) ? mark(m.j2) : m.termine ? m.s1 : '-' },
    { key: 'j2', name: m.j2, isWin: win < 0, score: hasBye(m) ? mark(m.j1) : m.termine ? m.s2 : '-' },
  ];

  return (
    <Pressable
      disabled={!isEdit}
      onPress={() => onPress?.(m)}
      accessibilityRole={isEdit ? 'button' : undefined}
      accessibilityLabel={`${m.j1} contre ${m.j2}`}
      style={({ pressed }) => [s.box, m.moi && s.mine, pressed && s.pressed]}
    >
      {lines.map(({ key, name, isWin, score }, i) => {
        const isBye = name === BYE;
        return (
          <View key={key} style={[gs.row, s.line, i > 0 && s.sep, isWin && !hasBye(m) && s.win]}>
            <Text style={[s.name, isWin && s.winTxt, isBye && s.bye]} numberOfLines={1}>
              {name}
            </Text>
            <Text style={[s.score, txt.num, isWin && s.winTxt, isBye && s.bye]}>{score}</Text>
          </View>
        );
      })}
      {(!!m.table || !!m.forfait) && (
        <View style={[gs.row, s.foot]}>
          {m.table ? <Badge label={`Table ${m.table}`} tone="live" pulse /> : <Text style={s.wo}>forfait</Text>}
        </View>
      )}
    </Pressable>
  );
}

const s = StyleSheet.create({
  cols: { gap: sp.lg, paddingHorizontal: sp.lg, paddingBottom: sp.sm },
  col: { width: BOX },
  cap: { textAlign: 'center', color: C.textMain, marginBottom: sp.md },
  stack: { flex: 1, justifyContent: 'space-around', gap: sp.md },
  box: {
    backgroundColor: C.bgCard,
    borderRadius: rad.md,
    borderWidth: 1,
    borderColor: C.border,
    overflow: 'hidden',
  },
  mine: { borderColor: C.primary },
  pressed: { borderColor: C.borderFocus },
  line: { gap: sp.sm, height: 40, paddingHorizontal: sp.md },
  sep: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: C.border },
  win: { backgroundColor: C.successMuted },
  name: { flex: 1, color: C.textMain, fontSize: 14, fontWeight: '600' },
  score: { width: 20, textAlign: 'right', color: C.textSub, fontSize: 15, fontWeight: '800' },
  winTxt: { color: C.success, fontWeight: '800' },
  bye: { color: C.textMuted, fontStyle: 'italic', fontWeight: '500' },
  foot: {
    justifyContent: 'center',
    paddingVertical: sp.xs,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: C.border,
  },
  wo: { color: C.textMuted, fontSize: 10, fontWeight: '700', textTransform: 'uppercase' },
});
