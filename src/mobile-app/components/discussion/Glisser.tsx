import { Ionicons } from '@expo/vector-icons';
import { useMemo, type ReactNode } from 'react';
import { StyleSheet } from 'react-native';
import { Gesture, GestureDetector } from 'react-native-gesture-handler';
import Animated, { runOnJS, useAnimatedStyle, useSharedValue, withTiming } from 'react-native-reanimated';
import { C, motion, sp } from '@/constants/theme';
import { hap } from '@/utils/hap';
import { isTactile } from '@/utils/web';

type Props = { children: ReactNode; onReply: () => void };

const DEBUT = 16; // px before the finger is taken for a swipe, not a scroll
const SEUIL = 48;
const MAX = 72;

// Called from the gesture's own thread, which can only be given a function on its own.
const tick = () => hap.hit();

// A message pulled to the right is answered. The list keeps the vertical moves.
export function Glisser({ children, onReply }: Props) {
  const x = useSharedValue(0);

  const pan = useMemo(
    () =>
      Gesture.Pan()
        .enabled(isTactile)
        .activeOffsetX([-1000, DEBUT])
        .failOffsetX([-DEBUT, 1000])
        .failOffsetY([-12, 12])
        .onUpdate(e => {
          const next = Math.min(MAX, Math.max(0, e.translationX - DEBUT));
          if (next >= SEUIL && x.value < SEUIL) runOnJS(tick)();
          x.value = next;
        })
        .onEnd(() => {
          if (x.value >= SEUIL) runOnJS(onReply)();
        })
        .onFinalize(() => {
          x.value = withTiming(0, { duration: motion.base, easing: motion.out });
        }),
    [onReply, x],
  );

  const line = useAnimatedStyle(() => ({ transform: [{ translateX: x.value }] }));
  const icon = useAnimatedStyle(() => ({ opacity: Math.min(1, x.value / SEUIL) }));

  return (
    <GestureDetector gesture={pan} touchAction="pan-y">
      <Animated.View>
        <Animated.View style={[s.icon, icon]} pointerEvents="none">
          <Ionicons name="arrow-undo" size={20} color={C.primary} />
        </Animated.View>
        <Animated.View style={line}>{children}</Animated.View>
      </Animated.View>
    </GestureDetector>
  );
}

const s = StyleSheet.create({
  icon: { position: 'absolute', left: sp.xs, top: 0, bottom: 0, justifyContent: 'center' },
});
