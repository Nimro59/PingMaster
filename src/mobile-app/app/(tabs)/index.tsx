import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useMemo, useRef, useState } from 'react';
import { FlatList, StyleSheet, View } from 'react-native';
import { EventRow } from '@/components/club/EventRow';
import { EventSheet } from '@/components/club/EventSheet';
import { IdentitySheet } from '@/components/club/IdentitySheet';
import { NewsSheet } from '@/components/club/NewsSheet';
import { NextEvent } from '@/components/club/NextEvent';
import { InstallCard } from '@/components/club/InstallCard';
import { NotifCard } from '@/components/club/NotifCard';
import { PointsCard } from '@/components/club/PointsCard';
import { PostCard } from '@/components/club/PostCard';
import { SalleCard } from '@/components/club/SalleCard';
import { SeanceCard } from '@/components/club/SeanceCard';
import { ServerStatus } from '@/components/club/ServerStatus';
import { CritCard } from '@/components/criterium/CritCard';
import { HomeChamp } from '@/components/equipes/HomeChamp';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Chip, Chips } from '@/components/ui/Chip';
import { Empty, Loader } from '@/components/ui/Empty';
import { Fab } from '@/components/ui/Fab';
import { Group, Row } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { Segmented } from '@/components/ui/Segmented';
import { Sheet } from '@/components/ui/Sheet';
import { C, rad, sp, tone, type Tone } from '@/constants/theme';
import { useAccueil } from '@/hooks/useAccueil';
import { useCheckIn } from '@/hooks/useCheckIn';
import { POST_TYPES, postCat, useFeed, usePublish, type Agenda } from '@/hooks/useFeed';
import { useServer } from '@/hooks/useServer';
import { useSession } from '@/hooks/useSession';
import type { Accueil, IconName, Post, Rsvp } from '@/types';
import { ask, tell } from '@/utils/ask';
import { plural } from '@/utils/fmt';

type Tab = 'feed' | 'agenda';
type Cat = 'tous' | (typeof POST_TYPES)[number]['key'];
type Item = { key: string; post: Post } | { key: string; evt: Agenda };
type Todo = { key: string; icon: IconName; t: Tone; label: string; sub: string; onPress: () => void };

const EMPTY = {
  feed: {
    icon: 'megaphone-outline',
    title: 'Aucune annonce pour le moment.',
    sub: 'Les annonces du club apparaîtront ici.',
  },
  agenda: {
    icon: 'calendar-outline',
    title: 'Aucun événement prévu.',
    sub: 'Les entraînements, matchs, AG, repas et stages du club apparaîtront ici.',
  },
} as const;

const COACH_SUB = 'Ajoutez un entraînement, un match, une AG ou un repas avec le bouton +.';
const CATS: { key: Cat; label: string; tone: Tone }[] = [{ key: 'tous', label: 'Tout', tone: 'muted' }, ...POST_TYPES];

const Gap = () => <View style={s.gap} />;

