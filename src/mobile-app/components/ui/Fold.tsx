import { Ionicons } from '@expo/vector-icons';
import { useState, type ReactNode } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { C, gs, sp, txt } from '@/constants/theme';

type Props = { title: string; children: ReactNode };

// A part of a long text, closed until its title is touched. Goes in a `List isFull`.
export function Fold({ title, children }: Props) {
  const [isOpen, setOpen] = useState(false);
  return (
    <View>
      <Pressable
        onPress={() => setOpen(v => !v)}
        accessibilityRole="button"
        accessibilityState={{ expanded: isOpen }}
        style={({ pressed }) => [gs.row, s.head, pressed && s.pressed]}
      >
        <Text style={[txt.h3, gs.fill]}>{title}</Text>
        <Ionicons name={isOpen ? 'chevron-up' : 'chevron-down'} size={18} color={C.textMuted} />
      </Pressable>
      {isOpen && <View style={s.body}>{children}</View>}
    </View>
  );
}

const s = StyleSheet.create({
  head: { gap: sp.md, minHeight: 56, paddingHorizontal: sp.lg, paddingVertical: sp.md },
  pressed: { backgroundColor: C.bgElevated },
  body: { gap: sp.md, paddingHorizontal: sp.lg, paddingBottom: sp.lg },
});
