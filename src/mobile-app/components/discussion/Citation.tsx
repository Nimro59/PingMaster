import { Image, StyleSheet, Text, View } from 'react-native';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import type { Citation as Cite } from '@/types';

type Props = { c: Cite; meId: number | null; isMe?: boolean };

// The message a reply answers: who, the first words, the photo. isMe: inside one of my bubbles, whose blue is brighter.
export function Citation({ c, meId, isMe }: Props) {
  return (
    <View style={[gs.row, s.box, isMe && s.boxMe]}>
      <View style={[gs.fill, s.words]}>
        {!!c.auteur && (
          <Text style={[txt.caption, s.who, isMe && s.whoMe]} numberOfLines={1}>
            {c.auteur_id !== null && c.auteur_id === meId ? 'Toi' : c.auteur}
          </Text>
        )}
        <Text style={[txt.sub, isMe && s.txtMe, !c.auteur && s.gone]} numberOfLines={2}>
          {c.contenu}
        </Text>
      </View>
      {!!c.photo && <Image source={{ uri: c.photo }} style={s.mini} />}
    </View>
  );
}

const s = StyleSheet.create({
  box: {
    gap: sp.sm,
    paddingVertical: 6,
    paddingHorizontal: 10,
    borderRadius: rad.sm,
    borderLeftWidth: 3,
    borderLeftColor: C.primary,
    backgroundColor: C.bgCard,
  },
  boxMe: { backgroundColor: C.table, borderLeftColor: C.ball },
  words: { minWidth: 90 },
  who: { color: C.primary },
  whoMe: { color: C.ball },
  txtMe: { color: C.tableSub },
  gone: { fontStyle: 'italic' },
  mini: { width: 38, height: 38, borderRadius: rad.xs, backgroundColor: C.bgElevated },
});
