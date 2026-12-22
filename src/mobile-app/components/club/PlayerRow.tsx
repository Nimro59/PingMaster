import { memo } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { edge } from '@/components/ui/Group';
import { C, gs, sp, tone, txt, type Tone } from '@/constants/theme';
import { progTone, type Ranked, type Tri } from '@/hooks/useStats';
import { catLabel, deltaLabel, ptsLabel } from '@/utils/fmt';

type Props = { p: Ranked; tri: Tri; i: number; n: number; onPress: (p: Ranked) => void };

type Look = { main: string; t?: Tone; sub: string | null; subTone?: Tone };

function lookOf(p: Ranked, tri: Tri): Look {
  if (tri === 'prog') return { main: deltaLabel(p.val), t: progTone(p.val), sub: ptsLabel(p.points, true) };
  if (tri === 'assid') {
    const a = p.assiduite;
    return { main: a ? `${a.pourcentage} %` : '–', sub: a ? `${a.present} sur ${a.total} séances` : null };
  }
  return {
    main: ptsLabel(p.points),
    sub: p.progression == null ? null : deltaLabel(p.progression),
    subTone: progTone(p.progression),
  };
}

// Row i of the n in the ranking.
export const PlayerRow = memo(function PlayerRow({ p, tri, i, n, onPress }: Props) {
  const look = lookOf(p, tri);
  const meta = [catLabel(p.categorie), p.clt != null && `classé ${p.clt}`].filter(Boolean).join(', ');
  return (
    <Pressable
      onPress={() => onPress(p)}
      accessibilityRole="button"
      style={({ pressed }) => [edge(i, n), gs.row, s.row, pressed && s.pressed]}
    >
      <Text style={[txt.h3, txt.num, s.rank, p.rank <= 3 && s.top]}>{p.rank}</Text>
      <View style={gs.fill}>
        <Text style={txt.body} numberOfLines={1}>
          {p.prenom} {p.nom.toUpperCase()}
        </Text>
        {!!meta && (
          <Text style={[txt.sub, txt.num]} numberOfLines={1}>
            {meta}
          </Text>
        )}
      </View>
      <View style={s.side}>
        <Text style={[txt.h3, txt.num, !!look.t && { color: tone[look.t].fg }]}>{look.main}</Text>
        {!!look.sub && <Text style={[txt.sub, txt.num, !!look.subTone && { color: tone[look.subTone].fg }]}>{look.sub}</Text>}
      </View>
    </Pressable>
  );
});

const s = StyleSheet.create({
  row: { gap: sp.md, minHeight: 60, paddingHorizontal: sp.lg, paddingVertical: sp.sm },
  pressed: { backgroundColor: C.bgElevated },
  rank: { width: 28, color: C.textSub },
  top: { color: C.live },
  side: { alignItems: 'flex-end' },
});
