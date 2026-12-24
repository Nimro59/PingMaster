import type { ReactNode } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Dot } from '@/components/ui/Badge';
import { C, gs, rad, sp, tone } from '@/constants/theme';

type Props = {
  label: string;
  tint?: { fg: string; bg: string };
  isOn: boolean;
  onPress: () => void;
  isDot?: boolean;
  isFill?: boolean;
};

const SLOP = { top: 4, bottom: 4 };

export function Chip({ label, tint: { fg, bg } = tone.primary, isOn, onPress, isDot = true, isFill }: Props) {
  return (
    <Pressable
      onPress={onPress}
      hitSlop={SLOP}
      accessibilityRole="radio"
      aria-checked={isOn}
      style={[gs.row, s.chip, isFill && s.fill, isOn && { backgroundColor: bg, borderColor: fg }]}
    >
      {isDot && <Dot color={fg} />}
      <Text style={[s.txt, isOn && { color: fg }]} numberOfLines={1}>
        {label}
      </Text>
    </Pressable>
  );
}

export function Chips({ children }: { children: ReactNode }) {
  return <View style={[gs.row, s.wrap]}>{children}</View>;
}

// Filters on one line, edge to edge of the page (inside its usual side margins).
export function ChipBar({ children }: { children: ReactNode }) {
  return (
    <ScrollView horizontal showsHorizontalScrollIndicator={false} keyboardShouldPersistTaps="handled" style={s.bar} contentContainerStyle={s.barIn}>
      {children}
    </ScrollView>
  );
}

const s = StyleSheet.create({
  wrap: { gap: sp.sm, flexWrap: 'wrap' },
  bar: { flexGrow: 0, marginHorizontal: -sp.lg },
  barIn: { gap: sp.sm, paddingHorizontal: sp.lg },
  chip: {
    gap: sp.sm,
    height: 40,
    paddingHorizontal: 14,
    borderRadius: rad.full,
    borderWidth: 1,
    borderColor: C.border,
  },
  fill: { flexGrow: 1, justifyContent: 'center', paddingHorizontal: sp.sm },
  txt: { color: C.textSub, fontSize: 14, fontWeight: '600' },
});
