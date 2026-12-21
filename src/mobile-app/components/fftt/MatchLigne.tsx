import { Ionicons } from '@expo/vector-icons';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { C, gs, sp, tone, txt, type Tone } from '@/constants/theme';
import { scoreOf } from '@/hooks/useEquipes';
import type { MatchFFTT } from '@/types';
import { dayLabel, parseDay } from '@/utils/fmt';

type Props = { m: MatchFFTT; equipe?: string; isFirst: boolean; onPress?: () => void };

export const isExempt = (m: MatchFFTT) => m.adversaire.toLowerCase() === 'exempt';

const toneOf = ({ score_pour: a, score_contre: b }: MatchFFTT): Tone =>
  a == null || b == null ? 'muted' : a > b ? 'success' : a < b ? 'danger' : 'live';

export const matchLabel = (m: MatchFFTT) => (isExempt(m) ? 'Exempt' : `${m.domicile ? 'contre' : 'à'} ${m.adversaire}`);

// One match seen from a team, in a Card with pad 0. With `equipe`, the list mixes the teams of one day.
export function MatchLigne({ m, equipe, isFirst, onPress }: Props) {
  const score = scoreOf(m);
  const d = parseDay(m.date);
  const quand = equipe ?? (d ? dayLabel(d) : isExempt(m) ? null : 'Date à venir');
  const sub = isExempt(m) ? [quand] : [quand, score ? null : m.heure, m.domicile ? 'domicile' : 'extérieur'];
  return (
    <Pressable
      disabled={!onPress}
      onPress={onPress}
      accessibilityRole={onPress ? 'button' : undefined}
      style={({ pressed }) => [gs.row, s.line, !isFirst && s.sep, pressed && s.pressed]}
    >
      <Text style={[txt.caption, txt.num, s.j]}>J{m.journee}</Text>
      <View style={gs.fill}>
        <Text style={txt.body} numberOfLines={1}>
          {m.adversaire}
        </Text>
        <Text style={[txt.sub, txt.num]} numberOfLines={1}>
          {sub.filter(Boolean).join(' · ')}
        </Text>
      </View>
      {!!score && <Text style={[txt.body, txt.num, s.score, { color: tone[toneOf(m)].fg }]}>{score}</Text>}
      {onPress ? <Ionicons name="chevron-forward" size={16} color={C.textMuted} /> : <View style={s.icon} />}
    </Pressable>
  );
}

const s = StyleSheet.create({
  line: { gap: sp.sm, minHeight: 56, paddingHorizontal: sp.md, paddingVertical: sp.sm },
  sep: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: C.border },
  pressed: { backgroundColor: C.bgElevated },
  j: { width: 28 },
  score: { fontWeight: '800' },
  icon: { width: 16 },
});
