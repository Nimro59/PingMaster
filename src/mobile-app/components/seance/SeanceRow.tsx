import { Ionicons } from '@expo/vector-icons';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { DateTile } from '@/components/ui/DateTile';
import { C, gs, sp, tone, txt } from '@/constants/theme';
import { horaire, isToday, seanceDay, seanceNom, STATUT } from '@/hooks/useSeances';
import type { Seance } from '@/types';
import { plural } from '@/utils/fmt';

type Props = { s: Seance; isCoach: boolean; onPress: () => void };

// Before the session, who said they come (and, for the coach, the announced absences); then how many came out of those expected.
const countOf = (s: Seance, isCoach: boolean, isPast: boolean) => {
  if (isCoach && (isPast || (isToday(s) && s.nb_presents > 0))) return `${s.nb_presents} sur ${s.nb_attendus ?? 0}`;
  if (isPast) return null;
  const n = s.viennent?.length ?? 0;
  return [n ? `${n} ${n > 1 ? 'viennent' : 'vient'}` : null, isCoach && s.nb_prevenus ? plural(s.nb_prevenus, 'absent') : null]
    .filter(Boolean)
    .join('\n');
};

export function SeanceRow({ s, isCoach, onPress }: Props) {
  const d = seanceDay(s);
  const isOff = s.statut === 'annulee';
  const mes = s.mes.filter(m => m.statut || m.vient);
  const count = isOff ? null : countOf(s, isCoach, d.getTime() < Date.now());
  return (
    <Pressable onPress={onPress} accessibilityRole="button" style={({ pressed }) => [gs.row, st.row, pressed && st.pressed]}>
      <DateTile d={d} />
      <View style={gs.fill}>
        <Text style={[txt.body, isOff && st.off]} numberOfLines={1}>
          {seanceNom(s)}
        </Text>
        <Text style={[txt.sub, txt.num]} numberOfLines={1}>
          {[horaire(s), s.lieu].filter(Boolean).join(', ')}
        </Text>
        {isOff && (
          <Text style={[txt.sub, { color: C.danger }]}>
            {s.motif_annulation ? `Annulée : ${s.motif_annulation}` : 'Annulée'}
          </Text>
        )}
        {!isOff &&
          mes.map(m => {
            const x = m.statut ? STATUT[m.statut] : { label: s.mes.length > 1 ? 'vient' : 'Tu viens', tone: 'success' as const };
            return (
              <Text key={m.joueur_id} style={[txt.sub, { color: tone[x.tone].fg }]}>
                {s.mes.length > 1 ? `${m.prenom} : ${x.label.toLowerCase()}` : x.label}
              </Text>
            );
          })}
      </View>
      {!!count && <Text style={[txt.sub, txt.num, st.count]}>{count}</Text>}
      <Ionicons name="chevron-forward" size={18} color={C.textMuted} />
    </Pressable>
  );
}

const st = StyleSheet.create({
  row: { gap: sp.md, minHeight: 84, paddingLeft: sp.sm, paddingRight: sp.lg, paddingVertical: sp.sm },
  pressed: { backgroundColor: C.bgElevated },
  count: { textAlign: 'right' },
  off: { color: C.textMuted, textDecorationLine: 'line-through' },
});
