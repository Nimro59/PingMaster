import { StyleSheet, Text } from 'react-native';
import { StatGrid, type Stat } from '@/components/club/StatTile';
import { Badge } from '@/components/ui/Badge';
import { Card } from '@/components/ui/Card';
import { Group, Row, Section } from '@/components/ui/Group';
import { sp, txt } from '@/constants/theme';
import { progTone } from '@/hooks/useStats';
import type { CritTour, FicheFFTT, VD } from '@/types';
import { critPlace, deltaDec, dmy, moisLabel, vdLabel } from '@/utils/fmt';

function toStats({ bilan: b, analyse: a }: FicheFFTT): Stat[] {
  const n = b.victoires + b.defaites;
  return [
    {
      label: 'Victoires',
      value: `${b.victoires}/${n}`,
      icon: 'checkmark-done-outline',
      t: 'success',
      sub: n ? `${Math.round((100 * b.victoires) / n)} % des parties` : 'Aucune partie jouée',
    },
    { label: 'Performances', value: String(a.perfs), icon: 'flash-outline', t: 'live', sub: 'Victoires sur mieux classé' },
    {
      label: 'Contre-perfs',
      value: String(a.contres),
      icon: 'arrow-down-circle-outline',
      t: a.contres ? 'danger' : 'muted',
      sub: 'Défaites contre moins bien classé',
    },
    {
      label: 'En attente',
      value: a.attente ? String(a.attente.parties) : '—',
      icon: 'hourglass-outline',
      t: 'accent',
      sub: !a.attente ? 'Indisponible' : a.attente.parties ? `${vdLabel(a.attente)}, pas encore dans les points` : 'Tout est compté',
    },
  ];
}

export function FicheSaison({ f, onTour }: { f: FicheFFTT; onTour: (t: CritTour) => void }) {
  const { belle, mois, epreuves, adversaires } = f.analyse;
  return (
    <>
      <StatGrid stats={toStats(f)} />

      {!!belle && (
        <Group title="Plus belle victoire">
          <Row
            icon="star-outline"
            t="live"
            label={`${belle.adversaire} (${belle.clt})`}
            sub={[belle.date ? dmy(belle.date) : null, belle.epreuve].filter(Boolean).join(' · ')}
          />
        </Group>
      )}

      {!!f.criterium?.length && (
        <Group title="Critérium fédéral">
          {f.criterium.map(t => (
            <Row
              key={t.tableau}
              icon="trophy-outline"
              t="live"
              label={`Tour ${t.tour} · ${t.division}`}
              sub={[t.niveau, t.date ? dmy(t.date) : null, t.points != null ? `${t.points} pts` : null].filter(Boolean).join(' · ')}
              right={<Text style={[txt.body, txt.num]}>{critPlace(t.rang)}</Text>}
              onPress={() => onTour(t)}
            />
          ))}
        </Group>
      )}

      {!!mois.length && (
        <Group title="Mois par mois">
          {mois.map(m => (
            <Row
              key={m.mois}
              icon="calendar-outline"
              t="primary"
              label={moisLabel(m.mois)}
              sub={vdLabel(m)}
              right={
                m.points == null ? <Text style={txt.sub}>en attente</Text> : <Badge label={deltaDec(m.points)} tone={progTone(m.points)} />
              }
            />
          ))}
        </Group>
      )}

      {epreuves.length > 1 && (
        <Group title="Par épreuve">
          {epreuves.map(e => (
            <Row key={e.epreuve} icon="layers-outline" t="accent" label={e.epreuve} right={<Vd x={e} />} />
          ))}
        </Group>
      )}

      {!!adversaires.length && (
        <Group title="Adversaires rencontrés plusieurs fois">
          {adversaires.map(a => (
            <Row
              key={a.nom}
              icon="repeat-outline"
              t="muted"
              label={`${a.nom}${a.clt ? ` (${a.clt})` : ''}`}
              right={<Vd x={a} />}
            />
          ))}
        </Group>
      )}

      {!mois.length && (
        <Section title="Saison">
          <Card>
            <Text style={[txt.sub, s.none]}>Aucune partie enregistrée à la FFTT cette saison.</Text>
          </Card>
        </Section>
      )}
    </>
  );
}

const Vd = ({ x }: { x: VD }) => <Text style={[txt.body, txt.num]}>{vdLabel(x)}</Text>;

const s = StyleSheet.create({
  none: { textAlign: 'center', paddingVertical: sp.md },
});
