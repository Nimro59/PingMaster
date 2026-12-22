import { StyleSheet, Text, View } from 'react-native';
import { C } from '@/constants/theme';

const initials = (name?: string | null) =>
  (name ?? '')
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map(w => w[0].toUpperCase())
    .join('') || '?';

export function Avatar({ name, size = 40 }: { name?: string | null; size?: number }) {
  return (
    <View style={[s.av, { width: size, height: size, borderRadius: size / 2 }]}>
      <Text style={[s.ini, { fontSize: Math.round(size * 0.38) }]}>{initials(name)}</Text>
    </View>
  );
}

const s = StyleSheet.create({
  av: { alignItems: 'center', justifyContent: 'center', backgroundColor: C.border },
  ini: { color: C.textMain, fontWeight: '600' },
});
