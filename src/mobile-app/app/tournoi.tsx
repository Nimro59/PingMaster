import { useRouter } from 'expo-router';
import { useMemo, useState } from 'react';
import { SectionList, StyleSheet, Text, View } from 'react-native';
import { PalmaresSheet } from '@/components/tournoi/PalmaresSheet';
import { ReglagesSheet } from '@/components/tournoi/ReglagesSheet';
import { TournoiRow } from '@/components/tournoi/TournoiRow';
import { IconBtn } from '@/components/ui/Btn';
import { Empty, Loader } from '@/components/ui/Empty';
import { Fab } from '@/components/ui/Fab';
import { edge } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { sp, txt } from '@/constants/theme';
import { useSession } from '@/hooks/useSession';
import { useTournois, type Reglages } from '@/hooks/useTournoi';

const OFFLINE = {
  icon: 'cloud-offline-outline',
  title: 'Serveur injoignable',
  sub: 'Tire vers le bas pour réessayer.',
} as const;

const NONE = {
  icon: 'trophy-outline',
  title: 'Aucun tournoi',
  sub: 'Les tournois du club apparaîtront ici.',
} as const;

const ORGA_SUB = 'Crée le premier tournoi du club avec le bouton +.';

export default function TournoisScreen() {
  const router = useRouter();
  const { list, isLoad, isReady, err, refresh, create, isSaving, pal } = useTournois();
  const { can } = useSession();
  const [isNew, setNew] = useState(false);
  const [isPal, setPal] = useState(false);
  const isOrga = can('entraineur');

  const sections = useMemo(
    () =>
      [
        { title: 'En cours et à venir', data: list.filter(t => t.status !== 'termine') },
        { title: 'Terminés', data: list.filter(t => t.status === 'termine') },
      ].filter(x => x.data.length),
    [list],
  );

  const onCreate = async (r: Reglages) => {
    const id = await create(r);
    if (id) router.push(`/tournoi/${id}`);
    return !!id;
  };

  const openPal = () => {
    setPal(true);
    pal.run();
  };

  const onPlayer = (joueurId: number) => {
    setPal(false);
    router.push(`/joueur/${joueurId}`);
  };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Tournois" right={<IconBtn icon="ribbon-outline" label="Palmarès" onPress={openPal} />} />
      <SectionList
        sections={sections}
        keyExtractor={t => String(t.id)}
        renderItem={({ item, index, section }) => (
          <View style={edge(index, section.data.length)}>
            <TournoiRow t={item} onPress={() => router.push(`/tournoi/${item.id}`)} />
          </View>
        )}
        renderSectionHeader={({ section }) => (
          <Text style={[txt.h2, s.sec, section === sections[0] && s.first]} accessibilityRole="header">
            {section.title}
          </Text>
        )}
        stickySectionHeadersEnabled={false}
        contentContainerStyle={s.list}
        refreshControl={pull(isLoad, () => refresh())}
        ListEmptyComponent={
          !isReady ? <Loader /> : err ? <Empty {...OFFLINE} /> : <Empty {...NONE} sub={isOrga ? ORGA_SUB : NONE.sub} />
        }
      />
      {isOrga && (
        <>
          <Fab icon="add" a11y="Nouveau tournoi" onPress={() => setNew(true)} />
          <ReglagesSheet visible={isNew} t={null} isLoad={isSaving} onSave={onCreate} onClose={() => setNew(false)} />
        </>
      )}
      <PalmaresSheet visible={isPal} pal={pal.data} err={pal.err} onPlayer={onPlayer} onClose={() => setPal(false)} />
    </Screen>
  );
}

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingBottom: 96 },
  sec: { marginTop: sp.xl, marginBottom: 10 },
  first: { marginTop: 0 },
});
