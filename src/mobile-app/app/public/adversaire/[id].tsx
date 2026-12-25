import { useLocalSearchParams, useRouter } from 'expo-router';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { campOf, quand } from '@/components/equipes/MatchHero';
import { CarnetExtrait } from '@/components/carnet/CarnetExtrait';
import { MatchLigne } from '@/components/fftt/MatchLigne';
import { Source } from '@/components/fftt/Source';
import { PersonRow } from '@/components/ui/PersonRow';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Empty } from '@/components/ui/Empty';
import { Group, List, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { MatchTable } from '@/components/ui/MatchTable';
import { Notice } from '@/components/ui/Notice';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { sp, txt } from '@/constants/theme';
import { useAdversaireFFTT } from '@/hooks/useFiche';
import type { AdversaireFFTT, MatchFFTT } from '@/types';
import { deltaLabel, plural, ptsLabel } from '@/utils/fmt';

// id: key of the club's team; j: journée of the match to come.
export default function AdversaireScreen() {
  const router = useRouter();
  const { id, j, nom } = useLocalSearchParams<{ id: string; j: string; nom?: string }>();
  const { fiche, isLoad, isReady, isGone, err, retry, isRefresh, refresh } = useAdversaireFFTT(id, j);

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title={fiche?.adversaire ?? nom ?? 'Adversaire'} />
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

const bilanOf = (r: NonNullable<AdversaireFFTT['rang']>) =>
  `${plural(r.vic ?? 0, 'victoire')}, ${plural(r.nul ?? 0, 'nul')}, ${plural(r.def ?? 0, 'défaite')}. Goal-average ${deltaLabel(r.ga)}${
    r.pg == null || r.pp == null ? '' : ` : ${r.pg} parties gagnées, ${r.pp} perdues`
  }.`;

function Body({ a, onFeuille, onPoule }: { a: AdversaireFFTT; onFeuille: (m: MatchFFTT) => void; onPoule: () => void }) {
  const nous = campOf(a.equipe.libelle, a.nous, true);
  const eux = campOf(a.adversaire, a.rang);
  const [x, y] = a.domicile ? [nous, eux] : [eux, nous];
  const jour = a.date ? quand({ date: a.date, heure: a.heure }) : 'Date à venir';
  const lieu = a.domicile ? 'à domicile' : 'à l’extérieur';
  return (
    <>
      <Card style={s.hero}>
        <MatchTable a={x} b={y} label={`${x.nom}, ${x.big ?? ''} contre ${y.nom}, ${y.big ?? ''}. ${jour}, ${lieu}`} />
        <View>
          <Text style={txt.h3}>{jour}</Text>
          <Text style={[txt.sub, txt.num]}>
            Journée {a.journee}, {lieu}
          </Text>
        </View>
        {!!a.rang?.joue && <Text style={[txt.sub, txt.num, txt.para]}>{bilanOf(a.rang)}</Text>}
      </Card>
      <CarnetExtrait club={a.adversaire} />
      <Section title="Ses résultats dans la poule">
        {a.resultats.length ? (
          <List isFull>
            {a.resultats.map(m => (
              <MatchLigne key={m.journee} m={m} onPress={m.id ? () => onFeuille(m) : undefined} />
            ))}
          </List>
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
              right={<Text style={[txt.body, txt.num]}>{ptsLabel(p.points, true)}</Text>}
            />
          ))}
        </Group>
      )}
      {a.incomplet && (
        <Notice tone="live" icon="hourglass-outline" text="Quelques feuilles restent à lire : actualise la page dans un instant." />
      )}
      <Btn label="Voir toute la poule" variant="secondary" onPress={onPoule} />
      <Source maj={a.maj} />
    </>
  );
}

const GONE = (
  <Empty icon="people-circle-outline" title="Pas d’adversaire à venir" sub="Cette rencontre est jouée, ou l’équipe est exempte." />
);

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingTop: sp.xs, paddingBottom: sp.xxl, gap: sp.xl },
  hero: { gap: sp.md, padding: sp.md },
});
