import { useRouter } from 'expo-router';
import { StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { List, Row, Section } from '@/components/ui/Group';
import { exerciceDe } from '@/constants/exercices';
import { sp, txt } from '@/constants/theme';
import { duree, total } from '@/hooks/useExercices';
import type { LigneProgramme } from '@/types';

type Props = { id: number; lignes: LigneProgramme[]; isCoach: boolean };

// What the session will be made of; each drill opens its drawing, to do again later.
export function Programme({ id, lignes, isCoach }: Props) {
  const router = useRouter();
  if (!lignes.length && !isCoach) return null;
  return (
    <Section title="Au programme" sub={lignes.length ? duree(total(lignes)) : undefined}>
      {lignes.length ? (
        <List isFull>
          {lignes.map((x, i) => {
            const e = exerciceDe(x.cle);
            return (
              <Row
                key={`${x.cle ?? x.nom}-${i}`}
                label={x.nom}
                sub={e?.but}
                right={
                  <View style={s.min}>
                    <Text style={[txt.sub, txt.num]}>{x.minutes} min</Text>
                  </View>
                }
                onPress={x.cle ? () => router.push({ pathname: '/exercices/[cle]', params: { cle: x.cle ?? '', nom: x.nom } }) : undefined}
              />
            );
          })}
        </List>
      ) : (
        <Text style={[txt.sub, txt.para]}>Choisis les exercices de la séance : ton groupe les verra avant de venir, et pourra les refaire.</Text>
      )}
      {isCoach && (
        <Btn
          label={lignes.length ? 'Modifier le programme' : 'Préparer la séance'}
          variant="secondary"
          onPress={() => router.push({ pathname: '/seance/programme/[id]', params: { id: String(id) } })}
        />
      )}
    </Section>
  );
}

const s = StyleSheet.create({ min: { paddingLeft: sp.sm } });
