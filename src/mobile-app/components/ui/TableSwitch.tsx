import { Pressable, StyleSheet, Text } from 'react-native';
import { Board } from '@/components/ui/MatchTable';
import { C, font, gs, sp } from '@/constants/theme';
import { hap } from '@/utils/hap';

type Opt<K extends string> = { key: K; label: string; sub: string };
type Props<K extends string> = { opts: [Opt<K>, Opt<K>]; value: K; onChange: (k: K) => void };

// Two choices, one on each side of the net: the ball goes to the chosen one.
export function TableSwitch<K extends string>({ opts, value, onChange }: Props<K>) {
  return (
    <Board ball={value === opts[0].key ? 'a' : 'b'} at={0.74} style={s.board}>
      {opts.map((o, i) => {
        const isOn = o.key === value;
        return (
          <Pressable
            key={o.key}
            accessibilityRole="tab"
            accessibilityState={{ selected: isOn }}
            accessibilityLabel={`${o.label}. ${o.sub}`}
            onPress={() => {
              if (isOn) return;
              hap.tap();
              onChange(o.key);
            }}
            style={[gs.fill, s.half, i === 1 && s.end]}
          >
            <Text style={[s.label, isOn && s.on]}>{o.label}</Text>
            <Text style={[s.sub, i === 1 && s.right]}>{o.sub}</Text>
          </Pressable>
        );
      })}
    </Board>
  );
}

const s = StyleSheet.create({
  board: { height: 176 },
  half: { paddingHorizontal: 14, paddingTop: 10 },
  end: { alignItems: 'flex-end' },
  label: { color: C.tableSub, fontFamily: font.semi, fontSize: 25, lineHeight: 28 },
  on: { color: C.white, fontFamily: font.bold },
  sub: { color: C.tableSub, fontSize: 13, lineHeight: 17, marginTop: sp.xxs },
  right: { textAlign: 'right' },
});
