import type { ReactNode } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Dot } from '@/components/ui/Badge';
import { C, gs, rad, sp, tone } from '@/constants/theme';

type Props = {
  label: string;
  tint?: { fg: string; bg: string };
  isOn: boolean;
  onPress: () => void;
  isDot?: boolean;
};

export function Chip({ label, tint: { fg, bg } = tone.primary, isOn, onPress, isDot = true }: Props) {
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="radio"
      accessibilityState={{ checked: isOn }}
      style={[gs.row, s.chip, isOn && { backgroundColor: bg, borderColor: fg }]}
    >
      {isDot && <Dot color={fg} />}
      <Text style={[s.txt, isOn && { color: fg }]}>{label}</Text>
    </Pressable>
  );
}

export function Chips({ children }: { children: ReactNode }) {
  return <View style={[gs.row, s.wrap]}>{children}</View>;
}

const s = StyleSheet.create({
  wrap: { gap: sp.sm, flexWrap: 'wrap' },
  chip: {
    gap: sp.sm,
    height: 44,
    paddingHorizontal: sp.md,
    borderRadius: rad.full,
    borderWidth: 1,
    borderColor: C.border,
    backgroundColor: C.bgCard,
  },
  txt: { color: C.textSub, fontSize: 14, fontWeight: '600' },
});
