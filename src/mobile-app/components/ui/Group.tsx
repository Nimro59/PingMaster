import { Ionicons } from '@expo/vector-icons';
import { Children, Fragment, ReactNode } from 'react';
import { Pressable, StyleProp, StyleSheet, Text, View, ViewStyle } from 'react-native';
import { Card } from '@/components/ui/Card';
import { C, gs, rad, sp, tone, txt, type Tone } from '@/constants/theme';
import type { IconName } from '@/types';

type SectionProps = { title: string; children: ReactNode; style?: StyleProp<ViewStyle> };

type RowProps = {
  icon: IconName;
  t: Tone;
  label: string;
  sub?: string;
  right?: ReactNode;
  onPress?: () => void;
};

export const TILE = 36;

export function Section({ title, children, style }: SectionProps) {
  return (
    <View style={[s.group, style]}>
      <Text style={[txt.caption, s.cap]}>{title}</Text>
      {children}
    </View>
  );
}

export function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Section title={title}>
      <Card pad={0} style={s.box}>
        {Children.toArray(children).map((row, i) => (
          <Fragment key={i}>
            {i > 0 && <View style={s.sep} />}
            {row}
          </Fragment>
        ))}
      </Card>
    </Section>
  );
}

export function Row({ icon, t, label, sub, right, onPress }: RowProps) {
  const { fg, bg } = tone[t];
  return (
    <Pressable
      onPress={onPress}
      disabled={!onPress}
      accessibilityRole={onPress ? 'button' : undefined}
      style={({ pressed }) => [gs.row, s.row, pressed && s.pressed]}
    >
      <View style={[gs.center, s.tile, { backgroundColor: bg }]}>
        <Ionicons name={icon} size={18} color={fg} />
      </View>
      <View style={gs.fill}>
        <Text style={txt.body}>{label}</Text>
        {!!sub && <Text style={txt.sub}>{sub}</Text>}
      </View>
      {right == null ? !!onPress && <Ionicons name="chevron-forward" size={18} color={C.textMuted} /> : <View>{right}</View>}
    </Pressable>
  );
}

const s = StyleSheet.create({
  group: { gap: sp.sm },
  cap: { marginLeft: sp.xs },
  box: { overflow: 'hidden' },
  sep: { height: StyleSheet.hairlineWidth, backgroundColor: C.border, marginLeft: sp.lg + TILE + sp.md },
  row: { gap: sp.md, minHeight: 60, paddingHorizontal: sp.lg, paddingVertical: sp.md },
  pressed: { backgroundColor: C.bgElevated },
  tile: { width: TILE, height: TILE, borderRadius: rad.sm },
});
