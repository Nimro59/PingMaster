import type { ReactNode } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Avatar } from '@/components/ui/Avatar';
import { TILE } from '@/components/ui/Group';
import { C, gs, sp, txt } from '@/constants/theme';

// isOn: the row is a box to tick.
type Props = { name: string; sub?: string | null; right?: ReactNode; isOn?: boolean; onPress?: () => void };

// Same layout as Group's Row (separator aligned), with the person's initials instead of an icon.
export function PersonRow({ name, sub, right, isOn, onPress }: Props) {
  const body = (
    <>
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
    </>
  );
  if (!onPress) return <View style={[gs.row, s.row]}>{body}</View>;
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole={isOn === undefined ? 'button' : 'checkbox'}
      accessibilityState={isOn === undefined ? undefined : { checked: isOn }}
      style={({ pressed }) => [gs.row, s.row, pressed && s.pressed]}
    >
      {body}
    </Pressable>
  );
}

const s = StyleSheet.create({
  row: { gap: sp.md, minHeight: 60, paddingHorizontal: sp.lg, paddingVertical: sp.md },
  pressed: { backgroundColor: C.bgElevated },
});
