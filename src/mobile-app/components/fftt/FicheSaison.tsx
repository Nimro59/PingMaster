import { StyleSheet, Text } from 'react-native';
import { StatGrid, type Stat } from '@/components/club/StatTile';
import { Analyse, Niveaux } from '@/components/fftt/Forme';
import { Card } from '@/components/ui/Card';
import { Group, Row, Section } from '@/components/ui/Group';
import { sp, tone, txt } from '@/constants/theme';
import { progTone } from '@/hooks/useStats';
import type { CritTour, FicheFFTT, VD } from '@/types';
import { cap, critPlace, deltaDec, dmy, moisLabel, vdLabel, vdShort } from '@/utils/fmt';

function toStats({ bilan: b, analyse: a }: FicheFFTT): Stat[] {
  const n = b.victoires + b.defaites;
  return [
    {
      label: 'Victoires',
      value: n ? `${Math.round((100 * b.victoires) / n)} %` : '–',
      sub: n ? `${b.victoires} sur ${n} parties` : 'Aucune partie jouée',
    },
    { label: 'Performances', value: String(a.perfs), sub: 'Victoires contre mieux classé' },
    { label: 'Contre-performances', value: String(a.contres), sub: 'Défaites contre moins bien classé' },
    {
      label: 'En attente',
      value: a.attente ? String(a.attente.parties) : '–',
      sub: !a.attente ? 'Indisponible' : a.attente.parties ? `${vdShort(a.attente)}, pas encore dans les points` : 'Tout est compté',
    },
  ];
}

export function FicheSaison({ f, onTour }: { f: FicheFFTT; onTour: (t: CritTour) => void }) {
  const { belle, mois, epreuves, adversaires, niveaux } = f.analyse;
  if (!mois.length && !f.criterium?.length) {
    return (
      <Section title="Saison">
        <Card>
          <Text style={[txt.sub, s.none]}>Aucune partie enregistrée à la FFTT cette saison.</Text>
        </Card>
      </Section>
    );
  }
  return (
    <>
      <Analyse f={f} />

      <Section title="Bilan">
        <StatGrid stats={toStats(f)} />
      </Section>

      <Section title="Selon l’adversaire">
        <Niveaux rows={niveaux} />
      </Section>

      {!!belle && (
        <Group title="Plus belle victoire" isFull>
          <Row
            label={`${belle.adversaire} (${belle.clt})`}
            sub={[belle.date ? dmy(belle.date) : null, belle.epreuve].filter(Boolean).join(', ')}
          />
        </Group>
      )}

      {!!f.criterium?.length && (
        <Group title="Critérium fédéral" isFull>
          {f.criterium.map(t => (
            <Row
              key={t.tableau}
              label={`Tour ${t.tour}, ${t.division}`}
              sub={[t.niveau, t.date ? dmy(t.date) : null, t.points != null ? `${t.points} pts` : null].filter(Boolean).join(', ')}
              right={<Text style={[txt.h3, txt.num]}>{critPlace(t.rang)}</Text>}
              onPress={() => onTour(t)}
            />
          ))}
        </Group>
      )}

      {!!mois.length && (
        <Group title="Mois par mois" isFull>
          {mois.map(m => (
            <Row
              key={m.mois}
              label={cap(moisLabel(m.mois))}
              sub={vdLabel(m)}
              right={
                m.points == null ? (
                  <Text style={txt.sub}>En attente</Text>
                ) : (
                  <Text style={[txt.h3, txt.num, { color: tone[progTone(m.points)].fg }]}>{deltaDec(m.points)}</Text>
                )
              }
            />
          ))}
        </Group>
      )}

      {epreuves.length > 1 && (
        <Group title="Par épreuve" isFull>
          {epreuves.map(e => (
            <Row key={e.epreuve} label={e.epreuve} right={<Vd x={e} />} />
          ))}
        </Group>
      )}

      {!!adversaires.length && (
        <Group title="Adversaires rencontrés plusieurs fois" isFull>
          {adversaires.map(a => (
            <Row key={a.nom} label={`${a.nom}${a.clt ? ` (${a.clt})` : ''}`} right={<Vd x={a} />} />
          ))}
        </Group>
      )}
    </>
  );
}

const Vd = ({ x }: { x: VD }) => <Text style={[txt.body, txt.num]}>{vdShort(x)}</Text>;

const s = StyleSheet.create({
  none: { textAlign: 'center', paddingVertical: sp.md },
});
