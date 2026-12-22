import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Card } from '@/components/ui/Card';
import { Dot } from '@/components/ui/Badge';
import { C, gs, sp, tone, txt, type Tone } from '@/constants/theme';
import { RESULTAT, scoreOf } from '@/hooks/useEquipes';
import type { EquipeAccueil, Place, Rencontre } from '@/types';
import { deltaLabel, placeLabel } from '@/utils/fmt';

export type LigneClub = {
  key: string;
  nom: string;
  sub?: string;
  isMine?: boolean;
  place: Partial<Place> | null;
  last: { t: Tone; text: string } | null;
  onPress: () => void;
};

const lastOf = (d: Rencontre | null) =>
  d?.resultat ? { t: RESULTAT[d.resultat].tone, text: `${scoreOf(d) ?? RESULTAT[d.resultat].label}, ${d.adversaire}` } : null;

export const lignesOf = (equipes: EquipeAccueil[], open: (e: EquipeAccueil) => void): LigneClub[] =>
  equipes.map(e => ({
    key: String(e.id),
    nom: e.nom,
    isMine: e.mienne,
    place: e.fftt,
    last: lastOf(e.derniere),
    onPress: () => open(e),
  }));

// Every club team in its poule: place, points and goal-average, with the last result.
export function ClubTable({ rows }: { rows: LigneClub[] }) {
  return (
    <Card pad={0} style={s.box}>
      <View style={[gs.row, s.line, s.th]}>
        <Text style={[txt.sub, gs.fill]}>Équipe</Text>
        <Text style={[txt.sub, s.col]}>Place</Text>
        <Text style={[txt.sub, s.col]}>Pts</Text>
        <Text style={[txt.sub, s.ga]}>GA</Text>
      </View>
      {rows.map(({ key, nom, sub, isMine, place: p, last, onPress }) => (
        <Pressable
          key={key}
          onPress={onPress}
          accessibilityRole="button"
          accessibilityLabel={[
            nom,
            sub,
            p?.rang ? `${placeLabel(p.rang)} sur ${p.equipes}, ${p.pts ?? 0} points, goal-average ${deltaLabel(p.ga)}` : 'classement à venir',
            last ? `dernier résultat ${last.text}` : null,
          ]
            .filter(Boolean)
            .join(', ')}
          style={({ pressed }) => [gs.row, s.line, s.sep, pressed && s.pressed]}
        >
          <View style={gs.fill}>
            <Text style={[txt.h3, isMine && s.mine]} numberOfLines={1}>
              {nom}
            </Text>
            {!!sub && <Text style={txt.sub}>{sub}</Text>}
            {!!last && (
              <View style={[gs.row, s.last]}>
                <Dot color={tone[last.t].fg} size={7} />
                <Text style={[txt.sub, txt.num, gs.fill]} numberOfLines={1}>
                  {last.text}
                </Text>
              </View>
            )}
          </View>
          <Text style={[txt.h3, txt.num, s.col, p?.rang === 1 && s.first]}>{p?.rang ? placeLabel(p.rang) : '–'}</Text>
          <Text style={[txt.body, txt.num, s.col]}>{p?.pts ?? '–'}</Text>
          <Text style={[txt.body, txt.num, s.ga]}>{p?.ga == null ? '–' : deltaLabel(p.ga)}</Text>
        </Pressable>
      ))}
    </Card>
  );
}

const s = StyleSheet.create({
  box: { overflow: 'hidden' },
  line: { gap: sp.sm, paddingHorizontal: sp.lg, paddingVertical: 10 },
  th: { paddingTop: sp.md, paddingBottom: sp.xs },
  sep: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: C.border },
  pressed: { backgroundColor: C.bgElevated },
  last: { gap: 6 },
  col: { width: 40, textAlign: 'right' },
  ga: { width: 38, textAlign: 'right' },
  mine: { color: C.primary },
  first: { color: C.live },
});
