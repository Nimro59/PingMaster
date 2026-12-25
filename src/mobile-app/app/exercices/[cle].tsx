import { Ionicons } from '@expo/vector-icons';
import { useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { Echange } from '@/components/exercices/Echange';
import { SeanceSheet } from '@/components/exercices/SeanceSheet';
import { Btn } from '@/components/ui/Btn';
import { Empty } from '@/components/ui/Empty';
import { Group, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Screen } from '@/components/ui/Screen';
import { exerciceDe } from '@/constants/exercices';
import { C, gs, sp, txt } from '@/constants/theme';
import { niveauLabel, themeLabel, useMaMain } from '@/hooks/useExercices';
import { useSession } from '@/hooks/useSession';

export default function ExerciceScreen() {
  const { cle, nom } = useLocalSearchParams<{ cle: string; nom?: string }>();
  const { can } = useSession();
  const { isGaucher, setGaucher } = useMaMain();
  const [isPick, setPick] = useState(false);
  const e = exerciceDe(cle);

  if (!e) {
    return (
      <Screen edges={['top', 'bottom']}>
        <Header back title={nom || 'Exercice'} />
        <Empty icon="tennisball-outline" title="Exercice inconnu" sub="Mets l’application à jour : il est peut-être plus récent qu’elle." />
      </Screen>
    );
  }

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title={e.nom} sub={`${themeLabel(e)}, ${niveauLabel(e)}, ${e.minutes} min`} />
      <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false}>
        <Text style={[txt.body, txt.para]}>{e.but}</Text>
        {!!e.coups && <Echange e={e} isGaucher={isGaucher} onMain={setGaucher} />}
        <Section title={e.coups ? 'Pour bien le faire' : 'Comment faire'}>
          <View style={s.conseils}>
            {e.conseils.map(c => (
              <View key={c} style={[gs.row, s.conseil]}>
                <Ionicons name="checkmark" size={18} color={C.textSub} />
                <Text style={[txt.body, txt.para, gs.fill]}>{c}</Text>
              </View>
            ))}
          </View>
        </Section>
        {(!!e.moins || !!e.plus) && (
          <Group title="Trop dur, trop facile ?">
            {!!e.moins && <Row icon="remove-circle-outline" label="Plus facile" sub={e.moins} />}
            {!!e.plus && <Row icon="add-circle-outline" label="Plus difficile" sub={e.plus} />}
          </Group>
        )}
        {can('entraineur') && <Btn label="Mettre au programme d’une séance" onPress={() => setPick(true)} />}
      </ScrollView>
      <SeanceSheet visible={isPick} e={e} onClose={() => setPick(false)} />
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl * 2, gap: sp.xl },
  conseils: { gap: sp.md },
  conseil: { gap: sp.sm, alignItems: 'flex-start' },
});
