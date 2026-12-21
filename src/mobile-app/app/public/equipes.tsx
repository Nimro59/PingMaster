import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { divLabel } from '@/components/equipes/EquipeCard';
import { LiensFFTT, PartageBtn } from '@/components/fftt/Liens';
import { isExempt, matchLabel, MatchLigne } from '@/components/fftt/MatchLigne';
import { Card } from '@/components/ui/Card';
import { Empty } from '@/components/ui/Empty';
import { Group, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { Segmented, type SegOpt } from '@/components/ui/Segmented';
import { C, gs, sp, txt } from '@/constants/theme';
import { scoreOf } from '@/hooks/useEquipes';
import { useEquipesFFTT } from '@/hooks/useFiche';
import type { EquipeFFTT, MatchFFTT } from '@/types';
import { dayLabel, isoDay, parseDay, placeLabel, sourceFFTT } from '@/utils/fmt';

type Vue = 'equipes' | 'avenir' | 'resultats';
type Go = { equipe: (e: EquipeFFTT) => void; match: (e: EquipeFFTT, m: MatchFFTT) => void };
type Item = { e: EquipeFFTT; m: MatchFFTT };

const TITRE = 'Équipes du club';

const VUES: SegOpt<Vue>[] = [
  { key: 'equipes', label: 'Équipes' },
  { key: 'avenir', label: 'À venir' },
  { key: 'resultats', label: 'Résultats' },
];

const isPlayed = (m: MatchFFTT) => scoreOf(m) != null;
const isNext = (m: MatchFFTT) => !isPlayed(m) && !!m.date && m.date >= isoDay(new Date());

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
  };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header
        back={router.canGoBack()}
        caption={liste?.club ?? 'Club'}
        title={TITRE}
        right={<PartageBtn path="/public/equipes" title={TITRE} />}
      >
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
            <Equipes list={liste.equipes} go={go} onBilan={() => router.push('/public/bilan')} />
          ) : (
            <Calendrier list={liste.equipes} isPast={vue === 'resultats'} go={go} />
          )}
          <Text style={[txt.sub, txt.num, s.foot]}>{sourceFFTT(liste.maj)}</Text>
        </ScrollView>
      ) : (
        <LoadState isReady={isReady} err={err} isLoad={isLoad} onRetry={retry} empty={null} />
      )}
    </Screen>
  );
}

function Equipes({ list, go, onBilan }: { list: EquipeFFTT[]; go: Go; onBilan: () => void }) {
  const champ = list.filter(e => e.championnat);
  const autres = list.filter(e => !e.championnat);
  return (
    <>
      <LiensFFTT sauf="equipes" />
      {!!champ.length && (
        <Section title="Championnat par équipes">
          {champ.map(e => (
            <EquipeRow key={e.cle} e={e} onPress={() => go.equipe(e)} />
          ))}
        </Section>
      )}
      {!!champ.length && (
        <Group title="Joueurs">
          <Row
            icon="podium-outline"
            t="success"
            label="Bilan individuel"
            sub="Victoires, défaites, doubles et performances de chacun"
            onPress={onBilan}
          />
        </Group>
      )}
      {!!autres.length && (
        <Section title="Autres épreuves">
          {autres.map(e => (
            <EquipeRow key={e.cle} e={e} onPress={() => go.equipe(e)} />
          ))}
        </Section>
      )}
    </>
  );
}

function EquipeRow({ e, onPress }: { e: EquipeFFTT; onPress: () => void }) {
  const sub = [divLabel(e), e.phase ? `phase ${e.phase}` : null, e.championnat ? null : e.epreuve].filter(Boolean);
  const last = e.rencontres.filter(isPlayed).pop();
  const next = e.rencontres.find(isNext);
  const day = parseDay(next?.date);
  return (
    <Card pad={sp.md} onPress={onPress} style={s.card}>
      <View style={[gs.row, s.row]}>
        <View style={gs.fill}>
          <Text style={txt.body} numberOfLines={1}>
            {e.libelle}
          </Text>
          <Text style={txt.sub} numberOfLines={2}>
            {sub.join(' · ')}
          </Text>
        </View>
        {e.rang != null && (
          <View style={s.end}>
            <Text style={[txt.body, txt.num, s.rang]}>{placeLabel(e.rang)}</Text>
            {e.pts != null && <Text style={[txt.sub, txt.num]}>{e.pts} pts</Text>}
          </View>
        )}
      </View>
      {(!!last || !!next) && (
        <View style={s.next}>
          {!!last && (
            <Text style={[txt.sub, txt.num]} numberOfLines={1}>
              Dernier résultat : {scoreOf(last)} {matchLabel(last)}
            </Text>
          )}
          {!!next && day && (
            <Text style={[txt.sub, txt.num]} numberOfLines={1}>
              Prochain match : {dayLabel(day)} {matchLabel(next)}
            </Text>
          )}
        </View>
      )}
    </Card>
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
      <Section key={j} title={d ? dayLabel(d) : 'Date inconnue'}>
        <Card pad={0} style={s.box}>
          {matchs.map(({ e, m }, i) => (
            <MatchLigne
              key={`${e.cle}-${m.journee}`}
              m={m}
              equipe={e.libelle}
              isFirst={i === 0}
              onPress={(isPast ? m.id : !isExempt(m)) ? () => go.match(e, m) : undefined}
            />
          ))}
        </Card>
      </Section>
    );
  });
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingTop: sp.xs, paddingBottom: sp.xxl, gap: sp.lg },
  card: { gap: sp.sm },
  row: { gap: sp.md },
  end: { alignItems: 'flex-end' },
  rang: { fontWeight: '700', color: C.primary },
  next: { gap: sp.xxs, paddingTop: sp.sm, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: C.border },
  box: { overflow: 'hidden' },
  foot: { textAlign: 'center' },
});
