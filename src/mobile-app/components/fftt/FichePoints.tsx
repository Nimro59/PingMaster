import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { PtsLine, recordOf } from '@/components/club/PtsLine';
import { StatGrid, type Stat } from '@/components/club/StatTile';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Group, List, Row, Section } from '@/components/ui/Group';
import { C, gs, sp, txt } from '@/constants/theme';
import { progTone } from '@/hooks/useStats';
import type { FicheFFTT, PhasePoints } from '@/types';
import { cltLabel, deltaLabel, phaseNom, placeLabel, plural, ptsLabel, saisonLabel } from '@/utils/fmt';

const gainTone = (d: number | null) => (d ? progTone(d) : undefined);

// Points: monthly situation; official: points of the phase (they give the classement); the gaps start from there.
function toStats(f: FicheFFTT, record: PhasePoints | null): Stat[] {
  return [
    { label: 'Points', value: ptsLabel(f.points), sub: 'Situation du mois' },
    {
      label: 'Classement',
      value: cltLabel(f.clt),
      sub: f.officiels == null ? 'Non classé' : `${ptsLabel(f.officiels, true)} officiels`,
    },
    { label: 'Ce mois-ci', value: deltaLabel(f.mois), t: gainTone(f.mois), sub: 'Depuis la situation précédente' },
    {
      label: `Phase ${f.phase.numero}`,
      value: deltaLabel(f.progression),
      t: gainTone(f.progression),
      sub: 'Depuis le début de la phase',
    },
    {
      label: 'Saison',
      value: deltaLabel(f.saison),
      t: gainTone(f.saison),
      sub: f.initiaux == null ? 'Pas de points de départ' : `Depuis ${ptsLabel(f.initiaux, true)}`,
    },
    {
      label: 'Record',
      value: record ? ptsLabel(record.points) : '–',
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
        <List isFull>
          <Row
            label={`Classement proposé : ${f.propose} au lieu de ${cltLabel(f.clt)}`}
            sub="Proposition de la FFTT d’après la dernière situation mensuelle"
          />
        </List>
      )}

      {!!r && (
        <Group title="Rangs" isFull>
          <Row label="Départemental" right={<Rang r={r.departement} />} />
          <Row label="Régional" right={<Rang r={r.region} />} />
          <Row
            label="National"
            sub={r.mois ? rangMois(r.mois) : undefined}
            right={<Rang r={r.national} />}
          />
        </Group>
      )}

      {f.phases.length > 1 && (
        <Section title={`Parcours depuis ${saisonLabel(f.phases[0].saison)}`}>
          <Card style={s.card}>
            <PtsLine data={f.phases} />
            {isAll && <Saisons phases={f.phases} />}
            <Btn
              label={isAll ? 'Masquer le détail' : 'Détail par saison'}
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

const rangMois = (n: number) => {
  const k = Math.abs(n);
  return `${plural(k, 'place')} ${n > 0 ? 'gagnée' : 'perdue'}${k > 1 ? 's' : ''} ce mois-ci`;
};

const Rang = ({ r }: { r: number | null }) => <Text style={[txt.h3, txt.num]}>{r == null ? '–' : placeLabel(r)}</Text>;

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
              {pts(x, n) == null ? '–' : ptsLabel(pts(x, n))}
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
