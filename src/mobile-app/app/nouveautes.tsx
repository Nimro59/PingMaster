import { ScrollView, StyleSheet } from 'react-native';
import { Items } from '@/components/club/NewsSheet';
import { Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Screen } from '@/components/ui/Screen';
import { NOUVEAUTES } from '@/constants/nouveautes';
import { sp } from '@/constants/theme';

export default function NouveautesScreen() {
  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Nouveautés" />
      <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false}>
        {NOUVEAUTES.map(n => (
          <Section key={n.cle} title={n.titre} sub={n.date}>
            <Items n={n} />
          </Section>
        ))}
      </ScrollView>
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl, gap: sp.xxl },
});
