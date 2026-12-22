import { StyleSheet, Text, View } from 'react-native';
import { C, gs, sp, txt } from '@/constants/theme';
import type { Bilan, Place } from '@/types';
import { deltaLabel, placeLabel } from '@/utils/fmt';

type Props = { bilan: Bilan; place?: Partial<Place> | null; rang?: number | null };

// A team in four figures: place, points, goal-average, record. The FFTT classement first, else the club's entries.
export function BilanEquipe({ bilan: b, place, rang }: Props) {
  const r = place?.rang ?? rang;
  const pts = place?.pts ?? b.points;
  const ga = place?.ga;
  return (
    <View style={[gs.row, s.figs]}>
      <Fig val={r ? placeLabel(r) : '–'} label={place?.equipes ? `sur ${place.equipes}` : 'place'} isTop={r === 1} />
      <Fig val={String(pts)} label={pts > 1 ? 'points' : 'point'} />
      {ga != null && <Fig val={deltaLabel(ga)} label="goal-average" />}
      <Fig val={`${b.victoires}-${b.nuls}-${b.defaites}`} label="V-N-D" />
    </View>
  );
}

const DEPART: Record<NonNullable<Place['regle']>, string> = {
  parties: ' : le goal\u2011average les départage',
  directe: ' : leurs rencontres directes les départagent',
};

export const egaliteTxt = (p?: Partial<Place> | null) =>
  p?.egalite
    ? `À égalité de points avec ${p.egalite > 1 ? `${p.egalite} autres équipes` : 'une autre équipe'}${p.regle ? DEPART[p.regle] : ''}.`
    : null;

function Fig({ val, label, isTop }: { val: string; label: string; isTop?: boolean }) {
  return (
    <View>
      <Text style={[txt.fig, isTop && s.top]}>{val}</Text>
      <Text style={[txt.sub, txt.num]}>{label}</Text>
    </View>
  );
}

const s = StyleSheet.create({
  figs: { gap: sp.xl, flexWrap: 'wrap', alignItems: 'flex-start' },
  top: { color: C.live },
});
