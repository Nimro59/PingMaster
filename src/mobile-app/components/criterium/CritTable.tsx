import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Card } from '@/components/ui/Card';
import { C, gs, sp, tone, txt } from '@/constants/theme';
import type { LigneCrit } from '@/types';

type Props = { rows: LigneCrit[]; onOpen: (x: LigneCrit) => void };

// Classement of a critérium group: place, player and club, FFTT classement, critérium points; the club's players stand
// out and open their FFTT card.
export function CritTable({ rows, onOpen }: Props) {
  return (
    <Card pad={0} style={s.box}>
      <View style={[gs.row, s.line]}>
        <Text style={[txt.caption, s.rang]}>#</Text>
        <Text style={[txt.caption, gs.fill]}>Joueur</Text>
        <Text style={[txt.caption, s.col]}>Clt</Text>
        <Text style={[txt.caption, s.col]}>Pts</Text>
      </View>
      {rows.map((x, i) => {
        const fg = x.du_club ? s.club : null;
        return (
          <Pressable
            key={`${x.nom}-${x.prenom}-${i}`}
            disabled={!x.id}
            onPress={() => onOpen(x)}
            accessibilityRole={x.id ? 'button' : undefined}
            accessibilityLabel={x.id ? `Fiche FFTT de ${x.prenom} ${x.nom}` : undefined}
            style={({ pressed }) => [gs.row, s.line, s.sep, x.du_club && s.mine, pressed && s.pressed]}
          >
            <Text style={[txt.body, txt.num, s.rang, fg]}>{x.rang ?? '–'}</Text>
            <View style={gs.fill}>
              <Text style={[txt.body, fg]} numberOfLines={1}>
                {x.nom} {x.prenom}
              </Text>
              <Text style={txt.sub} numberOfLines={1}>
                {x.rang == null ? `${x.club} · non classé` : x.club}
              </Text>
            </View>
            <Text style={[txt.sub, txt.num, s.col]}>{x.clt ?? '–'}</Text>
            <Text style={[txt.body, txt.num, s.col, fg]}>{x.points ?? '–'}</Text>
          </Pressable>
        );
      })}
    </Card>
  );
}

const s = StyleSheet.create({
  box: { overflow: 'hidden' },
  line: { gap: sp.sm, paddingHorizontal: sp.md, paddingVertical: sp.sm },
  sep: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: C.border },
  mine: { backgroundColor: tone.primary.bg },
  pressed: { backgroundColor: C.bgElevated },
  club: { color: C.primary },
  rang: { width: 28, textAlign: 'center' },
  col: { minWidth: 40, textAlign: 'right' },
});
