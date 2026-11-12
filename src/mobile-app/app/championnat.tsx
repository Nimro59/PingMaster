import { useState } from 'react';
import { ScrollView, StyleSheet } from 'react-native';
import { EquipesTab } from '@/components/championnat/EquipesTab';
import { OfficielsTab } from '@/components/championnat/OfficielsTab';
import { ReglesTab } from '@/components/championnat/ReglesTab';
import { StatutsTab } from '@/components/championnat/StatutsTab';
import { Empty } from '@/components/ui/Empty';
import { Header } from '@/components/ui/Header';
import { Screen } from '@/components/ui/Screen';
import { Segmented } from '@/components/ui/Segmented';
import { sp } from '@/constants/theme';
import { useSession } from '@/hooks/useSession';

type Tab = 'equipes' | 'regles' | 'officiels' | 'statuts';

const TABS: { key: Tab; label: string }[] = [
  { key: 'equipes', label: 'Équipes' },
  { key: 'regles', label: 'Règles' },
  { key: 'officiels', label: 'Officiels' },
  { key: 'statuts', label: 'Statuts' },
];

export default function ChampionnatScreen() {
  const { club, can } = useSession();
  const [tab, setTab] = useState<Tab>('equipes');

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back caption={club?.nom ?? 'Mon club'} title="Championnat">
        <Segmented opts={TABS} value={tab} onChange={setTab} />
      </Header>
      <ScrollView contentContainerStyle={s.body} keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false}>
        {!can('bureau') ? (
          <Empty icon="lock-closed-outline" title="Réservé au bureau" sub="La gestion du championnat est l’affaire du bureau." />
        ) : tab === 'equipes' ? (
          <EquipesTab />
        ) : tab === 'regles' ? (
          <ReglesTab />
        ) : tab === 'officiels' ? (
          <OfficielsTab />
        ) : (
          <StatutsTab />
        )}
      </ScrollView>
    </Screen>
  );
}

const s = StyleSheet.create({ body: { padding: sp.lg, paddingTop: 0, paddingBottom: sp.xxl * 2 } });
