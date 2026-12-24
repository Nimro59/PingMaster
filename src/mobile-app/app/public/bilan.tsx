import { useRouter } from 'expo-router';
import { useMemo } from 'react';
import { ScrollView, StyleSheet, Text } from 'react-native';
import { Filtres, useFiltres } from '@/components/fftt/Filtres';
import { PartageBtn } from '@/components/fftt/Liens';
import { ScoreVD } from '@/components/fftt/ScoreVD';
import { Source } from '@/components/fftt/Source';
import { Btn } from '@/components/ui/Btn';
import { Empty } from '@/components/ui/Empty';
import { Group, Row } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { Notice } from '@/components/ui/Notice';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { sp, txt } from '@/constants/theme';
import { useBilanFFTT } from '@/hooks/useFiche';
import type { BilanFFTT, BilanLigne } from '@/types';
import { plural } from '@/utils/fmt';

type Joueur = BilanFFTT['joueurs'][number];

const TITRE = 'Bilan individuel';
const CHAMPS = ['rencontres', 'victoires', 'defaites', 'doubles_v', 'doubles_d', 'perfs'] as const;

const somme = (lignes: BilanLigne[]) =>
  lignes.reduce<BilanLigne>(
    (t, x) => CHAMPS.reduce((r, k) => ({ ...r, [k]: r[k] + x[k] }), t),
    { rencontres: 0, victoires: 0, defaites: 0, doubles_v: 0, doubles_d: 0, perfs: 0 },
  );

// Same order as the server: most singles won, then fewest lost, then most matches played.
function filtrer(joueurs: Joueur[], cles: Set<string>) {
  return joueurs
    .map(j => ({ ...j, ...somme(j.equipes.filter(e => cles.has(e.cle))) }))
    .filter(j => j.rencontres > 0)
    .sort((a, b) => b.victoires - a.victoires || a.defaites - b.defaites || b.rencontres - a.rencontres || a.nom.localeCompare(b.nom));
}

export default function BilanScreen() {
  const router = useRouter();
  const { liste, isLoad, isReady, err, retry, isRefresh, refresh } = useBilanFFTT();
  const equipes = useMemo(() => liste?.equipes ?? [], [liste]);
  const f = useFiltres(equipes);
  const list = useMemo(() => filtrer(liste?.joueurs ?? [], f.cles), [liste, f.cles]);

  const open = (j: Joueur) => j.id && router.push({ pathname: '/public/joueur/[id]', params: { id: j.id, nom: j.nom } });

  return (
    <Screen edges={['top', 'bottom']}>
      <Header
        back
        sub={liste?.club}
        title={TITRE}
        right={<PartageBtn path="/public/bilan" title={TITRE} />}
      />
      {liste ? (
        <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false} refreshControl={pull(isRefresh, refresh)}>
          <Text style={[txt.sub, txt.para]}>
            Simples gagnés et perdus de chaque joueur, d’après les feuilles officielles du championnat par équipes. Une
            performance est une victoire sur un joueur mieux classé.
          </Text>
          <Filtres f={f} />
          {liste.incomplet && (
            <Notice
              tone="live"
              icon="hourglass-outline"
              text={`Lecture des feuilles de match : ${liste.lues} sur ${liste.feuilles}. Les bilans se complètent.`}
            />
          )}
          {list.length ? (
            <Group title={plural(list.length, 'joueur')} isFull>
              {list.map(j => (
                <Row key={j.nom} label={j.nom} sub={subOf(j)} right={<ScoreVD x={j} />} onPress={j.id ? () => open(j) : undefined} />
              ))}
            </Group>
          ) : (
            !liste.incomplet && (
              <Empty icon="podium-outline" title="Aucun bilan" sub="Aucune rencontre jouée pour ce choix, pour le moment." />
            )
          )}
          <Btn label="Bilan des doubles" variant="secondary" onPress={() => router.push('/public/doubles')} />
          <Source maj={liste.maj} />
        </ScrollView>
      ) : (
        <LoadState isReady={isReady} err={err} isLoad={isLoad} onRetry={retry} empty={null} />
      )}
    </Screen>
  );
}

const subOf = (j: Joueur) =>
  [
    plural(j.rencontres, 'rencontre'),
    j.perfs ? plural(j.perfs, 'performance') : null,
    j.doubles_v + j.doubles_d ? `doubles ${j.doubles_v}-${j.doubles_d}` : null,
  ]
    .filter(Boolean)
    .join(', ');

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingTop: sp.xs, paddingBottom: sp.xxl, gap: sp.lg },
});
