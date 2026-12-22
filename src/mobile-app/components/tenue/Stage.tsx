import { useEffect, useMemo, useRef } from 'react';
import { PanResponder, Pressable, StyleSheet, Text, View } from 'react-native';
import Animated, { useAnimatedStyle, useReducedMotion, useSharedValue, withTiming } from 'react-native-reanimated';
import Svg, { Ellipse } from 'react-native-svg';
import { TenueSvg } from '@/components/tenue/TenueSvg';
import { Card } from '@/components/ui/Card';
import { C, gs, motion, sp, txt } from '@/constants/theme';
import type { TenueModele } from '@/types';
import { hap } from '@/utils/hap';

export type Face = 'avant' | 'dos';
type Props = { m: TenueModele; face: Face; onFace: (f: Face) => void; nom?: string; numero?: string };

const LARG = 206;
const DEG_PAR_PX = 0.8;
const faceDe = (k: number): Face => (k % 2 ? 'dos' : 'avant');

// The outfit turns round its vertical axis: by a tap, or under the finger, then it settles on the nearest face.
// Half-turns are counted, so it always goes on the way it was pushed.
export function Stage({ m, face, onFace, nom, numero }: Props) {
  const isCalm = useReducedMotion();
  const tours = useRef(face === 'dos' ? 1 : 0);
  // On the web, letting go after a turn also sends a click: it must not turn the outfit a second time.
  const isDrag = useRef(false);
  const angle = useSharedValue(face === 'dos' ? 180 : 0);

  const poser = useMemo(
    () => (k: number) => {
      tours.current = k;
      angle.value = isCalm ? k * 180 : withTiming(k * 180, { duration: motion.ball, easing: motion.out });
    },
    [angle, isCalm],
  );

  useEffect(() => {
    if (faceDe(tours.current) !== face) poser(tours.current + 1);
  }, [face, poser]);

  const pan = useMemo(
    () =>
      PanResponder.create({
        onMoveShouldSetPanResponder: (_, g) => Math.abs(g.dx) > 8 && Math.abs(g.dx) > Math.abs(g.dy),
        onPanResponderGrant: () => {
          isDrag.current = true;
        },
        onPanResponderMove: (_, g) => {
          angle.value = tours.current * 180 + g.dx * DEG_PAR_PX;
        },
        onPanResponderRelease: (_, g) => {
          const pousse = Math.round((g.dx * DEG_PAR_PX) / 180) || (Math.abs(g.vx) > 0.3 ? Math.sign(g.vx) : 0);
          const k = tours.current + pousse;
          poser(k);
          onFace(faceDe(k));
        },
        onPanResponderTerminate: () => poser(tours.current),
      }),
    [angle, onFace, poser],
  );

  const avant = useAnimatedStyle(() => ({
    opacity: Math.cos((angle.value * Math.PI) / 180) >= 0 ? 1 : 0,
    transform: [{ perspective: 700 }, { rotateY: `${angle.value}deg` }],
  }));
  const dos = useAnimatedStyle(() => ({
    opacity: Math.cos((angle.value * Math.PI) / 180) < 0 ? 1 : 0,
    transform: [{ perspective: 700 }, { rotateY: `${angle.value + 180}deg` }],
  }));
  const ombre = useAnimatedStyle(() => ({
    transform: [{ scaleX: 0.25 + 0.75 * Math.abs(Math.cos((angle.value * Math.PI) / 180)) }],
  }));

  return (
    <Card pad={0} style={s.card}>
      <View {...pan.panHandlers}>
        <Pressable
          onPressIn={() => {
            isDrag.current = false;
          }}
          onPress={() => {
            if (isDrag.current) return;
            hap.tap();
            onFace(face === 'dos' ? 'avant' : 'dos');
          }}
          accessibilityRole="button"
          accessibilityLabel={`Tenue vue de ${face === 'dos' ? 'dos' : 'face'}`}
          accessibilityHint="Touche pour la tourner"
          style={[gs.center, s.stage]}
        >
          <View>
            <Animated.View style={avant}>
              <TenueSvg m={m} width={LARG} />
            </Animated.View>
            <Animated.View style={[StyleSheet.absoluteFill, dos]}>
              <TenueSvg m={m} face="dos" nom={nom} numero={numero} width={LARG} />
            </Animated.View>
          </View>
          <Animated.View style={ombre}>
            <Svg width={140} height={12}>
              <Ellipse cx={70} cy={6} rx={70} ry={6} fill={C.bgMain} />
            </Svg>
          </Animated.View>
          <Text style={txt.sub}>Touche-la ou fais-la glisser pour la tourner</Text>
        </Pressable>
      </View>
    </Card>
  );
}

const s = StyleSheet.create({
  card: { overflow: 'hidden' },
  stage: { paddingTop: sp.lg, paddingBottom: sp.md, gap: sp.sm },
});
