import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet } from 'react-native';
import { ClubTable, type LigneClub } from '@/components/equipes/ClubTable';
import { divLabel } from '@/components/equipes/EquipeCard';
import { LiensFFTT, PartageBtn } from '@/components/fftt/Liens';
import { isExempt, MatchLigne, matchTone } from '@/components/fftt/MatchLigne';
import { Source } from '@/components/fftt/Source';
import { Empty } from '@/components/ui/Empty';
import { Group, List, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { Segmented, type SegOpt } from '@/components/ui/Segmented';
import { sp } from '@/constants/theme';
import { scoreOf } from '@/hooks/useEquipes';
import { useEquipesFFTT } from '@/hooks/useFiche';
import type { EquipeFFTT, MatchFFTT } from '@/types';
import { dayLong, isoDay, parseDay } from '@/utils/fmt';

type Vue = 'equipes' | 'avenir' | 'resultats';
type Go = { equipe: (e: EquipeFFTT) => void; match: (e: EquipeFFTT, m: MatchFFTT) => void; bilan: () => void; doubles: () => void };
type Item = { e: EquipeFFTT; m: MatchFFTT };

const TITRE = 'Équipes du club';

const VUES: SegOpt<Vue>[] = [
  { key: 'equipes', label: 'Équipes' },
  { key: 'avenir', label: 'À venir' },
  { key: 'resultats', label: 'Résultats' },
];

const isPlayed = (m: MatchFFTT) => scoreOf(m) != null;
const isNext = (m: MatchFFTT) => !isPlayed(m) && !!m.date && m.date >= isoDay(new Date());

function toLigne(e: EquipeFFTT, onPress: () => void): LigneClub {
  const last = e.rencontres.filter(isPlayed).pop();
  return {
    key: e.cle,
    nom: e.libelle,
    sub: [divLabel(e), e.phase ? `phase ${e.phase}` : null, e.championnat ? null : e.epreuve].filter(Boolean).join(', '),
    place: e,
    last: last ? { t: matchTone(last), text: `${scoreOf(last)}, ${last.adversaire}` } : null,
    onPress,
  };
}

export default function EquipesPubliques() {
  const router = useRouter();
  const [vue, setVue] = useState<Vue>('equipes');
  const { liste, isLoad, isReady, err, retry, isRefresh, refresh } = useEquipesFFTT();

  const go: Go = {
    equipe: e => router.push({ pathname: '/public/equipe/[id]', params: { id: e.cle, nom: e.libelle } }),
    match: (e, m) =>
      m.id
        ? router.push({ pathname: '/public/rencontre/[id]', params: { id: m.id, e: e.cle } })
        : router.push({ pathname: '/public/adversaire/[id]', params: { id: e.cle, j: String(m.journee), nom: m.adversaire } }),
    bilan: () => router.push('/public/bilan'),
    doubles: () => router.push('/public/doubles'),
  };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back sub={liste?.club} title={TITRE} right={<PartageBtn path="/public/equipes" title={TITRE} />}>
        {!!liste?.equipes.length && <Segmented opts={VUES} value={vue} onChange={setVue} />}
      </Header>
      {liste ? (
        <ScrollView
          key={vue}
          contentContainerStyle={s.body}
          showsVerticalScrollIndicator={false}
          refreshControl={pull(isRefresh, refresh)}
        >
          {!liste.equipes.length ? (
            <Empty icon="people-circle-outline" title="Aucune équipe" sub="Aucune équipe engagée à la FFTT pour le moment." />
          ) : vue === 'equipes' ? (
            <Equipes list={liste.equipes} go={go} />
          ) : (
            <Calendrier list={liste.equipes} isPast={vue === 'resultats'} go={go} />
          )}
          <Source maj={liste.maj} />
        </ScrollView>
      ) : (
        <LoadState isReady={isReady} err={err} isLoad={isLoad} onRetry={retry} empty={null} />
      )}
    </Screen>
  );
}

function Equipes({ list, go }: { list: EquipeFFTT[]; go: Go }) {
  const champ = list.filter(e => e.championnat);
  const autres = list.filter(e => !e.championnat);
  return (
    <>
      {!!champ.length && (
        <Section title="Championnat par équipes" sub="GA : goal-average, parties gagnées moins parties perdues">
          <ClubTable rows={champ.map(e => toLigne(e, () => go.equipe(e)))} />
          <List>
            <Row
              icon="podium-outline"
              label="Bilan individuel"
              sub="Victoires, défaites, doubles et performances de chacun"
              onPress={go.bilan}
            />
            <Row icon="people-outline" label="Bilan des doubles" sub="Chaque paire, et ce qu’en attendaient les points" onPress={go.doubles} />
          </List>
        </Section>
      )}
      {!!autres.length && (
        <Section title="Autres épreuves">
          <ClubTable rows={autres.map(e => toLigne(e, () => go.equipe(e)))} />
        </Section>
      )}
      <LiensFFTT sauf="equipes" />
    </>
  );
}

// Every team's matches, by day: the nearest first to come, the latest first once played.
function Calendrier({ list, isPast, go }: { list: EquipeFFTT[]; isPast: boolean; go: Go }) {
  const items: Item[] = list.flatMap(e => e.rencontres.filter(isPast ? isPlayed : isNext).map(m => ({ e, m })));
  const jours = [...new Set(items.map(x => x.m.date ?? ''))].sort();
  if (isPast) jours.reverse();

  if (!items.length) {
    return (
      <Empty
        icon="calendar-outline"
        title={isPast ? 'Aucun résultat' : 'Aucune rencontre à venir'}
        sub={isPast ? 'Aucune rencontre jouée pour le moment.' : 'Le calendrier de la FFTT ne prévoit rien de plus pour le moment.'}
      />
    );
  }
  return jours.map(j => {
    const d = parseDay(j);
    const matchs = items.filter(x => (x.m.date ?? '') === j).sort((a, b) => (a.m.heure ?? '').localeCompare(b.m.heure ?? ''));
    return (
      <Group key={j} title={d ? dayLong(d) : 'Date inconnue'} isFull>
        {matchs.map(({ e, m }) => (
          <MatchLigne
            key={`${e.cle}-${m.journee}`}
            m={m}
            equipe={e.libelle}
            onPress={(isPast ? m.id : !isExempt(m)) ? () => go.match(e, m) : undefined}
          />
        ))}
      </Group>
    );
  });
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingTop: sp.xs, paddingBottom: sp.xxl, gap: sp.xl },
});