export default function Home() {
  const router = useRouter();
  const { club, moi, liens, can, refresh } = useSession();
  const { srv, ping } = useServer();
  const { posts, agenda, next, isRefresh, status, reload, markRead } = useFeed();
  const { acc, reload: reloadAcc, busy, setDispo } = useAccueil();
  const chk = useCheckIn();
  const [tab, setTab] = useState<Tab>('feed');
  const [cat, setCat] = useState<Cat>('tous');
  const [menu, setMenu] = useState<Post | null>(null);
  const [evtId, setEvtId] = useState<number | null>(null);
  const pub = usePublish();
  const { tab: toTab, post: toPost, evt: toEvt } = useLocalSearchParams<{ tab?: string; post?: string; evt?: string }>();
  const [hot, setHot] = useState<string | null>(null);
  const list = useRef<FlatList<Item>>(null);

  const isCoach = can('entraineur');
  const isBureau = can('bureau');
  const isMine = (auteurId?: number | null) => isBureau || (isCoach && !!auteurId && auteurId === moi?.id);
  const isPending = !!moi?.joueurs.some(l => l.statut === 'en_attente');
  const isFeed = tab === 'feed';
  const evt = agenda.find(e => e.id === evtId) ?? null;
  const shown = useMemo(() => (cat === 'tous' ? posts : posts.filter(p => postCat(p.type) === cat)), [posts, cat]);

  const rows = useMemo<Item[]>(
    () =>
      isFeed ? shown.map(post => ({ key: `p${post.id}`, post })) : agenda.map(e => ({ key: `e${e.id}`, evt: e })),
    [isFeed, shown, agenda],
  );

  useEffect(() => {
    if (isFeed) markRead();
  }, [isFeed, markRead]);

  // Link of a tapped notification (/?tab=feed&post=N): switch tab, reload, then highlight the item.
  useEffect(() => {
    if (toTab !== 'feed' && toTab !== 'agenda') return;
    setTab(toTab);
    setCat('tous');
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
    setMenu(null);
    if (!(await ask('Supprimer l’annonce ?', 'Elle disparaît pour tout le club.', 'Supprimer', true))) return;
    if (await pub.delPost(p.id)) reload(true);
  };

  const onPin = async (p: Post) => {
    setMenu(null);
    if (await pub.pinPost(p.id, !p.epingle)) reload(true);
  };

  const onAnswer = async (statut: Rsvp, accompagnants: number) => {
    if (evtId && (await pub.answer(evtId, statut, accompagnants))) {
      reload(true);
      reloadAcc(true);
    }
  };

  const onRefresh = () => {
    ping();
    reload();
    reloadAcc(true);
    refresh();
    chk.reload(true);
  };

  const todos = todoOf(acc, {
    dispos: () => router.push('/dispos'),
    convoc: () => acc?.convocation && router.push({ pathname: '/rencontre/[id]', params: { id: String(acc.convocation.id) } }),
    agenda: () => {
      setTab('agenda');
      list.current?.scrollToOffset({ offset: 0 });
    },
    compte: () => router.push('/compte'),
    sondages: () => router.push('/sondages'),
    signalements: () => router.push('/signalements'),
  });
  const nonLus = acc?.non_lus.messages ?? 0;

  return (
    <Screen>
      <Header
        caption={<ServerStatus srv={srv} />}
        title={club?.nom ?? 'PingMaster'}
        right={
          <>
            <IconBtn icon="radio-outline" label="Live" onPress={() => router.push('/scoreboard')} />
            <View>
              <IconBtn
                icon="chatbubbles-outline"
                label={nonLus ? `Discussion, ${plural(nonLus, 'message non lu', 'messages non lus')}` : 'Discussion'}
                onPress={() => router.push('/chat')}
              />
              {nonLus > 0 && <View style={s.dot} pointerEvents="none" />}
            </View>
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
              onMenu={isMine(item.post.auteur_id) ? () => setMenu(item.post) : undefined}
              onChanged={() => reload(true)}
            />
          ) : (
            <EventRow evt={item.evt} isHot={hot === item.key} onPress={() => setEvtId(item.evt.id)} />
          )
        }
        onScrollToIndexFailed={() => {}}
        ItemSeparatorComponent={Gap}
        ListHeaderComponent={
          <View style={s.head}>
            <InstallCard />
            <NotifCard />
            {todos.length > 0 && (
              <Group title="Aujourd’hui · à faire">
                {todos.map(t => (
                  <Row key={t.key} icon={t.icon} t={t.t} label={t.label} sub={t.sub} onPress={t.onPress} />
                ))}
              </Group>
            )}
            {!!acc && <SalleCard etat={acc.salle.etat} annoncer={acc.salle.annoncer} onChanged={() => reloadAcc(true)} />}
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
            <HomeChamp acc={acc} busy={busy} onDispo={setDispo} reload={() => reloadAcc(true)} />
            {!!acc?.points?.length && (
              <PointsCard
                points={acc.points}
                onPress={p => router.push({ pathname: '/public/joueur/[id]', params: { id: p.id, nom: p.prenom } })}
              />
            )}
            {!!acc?.criterium && <CritCard c={acc.criterium} onPress={() => router.push('/public/criterium')} />}
            {!!next && <NextEvent evt={next} onPress={() => setEvtId(next.id)} />}
            <Segmented
              opts={[
                { key: 'feed', label: 'Actualités', count: posts.length },
                { key: 'agenda', label: 'Agenda', count: agenda.length },
              ]}
              value={tab}
              onChange={setTab}
            />
            {isFeed && posts.length > 0 && (
              <Chips>
                {CATS.map(c => (
                  <Chip key={c.key} label={c.label} tint={tone[c.tone]} isOn={cat === c.key} isDot={c.key !== 'tous'} onPress={() => setCat(c.key)} />
                ))}
              </Chips>
            )}
          </View>
        }
        ListEmptyComponent={
          isFeed && posts.length > 0 ? (
            <Empty icon="filter-outline" title="Aucune annonce dans cette catégorie." />
          ) : (
            <ListState tab={tab} isCoach={isCoach} {...status[tab]} onRetry={onRefresh} />
          )
        }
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
      <EventSheet
        evt={evt}
        club={club?.nom ?? ''}
        isBusy={pub.isLoad}
        onClose={() => setEvtId(null)}
        onAnswer={onAnswer}
        onEdit={
          evt && isMine(evt.auteur_id)
            ? () => {
                setEvtId(null);
                router.push({ pathname: '/modal', params: { kind: 'event', id: String(evt.id) } });
              }
            : undefined
        }
      />
      <NewsSheet />
      <Sheet visible={!!menu} onClose={() => setMenu(null)} title="Annonce" sub={menu?.titre}>
        {!!menu && (
          <View style={s.menu}>
            <Btn
              label={menu.epingle ? 'Retirer l’épingle' : 'Épingler en tête des actualités'}
              icon="pin-outline"
              variant="secondary"
              onPress={() => onPin(menu)}
            />
            <Btn label="Supprimer" icon="trash-outline" variant="danger" onPress={() => onDelPost(menu)} />
          </View>
        )}
      </Sheet>
    </Screen>
  );
}

