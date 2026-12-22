import { useMemo } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { MatchRow } from '@/components/tournoi/MatchRow';
import { List, Section } from '@/components/ui/Group';
import { C, gs, sp, txt } from '@/constants/theme';
import { played, tours } from '@/hooks/useTournoi';
import type { Match, Poule } from '@/types';
import { plural, ptsLabel } from '@/utils/fmt';

type Props = {
  poule: Poule;
  onMatch?: (m: Match) => void;
};

// Ranking computed by the server (FFTT tie-breaks), shown as is.
export function PoolCard({ poule, onMatch }: Props) {
  const { matchs } = poule;
  const groups = useMemo(() => tours(matchs), [matchs]);
  const done = played(matchs);

  return (
    <Section
      title={`Poule ${poule.lettre}`}
      sub={matchs.length ? `${plural(done, 'match joué', 'matchs joués')} sur ${matchs.length}` : 'Aucun match dans cette poule'}
    >
      <List isFull>
        <View>
          <View style={[gs.row, s.tr, s.head]}>
            <Text style={[txt.sub, gs.fill]}>Joueur</Text>
            <Text style={[txt.sub, s.n]}>Joués</Text>
            <Text style={[txt.sub, s.n]}>Gagnés</Text>
            <Text style={[txt.sub, s.pts]}>Points</Text>
          </View>
          {poule.joueurs.map(row => (
            <View key={row.id} style={[gs.row, s.tr]}>
              <Text style={[txt.h3, txt.num, s.rank, row.rang === 1 && done > 0 && s.top]}>{row.rang}</Text>
              <Text style={[txt.body, gs.fill, row.moi && s.me]} numberOfLines={1}>
                {row.nom}
              </Text>
              <Text style={[txt.sub, txt.num, s.n]}>{row.joues}</Text>
              <Text style={[txt.body, txt.num, s.n]}>{row.victoires}</Text>
              <Text style={[txt.sub, txt.num, s.pts]}>{ptsLabel(row.points || null)}</Text>
            </View>
          ))}
        </View>
        {groups.map(group => (
          <View key={group.tour}>
            <Text style={[txt.sub, s.tour]}>Tour {group.tour}</Text>
            {group.matchs.map(m => (
              <MatchRow key={m.id} m={m} onPress={onMatch} />
            ))}
          </View>
        ))}
      </List>
    </Section>
  );
}

const s = StyleSheet.create({
  tr: { gap: sp.sm, minHeight: 40, paddingHorizontal: sp.lg },
  head: { minHeight: 32 },
  me: { color: C.primary },
  rank: { width: 20, color: C.textSub },
  top: { color: C.live },
  n: { width: 48, textAlign: 'center' },
  pts: { width: 48, textAlign: 'right' },
  tour: { paddingHorizontal: sp.lg, paddingTop: sp.md, paddingBottom: sp.xs },
});
