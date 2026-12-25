import { StyleSheet, Text, View } from 'react-native';
import { IconBtn } from '@/components/ui/Btn';
import { gs, sp, txt } from '@/constants/theme';

// less, more: read aloud by a screen reader, whole sentences because of their gender (« Une personne de plus »).
type Props = { label: string; value: number; min?: number; max: number; less: string; more: string; onChange: (n: number) => void };

export function Stepper({ label, value, min = 0, max, less, more, onChange }: Props) {
  return (
    <View style={[gs.row, s.row]}>
      <Text style={[txt.body, gs.fill]}>{label}</Text>
      <IconBtn icon="remove" size={38} label={less} disabled={value <= min} onPress={() => onChange(value - 1)} />
      <Text style={[txt.h2, txt.num, s.n]} aria-live="polite">
        {value}
      </Text>
      <IconBtn icon="add" size={38} label={more} disabled={value >= max} onPress={() => onChange(value + 1)} />
    </View>
  );
}

const s = StyleSheet.create({
  row: { gap: sp.md },
  n: { minWidth: 28, textAlign: 'center' },
});
