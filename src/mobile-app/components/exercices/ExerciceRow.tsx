import { Ionicons } from '@expo/vector-icons';
import type { ReactNode } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Schema } from '@/components/exercices/Schema';
import type { Exercice } from '@/constants/exercices';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import { niveauLabel, themeLabel } from '@/hooks/useExercices';

type Props = { e: Exercice; isGaucher: boolean; isOn?: boolean; right?: ReactNode; onPress: () => void };

// isOn: the row is to tick, in the choice of a programme.
export function ExerciceRow({ e, isGaucher, isOn, right, onPress }: Props) {
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole={isOn === undefined ? 'button' : 'checkbox'}
      aria-checked={isOn}
      style={({ pressed }) => [gs.row, s.row, (pressed || isOn) && s.on]}
    >
      {e.coups ? (
        <Schema e={e} isGaucher={isGaucher} width={34} isMini />
      ) : (
        <View style={[gs.center, s.icon]}>
          <Ionicons name={e.icon ?? 'tennisball-outline'} size={19} color={C.primary} />
        </View>
      )}
      <View style={gs.fill}>
        <Text style={txt.body}>{e.nom}</Text>
        <Text style={[txt.sub, txt.num]}>
          {themeLabel(e)}, {niveauLabel(e)}, {e.minutes} min
        </Text>
        <Text style={txt.sub} numberOfLines={2}>
          {e.but}
        </Text>
      </View>
      {right ?? <Ionicons name="chevron-forward" size={18} color={C.textMuted} />}
    </Pressable>
  );
}

const s = StyleSheet.create({
  row: { gap: sp.md, minHeight: 78, paddingHorizontal: sp.lg, paddingVertical: sp.md },
  on: { backgroundColor: C.bgElevated },
  icon: { width: 34, height: 60, borderRadius: rad.sm, backgroundColor: C.bgElevated },
});
