import { useRouter } from 'expo-router';
import { useMemo, useState } from 'react';
import { SectionList, StyleSheet, Text } from 'react-native';
import { PalmaresSheet } from '@/components/tournoi/PalmaresSheet';
import { ReglagesSheet } from '@/components/tournoi/ReglagesSheet';
import { TournoiCard } from '@/components/tournoi/TournoiCard';
import { IconBtn } from '@/components/ui/Btn';
import { Empty, Loader } from '@/components/ui/Empty';
import { Fab } from '@/components/ui/Fab';
import { Header } from '@/components/ui/Header';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { sp, txt } from '@/constants/theme';
import { useSession } from '@/hooks/useSession';
import { useTournois, type Reglages } from '@/hooks/useTournoi';

const OFFLINE = {
  icon: 'cloud-offline-outline',
  title: 'Serveur injoignable',
  sub: 'Tirez vers le bas pour réessayer.',
} as const;

const NONE = {
  icon: 'trophy-outline',
  title: 'Aucun tournoi',
  sub: 'Les tournois du club apparaîtront ici.',
} as const;

const ORGA_SUB = 'Créez le premier tournoi du club avec le bouton +.';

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
      <Header
        back
        caption="Compétitions"
        title="Tournois"
        right={<IconBtn icon="ribbon-outline" label="Palmarès" onPress={openPal} />}
      />
      <SectionList
        sections={sections}
        keyExtractor={t => String(t.id)}
        renderItem={({ item }) => <TournoiCard t={item} onPress={() => router.push(`/tournoi/${item.id}`)} />}
        renderSectionHeader={({ section }) => <Text style={[txt.caption, s.sec]}>{section.title}</Text>}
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
  list: { paddingHorizontal: sp.lg, paddingTop: sp.xs, paddingBottom: 96, gap: sp.md },
  sec: { marginTop: sp.sm },
});
