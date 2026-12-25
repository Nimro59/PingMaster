import { useRouter } from 'expo-router';
import { FlatList, StyleSheet, Text, View } from 'react-native';
import { ExerciceRow } from '@/components/exercices/ExerciceRow';
import { Chip, ChipBar } from '@/components/ui/Chip';
import { edge } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Screen } from '@/components/ui/Screen';
import { sp, txt } from '@/constants/theme';
import { FILTRES, useFiltre, useMaMain } from '@/hooks/useExercices';

export default function ExercicesScreen() {
  const router = useRouter();
  const { f, setF, list } = useFiltre();
  const { isGaucher } = useMaMain();

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Exercices" sub="À deux, en séance, ou tout seul" />
      <FlatList
        key={f}
        data={list}
        keyExtractor={e => e.cle}
        removeClippedSubviews={false}
        contentContainerStyle={s.list}
        showsVerticalScrollIndicator={false}
        ListHeaderComponent={
          <View style={s.head}>
            <ChipBar>
              {FILTRES.map(x => (
                <Chip key={x.key} label={x.label} isDot={false} isOn={f === x.key} onPress={() => setF(x.key)} />
              ))}
            </ChipBar>
          </View>
        }
        renderItem={({ item: e, index }) => (
          <View style={edge(index, list.length)}>
            <ExerciceRow e={e} isGaucher={isGaucher} onPress={() => router.push({ pathname: '/exercices/[cle]', params: { cle: e.cle } })} />
          </View>
        )}
        ListFooterComponent={
          <Text style={[txt.sub, txt.para, s.foot]}>
            Des classiques de l’entraînement, écrits pour l’application. L’entraîneur les adapte à chacun.
          </Text>
        }
      />
    </Screen>
  );
}

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl * 2 },
  head: { marginBottom: sp.lg },
  foot: { marginTop: sp.lg },
});
