import { useEffect, useMemo, useRef, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import Animated, { cancelAnimation, useAnimatedStyle, useReducedMotion, useSharedValue, withSequence, withTiming } from 'react-native-reanimated';
import { Schema } from '@/components/exercices/Schema';
import { Btn } from '@/components/ui/Btn';
import { Chip, Chips } from '@/components/ui/Chip';
import { Card } from '@/components/ui/Card';
import type { Exercice } from '@/constants/exercices';
import { C, gs, motion, sp, txt } from '@/constants/theme';
import { trajets, VUE } from '@/utils/echange';

const W = 232;
const K = W / VUE.w;
const BALLE = 14;
const VOL = motion.ball;
const RETOUR = 240; // from the bounce to the racket
const TOURS = 2;

type Props = { e: Exercice; isGaucher: boolean; onMain: (isGaucher: boolean) => void };

// The drawing, the exchange told shot by shot, and the ball that follows it when asked.
export function Echange({ e, isGaucher, onMain }: Props) {
  const l = useMemo(() => trajets(e, isGaucher), [e, isGaucher]);
  const isStill = useReducedMotion();
  const [step, setStep] = useState<number | null>(null);
  const x = useSharedValue(0);
  const y = useSharedValue(0);
  const h = useSharedValue(0); // height of the ball: its shadow moves away
  const timers = useRef<ReturnType<typeof setTimeout>[]>([]);

  const stop = () => {
    timers.current.forEach(clearTimeout);
    timers.current = [];
    [x, y, h].forEach(v => cancelAnimation(v));
    setStep(null);
  };
  useEffect(() => stop, [e, isGaucher]); // eslint-disable-line react-hooks/exhaustive-deps

  const play = () => {
    stop();
    const tour = VOL + RETOUR;
    const suite = Array.from({ length: TOURS }, () => l).flat();
    suite.forEach((t, i) => timers.current.push(setTimeout(() => setStep(t.n), i * tour)));
    timers.current.push(setTimeout(stop, suite.length * tour + RETOUR));
    if (isStill) return;
    x.value = l[0].de.x * K;
    y.value = l[0].de.y * K;
    h.value = 0;
    const axe = (k: 'x' | 'y') =>
      suite.flatMap((t, i) => {
        const suivant = suite[i + 1]?.de[k] ?? t.a[k];
        return [
          withTiming(t.a[k] * K, { duration: VOL, easing: motion.inOut }),
          withTiming(suivant * K, { duration: e.isSerie ? 1 : RETOUR, easing: motion.out }),
          ...(e.isSerie ? [withTiming(suivant * K, { duration: RETOUR - 1 })] : []),
        ];
      });
    x.value = withSequence(...axe('x'));
    y.value = withSequence(...axe('y'));
    h.value = withSequence(
      ...suite.flatMap(() => [
        withTiming(1, { duration: VOL / 2, easing: motion.out }),
        withTiming(0, { duration: VOL / 2, easing: motion.inOut }),
        withTiming(0, { duration: RETOUR }),
      ]),
    );
  };

  const balle = useAnimatedStyle(() => ({
    transform: [{ translateX: x.value - BALLE / 2 }, { translateY: y.value - BALLE / 2 - 8 * h.value }, { scale: 1 + 0.35 * h.value }],
  }));
  const ombre = useAnimatedStyle(() => ({
    opacity: 0.4 - 0.2 * h.value,
    transform: [{ translateX: x.value - BALLE / 2 + 2 + 5 * h.value }, { translateY: y.value - BALLE / 2 + 3 + 7 * h.value }],
  }));
  const isOn = step !== null;

  return (
    <Card style={s.card}>
      <View style={s.table} accessible accessibilityLabel={`Dessin de l’échange, vu de dessus. ${l.map(t => `${t.n} : ${t.t}`).join('. ')}`}>
        <Schema e={e} isGaucher={isGaucher} width={W} step={step} />
        {isOn && !isStill && (
          <>
            <Animated.View style={[s.balle, s.ombre, ombre]} pointerEvents="none" />
            <Animated.View style={[s.balle, s.or, balle]} pointerEvents="none" />
          </>
        )}
      </View>
      <Btn label={isOn ? 'Arrêter' : e.isSerie ? 'Voir les services' : 'Voir l’échange'} icon={isOn ? 'stop' : 'play'} variant="secondary" onPress={isOn ? stop : play} />
      <View style={s.coups}>
        {l.map(t => (
          <View key={t.n} style={[gs.row, s.coup]}>
            <View style={[gs.center, s.num, t.moi ? s.moi : s.lui]}>
              <Text style={[txt.sub, txt.num, s.n, t.moi && s.nMoi]}>{t.n}</Text>
            </View>
            <Text style={[txt.body, gs.fill, !t.moi && s.sien, isOn && step !== t.n && s.passe]}>{t.t}</Text>
          </View>
        ))}
        {!e.isSerie && <Text style={txt.sub}>Et on recommence.</Text>}
      </View>
      <View style={s.main}>
        <Text style={txt.sub}>Le dessin est fait pour :</Text>
        <Chips>
          <Chip label="Main droite" isDot={false} isOn={!isGaucher} onPress={() => onMain(false)} />
          <Chip label="Main gauche" isDot={false} isOn={isGaucher} onPress={() => onMain(true)} />
        </Chips>
      </View>
    </Card>
  );
}

const s = StyleSheet.create({
  card: { gap: sp.lg },
  table: { alignSelf: 'center', width: W, height: W * (VUE.h / VUE.w) },
  balle: { position: 'absolute', left: 0, top: 0, width: BALLE, height: BALLE, borderRadius: BALLE / 2 },
  or: { backgroundColor: C.live },
  ombre: { backgroundColor: C.shadow },
  coups: { gap: sp.md },
  coup: { gap: sp.md },
  num: { width: 24, height: 24, borderRadius: 12, borderWidth: 1.5 },
  moi: { backgroundColor: C.ball, borderColor: C.ball },
  lui: { borderColor: C.textSub },
  n: { fontWeight: '700', lineHeight: 17 },
  nMoi: { color: C.bgMain },
  sien: { color: C.textSub },
  passe: { opacity: 0.45 },
  main: { gap: sp.sm },
});
