import type { ReactElement, ReactNode } from 'react';
import { RefreshControlProps, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Badge } from '@/components/ui/Badge';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Empty } from '@/components/ui/Empty';
import { Section } from '@/components/ui/Group';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import { context } from '@/hooks/useTournoi';
import type { Match, TournoiDetail } from '@/types';
import { ago, plural } from '@/utils/fmt';

type Props = {
  d: TournoiDetail;
  isOrga: boolean;
  onScore: (m: Match) => void;
  onLive: (m: Match) => void;
  onRelease: (m: Match) => void;
  onCall: (m: Match, table: number) => void;
  refresh: ReactElement<RefreshControlProps>;
  foot?: ReactNode;
};

// « Appel des matchs » : who plays where, refreshed by the screen while the tournament runs.
export function TablesView({ d, isOrga, onScore, onLive, onRelease, onCall, refresh, foot }: Props) {
  const libre = d.tables.find(x => !x.match && x.num <= d.tournoi.nb_tables)?.num;
  const mine = d.tables.find(x => x.match?.moi);
  const next = d.file.find(m => m.moi);

  if (d.tournoi.status === 'inscription') {
    return <Empty icon="grid-outline" title="Pas encore de match" sub="Les tables s’activent au lancement des poules." />;
  }

  return (
    <ScrollView contentContainerStyle={s.body} refreshControl={refresh}>
      {!!mine?.match && (
        <Card style={[gs.row, s.call]}>
          <View style={[gs.center, s.num]}>
            <Text style={[s.numTxt, txt.num]}>{mine.num}</Text>
          </View>
          <View style={gs.fill}>
            <Text style={[txt.caption, s.callCap]}>À toi de jouer · table {mine.num}</Text>
            <Text style={txt.h2} numberOfLines={2}>
              {mine.match.j1} contre {mine.match.j2}
            </Text>
          </View>
        </Card>
      )}
      {!mine && !!next && (
        <Card style={s.soon}>
          <Text style={txt.caption}>Ton prochain match</Text>
          <Text style={txt.body}>
            {next.j1} contre {next.j2}
          </Text>
          <Text style={txt.sub}>Appelé dès qu’une table se libère.</Text>
        </Card>
      )}

      <Section title="Tables">
        <View style={s.grid}>
          {d.tables.map(({ num, match: m }) => (
            <Card key={num} pad={sp.md} style={[s.table, m?.moi && s.mineCard]}>
              <View style={gs.between}>
                <Text style={[txt.caption, s.tableCap]}>Table {num}</Text>
                {m ? <Text style={[txt.sub, txt.num]}>{ago(m.appele_le)}</Text> : <Badge label="Libre" tone="muted" />}
              </View>
              {m ? (
                <>
                  <Players m={m} />
                  <Text style={txt.sub} numberOfLines={1}>
                    {context(m)}
                    {m.arbitre ? ` · arbitre : ${m.arbitre}` : ''}
                  </Text>
                  <View style={[gs.row, s.acts]}>
                    {isOrga && <Btn label="Score" icon="create-outline" size="sm" onPress={() => onScore(m)} />}
                    <IconBtn icon="radio-outline" size={36} label="Diffuser en direct" onPress={() => onLive(m)} />
                    {isOrga && (
                      <IconBtn icon="pause-outline" size={36} label="Remettre en attente" onPress={() => onRelease(m)} />
                    )}
                  </View>
                </>
              ) : (
                <Text style={txt.sub}>Aucun match prêt pour l’instant.</Text>
              )}
            </Card>
          ))}
        </View>
      </Section>

      <Section title="À suivre">
        {d.file.length ? (
          <Card pad={0}>
            {d.file.map((m, i) => (
              <View key={m.id} style={[gs.row, s.row, i > 0 && s.sep, m.moi && s.mineRow]}>
                <Text style={[s.rank, txt.num]}>{i + 1}</Text>
                <View style={gs.fill}>
                  <Text style={txt.body} numberOfLines={1}>
                    {m.j1} – {m.j2}
                  </Text>
                  <Text style={txt.sub} numberOfLines={1}>
                    {context(m)}
                  </Text>
                </View>
                {isOrga && !!libre && (
                  <Btn label={`Table ${libre}`} size="sm" variant="secondary" onPress={() => onCall(m, libre)} />
                )}
              </View>
            ))}
          </Card>
        ) : (
          <Text style={txt.sub}>Aucun match prêt en attente de table.</Text>
        )}
        {d.attente > 0 && (
          <Text style={[txt.sub, txt.num]}>
            {plural(d.attente, 'match attend', 'matchs attendent')} qu’un joueur se libère.
          </Text>
        )}
      </Section>
      {foot}
    </ScrollView>
  );
}

function Players({ m }: { m: Match }) {
  const plus = (side: 1 | 2) => (m.handicap?.joueur === side ? ` (+${m.handicap.points})` : '');
  return (
    <View style={s.players}>
      <Text style={txt.body} numberOfLines={1}>
        {m.j1}
        <Text style={[s.hand, txt.num]}>{plus(1)}</Text>
      </Text>
      <Text style={[txt.caption, s.vs]}>contre</Text>
      <Text style={txt.body} numberOfLines={1}>
        {m.j2}
        <Text style={[s.hand, txt.num]}>{plus(2)}</Text>
      </Text>
    </View>
  );
}

const s = StyleSheet.create({
  body: { padding: sp.lg, gap: sp.xl, paddingBottom: sp.xxl },
  call: { gap: sp.md, borderColor: C.primary, backgroundColor: C.primaryMuted },
  num: { width: 56, height: 56, borderRadius: rad.md, backgroundColor: C.primary },
  numTxt: { color: C.white, fontSize: 28, fontWeight: '800' },
  callCap: { color: C.primary },
  soon: { gap: sp.xs },
  grid: { gap: sp.md },
  table: { gap: sp.sm },
  mineCard: { borderColor: C.primary },
  tableCap: { color: C.textMain, fontSize: 13, fontWeight: '800', letterSpacing: 1 },
  players: { gap: 2 },
  vs: { color: C.textMuted },
  hand: { color: C.live, fontSize: 13, fontWeight: '800' },
  acts: { gap: sp.sm, justifyContent: 'flex-end' },
  row: { gap: sp.md, paddingHorizontal: sp.lg, paddingVertical: sp.md },
  sep: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: C.border },
  mineRow: { backgroundColor: C.primaryMuted },
  rank: { width: 20, color: C.textMuted, fontSize: 13, fontWeight: '700' },
});
