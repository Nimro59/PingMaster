import { useLocalSearchParams, useRouter } from 'expo-router';
import { useState } from 'react';
import { FlatList, ScrollView, StyleSheet, Text, View } from 'react-native';
import Animated, { FadeIn } from 'react-native-reanimated';
import { Classement } from '@/components/tournoi/Classement';
import { Inscrits } from '@/components/tournoi/Inscrits';
import { PoolCard } from '@/components/tournoi/PoolCard';
import { ReglagesSheet } from '@/components/tournoi/ReglagesSheet';
import { ScoreModal } from '@/components/tournoi/ScoreModal';
import { TableauView } from '@/components/tournoi/TableauView';
import { TablesView } from '@/components/tournoi/TablesView';
import { StatusBadge } from '@/components/tournoi/TournoiCard';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Empty, Loader } from '@/components/ui/Empty';
import { Header } from '@/components/ui/Header';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { Segmented, type SegOpt } from '@/components/ui/Segmented';
import { gs, sp, txt } from '@/constants/theme';
import { useSession } from '@/hooks/useSession';
import { hasBye, played, TAB_OF, useTournoi, type ScoreIn, type Tab } from '@/hooks/useTournoi';
import type { Match } from '@/types';
import { plural } from '@/utils/fmt';

export default function TournoiScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const { can } = useSession();
  const isOrga = can('entraineur');
  const T = useTournoi(Number(id));
  const { d, isLoad, isReady, err, retry, isRefresh, reload, busy } = T;
  const [tab, setTab] = useState<Tab | null>(null);
  const [match, setMatch] = useState<Match | null>(null);
  const [isScore, setScore] = useState(false);
  const [isEdit, setEdit] = useState(false);

  if (!d) {
    return (
      <Screen edges={['top', 'bottom']}>
        <Header back caption="Tournois" title="Tournoi" />
        {!isReady || isLoad ? (
          <Loader />
        ) : (
          <Empty
            icon="cloud-offline-outline"
            title="Chargement impossible"
            sub={err ?? undefined}
            action={<Btn label="Réessayer" icon="refresh" variant="secondary" onPress={retry} />}
          />
        )}
      </Screen>
    );
  }

  const t = d.tournoi;
  const isOver = t.status === 'termine';
  const pick = tab ?? TAB_OF[t.status];
  const cur: Tab = pick === 'tables' && isOver ? 'classement' : pick === 'classement' && !isOver ? 'tables' : pick;
  const opts: SegOpt<Tab>[] = [
    { key: 'inscrits', label: 'Inscrits', count: d.inscrits.length },
    { key: 'poules', label: 'Poules', disabled: t.status === 'inscription' },
    { key: 'tableau', label: 'Tableau', disabled: !d.tableaux.length },
    isOver ? { key: 'classement', label: 'Classement' } : { key: 'tables', label: 'Tables', disabled: t.status === 'inscription' },
  ];
  const pools = d.poules.flatMap(p => p.matchs);
  const refresher = pull(isRefresh, reload);

  const canEdit = (m: Match) =>
    isOrga &&
    !hasBye(m) &&
    (m.poule === 'Tableau' || m.poule === 'Consolante' ? t.status === 'tableau' || isOver : t.status === 'poules');

  const openScore = (m: Match) => {
    if (!canEdit(m)) return;
    setMatch(m);
    setScore(true);
  };

  const onScore = async (s: ScoreIn) => {
    if (match && (await T.score(match.id, s))) setScore(false);
  };

  const onLive = (m: Match) => router.push({ pathname: '/scoreboard', params: { j1: m.j1, j2: m.j2, tm: String(m.id) } });

  const step = async (fn: () => Promise<boolean>) => {
    if (await fn()) setTab(null);
  };

  const onDelete = async () => {
    if (await T.remove()) {
      setEdit(false);
      router.back();
    }
  };

  const closeBar =
    t.status === 'poules' ? (
      <View style={s.foot}>
        <Text style={[txt.caption, txt.num, s.mid]}>
          {played(pools)}/{pools.length} matchs de poule joués
        </Text>
        {isOrga && (
          <Btn
            label="Générer le tableau final"
            icon="git-network-outline"
            size="lg"
            onPress={() => step(T.closePools)}
            isLoad={busy === 'close'}
            disabled={played(pools) < pools.length}
          />
        )}
      </View>
    ) : null;

  const body = () => {
    if (cur === 'inscrits') {
      return (
        <Inscrits
          t={t}
          parts={d.inscrits}
          isOrga={isOrga}
          isAdd={busy === 'add'}
          isGen={busy === 'gen'}
          onAdd={T.register}
          onRemove={T.unregister}
          onLaunch={() => step(T.launch)}
          refresh={refresher}
        />
      );
    }
    if (cur === 'poules') {
      return (
        <FlatList
          data={d.poules}
          keyExtractor={p => p.lettre}
          renderItem={({ item }) => <PoolCard poule={item} onMatch={isOrga && t.status === 'poules' ? openScore : undefined} />}
          contentContainerStyle={s.body}
          refreshControl={refresher}
          ListEmptyComponent={<Empty icon="grid-outline" title="Aucune poule" sub="Aucun joueur n’a été réparti." />}
          ListFooterComponent={closeBar}
        />
      );
    }
    if (cur === 'tableau') {
      return (
        <ScrollView refreshControl={refresher} contentContainerStyle={s.bracket}>
          <TableauView tableaux={d.tableaux} isPlaces={t.places} onMatch={isOrga ? openScore : undefined} />
        </ScrollView>
      );
    }
    if (cur === 'classement') return <Classement d={d} refresh={refresher} />;
    return (
      <TablesView
        d={d}
        isOrga={isOrga}
        onScore={openScore}
        onLive={onLive}
        onRelease={m => T.table(m, null)}
        onCall={(m, num) => T.table(m, num)}
        refresh={refresher}
        foot={closeBar}
      />
    );
  };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header
        back
        title={t.nom}
        caption={
          <View style={[gs.row, s.meta]}>
            <StatusBadge status={t.status} />
            <Text style={[txt.caption, txt.num]} numberOfLines={1}>
              {plural(t.nb_tables, 'table')}
            </Text>
          </View>
        }
        right={isOrga ? <IconBtn icon="settings-outline" label="Réglages du tournoi" onPress={() => setEdit(true)} /> : undefined}
      >
        <Segmented opts={opts} value={cur} onChange={setTab} />
      </Header>
      <Animated.View key={cur} entering={FadeIn.duration(180)} style={gs.fill}>
        {body()}
      </Animated.View>
      <ScoreModal
        match={match}
        manches={t.manches}
        detail={t.detail}
        visible={isScore}
        isLoad={busy === 'score'}
        onClose={() => setScore(false)}
        onSubmit={onScore}
      />
      {isOrga && (
        <ReglagesSheet
          visible={isEdit}
          t={t}
          isLoad={busy === 'save'}
          onSave={T.save}
          onDelete={onDelete}
          onClose={() => setEdit(false)}
        />
      )}
    </Screen>
  );
}

const s = StyleSheet.create({
  meta: { gap: sp.sm, marginBottom: sp.xs },
  body: { padding: sp.lg, gap: sp.lg, paddingBottom: sp.xxl },
  bracket: { paddingTop: sp.lg, paddingBottom: sp.xxl },
  foot: { gap: sp.md, paddingTop: sp.sm },
  mid: { textAlign: 'center' },
});
