import { useEffect, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import Animated, { useAnimatedStyle, useSharedValue, withSequence, withTiming } from 'react-native-reanimated';
import { Badge } from '@/components/ui/Badge';
import { Btn, IconBtn, usePress } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Chip, Chips } from '@/components/ui/Chip';
import { Input } from '@/components/ui/Input';
import { Notice } from '@/components/ui/Notice';
import { Sheet } from '@/components/ui/Sheet';
import { C, gs, motion, rad, sp, txt } from '@/constants/theme';
import { isSet, type ScoreIn } from '@/hooks/useTournoi';
import type { Match } from '@/types';
import { hap } from '@/utils/hap';

type Score = [number, number];
type Pair = [string, string];

type Props = {
  match: Match | null;
  manches: number;
  detail: boolean;
  visible: boolean;
  isLoad: boolean;
  onClose: () => void;
  onSubmit: (s: ScoreIn) => void;
};

type PadProps = Omit<Props, 'match' | 'visible' | 'onClose'> & { m: Match };

const presets = (n: number): Score[] => [
  ...Array.from({ length: n }, (_, l): Score => [n, l]),
  ...Array.from({ length: n }, (_, l): Score => [l, n]),
];

function readSets(rows: Pair[], n: number) {
  const sets: Score[] = [];
  let g1 = 0;
  let g2 = 0;
  for (const [i, [x, y]] of rows.entries()) {
    if (!x && !y) continue;
    if (n === g1 || n === g2) return { sets, g1, g2, err: 'Manche en trop : la partie est déjà gagnée.' };
    const a = Number(x);
    const b = Number(y);
    if (!x || !y || !isSet(a, b)) return { sets, g1, g2, err: `Manche ${i + 1} impossible : ${x || '?'}-${y || '?'}.` };
    sets.push([a, b]);
    g1 += a > b ? 1 : 0;
    g2 += b > a ? 1 : 0;
  }
  return { sets, g1, g2, err: null };
}

export function ScoreModal({ match, visible, onClose, ...rest }: Props) {
  return (
    <Sheet visible={visible} onClose={onClose} title="Résultat du match" sub={match ? `${match.j1} vs ${match.j2}` : undefined}>
      {!!match && <Pad key={match.id} m={match} {...rest} />}
    </Sheet>
  );
}

function Pad({ m, manches: n, detail, isLoad, onSubmit }: PadProps) {
  const [score, setScore] = useState<Score>([m.s1 || 0, m.s2 || 0]);
  const [rows, setRows] = useState<Pair[]>(() =>
    m.manches?.length ? m.manches.map(([a, b]): Pair => [String(a), String(b)]) : Array.from({ length: n }, (): Pair => ['', '']),
  );
  const [wo, setWo] = useState<0 | 1 | 2>(0);
  const read = readSets(rows, n);
  const [s1, s2] = detail ? [read.g1, read.g2] : score;
  const isDone = Math.max(s1, s2) === n && s1 !== s2;
  const hand = m.handicap;

  const set = (next: Score) => {
    hap.tap();
    setScore(next);
  };

  const edit = (i: number, side: 0 | 1, v: string) =>
    setRows(r => r.map((p, k): Pair => (k === i ? (side ? [p[0], v] : [v, p[1]]) : p)));

  const submit = () => {
    if (wo) onSubmit({ forfait: wo });
    else if (detail) onSubmit({ manches: read.sets });
    else onSubmit({ score1: s1, score2: s2 });
  };

  return (
    <ScrollView bounces={false} showsVerticalScrollIndicator={false} contentContainerStyle={s.body} keyboardShouldPersistTaps="handled">
      {!!hand && (
        <Notice
          text={`${hand.joueur === 1 ? m.j1 : m.j2} part avec ${hand.points} point${hand.points > 1 ? 's' : ''} d’avance à chaque manche.`}
          tone="live"
          icon="speedometer-outline"
        />
      )}
      {detail ? (
        <View style={s.sets}>
          <View style={[gs.row, s.setHead]}>
            <Text style={[txt.caption, gs.fill]} numberOfLines={1}>
              {m.j1}
            </Text>
            <Text style={[txt.h2, txt.num]}>
              {s1} – {s2}
            </Text>
            <Text style={[txt.caption, gs.fill, s.end]} numberOfLines={1}>
              {m.j2}
            </Text>
          </View>
          {rows.map(([a, b], i) => (
            <View key={i} style={[gs.row, s.setRow]}>
              <Input
                keyboardType="number-pad"
                maxLength={2}
                value={a}
                onChangeText={v => edit(i, 0, v)}
                placeholder="11"
                style={[txt.num, s.center]}
                wrapStyle={gs.fill}
              />
              <Text style={[txt.caption, s.setNum]}>Manche {i + 1}</Text>
              <Input
                keyboardType="number-pad"
                maxLength={2}
                value={b}
                onChangeText={v => edit(i, 1, v)}
                placeholder="8"
                style={[txt.num, s.center]}
                wrapStyle={gs.fill}
              />
            </View>
          ))}
          {rows.length < 2 * n - 1 && (
            <Btn label="Ajouter une manche" icon="add" variant="ghost" size="sm" onPress={() => setRows(r => [...r, ['', '']])} />
          )}
          {!!read.err && <Text style={[txt.sub, s.err]}>{read.err}</Text>}
        </View>
      ) : (
        <>
          <View style={[gs.row, s.sides]}>
            <Side name={m.j1} v={s1} max={n} isWin={s1 > s2} onStep={d => set([Math.min(n, Math.max(0, s1 + d)), s2])} />
            <Side name={m.j2} v={s2} max={n} isWin={s2 > s1} onStep={d => set([s1, Math.min(n, Math.max(0, s2 + d))])} />
          </View>
          <Text style={txt.caption}>Score rapide</Text>
          <View style={s.grid}>
            {presets(n).map(([p1, p2]) => (
              <Preset
                key={`${p1}-${p2}`}
                label={`${p1}-${p2}`}
                isOn={!wo && p1 === s1 && p2 === s2}
                onPress={() => {
                  setWo(0);
                  set([p1, p2]);
                }}
              />
            ))}
          </View>
        </>
      )}

      <Text style={txt.caption}>Forfait</Text>
      <Chips>
        {([1, 2] as const).map(k => (
          <Chip key={k} label={k === 1 ? m.j1 : m.j2} isOn={wo === k} onPress={() => setWo(wo === k ? 0 : k)} isDot={false} />
        ))}
      </Chips>

      <Btn
        label={wo ? `Forfait de ${wo === 1 ? m.j1 : m.j2}` : 'Valider le score'}
        icon="checkmark"
        size="lg"
        onPress={submit}
        disabled={!wo && (!isDone || (detail && !!read.err))}
        isLoad={isLoad}
      />
      {!wo && !detail && s1 === s2 && s1 > 0 && (
        <Text style={[txt.sub, s.hint]}>Une égalité est impossible au tennis de table.</Text>
      )}
    </ScrollView>
  );
}

