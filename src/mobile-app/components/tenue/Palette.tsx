import { useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Input } from '@/components/ui/Input';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import { NUANCES } from '@/hooks/useVie';
import { hap } from '@/utils/hap';

type Props = { label: string; value: string; onChange: (hex: string) => void };

const HEX = /^#[0-9A-Fa-f]{6}$/;

// Ready-made colours, plus the exact code (#RRGGBB) to match a real outfit from a photo.
export function Palette({ label, value, onChange }: Props) {
  const [code, setCode] = useState(value);
  useEffect(() => setCode(value), [value]);

  const onCode = (t: string) => {
    const v = (t.startsWith('#') ? t : `#${t}`).toUpperCase().slice(0, 7);
    setCode(v);
    if (HEX.test(v)) onChange(v);
  };

  return (
    <View style={s.group}>
      <View style={gs.between}>
        <Text style={txt.caption}>{label}</Text>
        <Input value={code} onChangeText={onCode} autoCapitalize="characters" autoCorrect={false} maxLength={7} wrapStyle={s.code} style={[txt.num, s.codeTxt]} accessibilityLabel={`${label} : code couleur`} />
      </View>
      <View style={s.swatches}>
        {NUANCES.map(c => {
          const isOn = c.toUpperCase() === value.toUpperCase();
          return (
            <Pressable
              key={c}
              onPress={() => {
                hap.tap();
                onChange(c);
              }}
              hitSlop={sp.xs}
              accessibilityRole="button"
              accessibilityLabel={`${label} ${c}`}
              accessibilityState={{ selected: isOn }}
              style={[gs.center, s.ring, isOn && s.ringOn]}
            >
              <View style={[s.swatch, { backgroundColor: c }]} />
            </Pressable>
          );
        })}
      </View>
    </View>
  );
}

const s = StyleSheet.create({
  group: { gap: sp.sm },
  code: { width: 112 },
  codeTxt: { paddingVertical: sp.xs },
  swatches: { flexDirection: 'row', flexWrap: 'wrap', gap: sp.xs },
  ring: { width: 36, height: 36, borderRadius: rad.full, borderWidth: 2, borderColor: 'transparent' },
  ringOn: { borderColor: C.primary },
  swatch: { width: 26, height: 26, borderRadius: rad.full, borderWidth: 1, borderColor: C.border },
});
