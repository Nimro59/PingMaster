import { StyleSheet, Text } from 'react-native';
import { Card } from '@/components/ui/Card';
import { sp, txt } from '@/constants/theme';
import type { CritAccueil } from '@/types';
import { critPlace, tourDates } from '@/utils/fmt';

const MAX_NOMS = 4;

// Home: next tour of the critérium fédéral and the club's places at the last one (from the server cache only).
export function CritCard({ c, onPress }: { c: CritAccueil; onPress: () => void }) {
  const d = c.dernier;
  const noms = d?.joueurs.slice(0, MAX_NOMS).map(j => `${j.nom} ${critPlace(j.rang).toLowerCase()}`) ?? [];
  const reste = (d?.joueurs.length ?? 0) - noms.length;
  return (
    <Card onPress={onPress} style={s.card}>
      {!!c.prochain && (
        <>
          <Text style={txt.h3}>Prochain tour : tour {c.prochain.tour}</Text>
          <Text style={[txt.sub, txt.num]}>{tourDates(c.prochain.dates)}</Text>
        </>
      )}
      {!!d && (
        <Text style={[txt.sub, txt.num]} numberOfLines={2}>
          Au tour {d.tour} : {noms.join(', ')}
          {reste > 0 ? ` et ${reste} autre${reste > 1 ? 's' : ''}` : ''}
        </Text>
      )}
    </Card>
  );
}

const s = StyleSheet.create({ card: { gap: sp.xxs } });
