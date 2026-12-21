import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet, Text } from 'react-native';
import { StatGrid, type Stat } from '@/components/club/StatTile';
import { CountBars } from '@/components/fftt/CountBars';
import { LiensFFTT, PartageBtn } from '@/components/fftt/Liens';
import { PersonRow } from '@/components/seance/PersonRow';
import { Badge } from '@/components/ui/Badge';
import { Card } from '@/components/ui/Card';
import { Group, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { Segmented } from '@/components/ui/Segmented';
import { sp, txt } from '@/constants/theme';
import { useClubFFTT } from '@/hooks/useFiche';
import { ECARTS, type Ecart } from '@/hooks/useStats';
import type { ClubFFTT, GainFFTT } from '@/types';
import { deltaLabel, plural, ptsLabel, sourceFFTT } from '@/utils/fmt';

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
    {
      label: 'Licenciés',
      value: String(c.licencies),
      icon: 'people-outline',
      t: 'primary',
      sub: `${c.competition} compétition · ${c.loisir} loisir`,
    },
    { label: 'Jeunes', value: String(jeunes), icon: 'happy-outline', t: 'live', sub: 'De poussin à junior' },
    { label: 'Femmes', value: String(c.femmes), icon: 'female-outline', t: 'accent', sub: plural(c.hommes, 'homme') },
    {
      label: 'Points moyens',
      value: c.moyenne == null ? '—' : ptsLabel(c.moyenne),
      icon: 'stats-chart-outline',
      t: 'success',
      sub: c.mediane == null ? 'Aucun joueur classé' : `${plural(classes, 'classé')} · médiane ${ptsLabel(c.mediane)}`,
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
        back={router.canGoBack()}
        caption={c?.club ?? 'Club'}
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
          <Text style={[txt.sub, txt.num, s.foot]}>{sourceFFTT(c.maj)}</Text>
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
    <>
      <Section title="Plus fortes progressions">
        <Segmented opts={ECARTS} value={ecart} onChange={setEcart} />
      </Section>
      {list.length ? (
        <Group title={DEPUIS[ecart]}>
          {list.map(x => (
            <PersonRow
              key={x.id}
              name={`${x.prenom} ${x.nom}`}
              right={<Badge label={deltaLabel(x.ecart)} tone="success" />}
              onPress={() => onOpen(x)}
            />
          ))}
        </Group>
      ) : (
        <Text style={[txt.sub, s.foot]}>Aucune progression pour le moment.</Text>
      )}
    </>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingTop: sp.xs, paddingBottom: sp.xxl, gap: sp.lg },
  foot: { textAlign: 'center' },
});
