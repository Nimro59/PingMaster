import { Ionicons } from '@expo/vector-icons';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import type { Message } from '@/types';
import { ago } from '@/utils/fmt';

type Props = {
  m: Message;
  isMe: boolean;
  isFirst: boolean;
  isLast: boolean;
  isDuo?: boolean;
  tags: string[];
  meTag: string | null;
  onLong?: () => void;
};

// Messages written before accounts existed, or by deleted accounts, have no author id: their name groups them.
export const who = (m?: Message) => m?.auteur_id ?? m?.auteur;

// « @Prénom Nom » of the stored mentions stands out; a mention of me even more.
function parts(text: string, tags: string[]) {
  if (!tags.length) return [text];
  const re = new RegExp(`(${tags.map(x => x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})`, 'g');
  return text.split(re);
}

// isFirst, isLast: place in a run of messages by the same person (one name above, one time below); isDuo: private.
export function Bubble({ m, isMe, isFirst, isLast, isDuo, tags, meTag, onLong }: Props) {
  return (
    <View style={[s.msg, isMe ? s.mine : s.theirs, isFirst && s.first]}>
      {!isMe && !isDuo && isFirst && <Text style={[txt.caption, s.author]}>{m.auteur}</Text>}
      <Pressable
        onLongPress={onLong}
        delayLongPress={350}
        disabled={!onLong}
        accessibilityHint={onLong ? 'Appui long pour les actions' : undefined}
        style={({ pressed }) => [s.bubble, isMe ? s.bubbleMe : s.bubbleThem, pressed && s.pressed]}
      >
        <Text style={[s.text, isMe && s.textMe]}>
          {parts(m.contenu, tags).map((p, i) =>
            tags.includes(p) ? (
              <Text key={i} style={[s.tag, isMe && s.tagMine, p === meTag && s.tagMe]}>
                {p}
              </Text>
            ) : (
              p
            ),
          )}
        </Text>
      </Pressable>
      {(isLast || !!m.epingle) && (
        <View style={[gs.row, s.meta]}>
          {!!m.epingle && <Ionicons name="pin" size={11} color={C.live} accessibilityLabel="Épinglé" />}
          <Text style={s.time}>{ago(m.date)}</Text>
        </View>
      )}
    </View>
  );
}

const s = StyleSheet.create({
  msg: { maxWidth: '80%', marginTop: sp.xs },
  first: { marginTop: sp.md },
  mine: { alignSelf: 'flex-end', alignItems: 'flex-end' },
  theirs: { alignSelf: 'flex-start', alignItems: 'flex-start' },
  author: { marginBottom: sp.xs, marginLeft: sp.xs },
  bubble: { paddingHorizontal: sp.md, paddingVertical: sp.sm, borderRadius: rad.lg },
  bubbleMe: { backgroundColor: C.action, borderBottomRightRadius: rad.xs },
  bubbleThem: { backgroundColor: C.bgElevated, borderBottomLeftRadius: rad.xs },
  pressed: { opacity: 0.85 },
  text: { color: C.textMain, fontSize: 15, lineHeight: 21, fontWeight: '500' },
  textMe: { color: C.white },
  tagMine: { color: C.white, textDecorationLine: 'underline' },
  meta: { gap: sp.xs, marginTop: sp.xs, marginHorizontal: sp.xs },
  time: { color: C.textMuted, fontSize: 12, lineHeight: 16 },
  tag: { fontWeight: '700', color: C.accent },
  tagMe: { color: C.live },
});
