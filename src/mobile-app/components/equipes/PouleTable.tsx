import { StyleSheet, Text, View } from 'react-native';
import { Card } from '@/components/ui/Card';
import { C, gs, sp, tone, txt } from '@/constants/theme';
import type { Egalite, LignePoule } from '@/types';
import { deltaLabel } from '@/utils/fmt';

const REGLE: Record<NonNullable<Egalite['regle']>, string> = {
  parties: 'le goal-average départage',
  directe: 'le résultat entre elles départage',
};

const explique = (e: Egalite, rows: LignePoule[]) => {
  const noms = e.equipes.map(n => {
    const ga = rows.find(r => r.equipe === n)?.ga;
    return e.regle === 'parties' && ga != null ? `${n} (${deltaLabel(ga)})` : n;
  });
  return `À ${e.pts} points, ${e.regle ? REGLE[e.regle] : 'ordre donné par la FFTT'} : ${noms.join(', puis ')}.`;
};

// FFTT classement of a poule, goal-average included; the club's team stands out, and ties are explained below.
export function PouleTable({ rows, egalites = [] }: { rows: LignePoule[]; egalites?: Egalite[] }) {
  const isOurs = (e: Egalite) => rows.some(r => r.club && e.equipes.includes(r.equipe));
  return (
    <View style={s.wrap}>
      <Card pad={0} style={s.box}>
        <View style={[gs.row, s.line, s.th]}>
          <Text style={[txt.sub, gs.fill, s.team]}>Équipe</Text>
          <Text style={[txt.sub, s.j]}>J</Text>
          <Text style={[txt.sub, s.pts]}>Pts</Text>
          <Text style={[txt.sub, s.ga]}>GA</Text>
        </View>
        {rows.map((c, i) => {
          const fg = c.club ? s.club : null;
          return (
            <View
              key={`${c.equipe}-${i}`}
              accessible
              accessibilityLabel={`${c.rang ?? ''} ${c.equipe}, ${c.pts ?? 0} points, goal-average ${deltaLabel(c.ga)}, ${c.vic ?? 0} victoires, ${c.nul ?? 0} nuls, ${c.def ?? 0} défaites`}
              style={[gs.row, s.line, s.sep, c.club && s.mine]}
            >
              <Text style={[txt.h3, txt.num, s.rang, fg]}>{c.rang ?? '–'}</Text>
              <View style={gs.fill}>
                <Text style={[txt.body, fg]} numberOfLines={1}>
                  {c.equipe}
                </Text>
                <Text style={[txt.sub, txt.num]}>
                  {c.vic ?? 0} V, {c.nul ?? 0} N, {c.def ?? 0} D
                </Text>
              </View>
              <Text style={[txt.sub, txt.num, s.j]}>{c.joue ?? '–'}</Text>
              <Text style={[txt.h3, txt.num, s.pts, fg]}>{c.pts ?? '–'}</Text>
              <Text style={[txt.body, txt.num, s.ga, fg]}>{c.ga == null ? '–' : deltaLabel(c.ga)}</Text>
            </View>
          );
        })}
      </Card>
      {[...egalites].sort((a, b) => Number(isOurs(b)) - Number(isOurs(a))).map(e => (
        <Text key={e.pts} style={[txt.sub, txt.num, isOurs(e) && s.ours]}>
          {explique(e, rows)}
        </Text>
      ))}
      <Text style={txt.sub}>GA : goal-average, parties gagnées moins parties perdues. J : rencontres jouées.</Text>
    </View>
  );
}

const s = StyleSheet.create({
  wrap: { gap: sp.sm },
  box: { overflow: 'hidden' },
  line: { gap: sp.sm, paddingHorizontal: sp.md, paddingVertical: sp.sm },
  th: { paddingTop: sp.md, paddingBottom: sp.xs },
  sep: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: C.border },
  mine: { backgroundColor: tone.primary.bg },
  club: { color: C.primary },
  ours: { color: C.textMain },
  team: { paddingLeft: 24 + sp.sm },
  rang: { width: 24, textAlign: 'center' },
  j: { width: 24, textAlign: 'right' },
  pts: { width: 32, textAlign: 'right' },
  ga: { width: 40, textAlign: 'right' },
});