type Go = Record<'dispos' | 'convoc' | 'agenda' | 'compte' | 'sondages' | 'signalements', () => void>;

function todoOf(acc: Accueil | null, go: Go): Todo[] {
  if (!acc) return [];
  const a = acc.a_faire;
  const items: (Todo | false)[] = [
    a.convocations > 0 && {
      key: 'convoc',
      icon: 'mail-unread-outline',
      t: 'primary',
      label: `${plural(a.convocations, 'convocation')} à confirmer`,
      sub: 'Championnat : le capitaine attend ta réponse',
      onPress: go.convoc,
    },
    a.dispos > 0 && {
      key: 'dispos',
      icon: 'calendar-outline',
      t: 'live',
      label: `${plural(a.dispos, 'dispo')} à donner`,
      sub: 'Championnat : toutes les journées en un écran',
      onPress: go.dispos,
    },
    a.agenda > 0 && {
      key: 'agenda',
      icon: 'hand-right-outline',
      t: 'accent',
      label: `${plural(a.agenda, 'réponse attendue', 'réponses attendues')} à l’agenda`,
      sub: 'Dis si tu viens (AG, repas, stage…)',
      onPress: go.agenda,
    },
    a.image > 0 && {
      key: 'image',
      icon: 'camera-outline',
      t: 'success',
      label: 'Droit à l’image à renseigner',
      sub: 'Autorises-tu les photos du club ? Sans réponse, c’est non.',
      onPress: go.compte,
    },
    a.sondages > 0 && {
      key: 'sondages',
      icon: 'stats-chart-outline',
      t: 'primary',
      label: `${plural(a.sondages, 'sondage')} à répondre`,
      sub: 'Donne ton avis en un geste',
      onPress: go.sondages,
    },
    a.signalements > 0 && {
      key: 'signalements',
      icon: 'construct-outline',
      t: 'live',
      label: `${plural(a.signalements, 'signalement')} de matériel`,
      sub: 'Table, filet, balles… à prendre en charge',
      onPress: go.signalements,
    },
    a.dossier > 0 && {
      key: 'dossier',
      icon: 'document-text-outline',
      t: 'danger',
      label: `${plural(a.dossier, 'dossier d’inscription incomplet', 'dossiers d’inscription incomplets')}`,
      sub: 'Ce qu’il manque est indiqué dans Mon compte',
      onPress: go.compte,
    },
  ];
  return items.filter((x): x is Todo => !!x);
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
  menu: { gap: sp.md },
  dot: {
    position: 'absolute',
    top: 6,
    right: 6,
    width: 10,
    height: 10,
    borderRadius: rad.full,
    backgroundColor: C.primary,
    borderWidth: 2,
    borderColor: C.bgMain,
  },
});
