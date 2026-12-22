import { Pressable, StyleSheet, Text, View } from 'react-native';
import { DateTile } from '@/components/ui/DateTile';
import { C, gs, sp, tone, txt, type Tone } from '@/constants/theme';
import { scoreOf } from '@/hooks/useEquipes';
import type { MatchFFTT } from '@/types';
import { parseDay } from '@/utils/fmt';

type Props = { m: MatchFFTT; equipe?: string; onPress?: () => void };

export const isExempt = (m: MatchFFTT) => m.adversaire.toLowerCase() === 'exempt';

export const matchTone = ({ score_pour: a, score_contre: b }: MatchFFTT): Tone =>
  a == null || b == null ? 'muted' : a > b ? 'success' : a < b ? 'danger' : 'live';

const matchLabel = (m: MatchFFTT) => (isExempt(m) ? 'Exempt' : `${m.domicile ? 'contre' : 'à'} ${m.adversaire}`);

// One match seen from a team. With `equipe`, the list mixes the teams of one day: their names replace the date.
export function MatchLigne({ m, equipe, onPress }: Props) {
  const score = scoreOf(m);
  const sub = isExempt(m)
    ? [`Journée ${m.journee}`]
    : [`Journée ${m.journee}`, m.domicile ? 'à domicile' : 'à l’extérieur', score ? null : m.heure];
  return (
    <Pressable
      disabled={!onPress}
      onPress={onPress}
      accessibilityRole={onPress ? 'button' : undefined}
      style={({ pressed }) => [gs.row, s.line, !!equipe && s.wide, pressed && s.pressed]}
    >
      {!equipe && <DateTile d={parseDay(m.date)} />}
      <View style={gs.fill}>
        {!!equipe && (
          <Text style={txt.h3} numberOfLines={1}>
            {equipe}
          </Text>
        )}
        <Text style={txt.body} numberOfLines={1}>
          {equipe ? matchLabel(m) : m.adversaire}
        </Text>
        <Text style={[txt.sub, txt.num]} numberOfLines={1}>
          {sub.filter(Boolean).join(', ')}
        </Text>
      </View>
      {!!score && <Text style={[txt.fig, { color: tone[matchTone(m)].fg }]}>{score}</Text>}
    </Pressable>
  );
}

const s = StyleSheet.create({
  line: { gap: sp.md, minHeight: 56, paddingLeft: sp.md, paddingRight: sp.lg, paddingVertical: sp.md },
  wide: { paddingLeft: sp.lg },
  pressed: { backgroundColor: C.bgElevated },
});
