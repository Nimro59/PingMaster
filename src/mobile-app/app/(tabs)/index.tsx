import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { EventRow } from '@/components/club/EventRow';
import { EventSheet } from '@/components/club/EventSheet';
import { IdentitySheet } from '@/components/club/IdentitySheet';
import { InstallCard } from '@/components/club/InstallCard';
import { MajCard } from '@/components/club/MajCard';
import { NewsSheet } from '@/components/club/NewsSheet';
import { NotifCard } from '@/components/club/NotifCard';
import { PointsCard } from '@/components/club/PointsCard';
import { PostLine } from '@/components/club/PostLine';
import { SalleCard } from '@/components/club/SalleCard';
import { SeanceCard, seanceTitre } from '@/components/club/SeanceCard';
import { ServerStatus } from '@/components/club/ServerStatus';
import { Todos } from '@/components/club/Todos';
import { CritCard } from '@/components/criterium/CritCard';
import { ClubTable, lignesOf } from '@/components/equipes/ClubTable';
import { MatchHero } from '@/components/equipes/MatchHero';
import { Ball } from '@/components/ui/Badge';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Empty, Loader } from '@/components/ui/Empty';
import { Fab } from '@/components/ui/Fab';
import { List, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { sp, txt } from '@/constants/theme';
import { useAccueil } from '@/hooks/useAccueil';
import { useCheckIn } from '@/hooks/useCheckIn';
import { useAgenda, usePosts } from '@/hooks/useFeed';
import { useServer } from '@/hooks/useServer';
import { useSession } from '@/hooks/useSession';
import { dayLong, plural } from '@/utils/fmt';

const MAX = 3;

export default function Home() {
  const router = useRouter();
  const { club, moi, liens, can, refresh } = useSession();
  const { srv, ping } = useServer();
  const { posts, ...feed } = usePosts();
  const { agenda, ...cal } = useAgenda();
  const { acc, reload: reloadAcc, busy, setDispo } = useAccueil();
  const chk = useCheckIn();
  const [evtId, setEvtId] = useState<number | null>(null);
  const { tab, post, evt } = useLocalSearchParams<{ tab?: string; post?: string; evt?: string }>();

  // Link of a tapped notification (/?tab=feed&post=N, /?tab=agenda&evt=N): the full list, on that item.
  useEffect(() => {
    if (tab !== 'feed' && tab !== 'agenda') return;
    router.setParams({ tab: undefined, post: undefined, evt: undefined });
    if (tab === 'feed') router.push({ pathname: '/actus', params: { post } });
    else router.push({ pathname: '/agenda', params: { evt } });
  }, [tab, post, evt, router]);

  const changed = () => {
    cal.reload(true);
    reloadAcc(true);
  };

  const onRefresh = () => {
    ping();
    feed.reload();
    cal.reload();
    reloadAcc(true);
    refresh();
    chk.reload(true);
  };

  const nonLus = (acc?.non_lus.messages ?? 0) + (acc?.non_lus.matchs ?? 0);
  const avenir = agenda.filter(e => !e.isPast && e.statut !== 'annule').slice(0, MAX);

  const training = (chk.isReady || !liens.length) && (
    <Section title={seanceTitre(chk.cible, chk.phase)}>
      <SeanceCard
        liens={liens}
        isPending={!!moi?.joueurs.some(l => l.statut === 'en_attente')}
        inscrit={chk.inscrit}
        isReady={chk.isReady}
        cible={chk.cible}
        phase={chk.phase}
        isDone={chk.isDone}
        isBusy={chk.busy !== null}
        onCheck={chk.checkIn}
        onCome={chk.come}
        onOpen={id => router.push({ pathname: '/seance/[id]', params: { id: String(id) } })}
        onLink={() => router.push('/qui')}
      />
      {!!acc && <SalleCard etat={acc.salle.etat} annoncer={acc.salle.annoncer} viennent={acc.salle.viennent ?? 0} onChanged={() => reloadAcc(true)} />}
    </Section>
  );
  // While the session is open, « Je suis là » comes first.
  const isNow = chk.phase === 'ouvert' && !chk.isDone;

  const body = () => {
    if (!acc && !feed.isReady) return <Loader label="Chargement du club…" />;
    if (!acc && feed.err) {
      return (
        <Empty
          icon="cloud-offline-outline"
          title="Le club est injoignable"
          sub={feed.err}
          action={<Btn label="Réessayer" variant="secondary" isLoad={feed.isLoad} onPress={onRefresh} />}
        />
      );
    }
    return (
      <>
        <MajCard />
        <InstallCard />
        <NotifCard />
        {isNow && training}
        {!!acc && <Todos acc={acc} />}
        {!!acc && <MatchHero acc={acc} busy={busy} onDispo={setDispo} reload={() => reloadAcc(true)} />}
        {!isNow && training}
        <Section title="Annonces" more={posts.length ? { label: 'Tout voir', onPress: () => router.push('/actus') } : undefined}>
          {posts.length ? (
            <List isFull>
              {posts.slice(0, MAX).map(p => (
                <PostLine key={p.id} post={p} onPress={() => router.push({ pathname: '/actus', params: { post: String(p.id) } })} />
              ))}
            </List>
          ) : (
            <Card>
              <Text style={txt.sub}>Aucune annonce pour le moment.</Text>
            </Card>
          )}
        </Section>
        {!!acc?.equipes.length && (
          <Section
            title="Nos équipes"
            sub="GA : goal-average de la poule. Source : FFTT"
            more={{ label: 'Tout voir', onPress: () => router.push('/equipes') }}
          >
            <ClubTable
              rows={lignesOf(acc.equipes, e => router.push({ pathname: '/equipe/[id]', params: { id: String(e.id) } }))}
            />
          </Section>
        )}
        <Section title="Agenda" more={{ label: 'Tout voir', onPress: () => router.push('/agenda') }}>
          {avenir.length ? (
            <List isFull>
              {avenir.map(e => (
                <EventRow key={e.id} evt={e} onPress={() => setEvtId(e.id)} />
              ))}
            </List>
          ) : (
            <Card>
              <Text style={txt.sub}>Aucun événement prévu.</Text>
            </Card>
          )}
        </Section>
        {!!acc?.points?.length && (
          <Section title="Points du mois" sub="Source : FFTT">
            <PointsCard
              points={acc.points}
              onPress={p => router.push({ pathname: '/public/joueur/[id]', params: { id: p.id, nom: p.prenom } })}
            />
          </Section>
        )}
        {!!acc?.criterium && (
          <Section title="Critérium fédéral" sub="Source : FFTT">
            <CritCard c={acc.criterium} onPress={() => router.push('/public/criterium')} />
          </Section>
        )}
      </>
    );
  };

  return (
    <Screen>
      <Header
        title={club?.nom ?? 'PingMaster'}
        sub={<ServerStatus srv={srv} date={dayLong(new Date(), false)} />}
        right={
          <>
            <IconBtn icon="radio-outline" label="Score en direct" onPress={() => router.push('/scoreboard')} />
            <View>
              <IconBtn
                icon="chatbubbles-outline"
                label={nonLus ? `Discussion, ${plural(nonLus, 'message non lu', 'messages non lus')}` : 'Discussion'}
                onPress={() => router.push('/chat')}
              />
              {nonLus > 0 && (
                <View style={s.dot} pointerEvents="none">
                  <Ball />
                </View>
              )}
            </View>
          </>
        }
      />
      <ScrollView
        contentContainerStyle={s.body}
        showsVerticalScrollIndicator={false}
        refreshControl={pull(feed.isLoad || cal.isLoad, onRefresh)}
      >
        {body()}
      </ScrollView>
      {can('entraineur') && <Fab icon="add" a11y="Publier une annonce ou un événement" onPress={() => router.push('/modal')} />}
      <IdentitySheet visible={chk.isPick} mes={chk.cible?.mes ?? []} busy={chk.busy} onCheck={chk.send} onClose={chk.closePick} />
      <EventSheet evt={agenda.find(e => e.id === evtId) ?? null} onClose={() => setEvtId(null)} onChanged={changed} />
      <NewsSheet />
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl * 3, gap: sp.xl },
  dot: { position: 'absolute', top: 2, right: 2 },
});
