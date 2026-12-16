import { StyleSheet, Text, View } from 'react-native';
import { Card } from '@/components/ui/Card';
import { C, gs, sp, tone, txt } from '@/constants/theme';
import type { LignePoule } from '@/types';

// FFTT classement of a poule; the club's team stands out.
export function PouleTable({ rows }: { rows: LignePoule[] }) {
  return (
    <Card pad={0} style={s.box}>
      <View style={[gs.row, s.line]}>
        <Text style={[txt.caption, s.rang]}>#</Text>
        <Text style={[txt.caption, gs.fill]}>Équipe</Text>
        <Text style={[txt.caption, s.col]}>J</Text>
        <Text style={[txt.caption, s.col, s.vnd]}>V-N-D</Text>
        <Text style={[txt.caption, s.col]}>Pts</Text>
      </View>
      {rows.map((c, i) => {
        const fg = c.club ? s.club : null;
        return (
          <View key={`${c.equipe}-${i}`} style={[gs.row, s.line, s.sep, c.club && s.mine]}>
            <Text style={[txt.body, txt.num, s.rang, fg]}>{c.rang ?? '–'}</Text>
            <Text style={[txt.body, gs.fill, fg]} numberOfLines={1}>
              {c.equipe}
            </Text>
            <Text style={[txt.sub, txt.num, s.col]}>{c.joue ?? '–'}</Text>
            <Text style={[txt.sub, txt.num, s.col, s.vnd]}>
              {c.vic ?? 0}-{c.nul ?? 0}-{c.def ?? 0}
            </Text>
            <Text style={[txt.body, txt.num, s.col, fg]}>{c.pts ?? '–'}</Text>
          </View>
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
  club: { color: C.primary },
  rang: { width: 24, textAlign: 'center' },
  col: { minWidth: 32, textAlign: 'right' },
  vnd: { minWidth: 56 },
});
