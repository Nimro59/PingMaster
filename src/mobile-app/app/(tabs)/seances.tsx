import { useRouter } from 'expo-router';
import { useMemo, useState } from 'react';
import { ScrollView, StyleSheet } from 'react-native';
import { NewSeanceSheet } from '@/components/seance/NewSeanceSheet';
import { SeanceRow } from '@/components/seance/SeanceRow';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Empty, Loader } from '@/components/ui/Empty';
import { Fab } from '@/components/ui/Fab';
import { Group } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { Segmented } from '@/components/ui/Segmented';
import { sp } from '@/constants/theme';
import { byPeriode, useSeances } from '@/hooks/useSeances';
import { useSession } from '@/hooks/useSession';

type Tab = 'next' | 'past';

export default function SeancesScreen() {
  const router = useRouter();
  const { liens, can } = useSession();
  const [tab, setTab] = useState<Tab>('next');
  const [isNew, setNew] = useState(false);
  const next = useSeances(0, 27);
  const past = useSeances(-42, -1, tab === 'past');
  const cur = tab === 'next' ? next : past;
  const isCoach = can('entraineur');
  const periodes = useMemo(() => byPeriode(cur.seances, tab === 'past'), [cur.seances, tab]);

  const open = (id: number) => router.push({ pathname: '/seance/[id]', params: { id: String(id) } });

  const empty = () => {
    if (!cur.isReady) return <Loader />;
    if (cur.err) {
      return (
        <Empty
          icon="cloud-offline-outline"
          title="Chargement impossible"
          sub={cur.err}
          action={<Btn label="Réessayer" variant="secondary" onPress={() => cur.reload()} />}
        />
      );
    }
    if (!isCoach && !liens.length) {
      return <Empty icon="link-outline" title="Aucun licencié rattaché" sub="Rattache ta licence pour voir tes séances." />;
    }
    if (!isCoach && !cur.inscrit) {
      return (
        <Empty
          icon="people-outline"
          title="Pas encore dans un groupe"
          sub="Le bureau du club t’inscrit dans ton groupe d’entraînement."
        />
      );
    }
    return tab === 'next' ? (
      <Empty
        icon="calendar-clear-outline"
        title="Aucune séance prévue"
        sub={
          can('bureau')
            ? 'Crée les groupes et leurs créneaux dans « Groupes et créneaux » : les séances apparaissent ici.'
            : 'Rien dans les 4 prochaines semaines.'
        }
        action={
          can('bureau') ? (
            <Btn label="Groupes et créneaux" variant="secondary" onPress={() => router.push('/groupes')} />
          ) : undefined
        }
      />
    ) : (
      <Empty icon="time-outline" title="Aucune séance passée" sub="Rien ces 6 dernières semaines." />
    );
  };

  return (
    <Screen>
      <Header
        title="Séances"
        right={
          <>
            {isCoach && <IconBtn icon="stats-chart-outline" label="Présences" onPress={() => router.push('/assiduite')} />}
            {can('bureau') && <IconBtn icon="people-outline" label="Groupes" onPress={() => router.push('/groupes')} />}
          </>
        }
      />
      <ScrollView
        contentContainerStyle={s.list}
        showsVerticalScrollIndicator={false}
        refreshControl={pull(cur.isRefresh, cur.refresh)}
      >
        <Segmented
          opts={[
            { key: 'next', label: 'À venir' },
            { key: 'past', label: 'Passées' },
          ]}
          value={tab}
          onChange={setTab}
        />
        {cur.isReady && !cur.err && periodes.length
          ? periodes.map(w => (
              <Group key={w.titre} title={w.titre}>
                {w.seances.map(x => (
                  <SeanceRow key={x.id} s={x} isCoach={isCoach} onPress={() => open(x.id)} />
                ))}
              </Group>
            ))
          : empty()}
      </ScrollView>
      {isCoach && <Fab icon="add" a11y="Nouvelle séance" onPress={() => setNew(true)} />}
      <NewSeanceSheet visible={isNew} onClose={() => setNew(false)} onDone={() => next.reload(true)} />
    </Screen>
  );
}

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl * 3, gap: sp.xl },
});
