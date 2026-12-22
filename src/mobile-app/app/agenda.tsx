import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useMemo, useState } from 'react';
import { ScrollView, StyleSheet } from 'react-native';
import { EventRow } from '@/components/club/EventRow';
import { EventSheet } from '@/components/club/EventSheet';
import { Chip, ChipBar } from '@/components/ui/Chip';
import { Empty } from '@/components/ui/Empty';
import { Fab } from '@/components/ui/Fab';
import { Group } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { Segmented, type SegOpt } from '@/components/ui/Segmented';
import { sp } from '@/constants/theme';
import { EVT, evtOf, useAgenda, type Agenda, type EvtKey } from '@/hooks/useFeed';
import { useSession } from '@/hooks/useSession';
import { tell } from '@/utils/ask';
import { monthLong } from '@/utils/fmt';

type Vue = 'avenir' | 'passes';
type Type = 'tous' | EvtKey;

const VUES: SegOpt<Vue>[] = [
  { key: 'avenir', label: 'À venir' },
  { key: 'passes', label: 'Passés' },
];

const keyOf = (e: Agenda): EvtKey | null => {
  const t = evtOf(e.type);
  return 'key' in t ? t.key : null;
};

const byMonth = (list: Agenda[]) => {
  const res: { titre: string; evts: Agenda[] }[] = [];
  for (const e of list) {
    const titre = e.at ? monthLong(e.at) : 'Date à préciser';
    if (res.at(-1)?.titre === titre) res.at(-1)?.evts.push(e);
    else res.push({ titre, evts: [e] });
  }
  return res;
};

// The club's agenda, month by month; `evt` (tapped notification) opens that event.
export default function AgendaScreen() {
  const router = useRouter();
  const { evt } = useLocalSearchParams<{ evt?: string }>();
  const { can } = useSession();
  const { agenda, isLoad, isReady, err, reload } = useAgenda();
  const [vue, setVue] = useState<Vue>('avenir');
  const [type, setType] = useState<Type>('tous');
  const [evtId, setEvtId] = useState(Number(evt) || null);
  const isCoach = can('entraineur');
  const open = agenda.find(e => e.id === evtId) ?? null;

  useEffect(() => {
    if (!evtId || !isReady || err || open) return;
    setEvtId(null);
    tell('Introuvable', 'Cet événement n’existe plus.');
  }, [evtId, isReady, err, open]);

  const ici = useMemo(() => agenda.filter(e => e.isPast === (vue === 'passes')), [agenda, vue]);
  const types = EVT.filter(t => ici.some(e => keyOf(e) === t.key));
  const sel = types.some(t => t.key === type) ? type : 'tous';
  const mois = byMonth(sel === 'tous' ? ici : ici.filter(e => keyOf(e) === sel));

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Agenda">
        <Segmented opts={VUES} value={vue} onChange={setVue} />
        {types.length > 1 && (
          <ChipBar>
            <Chip label="Tout" isOn={sel === 'tous'} isDot={false} onPress={() => setType('tous')} />
            {types.map(t => (
              <Chip key={t.key} label={t.label} isOn={sel === t.key} isDot={false} onPress={() => setType(t.key)} />
            ))}
          </ChipBar>
        )}
      </Header>
      <ScrollView
        key={vue}
        contentContainerStyle={s.body}
        showsVerticalScrollIndicator={false}
        refreshControl={pull(isLoad, () => reload())}
      >
        {mois.length ? (
          mois.map(m => (
            <Group key={m.titre} title={m.titre} isFull>
              {m.evts.map(e => (
                <EventRow key={e.id} evt={e} onPress={() => setEvtId(e.id)} />
              ))}
            </Group>
          ))
        ) : (
          <LoadState
            isReady={isReady}
            err={err}
            isLoad={isLoad}
            onRetry={() => reload()}
            empty={
              <Empty
                icon="calendar-outline"
                title={vue === 'avenir' ? 'Rien de prévu' : 'Aucun événement passé'}
                sub={
                  vue === 'passes'
                    ? undefined
                    : isCoach
                      ? 'Ajoute un match, une assemblée ou un repas avec le bouton +.'
                      : 'Les matchs, assemblées, repas et stages du club apparaîtront ici.'
                }
              />
            }
          />
        )}
      </ScrollView>
      {isCoach && (
        <Fab icon="add" a11y="Nouvel événement" onPress={() => router.push({ pathname: '/modal', params: { kind: 'event' } })} />
      )}
      <EventSheet evt={open} onClose={() => setEvtId(null)} onChanged={() => reload(true)} />
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl * 3, gap: sp.xl },
});
