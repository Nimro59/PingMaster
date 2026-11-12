import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { StyleSheet, Text, View } from 'react-native';
import { ConvocCard } from '@/components/equipes/ConvocCard';
import { Card } from '@/components/ui/Card';
import { C, gs, rad, sp, tone, txt } from '@/constants/theme';
import { useAnswer, useChampionnat } from '@/hooks/useEquipes';
import { useSession } from '@/hooks/useSession';
import { plural } from '@/utils/fmt';

// Home: the next call-up of my players, and the availabilities still to give for the current phase.
export function HomeChamp() {
  const router = useRouter();
  const { liens } = useSession();
  const { vue, reload } = useChampionnat(null, null, liens.length > 0);
  const { busy, answer } = useAnswer(() => reload(true));
  if (!vue) return null;
  const c = vue.convocations[0];

  return (
    <>
      {!!c && (
        <ConvocCard
          c={c}
          busy={busy}
          onAnswer={(jid, st) => answer(c.id, jid, st)}
          onOpen={() => router.push({ pathname: '/rencontre/[id]', params: { id: String(c.id) } })}
        />
      )}
      {vue.dispos_a_donner > 0 && (
        <Card elevated onPress={() => router.push('/dispos')} style={[gs.row, s.card]}>
          <View style={[gs.center, s.tile]}>
            <Ionicons name="calendar-outline" size={18} color={tone.live.fg} />
          </View>
          <View style={gs.fill}>
            <Text style={txt.body}>{plural(vue.dispos_a_donner, 'dispo')} à donner</Text>
            <Text style={txt.sub}>Championnat : toutes les journées en un écran</Text>
          </View>
          <Ionicons name="chevron-forward" size={18} color={C.textMuted} />
        </Card>
      )}
    </>
  );
}

const s = StyleSheet.create({
  card: { gap: sp.md },
  tile: { width: 36, height: 36, borderRadius: rad.sm, backgroundColor: tone.live.bg },
});
