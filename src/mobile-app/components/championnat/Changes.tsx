import { StyleSheet, Text } from 'react-native';
import { Card } from '@/components/ui/Card';
import { sp, txt } from '@/constants/theme';
import type { SyncLigne } from '@/types';
import { ddmm, plural } from '@/utils/fmt';

type Props = { nouvelles: SyncLigne[]; modifiees: SyncLigne[]; inchangees: number };

const MAX = 40;

const quand = (l: SyncLigne) => `J${l.journee}, ${ddmm(l.date)}${l.heure ? ` à ${l.heure}` : ''}`;

// What an update of the calendar would change, shown before it is applied.
export function Changes({ nouvelles, modifiees, inchangees }: Props) {
  return (
    <Card style={s.sum}>
      <Text style={[txt.h3, txt.num]}>
        {plural(nouvelles.length, 'nouvelle rencontre', 'nouvelles rencontres')}, {plural(modifiees.length, 'modifiée')},{' '}
        {plural(inchangees, 'inchangée')}
      </Text>
      {[...nouvelles, ...modifiees].slice(0, MAX).map((l, i) => (
        <Text key={`${l.equipe}-${l.journee}-${i}`} style={[txt.sub, txt.num]} numberOfLines={1}>
          {l.equipe}, {quand(l)}, {l.domicile ? 'reçoit' : 'va à'} {l.adversaire}
        </Text>
      ))}
    </Card>
  );
}

const s = StyleSheet.create({ sum: { gap: sp.xs } });
