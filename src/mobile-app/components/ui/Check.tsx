import { Ionicons } from '@expo/vector-icons';
import { ActivityIndicator, Pressable, StyleProp, StyleSheet, Text, View, ViewStyle } from 'react-native';
import { C, gs, rad, sp } from '@/constants/theme';
import { hap } from '@/utils/hap';

type Props = {
  label: string;
  isOn: boolean;
  onPress: () => void;
  isLoad?: boolean;
  style?: StyleProp<ViewStyle>;
};

// A box to tick: something is done, or true. `Chip` is for a choice among several.
export function Check({ label, isOn, onPress, isLoad, style }: Props) {
  return (
    <Pressable
      onPress={() => {
        hap.tap();
        onPress();
      }}
      disabled={isLoad}
      accessibilityRole="checkbox"
      accessibilityLabel={label}
      accessibilityState={{ checked: isOn, busy: !!isLoad }}
      style={({ pressed }) => [gs.row, s.box, isOn && s.on, pressed && s.pressed, style]}
    >
      <View style={[gs.center, s.icon]}>
        {isLoad ? (
          <ActivityIndicator size="small" color={C.success} />
        ) : (
          <Ionicons name={isOn ? 'checkbox' : 'square-outline'} size={22} color={isOn ? C.success : C.textMuted} />
        )}
      </View>
      <Text style={[gs.fill, s.label, isOn && s.labelOn]}>{label}</Text>
    </Pressable>
  );
}

const s = StyleSheet.create({
  box: {
    gap: sp.sm,
    minHeight: 46,
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: rad.md,
    borderWidth: 1,
    borderColor: C.border,
  },
  on: { backgroundColor: C.successMuted, borderColor: 'transparent' },
  pressed: { backgroundColor: C.bgElevated },
  icon: { width: 24, height: 24 },
  label: { color: C.textSub, fontSize: 14, lineHeight: 18, fontWeight: '600' },
  labelOn: { color: C.textMain },
});
