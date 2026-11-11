import { StyleSheet, Text, View } from 'react-native';
import { Badge } from '@/components/ui/Badge';
import { Card } from '@/components/ui/Card';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import { horaire, isToday, seanceDay, seanceNom, STATUT } from '@/hooks/useSeances';
import type { Seance } from '@/types';
import { monthShort } from '@/utils/fmt';

const JOUR = ['dim.', 'lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.'];

type Props = { s: Seance; isCoach: boolean; onPress: () => void };

export function SeanceRow({ s, isCoach, onPress }: Props) {
  const d = seanceDay(s);
  const isOff = s.statut === 'annulee';
  const today = isToday(s);
  return (
    <Card onPress={onPress} style={[gs.row, st.card, today && st.today]}>
      <View style={[st.date, today && st.dateToday]}>
        <Text style={[st.wd, today && st.on]}>{today ? 'auj.' : JOUR[d.getDay()]}</Text>
        <Text style={[st.day, txt.num, today && st.on]}>{d.getDate()}</Text>
        <Text style={[st.wd, today && st.on]}>{monthShort(d)}</Text>
      </View>
      <View style={[gs.fill, st.mid]}>
        <Text style={[txt.body, isOff && st.off]} numberOfLines={1}>
          {seanceNom(s)}
        </Text>
        <Text style={[txt.sub, txt.num]} numberOfLines={1}>
          {horaire(s)}
          {s.lieu ? ` · ${s.lieu}` : ''}
        </Text>
        {isOff ? (
          <Badge label={s.motif_annulation ? `Annulée · ${s.motif_annulation}` : 'Annulée'} tone="danger" style={st.badge} />
        ) : (
          <View style={[gs.row, st.chips]}>
            {s.mes.map(m => {
              const x = m.statut ? STATUT[m.statut] : null;
              return (
                <Badge
                  key={m.joueur_id}
                  label={s.mes.length > 1 ? `${m.prenom} · ${x?.label ?? '?'}` : (x?.label ?? 'Pas de réponse')}
                  tone={x?.tone ?? 'muted'}
                  icon={x?.icon}
                />
              );
            })}
          </View>
        )}
      </View>
      {isCoach && !isOff && (
        <View style={st.count}>
          <Text style={[st.big, txt.num]}>{s.nb_presents}</Text>
          <Text style={[st.small, txt.num]}>/ {s.nb_attendus ?? 0}</Text>
          {!!s.nb_prevenus && <Text style={[st.warn, txt.num]}>{s.nb_prevenus} abs.</Text>}
        </View>
      )}
    </Card>
  );
}

const st = StyleSheet.create({
  card: { gap: sp.md, alignItems: 'flex-start' },
  today: { borderColor: C.primary },
  date: {
    width: 52,
    paddingVertical: sp.sm,
    borderRadius: rad.md,
    alignItems: 'center',
    backgroundColor: C.bgElevated,
  },
  dateToday: { backgroundColor: C.primaryMuted },
  wd: { color: C.textSub, fontSize: 11, fontWeight: '700', textTransform: 'uppercase' },
  day: { color: C.textMain, fontSize: 22, fontWeight: '800' },
  on: { color: C.primary },
  mid: { gap: sp.xs },
  off: { color: C.textMuted, textDecorationLine: 'line-through' },
  badge: { alignSelf: 'flex-start' },
  chips: { gap: sp.xs, flexWrap: 'wrap' },
  count: { alignItems: 'flex-end', minWidth: 44 },
  big: { color: C.success, fontSize: 20, fontWeight: '800' },
  small: { color: C.textMuted, fontSize: 12, fontWeight: '600' },
  warn: { color: C.live, fontSize: 11, fontWeight: '700', marginTop: sp.xxs },
});
