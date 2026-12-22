import type { ReactElement } from 'react';
import { RefreshControlProps, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Empty } from '@/components/ui/Empty';
import { List, Section } from '@/components/ui/Group';
import { C, gs, sp, txt } from '@/constants/theme';
import type { TournoiDetail } from '@/types';
import { placeLabel } from '@/utils/fmt';

// Final places, then (without « tous classés » or consolante) the players stopped in the pools, by pool rank.
export function Classement({ d, refresh }: { d: TournoiDetail; refresh: ReactElement<RefreshControlProps> }) {
  const placed = new Set(d.classement.map(c => c.id));
  const others = d.poules
    .flatMap(p => p.joueurs.map(j => ({ ...j, lettre: p.lettre })))
    .filter(j => !placed.has(j.id))
    .sort((a, b) => a.rang - b.rang || a.lettre.localeCompare(b.lettre));

  if (!d.classement.length) {
    return <Empty icon="podium-outline" title="Pas encore de classement" sub="Les places tombent avec les derniers matchs." />;
  }

  return (
    <ScrollView contentContainerStyle={s.body} refreshControl={refresh}>
      <List isFull>
        {d.classement.map(c => (
          <View key={c.id} style={[gs.row, s.row, c.moi && s.mine]}>
            <Text style={[txt.h3, txt.num, s.place, c.place <= 3 && s.top]}>{placeLabel(c.place)}</Text>
            <Text style={[c.place === 1 ? txt.h3 : txt.body, gs.fill]} numberOfLines={2}>
              {c.nom}
            </Text>
          </View>
        ))}
      </List>
      {!!others.length && (
        <Section title="Éliminés en poule">
          <List isFull>
            {others.map(j => (
              <View key={j.id} style={[gs.row, s.row, j.moi && s.mine]}>
                <Text style={[txt.body, gs.fill]} numberOfLines={1}>
                  {j.nom}
                </Text>
                <Text style={[txt.sub, txt.num]}>
                  {placeLabel(j.rang)} de la poule {j.lettre}
                </Text>
              </View>
            ))}
          </List>
        </Section>
      )}
    </ScrollView>
  );
}

const s = StyleSheet.create({
  body: { padding: sp.lg, paddingTop: 0, gap: sp.xl, paddingBottom: sp.xxl },
  row: { gap: sp.md, minHeight: 52, paddingHorizontal: sp.lg, paddingVertical: sp.sm },
  mine: { backgroundColor: C.primaryMuted },
  place: { width: 36, color: C.textSub },
  top: { color: C.live },
});
