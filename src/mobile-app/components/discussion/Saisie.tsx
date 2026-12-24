import { Ionicons } from '@expo/vector-icons';
import { useEffect, useRef, type ReactNode } from 'react';
import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { Citation } from '@/components/discussion/Citation';
import { IconBtn } from '@/components/ui/Btn';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import { MAX_MSG, tagOf, type Conversation } from '@/hooks/useConversation';
import { isTactile, isWeb } from '@/utils/web';

type Props = { c: Conversation; placeholder: string; onPhoto?: () => void };

// Where a message is written: the one it answers above it, the names offered after an « @ », and a field that grows with it.
export function Saisie({ c, placeholder, onPhoto }: Props) {
  const ref = useRef<TextInput>(null);
  const { draft, reponse, edit, meId } = c;
  const cite = edit ? { id: edit.id, auteur: 'Modifier le message', auteur_id: null, contenu: edit.contenu, photo: edit.photo?.mini ?? null } : reponse;
  const key = cite?.id;

  // Answering, or correcting: the keyboard is there at once.
  useEffect(() => {
    if (key) ref.current?.focus();
  }, [key]);

  return (
    <View style={s.wrap}>
      {c.sugg.map(m => (
        <Pressable key={m.id} onPress={() => c.pick(m)} accessibilityRole="button" style={({ pressed }) => [s.sugg, pressed && s.pressed]}>
          <Text style={txt.body}>{tagOf(m)}</Text>
        </Pressable>
      ))}
      {!!cite && (
        <View style={[gs.row, s.bar]}>
          <Ionicons name={edit ? 'create-outline' : 'arrow-undo'} size={18} color={C.primary} />
          <View style={gs.fill}>
            <Citation c={cite} meId={meId} />
          </View>
          <IconBtn icon="close" size={38} bg="transparent" color={C.textSub} label={edit ? 'Ne pas modifier' : 'Ne plus répondre à ce message'} onPress={c.dropBar} />
        </View>
      )}
      <View style={[gs.row, s.row]}>
        {!!onPhoto && !edit && <IconBtn icon="image-outline" size={46} iconSize={24} bg="transparent" color={C.primary} label="Envoyer des photos" onPress={onPhoto} />}
        <View style={[gs.fill, s.box]}>
          <Grandit texte={draft}>
            <TextInput
              ref={ref}
              value={draft}
              onChangeText={c.onDraft}
              placeholder={placeholder}
              placeholderTextColor={C.textMuted}
              accessibilityLabel={placeholder}
              selectionColor={C.primary}
              keyboardAppearance="dark"
              maxLength={MAX_MSG}
              multiline
              // On a computer, Enter sends and Shift+Enter goes to the next line; on a phone, the button sends.
              onKeyPress={e => {
                const k = e.nativeEvent as { key: string; shiftKey?: boolean };
                if (isTactile || k.key !== 'Enter' || k.shiftKey) return;
                e.preventDefault();
                c.send();
              }}
              style={[s.input, isWeb && s.inputWeb]}
            />
          </Grandit>
        </View>
        <IconBtn
          icon={edit ? 'checkmark' : 'send'}
          size={46}
          color={C.white}
          bg={C.action}
          label={edit ? 'Enregistrer la modification' : 'Envoyer'}
          onPress={c.send}
          disabled={!draft.trim()}
        />
      </View>
    </View>
  );
}

// A browser's text area keeps its height: the same words, invisible behind it, give it theirs. A phone's field grows by itself.
function Grandit({ texte, children }: { texte: string; children: ReactNode }) {
  if (!isWeb) return children;
  return (
    <View style={s.grandit}>
      <Text style={[s.input, s.ombre]} accessible={false} aria-hidden>
        {`${texte}\u200b`}
      </Text>
      {children}
    </View>
  );
}

const MAX_H = 132;

const s = StyleSheet.create({
  wrap: { borderTopWidth: 1, borderTopColor: C.divider, backgroundColor: C.bgMain },
  sugg: { paddingHorizontal: sp.lg, paddingVertical: sp.md, backgroundColor: C.bgCard },
  pressed: { backgroundColor: C.bgElevated },
  bar: { gap: sp.sm, paddingLeft: sp.lg, paddingRight: sp.sm, paddingTop: sp.sm },
  row: { gap: sp.xs, paddingHorizontal: sp.sm, paddingVertical: sp.sm, alignItems: 'flex-end' },
  box: {
    minHeight: 46,
    justifyContent: 'center',
    marginHorizontal: sp.xs,
    paddingHorizontal: sp.md,
    borderRadius: rad.lg + sp.sm,
    borderWidth: 1,
    borderColor: C.borderInput,
  },
  input: { maxHeight: MAX_H, paddingVertical: 11, color: C.textMain, fontSize: 15, lineHeight: 21, fontWeight: '500' },
  inputWeb: { position: 'absolute', top: 0, left: 0, right: 0, bottom: 0, maxHeight: MAX_H },
  grandit: { maxHeight: MAX_H, overflow: 'hidden' },
  ombre: { opacity: 0 },
});
