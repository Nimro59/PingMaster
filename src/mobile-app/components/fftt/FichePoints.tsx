import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { PtsLine, recordOf } from '@/components/club/PtsLine';
import { StatGrid, type Stat } from '@/components/club/StatTile';
import { Badge } from '@/components/ui/Badge';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Group, Row, Section } from '@/components/ui/Group';
import { C, gs, sp, txt } from '@/constants/theme';
import { progTone } from '@/hooks/useStats';
import type { FicheFFTT, PhasePoints } from '@/types';
import { cltLabel, deltaLabel, phaseNom, plural, ptsLabel, saisonLabel } from '@/utils/fmt';

const rangLabel = (r: number | null) => (r == null ? '—' : r === 1 ? '1er' : `${r}e`);

// Points: monthly situation; official: points of the phase (they give the classement); the gaps start from there.
function toStats(f: FicheFFTT, record: PhasePoints | null): Stat[] {
  return [
    { label: 'Points', value: ptsLabel(f.points), icon: 'stats-chart-outline', t: 'primary', sub: 'Situation du mois' },
    {
      label: 'Classement',
      value: cltLabel(f.clt),
      icon: 'ribbon-outline',
      t: 'accent',
      sub: f.officiels == null ? 'Non classé' : `${ptsLabel(f.officiels, true)} officiels`,
    },
    {
      label: 'Mois',
      value: deltaLabel(f.mois),
      icon: 'trending-up',
      t: progTone(f.mois),
      sub: 'Depuis la situation précédente',
    },
    {
      label: `Phase ${f.phase.numero}`,
      value: deltaLabel(f.progression),
      icon: 'trending-up',
      t: progTone(f.progression),
      sub: 'Depuis le début de la phase',
    },
    {
      label: 'Saison',
      value: deltaLabel(f.saison),
      icon: 'calendar-outline',
      t: progTone(f.saison),
      sub: f.initiaux == null ? 'Pas de points de départ' : `Depuis ${ptsLabel(f.initiaux, true)}`,
    },
    {
      label: 'Record',
      value: record ? ptsLabel(record.points) : '—',
      icon: 'trophy-outline',
      t: 'live',
      sub: record ? `Points officiels, ${phaseNom(record)}` : 'Aucune phase classée',
    },
  ];
}

export function FichePoints({ f }: { f: FicheFFTT }) {
  const [isAll, setAll] = useState(false);
  const r = f.rangs;
  return (
    <>
      <StatGrid stats={toStats(f, recordOf(f.phases))} />

      {f.propose != null && f.propose !== f.clt && (
        <Group title="Classement proposé">
          <Row
            icon="ribbon-outline"
            t="accent"
            label={`${f.propose} au lieu de ${cltLabel(f.clt)}`}
            sub="Proposition de la FFTT d’après la dernière situation mensuelle"
          />
        </Group>
      )}

      {!!r && (
        <Group title="Rangs">
          <Row icon="map-outline" t="primary" label="Départemental" right={<Rang r={r.departement} />} />
          <Row icon="flag-outline" t="accent" label="Régional" right={<Rang r={r.region} />} />
          <Row icon="podium-outline" t="live" label="National" right={<Rang r={r.national} />} />
          {!!r.mois && (
            <Row
              icon={r.mois > 0 ? 'arrow-up-outline' : 'arrow-down-outline'}
              t={progTone(r.mois)}
              label="Sur le mois"
              sub="Classement général de la FFTT"
              right={<Badge label={`${r.mois > 0 ? '+' : '−'}${plural(Math.abs(r.mois), 'place')}`} tone={progTone(r.mois)} />}
            />
          )}
        </Group>
      )}

      {f.phases.length > 1 && (
        <Section title={`Parcours depuis ${saisonLabel(f.phases[0].saison)}`}>
          <Card style={s.card}>
            <PtsLine data={f.phases} />
            {isAll && <Saisons phases={f.phases} />}
            <Btn
              label={isAll ? 'Masquer le détail' : 'Détail par saison'}
              icon={isAll ? 'chevron-up' : 'list-outline'}
              variant="ghost"
              size="sm"
              onPress={() => setAll(!isAll)}
            />
          </Card>
        </Section>
      )}
    </>
  );
}

const Rang = ({ r }: { r: number | null }) => <Text style={[txt.body, txt.num]}>{rangLabel(r)}</Text>;

function Saisons({ phases }: { phases: PhasePoints[] }) {
  const saisons = [...new Set(phases.map(p => p.saison))].reverse();
  const pts = (saison: number, numero: number) => phases.find(p => p.saison === saison && p.numero === numero)?.points;
  return (
    <View>
      <View style={[gs.row, s.line]}>
        <Text style={[txt.caption, gs.fill]}>Saison</Text>
        <Text style={[txt.caption, s.col]}>Phase 1</Text>
        <Text style={[txt.caption, s.col]}>Phase 2</Text>
      </View>
      {saisons.map(x => (
        <View key={x} style={[gs.row, s.line, s.sep]}>
          <Text style={[txt.sub, txt.num, gs.fill]}>{saisonLabel(x)}</Text>
          {[1, 2].map(n => (
            <Text key={n} style={[txt.body, txt.num, s.col]}>
              {pts(x, n) == null ? '—' : ptsLabel(pts(x, n))}
            </Text>
          ))}
        </View>
      ))}
    </View>
  );
}

const s = StyleSheet.create({
  card: { gap: sp.md },
  line: { gap: sp.sm, paddingVertical: sp.sm },
  sep: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: C.border },
  col: { width: 72, textAlign: 'right' },
});
