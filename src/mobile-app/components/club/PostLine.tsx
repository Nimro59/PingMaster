import { Ionicons } from '@expo/vector-icons';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Ball } from '@/components/ui/Badge';
import { C, gs, sp, txt } from '@/constants/theme';
import type { Post } from '@/types';
import { ago } from '@/utils/fmt';

// Home: an announcement in a few lines; the ball marks the ones not read yet.
export function PostLine({ post: p, onPress }: { post: Post; onPress: () => void }) {
  return (
    <Pressable onPress={onPress} accessibilityRole="button" style={({ pressed }) => [s.line, pressed && s.pressed]}>
      <View style={[gs.row, s.top]}>
        {!!p.nouveau && <Ball size={8} />}
        {!!p.epingle && <Ionicons name="pin" size={14} color={C.live} accessibilityLabel="Épinglée" />}
        <Text style={[txt.body, gs.fill, p.nouveau && txt.strong]} numberOfLines={1}>
          {p.titre}
        </Text>
        <Text style={[txt.sub, txt.num]}>{ago(p.date)}</Text>
      </View>
      <Text style={txt.sub} numberOfLines={2}>
        {p.contenu}
      </Text>
    </Pressable>
  );
}

const s = StyleSheet.create({
  line: { gap: sp.xxs, paddingHorizontal: sp.lg, paddingVertical: sp.md },
  pressed: { backgroundColor: C.bgElevated },
  top: { gap: sp.sm },
});
