import { Ionicons } from '@expo/vector-icons';
import { StyleSheet, Text, View } from 'react-native';
import { Card } from '@/components/ui/Card';
import { gs, rad, sp, tone, txt } from '@/constants/theme';
import type { CritAccueil } from '@/types';
import { critPlace, tourDates } from '@/utils/fmt';

const MAX_NOMS = 4;

// Home: next tour of the critérium fédéral and the club's places at the last one (from the server cache only).
export function CritCard({ c, onPress }: { c: CritAccueil; onPress: () => void }) {
  const d = c.dernier;
  const noms = d?.joueurs.slice(0, MAX_NOMS).map(j => `${j.nom} ${critPlace(j.rang).toLowerCase()}`) ?? [];
  const reste = (d?.joueurs.length ?? 0) - noms.length;
  return (
    <Card elevated onPress={onPress} style={[gs.row, s.card]}>
      <View style={[gs.center, s.tile]}>
        <Ionicons name="trophy-outline" size={20} color={tone.live.fg} />
      </View>
      <View style={[gs.fill, s.info]}>
        <Text style={txt.caption}>Critérium fédéral · source FFTT</Text>
        {!!c.prochain && (
          <>
            <Text style={txt.body}>Prochain tour : tour {c.prochain.tour}</Text>
            <Text style={[txt.sub, txt.num]}>{tourDates(c.prochain.dates)}</Text>
          </>
        )}
        {!!d && (
          <Text style={[txt.sub, txt.num]} numberOfLines={2}>
            Tour {d.tour} : {noms.join(', ')}
            {reste > 0 ? ` et ${reste} autre${reste > 1 ? 's' : ''}` : ''}
          </Text>
        )}
      </View>
    </Card>
  );
}

const s = StyleSheet.create({
  card: { gap: sp.md, alignItems: 'flex-start' },
  tile: { width: 36, height: 36, borderRadius: rad.sm, backgroundColor: tone.live.bg },
  info: { gap: sp.xs },
});
