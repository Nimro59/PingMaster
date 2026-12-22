import { StyleSheet, Text, View } from 'react-native';
import { C, txt } from '@/constants/theme';
import { monthShort, weekday } from '@/utils/fmt';

const isNow = (d: Date) => d.toDateString() === new Date().toDateString();

// Date column of a row: weekday, day, month. Today stands out.
export function DateTile({ d }: { d: Date | null }) {
  if (!d) return <View style={s.box} />;
  const today = isNow(d);
  return (
    <View style={s.box}>
      <Text style={[txt.sub, today && s.today]}>{today ? 'auj.' : weekday(d)}</Text>
      <Text style={[txt.fig, today && s.today]}>{d.getDate()}</Text>
      <Text style={[txt.sub, today && s.today]}>{monthShort(d)}</Text>
    </View>
  );
}

const s = StyleSheet.create({
  box: { width: 44, alignItems: 'center' },
  today: { color: C.live },
});
