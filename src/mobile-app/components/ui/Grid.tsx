import { Ionicons } from '@expo/vector-icons';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Card } from '@/components/ui/Card';
import { C, gs, rad, sp } from '@/constants/theme';
import type { IconName } from '@/types';

export type Tile = { icon: IconName; label: string; onPress: () => void };

// Tools found by their picture, three to a row, in one card.
export function Grid({ tiles }: { tiles: Tile[] }) {
  return (
    <Card pad={sp.sm} style={s.box}>
      {tiles.map(t => (
        <Pressable
          key={t.label}
          onPress={t.onPress}
          accessibilityRole="button"
          accessibilityLabel={t.label}
          style={({ pressed }) => [s.cell, pressed && s.pressed]}
        >
          <View style={[gs.center, s.tile]}>
            <Ionicons name={t.icon} size={23} color={C.primary} />
          </View>
          <Text style={s.label} numberOfLines={2}>
            {t.label}
          </Text>
        </Pressable>
      ))}
    </Card>
  );
}

const s = StyleSheet.create({
  box: { flexDirection: 'row', flexWrap: 'wrap' },
  cell: { width: '33.33%', alignItems: 'center', gap: sp.sm, paddingVertical: sp.md, paddingHorizontal: sp.xs, borderRadius: rad.md },
  pressed: { backgroundColor: C.bgElevated },
  tile: { width: 48, height: 48, borderRadius: rad.md, backgroundColor: C.bgElevated },
  label: { color: C.textMain, fontSize: 13, lineHeight: 17, fontWeight: '500', textAlign: 'center' },
});
