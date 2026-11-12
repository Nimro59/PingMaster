import { Ionicons } from '@expo/vector-icons';
import type { ReactElement } from 'react';
import { RefreshControlProps, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Card } from '@/components/ui/Card';
import { Empty } from '@/components/ui/Empty';
import { Section } from '@/components/ui/Group';
import { C, gs, sp, txt } from '@/constants/theme';
import type { TournoiDetail } from '@/types';
import { placeLabel } from '@/utils/fmt';

const MEDAL = [C.live, C.textSub, C.accent];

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
      <Card pad={0}>
        {d.classement.map((c, i) => (
          <View key={c.id} style={[gs.row, s.row, i > 0 && s.sep, c.moi && s.mine]}>
            <View style={[gs.center, s.place]}>
              {c.place <= 3 ? (
                <Ionicons name="trophy" size={18} color={MEDAL[c.place - 1]} />
              ) : (
                <Text style={[s.placeTxt, txt.num]}>{placeLabel(c.place)}</Text>
              )}
            </View>
            <Text style={[txt.body, gs.fill]} numberOfLines={2}>
              {c.nom}
            </Text>
            {c.place <= 3 && <Text style={[s.placeTxt, txt.num]}>{placeLabel(c.place)}</Text>}
          </View>
        ))}
      </Card>
      {!!others.length && (
        <Section title="Éliminés en poule">
          <Card pad={0}>
            {others.map((j, i) => (
              <View key={j.id} style={[gs.row, s.row, i > 0 && s.sep, j.moi && s.mine]}>
                <Text style={[txt.body, gs.fill]} numberOfLines={1}>
                  {j.nom}
                </Text>
                <Text style={[txt.sub, txt.num]}>
                  {placeLabel(j.rang)} poule {j.lettre}
                </Text>
              </View>
            ))}
          </Card>
        </Section>
      )}
    </ScrollView>
  );
}

const s = StyleSheet.create({
  body: { padding: sp.lg, gap: sp.xl, paddingBottom: sp.xxl },
  row: { gap: sp.md, minHeight: 52, paddingHorizontal: sp.lg, paddingVertical: sp.sm },
  sep: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: C.border },
  mine: { backgroundColor: C.primaryMuted },
  place: { width: 36 },
  placeTxt: { color: C.textSub, fontSize: 14, fontWeight: '800' },
});
