import { Ionicons } from '@expo/vector-icons';
import { Children, Fragment, ReactNode } from 'react';
import { Pressable, StyleProp, StyleSheet, Text, View, ViewStyle } from 'react-native';
import { Card } from '@/components/ui/Card';
import { C, gs, hit, rad, sp, tone, txt, type Tone } from '@/constants/theme';
import type { IconName } from '@/types';

type SectionProps = {
  title: string;
  sub?: string;
  more?: { label: string; onPress: () => void };
  children: ReactNode;
  style?: StyleProp<ViewStyle>;
};

type RowProps = {
  icon?: IconName;
  t?: Tone;
  label: string;
  sub?: string;
  right?: ReactNode;
  onPress?: () => void;
};

export const TILE = 36;

// `more` opens the full list of what the section only starts.
export function Section({ title, sub, more, children, style }: SectionProps) {
  return (
    <View style={[s.group, style]}>
      <View style={[gs.row, s.head]}>
        <View style={gs.fill}>
          <Text style={txt.h2} accessibilityRole="header">
            {title}
          </Text>
          {!!sub && <Text style={[txt.sub, txt.num]}>{sub}</Text>}
        </View>
        {!!more && (
          <Pressable onPress={more.onPress} hitSlop={hit} accessibilityRole="button" accessibilityLabel={`${title} : ${more.label}`}>
            <Text style={s.more}>{more.label}</Text>
          </Pressable>
        )}
      </View>
      {children}
    </View>
  );
}

export function Group({ children, isFull, ...rest }: Omit<SectionProps, 'style'> & { isFull?: boolean }) {
  return (
    <Section {...rest}>
      <List isFull={isFull}>{children}</List>
    </Section>
  );
}

// Rows in one card, thin lines between them.
export function List({ children, isFull }: { children: ReactNode; isFull?: boolean }) {
  return (
    <Card pad={0} style={s.box}>
      {Children.toArray(children).map((row, i) => (
        <Fragment key={i}>
          {i > 0 && <View style={[s.sep, isFull && s.sepFull]} />}
          {row}
        </Fragment>
      ))}
    </Card>
  );
}

// Same card, drawn row by row, for the long lists of a FlatList: the row of index i out of n. `part` sets every border and
// radius, even to 0: on Android (React Native 0.81), a filter that takes one away from a view that clips its children
// (NaN width) hides them, and only the row's background is left.
export const edge = (i: number, n: number) => [s.part, i > 0 && s.partSep, i === 0 && s.partTop, i === n - 1 && s.partEnd];

// Colour only when it says something (to do, done, danger): menus keep neutral icons, and lists of facts need none
// (their card is then a List `isFull`).
export function Row({ icon, t = 'primary', label, sub, right, onPress }: RowProps) {
  const { fg } = tone[t];
  return (
    <Pressable
      onPress={onPress}
      disabled={!onPress}
      accessibilityRole={onPress ? 'button' : undefined}
      style={({ pressed }) => [gs.row, s.row, pressed && s.pressed]}
    >
      {!!icon && (
        <View style={[gs.center, s.tile]}>
          <Ionicons name={icon} size={19} color={fg} />
        </View>
      )}
      <View style={gs.fill}>
        <Text style={txt.body}>{label}</Text>
        {!!sub && <Text style={txt.sub}>{sub}</Text>}
      </View>
      {right == null ? !!onPress && <Ionicons name="chevron-forward" size={18} color={C.textMuted} /> : <View>{right}</View>}
    </Pressable>
  );
}

const s = StyleSheet.create({
  group: { gap: 10 },
  head: { gap: sp.md, alignItems: 'flex-end' },
  more: { color: C.primary, fontSize: 14, lineHeight: 24, fontWeight: '600' },
  box: { overflow: 'hidden' },
  sep: { height: StyleSheet.hairlineWidth, backgroundColor: C.border, marginLeft: sp.lg + TILE + sp.md },
  sepFull: { marginLeft: 0 },
  part: {
    backgroundColor: C.bgCard,
    overflow: 'hidden',
    borderTopWidth: 0,
    borderTopColor: C.border,
    borderTopLeftRadius: 0,
    borderTopRightRadius: 0,
    borderBottomLeftRadius: 0,
    borderBottomRightRadius: 0,
  },
  partSep: { borderTopWidth: StyleSheet.hairlineWidth },
  partTop: { borderTopLeftRadius: rad.lg, borderTopRightRadius: rad.lg },
  partEnd: { borderBottomLeftRadius: rad.lg, borderBottomRightRadius: rad.lg },
  row: { gap: sp.md, minHeight: 58, paddingHorizontal: sp.lg, paddingVertical: 10 },
  pressed: { backgroundColor: C.bgElevated },
  tile: { width: TILE, height: TILE, borderRadius: rad.sm, backgroundColor: C.bgElevated },
});
