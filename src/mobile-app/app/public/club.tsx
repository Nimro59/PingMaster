import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet, Text } from 'react-native';
import { StatGrid, type Stat } from '@/components/club/StatTile';
import { CountBars } from '@/components/fftt/CountBars';
import { LiensFFTT, PartageBtn } from '@/components/fftt/Liens';
import { Source } from '@/components/fftt/Source';
import { PersonRow } from '@/components/ui/PersonRow';
import { Card } from '@/components/ui/Card';
import { List, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { Segmented } from '@/components/ui/Segmented';
import { C, sp, txt } from '@/constants/theme';
import { useClubFFTT } from '@/hooks/useFiche';
import { ECARTS, type Ecart } from '@/hooks/useStats';
import type { ClubFFTT, GainFFTT } from '@/types';
import { deltaLabel, plural, ptsLabel } from '@/utils/fmt';

const TITRE = 'Le club en chiffres';
const JEUNES = 5;

const DEPUIS: Record<Ecart, string> = {
  mois: 'Depuis la situation mensuelle précédente',
  progression: 'Depuis le début de la phase',
  saison: 'Depuis le début de la saison',
};

function toStats(c: ClubFFTT): Stat[] {
  const classes = c.classements.reduce((t, x) => t + x.joueurs, 0);
  const jeunes = c.categories.slice(0, JEUNES).reduce((t, x) => t + x.joueurs, 0);
  return [
    { label: 'Licenciés', value: String(c.licencies), sub: `${c.competition} en compétition, ${c.loisir} en loisir` },
    { label: 'Jeunes', value: String(jeunes), sub: 'De poussin à junior' },
    { label: 'Femmes', value: String(c.femmes), sub: `Et ${plural(c.hommes, 'homme')}` },
    {
      label: 'Points en moyenne',
      value: c.moyenne == null ? '–' : ptsLabel(c.moyenne),
      sub: c.mediane == null ? 'Aucun joueur classé' : `${plural(classes, 'classé')}, médiane ${ptsLabel(c.mediane)}`,
    },
  ];
}

export default function ClubScreen() {
  const router = useRouter();
  const { liste: c, isLoad, isReady, err, retry, isRefresh, refresh } = useClubFFTT();
  const open = (p: GainFFTT) =>
    router.push({ pathname: '/public/joueur/[id]', params: { id: p.id, nom: `${p.prenom} ${p.nom}` } });

  return (
    <Screen edges={['top', 'bottom']}>
      <Header
        back
        sub={c?.club}
        title={TITRE}
        right={<PartageBtn path="/public/club" title={TITRE} />}
      />
      {c ? (
        <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false} refreshControl={pull(isRefresh, refresh)}>
          <StatGrid stats={toStats(c)} />
          {!!c.classements.length && (
            <Section title="Joueurs par classement">
              <Card>
                <CountBars title="Joueurs par classement" data={c.classements.map(x => ({ label: String(x.clt), n: x.joueurs }))} />
              </Card>
            </Section>
          )}
          <Section title="Licenciés par catégorie">
            <Card>
              <CountBars title="Licenciés par catégorie" data={c.categories.map(x => ({ label: x.libelle, n: x.joueurs }))} />
            </Card>
          </Section>
          <Progressions p={c.progressions} onOpen={open} />
          <Section title="À voir aussi">
            <LiensFFTT sauf="club" />
          </Section>
          <Source maj={c.maj} />
        </ScrollView>
      ) : (
        <LoadState isReady={isReady} err={err} isLoad={isLoad} onRetry={retry} empty={null} />
      )}
    </Screen>
  );
}

function Progressions({ p, onOpen }: { p: ClubFFTT['progressions']; onOpen: (x: GainFFTT) => void }) {
  const [ecart, setEcart] = useState<Ecart>('mois');
  const list = p[ecart];
  return (
    <Section title="Plus fortes progressions" sub={DEPUIS[ecart]}>
      <Segmented opts={ECARTS} value={ecart} onChange={setEcart} />
      {list.length ? (
        <List>
          {list.map(x => (
            <PersonRow
              key={x.id}
              name={`${x.prenom} ${x.nom}`}
              right={<Text style={[txt.h3, txt.num, s.gain]}>{deltaLabel(x.ecart)}</Text>}
              onPress={() => onOpen(x)}
            />
          ))}
        </List>
      ) : (
        <Text style={txt.sub}>Aucune progression pour le moment.</Text>
      )}
    </Section>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingTop: sp.xs, paddingBottom: sp.xxl, gap: sp.xl },
  gain: { color: C.success },
});
