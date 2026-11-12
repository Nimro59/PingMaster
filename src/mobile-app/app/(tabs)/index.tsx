import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useMemo, useRef, useState } from 'react';
import { FlatList, StyleSheet, View } from 'react-native';
import { EventRow } from '@/components/club/EventRow';
import { IdentitySheet } from '@/components/club/IdentitySheet';
import { NextEvent } from '@/components/club/NextEvent';
import { NotifCard } from '@/components/club/NotifCard';
import { PostCard } from '@/components/club/PostCard';
import { SeanceCard } from '@/components/club/SeanceCard';
import { ServerStatus } from '@/components/club/ServerStatus';
import { HomeChamp } from '@/components/equipes/HomeChamp';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Empty, Loader } from '@/components/ui/Empty';
import { Fab } from '@/components/ui/Fab';
import { Header } from '@/components/ui/Header';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { Segmented } from '@/components/ui/Segmented';
import { sp } from '@/constants/theme';
import { useCheckIn } from '@/hooks/useCheckIn';
import { useFeed, usePublish, type Agenda } from '@/hooks/useFeed';
import { useServer } from '@/hooks/useServer';
import { useSession } from '@/hooks/useSession';
import type { Post } from '@/types';
import { ask, tell } from '@/utils/ask';

type Tab = 'feed' | 'agenda';
type Row = { key: string; post: Post } | { key: string; evt: Agenda };

const EMPTY = {
  feed: {
    icon: 'megaphone-outline',
    title: 'Aucune annonce pour le moment.',
    sub: 'Les annonces du club apparaîtront ici.',
  },
  agenda: {
    icon: 'calendar-outline',
    title: 'Aucun événement prévu.',
    sub: 'Les entraînements, matchs et réunions du club apparaîtront ici.',
  },
} as const;

const COACH_SUB = 'Ajoutez un entraînement, un match ou une réunion avec le bouton +.';

const Gap = () => <View style={s.gap} />;

