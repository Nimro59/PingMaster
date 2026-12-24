import { StyleSheet, Text, View } from 'react-native';
import { txt } from '@/constants/theme';
import type { VD } from '@/types';
import { pct, vdShort } from '@/utils/fmt';

// Won and lost, and the share won: the right end of a line of a review.
export function ScoreVD({ x }: { x: VD }) {
  const n = x.victoires + x.defaites;
  return (
    <View style={s.end}>
      <Text style={[txt.body, txt.num]}>{vdShort(x)}</Text>
      {n > 0 && <Text style={[txt.sub, txt.num]}>{pct(x.victoires, n)}</Text>}
    </View>
  );
}

const s = StyleSheet.create({ end: { alignItems: 'flex-end' } });
