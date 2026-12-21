import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Badge } from '@/components/ui/Badge';
import { Card } from '@/components/ui/Card';
import { C, gs, sp, txt } from '@/constants/theme';
import { progTone } from '@/hooks/useStats';
import type { MesPoints } from '@/types';
import { cltLabel, deltaLabel, ptsLabel } from '@/utils/fmt';

// Home: FFTT points of the month of my players (me, my children), from the server cache only.
export function PointsCard({ points, onPress }: { points: MesPoints[]; onPress: (p: MesPoints) => void }) {
  return (
    <Card elevated pad={0} style={s.card}>
      <Text style={[txt.caption, s.cap]}>Points du mois · source FFTT</Text>
      {points.map((p, i) => (
        <Pressable
          key={p.joueur_id}
          onPress={() => onPress(p)}
          accessibilityRole="button"
          accessibilityLabel={`${p.prenom} : ${ptsLabel(p.points, true)}, ${deltaLabel(p.mois)} sur le mois. Ouvrir la fiche FFTT`}
          style={({ pressed }) => [gs.row, s.line, i > 0 && s.sep, pressed && s.pressed]}
        >
          <View style={gs.fill}>
            <Text style={txt.body} numberOfLines={1}>
              {p.prenom}
            </Text>
            <Text style={[txt.sub, txt.num]}>
              Classement {cltLabel(p.clt)}
              {p.progression == null ? '' : ` · ${deltaLabel(p.progression)} sur la phase`}
            </Text>
          </View>
          {p.mois != null && (
            <View>
              <Badge label={deltaLabel(p.mois)} tone={progTone(p.mois)} />
            </View>
          )}
          <Text style={[txt.h1, txt.num]}>{ptsLabel(p.points)}</Text>
        </Pressable>
      ))}
    </Card>
  );
}

const s = StyleSheet.create({
  card: { overflow: 'hidden' },
  cap: { paddingHorizontal: sp.lg, paddingTop: sp.md },
  line: { gap: sp.md, paddingHorizontal: sp.lg, paddingVertical: sp.md },
  sep: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: C.border },
  pressed: { backgroundColor: C.bgCard },
});
