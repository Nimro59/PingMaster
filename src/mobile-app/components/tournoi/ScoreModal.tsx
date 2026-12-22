import { useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import Animated from 'react-native-reanimated';
import { Btn, usePress } from '@/components/ui/Btn';
import { Chip, Chips } from '@/components/ui/Chip';
import { Input } from '@/components/ui/Input';
import { MatchTable } from '@/components/ui/MatchTable';
import { Sheet } from '@/components/ui/Sheet';
import { C, gs, rad, sp, txt } from '@/constants/theme';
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

// The final scores of a match in n sets, by number of sets lost by the winner.
const finals = (n: number): [Score, Score][] => Array.from({ length: n }, (_, l) => [[n, l], [l, n]]);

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
    <Sheet visible={visible} onClose={onClose} title="Résultat du match">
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
  const avance = (k: 1 | 2) => (hand?.joueur === k ? `+${hand.points} par manche` : wo === k ? 'forfait' : null);

  const set = (next: Score) => {
    hap.tap();
    setWo(0);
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
      <MatchTable
        a={{ nom: m.j1, big: wo ? null : String(s1), sub: [avance(1)], isClub: s1 > s2 }}
        b={{ nom: m.j2, big: wo ? null : String(s2), sub: [avance(2)], isClub: s2 > s1 }}
        isScore
        label={`${m.j1} ${s1}, ${m.j2} ${s2}`}
      />
      {detail ? (
        <View style={s.sets}>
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
              <Text style={[txt.sub, txt.num, s.setNum]}>Manche {i + 1}</Text>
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
            <Btn label="Ajouter une manche" variant="ghost" size="sm" onPress={() => setRows(r => [...r, ['', '']])} />
          )}
          {!!read.err && <Text style={[txt.sub, s.err]}>{read.err}</Text>}
        </View>
      ) : (
        <View style={s.grid}>
          {finals(n).map(pair => (
            <View key={pair[0][1]} style={[gs.row, s.pair]}>
              {pair.map(([p1, p2]) => (
                <Preset
                  key={`${p1}-${p2}`}
                  label={`${p1} – ${p2}`}
                  isOn={!wo && p1 === s1 && p2 === s2}
                  onPress={() => set([p1, p2])}
                />
              ))}
            </View>
          ))}
        </View>
      )}

      <View style={s.wo}>
        <Text style={txt.sub}>Forfait de</Text>
        <Chips>
          {([1, 2] as const).map(k => (
            <Chip key={k} label={k === 1 ? m.j1 : m.j2} isOn={wo === k} onPress={() => setWo(wo === k ? 0 : k)} isDot={false} />
          ))}
        </Chips>
      </View>

      <Btn
        label={wo ? `Forfait de ${wo === 1 ? m.j1 : m.j2}` : 'Valider le score'}
        size="lg"
        onPress={submit}
        disabled={!wo && (!isDone || (detail && !!read.err))}
        isLoad={isLoad}
      />
    </ScrollView>
  );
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
        <Text style={[txt.h3, txt.num, isOn && s.presetTxtOn]}>{label}</Text>
      </Pressable>
    </Animated.View>
  );
}

const s = StyleSheet.create({
  body: { gap: sp.lg, paddingBottom: sp.xs },
  grid: { gap: sp.sm },
  pair: { gap: sp.sm },
  cell: { flex: 1 },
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
  presetTxtOn: { color: C.primary },
  wo: { gap: sp.sm },
  sets: { gap: sp.sm },
  setRow: { gap: sp.sm },
  setNum: { width: 84, textAlign: 'center' },
  center: { textAlign: 'center' },
  err: { color: C.danger },
});
