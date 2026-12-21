import { useLocalSearchParams, useRouter } from 'expo-router';
import { ScrollView, StyleSheet, Text } from 'react-native';
import { StatGrid, type Stat } from '@/components/club/StatTile';
import { MatchLigne } from '@/components/fftt/MatchLigne';
import { PersonRow } from '@/components/seance/PersonRow';
import { Badge } from '@/components/ui/Badge';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Empty } from '@/components/ui/Empty';
import { Group, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { Notice } from '@/components/ui/Notice';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { sp, txt } from '@/constants/theme';
import { useAdversaireFFTT } from '@/hooks/useFiche';
import type { AdversaireFFTT, MatchFFTT } from '@/types';
import { dayLabel, parseDay, placeLabel, plural, ptsLabel, sourceFFTT } from '@/utils/fmt';

function toStats({ rang: r, equipes }: AdversaireFFTT): Stat[] {
  if (!r) return [];
  const joues = r.joue ?? 0;
  return [
    {
      label: 'Place',
      value: r.rang == null ? '—' : placeLabel(r.rang),
      icon: 'podium-outline',
      t: 'live',
      sub: `sur ${plural(equipes, 'équipe')} · ${r.pts ?? 0} pts`,
    },
    {
      label: 'Bilan',
      value: `${r.vic ?? 0}-${r.nul ?? 0}-${r.def ?? 0}`,
      icon: 'stats-chart-outline',
      t: 'primary',
      sub: joues ? `${plural(joues, 'rencontre')} : victoires, nuls, défaites` : 'Aucune rencontre jouée',
    },
  ];
}

// id: key of the club's team; j: journée of the match to come.
export default function AdversaireScreen() {
  const router = useRouter();
  const { id, j, nom } = useLocalSearchParams<{ id: string; j: string; nom?: string }>();
  const { fiche, isLoad, isReady, isGone, err, retry, isRefresh, refresh } = useAdversaireFFTT(id, j);

  return (
    <Screen edges={['top', 'bottom']}>
      <Header
        back={router.canGoBack()}
        caption={fiche ? `${fiche.equipe.libelle} · J${fiche.journee}` : 'Prochain adversaire'}
        title={fiche?.adversaire ?? nom ?? 'Adversaire'}
      />
      {fiche ? (
        <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false} refreshControl={pull(isRefresh, refresh)}>
          <Body
            a={fiche}
            onFeuille={m => m.id && router.push({ pathname: '/public/rencontre/[id]', params: { id: m.id, e: fiche.equipe.cle } })}
            onPoule={() => router.push({ pathname: '/public/equipe/[id]', params: { id: fiche.equipe.cle, nom: fiche.equipe.libelle } })}
          />
        </ScrollView>
      ) : (
        <LoadState isReady={isReady} err={isGone ? null : err} isLoad={isLoad} onRetry={retry} empty={GONE} />
      )}
    </Screen>
  );
}

function Body({ a, onFeuille, onPoule }: { a: AdversaireFFTT; onFeuille: (m: MatchFFTT) => void; onPoule: () => void }) {
  const d = parseDay(a.date);
  return (
    <>
      <Text style={[txt.body, txt.num]}>
        {[d ? dayLabel(d) : 'Date à venir', a.heure, a.domicile ? 'à domicile' : 'à l’extérieur'].filter(Boolean).join(' · ')}
      </Text>
      <StatGrid stats={toStats(a)} />
      <Section title="Ses résultats dans la poule">
        {a.resultats.length ? (
          <Card pad={0} style={s.box}>
            {a.resultats.map((m, i) => (
              <MatchLigne key={m.journee} m={m} isFirst={i === 0} onPress={m.id ? () => onFeuille(m) : undefined} />
            ))}
          </Card>
        ) : (
          <Text style={txt.sub}>Aucune rencontre jouée dans cette poule pour le moment.</Text>
        )}
      </Section>
      {!!a.joueurs?.length && (
        <Group title="Joueurs déjà alignés">
          {a.joueurs.map(p => (
            <PersonRow
              key={p.nom}
              name={p.nom}
              sub={plural(p.rencontres, 'rencontre')}
              right={<Badge label={ptsLabel(p.points, true)} tone="muted" />}
            />
          ))}
        </Group>
      )}
      {a.incomplet && (
        <Notice tone="live" icon="hourglass-outline" text="Quelques feuilles restent à lire : actualise la page dans un instant." />
      )}
      <Btn label="Voir toute la poule" icon="podium-outline" variant="secondary" onPress={onPoule} />
      <Text style={[txt.sub, txt.num, s.foot]}>{sourceFFTT(a.maj)}</Text>
    </>
  );
}

const GONE = (
  <Empty icon="people-circle-outline" title="Pas d’adversaire à venir" sub="Cette rencontre est jouée, ou l’équipe est exempte." />
);

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingTop: sp.xs, paddingBottom: sp.xxl, gap: sp.lg },
  box: { overflow: 'hidden' },
  foot: { textAlign: 'center' },
});
