import type { ReactElement, ReactNode } from 'react';
import { RefreshControlProps, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Empty } from '@/components/ui/Empty';
import { List, Section } from '@/components/ui/Group';
import { MatchTable } from '@/components/ui/MatchTable';
import { C, gs, sp, txt } from '@/constants/theme';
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

const avance = (m: Match, side: 1 | 2) => (m.handicap?.joueur === side ? `+${m.handicap.points} par manche` : null);

// « Appel des matchs » : who plays where, refreshed by the screen while the tournament runs.
export function TablesView({ d, isOrga, onScore, onLive, onRelease, onCall, refresh, foot }: Props) {
  const libre = d.tables.find(x => !x.match && x.num <= d.tournoi.nb_tables)?.num;
  const mine = d.tables.find(x => x.match?.moi);
  const next = d.file.find(m => m.moi);
  const moi = new Set(d.inscrits.filter(p => p.moi).map(p => p.id));

  if (d.tournoi.status === 'inscription') {
    return <Empty icon="grid-outline" title="Pas encore de match" sub="Les tables s’activent au lancement des poules." />;
  }

  return (
    <ScrollView contentContainerStyle={s.body} refreshControl={refresh}>
      {!!mine?.match && (
        <Section title="À toi de jouer" sub={`Table ${mine.num}, ${context(mine.match).toLowerCase()}`}>
          <MatchTable
            a={{ nom: mine.match.j1, sub: [avance(mine.match, 1)] }}
            b={{ nom: mine.match.j2, sub: [avance(mine.match, 2)] }}
            ball={mine.match.j1_id != null && moi.has(mine.match.j1_id) ? 'a' : 'b'}
            label={`À toi de jouer, table ${mine.num} : ${mine.match.j1} contre ${mine.match.j2}`}
          />
        </Section>
      )}
      {!mine && !!next && (
        <Card style={s.soon}>
          <Text style={txt.sub}>Ton prochain match</Text>
          <Text style={txt.h3}>
            {next.j1} contre {next.j2}
          </Text>
          <Text style={txt.sub}>Appelé dès qu’une table se libère.</Text>
        </Card>
      )}

      <Section title="Sur les tables">
        <List isFull>
          {d.tables.map(({ num, match: m }) => (
            <View key={num} style={[gs.row, s.table, m?.moi && s.mine]}>
              <Text style={[txt.fig, s.num, !m && s.free]}>{num}</Text>
              {m ? (
                <View style={[gs.fill, s.in]}>
                  <Names m={m} />
                  <Text style={[txt.sub, txt.num]}>
                    {[context(m), m.arbitre && `arbitre ${m.arbitre}`, m.appele_le && ago(m.appele_le).toLowerCase()]
                      .filter(Boolean)
                      .join(', ')}
                  </Text>
                  <View style={[gs.row, s.acts]}>
                    {isOrga && <Btn label="Saisir le score" size="sm" onPress={() => onScore(m)} />}
                    <IconBtn icon="radio-outline" size={38} label="Diffuser en direct" onPress={() => onLive(m)} />
                    {isOrga && <IconBtn icon="pause-outline" size={38} label="Remettre en attente" onPress={() => onRelease(m)} />}
                  </View>
                </View>
              ) : (
                <Text style={txt.sub}>Libre</Text>
              )}
            </View>
          ))}
        </List>
      </Section>

      <Section title="À suivre">
        {d.file.length ? (
          <List isFull>
            {d.file.map(m => (
              <View key={m.id} style={[gs.row, s.row, m.moi && s.mine]}>
                <View style={gs.fill}>
                  <Names m={m} />
                  <Text style={txt.sub}>{context(m)}</Text>
                </View>
                {isOrga && !!libre && <Btn label={`Table ${libre}`} size="sm" variant="secondary" onPress={() => onCall(m, libre)} />}
              </View>
            ))}
          </List>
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

function Names({ m }: { m: Match }) {
  const plus = (side: 1 | 2) => (m.handicap?.joueur === side ? ` (+${m.handicap.points})` : '');
  return (
    <Text style={txt.body}>
      {m.j1}
      {plus(1)}
      <Text style={s.vs}> contre </Text>
      {m.j2}
      {plus(2)}
    </Text>
  );
}

const s = StyleSheet.create({
  body: { padding: sp.lg, paddingTop: 0, gap: sp.xl, paddingBottom: sp.xxl },
  soon: { gap: sp.xs },
  table: { gap: sp.md, paddingHorizontal: sp.lg, paddingVertical: sp.md },
  in: { gap: sp.xxs },
  num: { width: 26, alignSelf: 'flex-start' },
  free: { color: C.textMuted },
  vs: { color: C.textSub },
  acts: { gap: sp.sm, marginTop: sp.sm },
  row: { gap: sp.md, paddingHorizontal: sp.lg, paddingVertical: sp.md },
  mine: { backgroundColor: C.primaryMuted },
});
