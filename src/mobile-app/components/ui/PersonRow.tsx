import type { ReactNode } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Avatar } from '@/components/ui/Avatar';
import { TILE } from '@/components/ui/Group';
import { C, gs, sp, txt } from '@/constants/theme';

type Props = { name: string; sub?: string | null; right?: ReactNode; onPress?: () => void };

// Same layout as Group's Row (separator aligned), with the person's initials instead of an icon.
export function PersonRow({ name, sub, right, onPress }: Props) {
  return (
    <Pressable
      onPress={onPress}
      disabled={!onPress}
      accessibilityRole={onPress ? 'button' : undefined}
      style={({ pressed }) => [gs.row, s.row, pressed && s.pressed]}
    >
      <Avatar name={name} size={TILE} />
      <View style={gs.fill}>
        <Text style={txt.body} numberOfLines={1}>
          {name}
        </Text>
        {!!sub && (
          <Text style={txt.sub} numberOfLines={2}>
            {sub}
          </Text>
        )}
      </View>
      {!!right && <View>{right}</View>}
    </Pressable>
  );
}

const s = StyleSheet.create({
  row: { gap: sp.md, minHeight: 60, paddingHorizontal: sp.lg, paddingVertical: sp.md },
  pressed: { backgroundColor: C.bgElevated },
});
