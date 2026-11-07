import { useRouter } from 'expo-router';
import { useMemo, useState } from 'react';
import { FlatList, StyleSheet, View } from 'react-native';
import { CheckInCard } from '@/components/club/CheckInCard';
import { EventRow } from '@/components/club/EventRow';
import { IdentitySheet } from '@/components/club/IdentitySheet';
import { NextEvent } from '@/components/club/NextEvent';
import { PostCard } from '@/components/club/PostCard';
import { ServerStatus } from '@/components/club/ServerStatus';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Empty, Loader } from '@/components/ui/Empty';
import { Fab } from '@/components/ui/Fab';
import { Header } from '@/components/ui/Header';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { Segmented } from '@/components/ui/Segmented';
import { sp } from '@/constants/theme';
import { useCheckIn } from '@/hooks/useCheckIn';
import { useFeed, type Agenda } from '@/hooks/useFeed';
import { useServer } from '@/hooks/useServer';
import { useSession } from '@/hooks/useSession';
import type { Post } from '@/types';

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
  const { isDone, nbDone, isPick, checkIn, send, closePick } = useCheckIn(liens);
  const [tab, setTab] = useState<Tab>('feed');

  const isCoach = can('entraineur');
  const isPending = !!moi?.joueurs.some(l => l.statut === 'en_attente');
  const isFeed = tab === 'feed';

  const rows = useMemo<Row[]>(
    () =>
      isFeed
        ? posts.map(post => ({ key: `p${post.id}`, post }))
        : agenda.map(evt => ({ key: `e${evt.id}`, evt })),
    [isFeed, posts, agenda],
  );

  const onRefresh = () => {
    ping();
    reload();
    refresh();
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
        data={rows}
        keyExtractor={r => r.key}
        renderItem={({ item }) => ('post' in item ? <PostCard post={item.post} /> : <EventRow evt={item.evt} />)}
        ItemSeparatorComponent={Gap}
        ListHeaderComponent={
          <View style={s.head}>
            <CheckInCard
              liens={liens}
              nbDone={nbDone}
              isPending={isPending}
              onPress={checkIn}
              onLink={() => router.push('/qui')}
            />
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
      <IdentitySheet visible={isPick} liens={liens} isDone={isDone} onCheck={send} onClose={closePick} />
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
