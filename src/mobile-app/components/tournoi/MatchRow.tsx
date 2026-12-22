import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Badge } from '@/components/ui/Badge';
import { C, gs, sp, txt } from '@/constants/theme';
import { BYE, hasBye, winSide } from '@/hooks/useTournoi';
import type { Match } from '@/types';

type Props = {
  m: Match;
  onPress?: (m: Match) => void;
};

export function MatchRow({ m, onPress }: Props) {
  const win = winSide(m);
  const isEdit = !!onPress && !hasBye(m);

  const tint = (name: string, isWin: boolean) => (name === BYE ? s.bye : isWin ? txt.strong : m.termine ? s.lose : null);

  const plus = (side: 1 | 2) =>
    m.handicap?.joueur === side ? <Text style={[txt.sub, txt.num]}> +{m.handicap.points}</Text> : null;

  return (
    <Pressable
      disabled={!isEdit}
      onPress={() => onPress?.(m)}
      accessibilityRole={isEdit ? 'button' : undefined}
      accessibilityLabel={`${m.j1} contre ${m.j2}${m.termine ? `, ${m.s1} à ${m.s2}` : ''}`}
      style={({ pressed }) => [gs.row, s.row, m.moi && s.mine, pressed && s.pressed]}
    >
      <Text style={[txt.body, gs.fill, tint(m.j1, win > 0)]} numberOfLines={2}>
        {m.j1}
        {plus(1)}
      </Text>
      <View style={s.mid}>
        {m.termine ? (
          <>
            <Text style={[txt.h3, txt.num]}>
              {m.s1} – {m.s2}
            </Text>
            {!!m.forfait && <Text style={txt.sub}>forfait</Text>}
          </>
        ) : m.table ? (
          <Badge label={`Table ${m.table}`} tone="live" pulse />
        ) : (
          <Text style={txt.sub}>à jouer</Text>
        )}
      </View>
      <Text style={[txt.body, gs.fill, s.right, tint(m.j2, win < 0)]} numberOfLines={2}>
        {plus(2)}
        {m.j2}
      </Text>
    </Pressable>
  );
}

const s = StyleSheet.create({
  row: { gap: sp.sm, minHeight: 52, paddingHorizontal: sp.lg, paddingVertical: sp.sm },
  mine: { backgroundColor: C.primaryMuted },
  pressed: { backgroundColor: C.bgElevated },
  right: { textAlign: 'right' },
  lose: { color: C.textSub },
  bye: { color: C.textMuted, fontStyle: 'italic' },
  mid: { width: 84, alignItems: 'center' },
});