export default function Home() {
  const router = useRouter();
  const { club, moi, liens, can, refresh } = useSession();
  const { srv, ping } = useServer();
  const { posts, agenda, next, isRefresh, status, reload } = useFeed();
  const chk = useCheckIn();
  const [tab, setTab] = useState<Tab>('feed');
  const { delPost } = usePublish();
  const { tab: toTab, post: toPost, evt: toEvt } = useLocalSearchParams<{ tab?: string; post?: string; evt?: string }>();
  const [hot, setHot] = useState<string | null>(null);
  const list = useRef<FlatList<Row>>(null);

  const isCoach = can('entraineur');
  const isBureau = can('bureau');
  const isMine = (auteurId?: number | null) => isBureau || (isCoach && !!auteurId && auteurId === moi?.id);
  const isPending = !!moi?.joueurs.some(l => l.statut === 'en_attente');
  const isFeed = tab === 'feed';

  const rows = useMemo<Row[]>(
    () =>
      isFeed
        ? posts.map(post => ({ key: `p${post.id}`, post }))
        : agenda.map(evt => ({ key: `e${evt.id}`, evt })),
    [isFeed, posts, agenda],
  );

  // Link of a tapped notification (/?tab=feed&post=N): switch tab, reload, then highlight the item.
  useEffect(() => {
    if (toTab !== 'feed' && toTab !== 'agenda') return;
    setTab(toTab);
    router.setParams({ tab: undefined, post: undefined, evt: undefined });
    reload(true).then(() => setHot(toPost ? `p${toPost}` : toEvt ? `e${toEvt}` : null));
  }, [toTab, toPost, toEvt, router, reload]);

  useEffect(() => {
    if (!hot) return;
    const i = rows.findIndex(r => r.key === hot);
    if (i < 0) {
      setHot(null);
      tell('Introuvable', hot.startsWith('p') ? 'Cette annonce n’existe plus.' : 'Cet événement n’existe plus.');
      return;
    }
    list.current?.scrollToIndex({ index: i, viewPosition: 0.2 });
    const id = setTimeout(() => setHot(null), 4000);
    return () => clearTimeout(id);
  }, [hot, rows]);

  const onDelPost = async (p: Post) => {
    if (!(await ask('Supprimer l’annonce ?', 'Elle disparaît pour tout le club.', 'Supprimer', true))) return;
    if (await delPost(p.id)) reload(true);
  };

  const onRefresh = () => {
    ping();
    reload();
    refresh();
    chk.reload(true);
  };

  return (
    <Screen>
      <Header
        caption={<ServerStatus srv={srv} />}
        title={club?.nom ?? 'PingMaster'}
        right={
          <>
            <IconBtn icon="radio-outline" label="Live" onPress={() => router.push('/scoreboard')} />
            <IconBtn icon="chatbubbles-outline" label="Discussion" onPress={() => router.push('/chat')} />
          </>
        }
      />
      <FlatList
        ref={list}
        data={rows}
        keyExtractor={r => r.key}
        renderItem={({ item }) =>
          'post' in item ? (
            <PostCard
              post={item.post}
              isHot={hot === item.key}
              onDelete={isMine(item.post.auteur_id) ? () => onDelPost(item.post) : undefined}
            />
          ) : (
            <EventRow
              evt={item.evt}
              isHot={hot === item.key}
              onPress={
                isMine(item.evt.auteur_id)
                  ? () => router.push({ pathname: '/modal', params: { kind: 'event', id: String(item.evt.id) } })
                  : undefined
              }
            />
          )
        }
        onScrollToIndexFailed={() => {}}
        ItemSeparatorComponent={Gap}
        ListHeaderComponent={
          <View style={s.head}>
            <NotifCard />
            <SeanceCard
              liens={liens}
              isPending={isPending}
              inscrit={chk.inscrit}
              isReady={chk.isReady}
              cible={chk.cible}
              phase={chk.phase}
              isDone={chk.isDone}
              isBusy={chk.busy !== null}
              onCheck={chk.checkIn}
              onOpen={id => router.push({ pathname: '/seance/[id]', params: { id: String(id) } })}
              onLink={() => router.push('/qui')}
            />
            <HomeChamp />
            {!!next && <NextEvent evt={next} />}
            <Segmented
              opts={[
                { key: 'feed', label: 'Actualités', count: posts.length },
                { key: 'agenda', label: 'Agenda', count: agenda.length },
              ]}
              value={tab}
              onChange={setTab}
            />
          </View>
        }
        ListEmptyComponent={<ListState tab={tab} isCoach={isCoach} {...status[tab]} onRetry={onRefresh} />}
        contentContainerStyle={s.list}
        showsVerticalScrollIndicator={false}
        refreshControl={pull(isRefresh, onRefresh)}
      />
      {isCoach && (
        <Fab
          icon="add"
          a11y={isFeed ? 'Nouvelle annonce' : 'Nouvel événement'}
          onPress={() => router.push({ pathname: '/modal', params: { kind: isFeed ? 'post' : 'event' } })}
        />
      )}
      <IdentitySheet
        visible={chk.isPick}
        mes={chk.cible?.mes ?? []}
        busy={chk.busy}
        onCheck={chk.send}
        onClose={chk.closePick}
      />
    </Screen>
  );
}

type StateProps = { tab: Tab; isCoach: boolean; isReady: boolean; err: string | null; onRetry: () => void };

function ListState({ tab, isCoach, isReady, err, onRetry }: StateProps) {
  if (!isReady) return <Loader />;
  if (err) {
    return (
      <Empty
        icon="cloud-offline-outline"
        title="Chargement impossible"
        sub={err}
        action={<Btn label="Réessayer" icon="refresh" variant="secondary" onPress={onRetry} />}
      />
    );
  }
  const empty = EMPTY[tab];
  return <Empty {...empty} sub={isCoach && tab === 'agenda' ? COACH_SUB : empty.sub} />;
}

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl * 3 },
  head: { gap: sp.lg, marginBottom: sp.md },
  gap: { height: sp.md },
});
