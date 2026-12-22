import { Pressable, StyleSheet, Text, View } from 'react-native';
import { List } from '@/components/ui/Group';
import { C, gs, sp, tone, txt } from '@/constants/theme';
import { progTone } from '@/hooks/useStats';
import type { MesPoints } from '@/types';
import { cltLabel, deltaLabel, ptsLabel } from '@/utils/fmt';

// Home: FFTT points of the month of my players (me, my children), from the server cache only.
export function PointsCard({ points, onPress }: { points: MesPoints[]; onPress: (p: MesPoints) => void }) {
  return (
    <List isFull>
      {points.map(p => (
        <Pressable
          key={p.joueur_id}
          onPress={() => onPress(p)}
          accessibilityRole="button"
          accessibilityLabel={`${p.prenom} : ${ptsLabel(p.points, true)}, ${deltaLabel(p.mois)} sur le mois. Ouvrir la fiche FFTT`}
          style={({ pressed }) => [gs.row, s.line, pressed && s.pressed]}
        >
          <View style={gs.fill}>
            <Text style={txt.h3} numberOfLines={1}>
              {p.prenom}
            </Text>
            <Text style={[txt.sub, txt.num]}>
              Classement {cltLabel(p.clt)}
              {p.progression == null ? '' : `, ${deltaLabel(p.progression)} sur la phase`}
            </Text>
          </View>
          <View style={s.end}>
            <Text style={txt.fig}>{ptsLabel(p.points)}</Text>
            {p.mois != null && (
              <Text style={[txt.sub, txt.num, { color: tone[progTone(p.mois)].fg }]}>{deltaLabel(p.mois)} ce mois-ci</Text>
            )}
          </View>
        </Pressable>
      ))}
    </List>
  );
}

const s = StyleSheet.create({
  line: { gap: sp.md, paddingHorizontal: sp.lg, paddingVertical: sp.md },
  pressed: { backgroundColor: C.bgElevated },
  end: { alignItems: 'flex-end' },
});
