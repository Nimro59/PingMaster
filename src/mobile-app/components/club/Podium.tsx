import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Avatar } from '@/components/ui/Avatar';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import type { Ranked, Tri } from '@/hooks/useStats';
import { deltaLabel, ptsLabel } from '@/utils/fmt';

const SLOTS = [1, 0, 2];
const STEP = [84, 60, 44];
const AV = [60, 48, 48];

type Props = { top: Ranked[]; tri: Tri; onPress: (p: Ranked) => void };

const valOf = (p: Ranked, tri: Tri) =>
  tri === 'pts' ? ptsLabel(p.points, true) : tri === 'prog' ? `${deltaLabel(p.val)} pts` : `${p.assiduite?.pourcentage ?? 0} %`;

export function Podium({ top, tri, onPress }: Props) {
  return (
    <View style={s.row}>
      {SLOTS.map(i => {
        const p = top[i];
        if (!p) return <View key={i} style={gs.fill} />;
        const val = valOf(p, tri);
        return (
          <Pressable
            key={p.id}
            onPress={() => onPress(p)}
            accessibilityRole="button"
            accessibilityLabel={`Rang ${p.rank}, ${p.prenom} ${p.nom}, ${val}`}
            style={({ pressed }) => [gs.fill, s.col, pressed && s.pressed]}
          >
            <Avatar name={`${p.prenom} ${p.nom}`} size={AV[i]} />
            <Text style={[txt.h3, s.name]} numberOfLines={1}>
              {p.prenom}
            </Text>
            <Text style={[txt.sub, txt.num]} numberOfLines={1}>
              {val}
            </Text>
            <View style={[s.step, { height: STEP[i] }, i === 0 && s.first]}>
              <Text style={[txt.h1, txt.num, i === 0 && s.firstTxt]}>{p.rank}</Text>
            </View>
          </Pressable>
        );
      })}
    </View>
  );
}

const s = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'flex-end', gap: sp.xs, paddingTop: sp.sm },
  col: { alignItems: 'center' },
  pressed: { opacity: 0.7 },
  name: { marginTop: sp.sm },
  step: {
    alignSelf: 'stretch',
    alignItems: 'center',
    marginTop: sp.sm,
    paddingTop: sp.sm,
    borderTopLeftRadius: rad.sm,
    borderTopRightRadius: rad.sm,
    backgroundColor: C.bgElevated,
  },
  first: { backgroundColor: C.live },
  firstTxt: { color: C.bgMain },
});
