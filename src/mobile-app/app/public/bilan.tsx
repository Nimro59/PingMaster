import { useRouter } from 'expo-router';
import { useMemo, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { PartageBtn } from '@/components/fftt/Liens';
import { PersonRow } from '@/components/seance/PersonRow';
import { Chip, Chips } from '@/components/ui/Chip';
import { Empty } from '@/components/ui/Empty';
import { Group } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { Notice } from '@/components/ui/Notice';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { Segmented } from '@/components/ui/Segmented';
import { sp, txt } from '@/constants/theme';
import { useBilanFFTT } from '@/hooks/useFiche';
import type { BilanFFTT, BilanLigne } from '@/types';
import { plural, sourceFFTT } from '@/utils/fmt';

type Joueur = BilanFFTT['joueurs'][number];
type Equipe = BilanFFTT['equipes'][number];

const TITRE = 'Bilan individuel';
const CHAMPS = ['rencontres', 'victoires', 'defaites', 'doubles_v', 'doubles_d', 'perfs'] as const;

const nomOf = (e: Equipe) => (e.championnat === 'feminin' && !/ F$/.test(e.libelle) ? `${e.libelle} F` : e.libelle);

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
  const [phase, setPhase] = useState('0');
  const [equipe, setEquipe] = useState<string | null>(null);

  const equipes = useMemo(() => liste?.equipes ?? [], [liste]);
  const noms = [...new Set(equipes.map(nomOf))];
  const phases = [...new Set(equipes.map(e => e.phase))];
  const list = useMemo(() => {
    const cles = equipes.filter(e => (phase === '0' || e.phase === Number(phase)) && (!equipe || nomOf(e) === equipe));
    return filtrer(liste?.joueurs ?? [], new Set(cles.map(e => e.cle)));
  }, [liste, equipes, phase, equipe]);

  const open = (j: Joueur) => j.id && router.push({ pathname: '/public/joueur/[id]', params: { id: j.id, nom: j.nom } });

  return (
    <Screen edges={['top', 'bottom']}>
      <Header
        back={router.canGoBack()}
        caption={liste?.club ?? 'Championnat par équipes'}
        title={TITRE}
        right={<PartageBtn path="/public/bilan" title={TITRE} />}
      />
      {liste ? (
        <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false} refreshControl={pull(isRefresh, refresh)}>
          <Text style={[txt.sub, txt.para]}>
            D’après les feuilles officielles du championnat par équipes : simples gagnés et perdus, doubles, performances
            (victoire sur un joueur mieux classé).
          </Text>
          {phases.length > 1 && (
            <Segmented
              opts={[
                { key: '0', label: 'Saison' },
                { key: '1', label: 'Phase 1' },
                { key: '2', label: 'Phase 2' },
              ]}
              value={phase}
              onChange={setPhase}
            />
          )}
          {noms.length > 1 && (
            <Chips>
              <Chip label="Toutes" isDot={false} isOn={!equipe} onPress={() => setEquipe(null)} />
              {noms.map(n => (
                <Chip key={n} label={n} isDot={false} isOn={equipe === n} onPress={() => setEquipe(n)} />
              ))}
            </Chips>
          )}
          {liste.incomplet && (
            <Notice
              tone="live"
              icon="hourglass-outline"
              text={`Lecture des feuilles de match : ${liste.lues} sur ${liste.feuilles}. Les bilans se complètent.`}
            />
          )}
          {list.length ? (
            <Group title={plural(list.length, 'joueur')}>
              {list.map(j => (
                <PersonRow key={j.nom} name={j.nom} sub={subOf(j)} right={<Score j={j} />} onPress={j.id ? () => open(j) : undefined} />
              ))}
            </Group>
          ) : (
            !liste.incomplet && (
              <Empty icon="podium-outline" title="Aucun bilan" sub="Aucune rencontre jouée pour ce choix, pour le moment." />
            )
          )}
          <Text style={[txt.sub, txt.num, s.foot]}>{sourceFFTT(liste.maj)}</Text>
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
    j.doubles_v + j.doubles_d ? `doubles ${j.doubles_v}-${j.doubles_d}` : null,
    j.perfs ? plural(j.perfs, 'perf') : null,
  ]
    .filter(Boolean)
    .join(' · ');

function Score({ j }: { j: Joueur }) {
  const n = j.victoires + j.defaites;
  return (
    <View style={s.end}>
      <Text style={[txt.body, txt.num]}>
        {j.victoires}-{j.defaites}
      </Text>
      <Text style={[txt.sub, txt.num]}>{n ? `${Math.round((100 * j.victoires) / n)} %` : '—'}</Text>
    </View>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingTop: sp.xs, paddingBottom: sp.xxl, gap: sp.lg },
  end: { alignItems: 'flex-end' },
  foot: { textAlign: 'center' },
});
