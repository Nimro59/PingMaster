import { Ionicons } from '@expo/vector-icons';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Badge } from '@/components/ui/Badge';
import { C, gs, sp, txt, type Tone } from '@/constants/theme';
import { formatLabel } from '@/hooks/useTournoi';
import type { Statut, Tournoi } from '@/types';
import { dateLabel, placeLabel, plural, whenLabel } from '@/utils/fmt';

type Look = { label: string; tone: Tone; pulse?: boolean };

const LOOK: Record<Statut, Look> = {
  inscription: { label: 'Inscriptions', tone: 'primary' },
  poules: { label: 'Poules', tone: 'live', pulse: true },
  tableau: { label: 'Tableau final', tone: 'live', pulse: true },
  termine: { label: 'Terminé', tone: 'muted' },
};

const look = (status: Statut): Look => LOOK[status] ?? { label: status, tone: 'muted' };

export function StatusBadge({ status }: { status: Statut }) {
  const { label, tone: t, pulse } = look(status);
  return <Badge label={label} tone={t} pulse={pulse} />;
}

export function TournoiRow({ t, onPress }: { t: Tournoi; onPress: () => void }) {
  const when = whenLabel(t.jour, t.heure) ?? dateLabel(t.date);
  const isOver = t.status === 'termine';
  const podium = isOver ? t.podium : null;
  return (
    <Pressable onPress={onPress} accessibilityRole="button" style={({ pressed }) => [gs.row, s.row, pressed && s.pressed]}>
      <View style={[gs.fill, s.body]}>
        <Text style={txt.h3} numberOfLines={2}>
          {t.nom}
        </Text>
        <Text style={[txt.sub, txt.num]}>
          {when}, {plural(t.nb_inscrits, t.double ? 'paire' : 'inscrit')}
        </Text>
        {podium?.length ? (
          <Text style={[txt.sub, txt.num, s.podium]} numberOfLines={2}>
            {podium.map(p => `${placeLabel(p.place)} ${p.nom}`).join(', ')}
          </Text>
        ) : (
          <Text style={txt.sub}>{formatLabel(t)}</Text>
        )}
        {!isOver && (
          <View style={[gs.row, s.tags]}>
            <StatusBadge status={t.status} />
            {t.inscrit && <Badge label="Inscrit" tone="success" icon="checkmark" />}
            {t.status === 'inscription' && !t.ouvert && <Badge label="Clos" tone="muted" />}
          </View>
        )}
      </View>
      <Ionicons name="chevron-forward" size={18} color={C.textMuted} />
    </Pressable>
  );
}

const s = StyleSheet.create({
  row: { gap: sp.md, paddingHorizontal: sp.lg, paddingVertical: sp.md },
  pressed: { backgroundColor: C.bgElevated },
  body: { gap: sp.xxs },
  tags: { gap: sp.sm, flexWrap: 'wrap', marginTop: sp.xs },
  podium: { color: C.textMain },
});
