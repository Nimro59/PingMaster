import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Badge } from '@/components/ui/Badge';
import { C, rad, sp, txt } from '@/constants/theme';
import { BYE, hasBye, winSide } from '@/hooks/useTournoi';
import type { Match } from '@/types';

type Props = {
  m: Match;
  onPress?: (m: Match) => void;
};

export function MatchRow({ m, onPress }: Props) {
  const win = winSide(m);
  const isEdit = !!onPress && !hasBye(m);

  const tint = (name: string, isWin: boolean) => {
    if (name === BYE) return s.bye;
    if (isWin) return s.win;
    return m.termine ? s.lose : null;
  };

  const plus = (side: 1 | 2) =>
    m.handicap?.joueur === side ? <Text style={[s.hand, txt.num]}> +{m.handicap.points}</Text> : null;

  return (
    <Pressable
      disabled={!isEdit}
      onPress={() => onPress?.(m)}
      accessibilityRole={isEdit ? 'button' : undefined}
      accessibilityLabel={`${m.j1} contre ${m.j2}`}
      style={({ pressed }) => [s.row, m.moi && s.mine, pressed && s.pressed]}
    >
      <Text style={[s.name, tint(m.j1, win > 0)]} numberOfLines={1}>
        {m.j1}
        {plus(1)}
      </Text>
      <View style={s.mid}>
        {m.termine ? (
          <View style={s.score}>
            <Text style={[s.scoreTxt, txt.num]}>
              {m.s1} – {m.s2}
            </Text>
            {!!m.forfait && <Text style={s.wo}>forfait</Text>}
          </View>
        ) : m.table ? (
          <Badge label={`Table ${m.table}`} tone="live" pulse />
        ) : (
          <Badge label="À jouer" tone="primary" />
        )}
      </View>
      <Text style={[s.name, s.right, tint(m.j2, win < 0)]} numberOfLines={1}>
        {plus(2)}
        {m.j2}
      </Text>
    </Pressable>
  );
}

const s = StyleSheet.create({
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: sp.sm,
    minHeight: 52,
    paddingHorizontal: sp.lg,
    paddingVertical: sp.md,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: C.border,
  },
  mine: { backgroundColor: C.primaryMuted },
  pressed: { backgroundColor: C.bgElevated },
  name: { flex: 1, color: C.textMain, fontSize: 14, fontWeight: '600' },
  right: { textAlign: 'right' },
  win: { color: C.success, fontWeight: '800' },
  lose: { color: C.textSub, fontWeight: '500' },
  bye: { color: C.textMuted, fontStyle: 'italic', fontWeight: '500' },
  hand: { color: C.live, fontSize: 12, fontWeight: '800' },
  mid: { width: 84, alignItems: 'center' },
  score: {
    minWidth: 64,
    alignItems: 'center',
    paddingHorizontal: sp.sm,
    paddingVertical: sp.xs,
    borderRadius: rad.sm,
    backgroundColor: C.bgElevated,
  },
  scoreTxt: { color: C.textMain, fontSize: 15, fontWeight: '800' },
  wo: { color: C.textMuted, fontSize: 10, fontWeight: '700', textTransform: 'uppercase' },
});
