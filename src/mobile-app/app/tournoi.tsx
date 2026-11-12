import { useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { BackHandler, FlatList, ScrollView, StyleSheet, Text, View } from 'react-native';
import Animated, { FadeIn } from 'react-native-reanimated';
import { BracketView } from '@/components/tournoi/BracketView';
import { CreateSheet } from '@/components/tournoi/CreateSheet';
import { Inscrits } from '@/components/tournoi/Inscrits';
import { PoolCard } from '@/components/tournoi/PoolCard';
import { ScoreModal } from '@/components/tournoi/ScoreModal';
import { StatusBadge, TournoiCard } from '@/components/tournoi/TournoiCard';
import { Btn } from '@/components/ui/Btn';
import { Empty, Loader } from '@/components/ui/Empty';
import { Fab } from '@/components/ui/Fab';
import { Header } from '@/components/ui/Header';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { Segmented, type SegOpt } from '@/components/ui/Segmented';
import { gs, sp, txt } from '@/constants/theme';
import { useSession } from '@/hooks/useSession';
import { hasBye, played, poolKeys, poolMatchs, useTournoi, useTournois, type Tab } from '@/hooks/useTournoi';
import type { Match, Tournoi } from '@/types';
import { plural } from '@/utils/fmt';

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

export default function TournoiScreen() {
  const { list, isLoad, isReady, err, refresh, create, isSaving } = useTournois();
  const { can } = useSession();
  const [sel, setSel] = useState<Tournoi | null>(null);
  const [isNew, setNew] = useState(false);
  const isOrga = can('entraineur');

  const back = useCallback(() => {
    setSel(null);
    refresh(true);
  }, [refresh]);

  if (sel) return <Detail key={sel.id} t={sel} isOrga={isOrga} onBack={back} />;

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back caption="Compétitions" title="Tournois" />
      <FlatList
        data={list}
        keyExtractor={t => String(t.id)}
        renderItem={({ item }) => <TournoiCard t={item} onPress={() => setSel(item)} />}
        contentContainerStyle={s.list}
        refreshControl={pull(isLoad, () => refresh())}
        ListEmptyComponent={
          !isReady ? <Loader /> : err ? <Empty {...OFFLINE} /> : <Empty {...NONE} sub={isOrga ? ORGA_SUB : NONE.sub} />
        }
      />
      {isOrga && (
        <>
          <Fab icon="add" a11y="Nouveau tournoi" onPress={() => setNew(true)} />
          <CreateSheet visible={isNew} isLoad={isSaving} onClose={() => setNew(false)} onSubmit={create} />
        </>
      )}
    </Screen>
  );
}

function Detail({ t, isOrga, onBack }: { t: Tournoi; isOrga: boolean; onBack: () => void }) {
  const {
    status,
    tab,
    show,
    parts,
    poules,
    isLoad,
    err,
    retry,
    isRefresh,
    reload,
    busy,
    addGuest,
    addMember,
    launch,
    closePools,
    updScore,
  } = useTournoi(t);
  const [match, setMatch] = useState<Match | null>(null);
  const [isScore, setScore] = useState(false);

  useFocusEffect(
    useCallback(() => {
      const sub = BackHandler.addEventListener('hardwareBackPress', () => {
        onBack();
        return true;
      });
      return () => sub.remove();
    }, [onBack]),
  );

  const openScore = (m: Match) => {
    if (hasBye(m)) return;
    setMatch(m);
    setScore(true);
  };

  const onScore = async (s1: number, s2: number) => {
    if (match && (await updScore(match.id, s1, s2))) setScore(false);
  };

  const opts: SegOpt<Tab>[] = [
    { key: 'inscrits', label: 'Inscrits', count: parts?.length },
    { key: 'poules', label: 'Poules', disabled: status === 'inscription' },
    { key: 'tableau', label: 'Tableau', disabled: status !== 'tableau' && status !== 'termine' },
  ];

  const refresher = pull(isRefresh, reload);
  const wait = <Wait isLoad={isLoad} err={err} onRetry={retry} />;

  const body = () => {
    if (tab === 'inscrits') {
      if (!parts) return wait;
      return (
        <Inscrits
          parts={parts}
          isOpen={status === 'inscription'}
          isOrga={isOrga}
          isAdd={busy === 'add'}
          isGen={busy === 'gen'}
          onMember={addMember}
          onGuest={addGuest}
          onLaunch={launch}
          refresh={refresher}
        />
      );
    }
    if (!poules) return wait;
    if (tab === 'poules') {
      const all = poolMatchs(poules);
      return (
        <FlatList
          data={poolKeys(poules)}
          keyExtractor={k => k}
          renderItem={({ item }) => (
            <PoolCard
              letter={item}
              poule={poules[item]}
              onMatch={isOrga && status === 'poules' ? openScore : undefined}
            />
          )}
          contentContainerStyle={s.body}
          refreshControl={refresher}
          ListEmptyComponent={<Empty icon="grid-outline" title="Aucune poule" sub="Aucun joueur n’a été réparti." />}
          ListFooterComponent={
            status === 'poules' ? (
              <View style={s.foot}>
                <Text style={[txt.caption, txt.num, s.mid]}>
                  {played(all)}/{all.length} matchs joués
                </Text>
                {isOrga && (
                  <Btn
                    label="Générer le tableau final"
                    icon="git-network-outline"
                    size="lg"
                    onPress={closePools}
                    isLoad={busy === 'close'}
                  />
                )}
              </View>
            ) : null
          }
        />
      );
    }
    if (poules.Tableau) {
      return (
        <ScrollView refreshControl={refresher} contentContainerStyle={s.bracket}>
          <BracketView matchs={poules.Tableau.matchs} onMatch={isOrga ? openScore : undefined} />
        </ScrollView>
      );
    }
    if (isLoad || err) return wait;
    return (
      <Empty
        icon="git-network-outline"
        title="Tableau indisponible"
        sub="Le tableau final n’a pas encore été généré."
      />
    );
  };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header
        back
        onBack={onBack}
        title={t.nom}
        caption={
          <View style={[gs.row, s.meta]}>
            <StatusBadge status={status} />
            <Text style={[txt.caption, txt.num]} numberOfLines={1}>
              {plural(t.nb_tables, 'table')}
            </Text>
          </View>
        }
      >
        <Segmented opts={opts} value={tab} onChange={show} />
      </Header>
      <Animated.View key={tab} entering={FadeIn.duration(180)} style={gs.fill}>
        {body()}
      </Animated.View>
      <ScoreModal
        match={match}
        visible={isScore}
        isLoad={busy === 'score'}
        onClose={() => setScore(false)}
        onSubmit={onScore}
      />
    </Screen>
  );
}

function Wait({ isLoad, err, onRetry }: { isLoad: boolean; err: string | null; onRetry: () => void }) {
  if (isLoad || !err) return <Loader />;
  return (
    <Empty
      icon="cloud-offline-outline"
      title="Chargement impossible"
      sub={err}
      action={<Btn label="Réessayer" icon="refresh" variant="secondary" onPress={onRetry} />}
    />
  );
}

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingTop: sp.xs, paddingBottom: 96, gap: sp.md },
  meta: { gap: sp.sm, marginBottom: sp.xs },
  body: { padding: sp.lg, gap: sp.lg, paddingBottom: sp.xxl },
  bracket: { paddingTop: sp.lg, paddingBottom: sp.xxl },
  foot: { gap: sp.md, paddingTop: sp.sm },
  mid: { textAlign: 'center' },
});
