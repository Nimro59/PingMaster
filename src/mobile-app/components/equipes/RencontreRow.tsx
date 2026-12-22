import { Pressable, StyleSheet, Text, View } from 'react-native';
import { DateTile } from '@/components/ui/DateTile';
import { C, gs, sp, tone, txt } from '@/constants/theme';
import { rencontreDay, RESULTAT, scoreOf } from '@/hooks/useEquipes';
import type { Rencontre } from '@/types';

type Props = { r: Rencontre; onPress?: () => void };

const etatOf = (r: Rencontre) =>
  r.resultat ? null : r.statut === 'reportee' ? 'Reportée' : r.publiee ? 'Composition publiée' : null;

export function RencontreRow({ r, onPress }: Props) {
  const res = r.resultat ? RESULTAT[r.resultat] : null;
  const score = scoreOf(r);
  const isExempt = r.issue === 'exempt';
  const etat = etatOf(r);
  const sub = isExempt
    ? [`Journée ${r.journee}`]
    : [`Journée ${r.journee}`, r.domicile ? 'à domicile' : 'à l’extérieur', res ? null : r.heure];
  return (
    <Pressable
      onPress={onPress}
      disabled={!onPress}
      accessibilityRole={onPress ? 'button' : undefined}
      style={({ pressed }) => [gs.row, s.row, pressed && s.pressed]}
    >
      <DateTile d={rencontreDay(r)} />
      <View style={gs.fill}>
        <Text style={txt.body} numberOfLines={1}>
          {isExempt ? 'Exempt' : r.adversaire}
        </Text>
        <Text style={[txt.sub, txt.num]}>{sub.filter(Boolean).join(', ')}</Text>
        {!!etat && <Text style={[txt.sub, { color: r.statut === 'reportee' ? C.live : C.primary }]}>{etat}</Text>}
      </View>
      {!!res && !isExempt && (
        <View style={s.res}>
          {!!score && <Text style={[txt.fig, { color: tone[res.tone].fg }]}>{score}</Text>}
          <Text style={[txt.sub, s.end]} numberOfLines={2}>
            {res.label}
          </Text>
        </View>
      )}
    </Pressable>
  );
}

const s = StyleSheet.create({
  row: { gap: sp.md, paddingLeft: sp.md, paddingRight: sp.lg, paddingVertical: sp.md },
  pressed: { backgroundColor: C.bgElevated },
  res: { alignItems: 'flex-end', maxWidth: 104 },
  end: { textAlign: 'right' },
});
