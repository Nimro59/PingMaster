import { ReactNode, useEffect, useState } from 'react';
import { Pressable, StyleProp, StyleSheet, Text, View, ViewStyle } from 'react-native';
import Animated, { useAnimatedStyle, useReducedMotion, useSharedValue, withDelay, withTiming } from 'react-native-reanimated';
import { C, font, gs, motion, rad, sp, txt } from '@/constants/theme';
import { teamLabel } from '@/utils/fmt';

export type Side = 'a' | 'b';

// big: score, place or percentage of the side; sub: what comes with it, one short line each.
export type Camp = { nom: string; big?: string | null; sub?: (string | null | undefined)[]; isClub?: boolean };

type Props = {
  a: Camp;
  b: Camp;
  label: string;
  isScore?: boolean;
  ball?: Side | null;
  onPress?: () => void;
};

const BALL = 16;
const OVER = 7;

type BoardProps = { ball?: Side | null; at?: number; style?: StyleProp<ViewStyle>; children: ReactNode };

// The table seen from above: two halves as children, the net between them, the ball on one side. at: height of the
// ball's line, from 0 (top) to 1.
export function Board({ ball, at = 0.5, style, children }: BoardProps) {
  const [w, setW] = useState(0);
  return (
    <View style={[s.wrap, style]} onLayout={e => setW(e.nativeEvent.layout.width)}>
      <View style={[s.table, !!style && gs.fill]}>
        {children}
        <View style={s.mid} pointerEvents="none" />
      </View>
      <View style={s.shade} pointerEvents="none" />
      <View style={s.net} pointerEvents="none" />
      {!!ball && w > 0 && <Flight side={ball} w={w} at={at} />}
    </View>
  );
}

// A match is always read on that table: home side on the left, away side on the right. The ball lies on the side whose
// turn it is; answering sends it over the net.
export function MatchTable({ a, b, label, isScore, ball, onPress }: Props) {
  return (
    <Pressable
      onPress={onPress}
      disabled={!onPress}
      accessible
      accessibilityRole={onPress ? 'button' : undefined}
      accessibilityLabel={label}
      style={({ pressed }) => pressed && s.pressed}
    >
      <Board ball={ball}>
        <Half c={a} isScore={isScore} />
        <Half c={b} isScore={isScore} isEnd />
      </Board>
    </Pressable>
  );
}

function Half({ c, isScore, isEnd }: { c: Camp; isScore?: boolean; isEnd?: boolean }) {
  const end = isEnd ? s.end : null;
  const sub = c.sub?.filter(Boolean) ?? [];
  return (
    <View style={gs.fill}>
      <View style={[s.zone, end]}>
        <Text style={[s.name, c.isClub && s.ours, isEnd && s.right]} numberOfLines={2}>
          {teamLabel(c.nom)}
        </Text>
      </View>
      <View style={[s.zone, s.low, isEnd && s.flip]}>
        {!!c.big && <Text style={isScore ? s.score : s.big}>{c.big}</Text>}
        {!!sub.length && (
          <View style={[s.subs, end]}>
            {sub.map(x => (
              <Text key={x} style={[s.sub, isEnd && s.right]} numberOfLines={1}>
                {x}
              </Text>
            ))}
          </View>
        )}
      </View>
    </View>
  );
}

// First shown, the ball comes from the other side; then it follows `side`.
function Flight({ side, w, at: line }: { side: Side; w: number; at: number }) {
  const isStill = useReducedMotion();
  const to = side === 'a' ? 0 : 1;
  const x = useSharedValue(isStill ? to : 1 - to);

  useEffect(() => {
    x.value = isStill ? to : withDelay(motion.fast, withTiming(to, { duration: motion.ball, easing: motion.inOut }));
  }, [to, isStill, x]);

  const at = (v: number) => {
    'worklet';
    return w * (0.25 + 0.5 * v) - BALL / 2;
  };
  const ball = useAnimatedStyle(() => {
    const h = Math.sin(Math.PI * x.value);
    return { transform: [{ translateX: at(x.value) }, { translateY: -12 * h }, { scale: 1 + 0.5 * h }] };
  });
  const shade = useAnimatedStyle(() => {
    const h = Math.sin(Math.PI * x.value);
    return { opacity: 0.4 - 0.2 * h, transform: [{ translateX: at(x.value) + 3 + 8 * h }, { translateY: 4 + 10 * h }] };
  });

  const top = `${100 * line}%` as const;
  return (
    <>
      <Animated.View style={[s.ball, s.ballShade, { top }, shade]} pointerEvents="none" />
      <Animated.View style={[s.ball, s.ballOn, { top }, ball]} pointerEvents="none" />
    </>
  );
}

const s = StyleSheet.create({
  wrap: { paddingVertical: OVER },
  pressed: { opacity: 0.85 },
  table: { flexDirection: 'row', minHeight: 164, backgroundColor: C.table, borderWidth: 3, borderColor: C.ball, borderRadius: rad.xs },
  mid: { position: 'absolute', left: 0, right: 0, top: '50%', height: 1, backgroundColor: C.ball, opacity: 0.55 },
  net: { position: 'absolute', top: 0, bottom: 0, left: '50%', width: 4, marginLeft: -2, borderRadius: rad.xs, backgroundColor: C.ball },
  shade: { position: 'absolute', top: OVER + 3, bottom: OVER + 3, left: '50%', width: 9, backgroundColor: C.shadow, opacity: 0.22 },
  zone: { flex: 1, justifyContent: 'center', paddingHorizontal: 14, paddingVertical: sp.sm },
  low: { flexDirection: 'row', alignItems: 'center', justifyContent: 'flex-start', gap: 10 },
  flip: { flexDirection: 'row-reverse' },
  end: { alignItems: 'flex-end' },
  right: { textAlign: 'right' },
  name: { color: C.tableSub, fontFamily: font.semi, fontSize: 23, lineHeight: 25 },
  ours: { color: C.white, fontFamily: font.bold },
  big: { color: C.white, fontFamily: font.bold, fontSize: 32, lineHeight: 36, fontVariant: ['tabular-nums'] },
  score: { ...StyleSheet.flatten(txt.score), color: C.white },
  subs: { flexShrink: 1 },
  sub: { color: C.tableSub, fontSize: 13, lineHeight: 17, fontVariant: ['tabular-nums'] },
  ball: { position: 'absolute', left: 0, width: BALL, height: BALL, marginTop: -BALL / 2, borderRadius: BALL / 2 },
  ballOn: { backgroundColor: C.live },
  ballShade: { backgroundColor: C.shadow },
});