type SideProps = {
  name: string;
  v: number;
  max: number;
  isWin: boolean;
  onStep: (d: number) => void;
};

function Side({ name, v, max, isWin, onStep }: SideProps) {
  return (
    <Card style={[s.side, isWin && s.sideWin]}>
      <Text style={[txt.body, s.name]} numberOfLines={2}>
        {name}
      </Text>
      <View style={s.crown}>{isWin && <Badge label="Vainqueur" tone="success" icon="trophy" />}</View>
      <Num v={v} isWin={isWin} />
      <View style={[gs.row, s.steps]}>
        <IconBtn icon="remove" size={52} onPress={() => onStep(-1)} disabled={v <= 0} label={`Retirer un set à ${name}`} />
        <IconBtn
          icon="add"
          size={52}
          color={C.primary}
          onPress={() => onStep(1)}
          disabled={v >= max}
          label={`Ajouter un set à ${name}`}
        />
      </View>
    </Card>
  );
}

function Num({ v, isWin }: { v: number; isWin: boolean }) {
  const scale = useSharedValue(1);

  useEffect(() => {
    scale.value = withSequence(
      withTiming(1.08, { duration: motion.fast, easing: motion.out }),
      withTiming(1, { duration: motion.base, easing: motion.inOut }),
    );
  }, [v, scale]);

  const bump = useAnimatedStyle(() => ({ transform: [{ scale: scale.value }] }));

  return <Animated.Text style={[s.num, txt.num, isWin && s.numWin, bump]}>{v}</Animated.Text>;
}

function Preset({ label, isOn, onPress }: { label: string; isOn: boolean; onPress: () => void }) {
  const press = usePress(0.95);
  return (
    <Animated.View style={[s.cell, press.style]}>
      <Pressable
        onPress={onPress}
        onPressIn={press.onPressIn}
        onPressOut={press.onPressOut}
        accessibilityRole="button"
        accessibilityState={{ selected: isOn }}
        style={[s.preset, isOn && s.presetOn]}
      >
        <Text style={[s.presetTxt, txt.num, isOn && s.presetTxtOn]}>{label}</Text>
      </Pressable>
    </Animated.View>
  );
}

const s = StyleSheet.create({
  body: { gap: sp.lg, paddingBottom: sp.xs },
  sides: { alignItems: 'stretch', gap: sp.md },
  side: { flex: 1, alignItems: 'center', gap: sp.sm },
  sideWin: { borderColor: C.success, backgroundColor: C.successMuted },
  name: { minHeight: 40, lineHeight: 20, textAlign: 'center' },
  crown: { height: 22, justifyContent: 'center' },
  num: { color: C.textMain, fontSize: 64, lineHeight: 72, fontWeight: '800' },
  numWin: { color: C.success },
  steps: { gap: sp.md },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: sp.sm },
  cell: { flexBasis: '22%', flexGrow: 1 },
  preset: {
    height: 48,
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: rad.md,
    borderWidth: 1,
    borderColor: C.border,
    backgroundColor: C.bgCard,
  },
  presetOn: { borderColor: C.primary, backgroundColor: C.primaryMuted },
  presetTxt: { color: C.textMain, fontSize: 16, fontWeight: '700' },
  presetTxtOn: { color: C.primary },
  hint: { textAlign: 'center', marginTop: -sp.sm },
  sets: { gap: sp.sm },
  setHead: { gap: sp.md, marginBottom: sp.xs },
  end: { textAlign: 'right' },
  setRow: { gap: sp.sm },
  setNum: { width: 84, textAlign: 'center', color: C.textMuted },
  center: { textAlign: 'center' },
  err: { color: C.danger },
});
