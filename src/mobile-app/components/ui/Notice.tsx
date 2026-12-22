import { Ionicons } from '@expo/vector-icons';
import { StyleProp, StyleSheet, Text, View, ViewStyle } from 'react-native';
import { gs, rad, sp, tone, txt, type Tone } from '@/constants/theme';
import type { IconName } from '@/types';

type Props = {
  text: string;
  tone?: Tone;
  icon?: IconName;
  style?: StyleProp<ViewStyle>;
};

export function Notice({ text, tone: t = 'danger', icon = 'alert-circle', style }: Props) {
  const { fg, bg } = tone[t];
  return (
    <View
      style={[gs.row, s.box, { backgroundColor: bg }, style]}
      accessibilityRole={t === 'danger' ? 'alert' : undefined}
      accessibilityLiveRegion="polite"
    >
      <Ionicons name={icon} size={18} color={fg} />
      <Text style={[txt.sub, txt.para, s.txt, { color: fg }]}>{text}</Text>
    </View>
  );
}

const s = StyleSheet.create({
  box: { gap: sp.sm, padding: sp.md, borderRadius: rad.md, alignItems: 'flex-start' },
  txt: { flex: 1, fontWeight: '500' },
});
