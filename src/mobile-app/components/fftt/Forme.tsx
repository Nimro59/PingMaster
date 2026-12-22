import { useRouter } from 'expo-router';
import { StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Group, Row, Section } from '@/components/ui/Group';
import { C, gs, rad, sp, tone, txt, type Tone } from '@/constants/theme';
import type { FicheFFTT, FormeFFTT, Niveau, ParNiveau, Rival } from '@/types';
import { plural, vdLabel, vdShort } from '@/utils/fmt';

export const NIVEAU: Record<FormeFFTT['niveau'], { label: string; t: Tone }> = {
  hausse: { label: 'En forme', t: 'success' },
  stable: { label: 'Dans ses points', t: 'muted' },
  baisse: { label: 'En dessous de ses points', t: 'danger' },
};

const FACE: Record<Niveau, string> = { mieux: 'Contre mieux classé', egal: 'Contre même niveau', moins: 'Contre moins bien classé' };

const dec = (v: number) => String(Math.abs(v)).replace('.', ',');

const ecartTxt = (e: number | null) =>
  !e ? null : `${dec(e)} victoire${Math.abs(e) >= 2 ? 's' : ''} de ${e > 0 ? 'plus' : 'moins'} que ses points ne l’annonçaient`;

// Last matches, latest on the right: a letter in each mark, so that the colour is never alone.
export function Serie({ parties }: { parties: boolean[] }) {
  return (
    <View style={[gs.row, s.serie]} accessible accessibilityLabel={`Dernières parties : ${parties.map(v => (v ? 'victoire' : 'défaite')).join(', ')}`}>
      {parties.map((v, i) => (
        <View key={i} style={[gs.center, s.mark, v ? s.won : s.lost]}>
          <Text style={[s.letter, v && s.onWon]}>{v ? 'V' : 'D'}</Text>
        </View>
      ))}
    </View>
  );
}

function FormeCard({ f }: { f: FormeFFTT }) {
  const n = NIVEAU[f.niveau];
  const suite = f.suite.nombre > 1 ? `${plural(f.suite.nombre, f.suite.victoires ? 'victoire' : 'défaite')} de suite` : null;
  const detail = [suite, ecartTxt(f.ecart)].filter(Boolean).join(', ');
  return (
    <Card style={s.card}>
      <View style={[gs.row, s.head]}>
        <Text style={[txt.h3, gs.fill, n.t !== 'muted' && { color: tone[n.t].fg }]}>{n.label}</Text>
        <Text style={[txt.sub, txt.num]}>{vdShort(f)}</Text>
      </View>
      <Serie parties={f.parties} />
      {!!detail && <Text style={[txt.sub, txt.num]}>{detail.charAt(0).toUpperCase() + detail.slice(1)}.</Text>}
    </Card>
  );
}

const rivalLabel = (r: Rival) => `${r.nom}${r.clt ? ` (${r.clt})` : ''}`;

export function Niveaux({ rows }: { rows: ParNiveau }) {
  return (
    <Card style={s.card}>
      {rows.map(x => {
        const n = x.victoires + x.defaites;
        const pct = n ? Math.round((100 * x.victoires) / n) : 0;
        return (
          <View key={x.niveau} style={s.niveau} accessible accessibilityLabel={`${FACE[x.niveau]} : ${vdLabel(x)}`}>
            <View style={[gs.row, s.head]}>
              <Text style={[txt.body, gs.fill]}>{FACE[x.niveau]}</Text>
              <Text style={[txt.sub, txt.num]}>{n ? `${vdShort(x)} (${pct} %)` : 'Aucune partie'}</Text>
            </View>
            <View style={s.track}>
              <View style={[s.bar, { width: `${pct}%` }]} />
            </View>
          </View>
        );
      })}
    </Card>
  );
}

// « Moneyball »: form of the moment, the opponent who always wins, and the way to the match forecast.
export function Analyse({ f }: { f: FicheFFTT }) {
  const router = useRouter();
  const { forme, bete, favori } = f.analyse;
  return (
    <>
      <Section title="Forme du moment">
        {forme ? (
          <FormeCard f={forme} />
        ) : (
          <Text style={txt.sub}>Elle se calcule à partir de trois parties jouées dans la saison.</Text>
        )}
        <Btn
          label="Prévoir un match"
          variant="secondary"
          onPress={() => router.push({ pathname: '/public/duel', params: { a: f.id } })}
        />
      </Section>
      {(!!bete || !!favori) && (
        <Group title="Rivaux de la saison" isFull>
          {!!bete && <Row label={rivalLabel(bete)} sub={`Bête noire : ${vdLabel(bete)}`} />}
          {!!favori && <Row label={rivalLabel(favori)} sub={`Adversaire favori : ${vdLabel(favori)}`} />}
        </Group>
      )}
    </>
  );
}

const s = StyleSheet.create({
  card: { gap: sp.md },
  head: { gap: sp.md },
  serie: { gap: 6 },
  mark: { flex: 1, maxWidth: 30, aspectRatio: 1, borderRadius: rad.full, borderWidth: 1.5 },
  won: { backgroundColor: C.success, borderColor: C.success },
  lost: { borderColor: C.danger },
  letter: { color: C.danger, fontSize: 13, fontWeight: '700' },
  onWon: { color: C.bgMain },
  niveau: { gap: 6 },
  track: { height: 6, borderRadius: rad.full, backgroundColor: C.bgElevated, overflow: 'hidden' },
  bar: { height: 6, borderRadius: rad.full, backgroundColor: C.primary },
});
