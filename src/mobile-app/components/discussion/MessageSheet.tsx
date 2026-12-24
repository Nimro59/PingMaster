import { useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { etatLabel } from '@/components/discussion/Etat';
import { Loader } from '@/components/ui/Empty';
import { Group, List, Row } from '@/components/ui/Group';
import { PersonRow } from '@/components/ui/PersonRow';
import { Sheet } from '@/components/ui/Sheet';
import { EMOJIS, RAPIDES } from '@/constants/emojis';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import { useLectures, useReagi } from '@/hooks/useCanaux';
import { isModifiable } from '@/hooks/useConversation';
import type { Membre, Message } from '@/types';
import { copyText } from '@/utils/ask';
import { heureOf, jourLabel, plural, typo } from '@/utils/fmt';
import { hap } from '@/utils/hap';

export type Acts = {
  onReact: (m: Message, emoji: string) => void;
  onReply: (m: Message) => void;
  onEdit: (m: Message) => void;
  onForward: (m: Message) => void;
  onPin: (m: Message) => void;
  onRemove: (m: Message) => void;
};

type Props = Acts & {
  m: Message | null;
  // Opened from « Lu par 3 sur 8 »: the readers first.
  isLu: boolean;
  isMe: boolean;
  isDuo: boolean;
  isOuvert: boolean;
  canPin: boolean;
  canDel: boolean;
  onClose: () => void;
};

// Everything that can be done with a message; who reacted, and for mine who read it.
export function MessageSheet({ m, onClose, ...rest }: Props) {
  return (
    <Sheet visible={!!m} onClose={onClose} title={rest.isMe ? 'Ton message' : m?.auteur || 'Message'} sub={m ? `${jourLabel(m.date)}, ${heureOf(m.date)}` : undefined}>
      {!!m && <Contenu key={m.id} m={m} onClose={onClose} {...rest} />}
    </Sheet>
  );
}

function Contenu({ m, isLu, isMe, isDuo, isOuvert, canPin, canDel, onClose, ...acts }: Props & { m: Message }) {
  const [isAll, setAll] = useState(false);
  const mine = m.reactions?.find(r => r.moi)?.emoji;
  const run = (f: (m: Message) => void) => () => {
    onClose();
    f(m);
  };
  const lecteurs = isMe && !isDuo && !!m.etat && <Lecteurs m={m} />;

  return (
    <ScrollView style={s.scroll} contentContainerStyle={s.body} keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false}>
      {isLu && lecteurs}
      {isOuvert && (
        <View style={[gs.row, s.emojis]}>
          {(isAll ? EMOJIS : RAPIDES).map(e => (
            <Pressable
              key={e}
              accessibilityRole="button"
              accessibilityLabel={`Réagir avec ${e}`}
              accessibilityState={{ selected: mine === e }}
              onPress={() => {
                hap.tap();
                onClose();
                acts.onReact(m, e);
              }}
              style={({ pressed }) => [gs.center, s.emoji, (pressed || mine === e) && s.emojiOn]}
            >
              <Text style={s.emojiTxt}>{e}</Text>
            </Pressable>
          ))}
          {!isAll && (
            <Pressable accessibilityRole="button" accessibilityLabel="Autres emojis" onPress={() => setAll(true)} style={[gs.center, s.emoji]}>
              <Text style={[txt.h2, s.plus]}>+</Text>
            </Pressable>
          )}
        </View>
      )}
      {!!m.reactions?.length && <Reactions m={m} />}
      <List>
        {isOuvert && <Row icon="arrow-undo-outline" label="Répondre" right={false} onPress={run(acts.onReply)} />}
        {!m.muet && (
          <Row
            icon="copy-outline"
            label="Copier le texte"
            right={false}
            onPress={() => {
              onClose();
              copyText(m.contenu);
            }}
          />
        )}
        <Row icon="arrow-redo-outline" label="Transférer" right={false} onPress={run(acts.onForward)} />
        {isMe && isOuvert && isModifiable(m) && (
          <Row icon="create-outline" label="Modifier" sub="Dans le quart d’heure qui suit l’envoi" right={false} onPress={run(acts.onEdit)} />
        )}
        {canPin && <Row icon="pin-outline" label={m.epingle ? 'Retirer l’épingle' : 'Épingler en haut'} right={false} onPress={run(acts.onPin)} />}
        {canDel && <Row icon="trash-outline" t="danger" label="Supprimer" right={false} onPress={run(acts.onRemove)} />}
      </List>
      {!isLu && lecteurs}
    </ScrollView>
  );
}

function Reactions({ m }: { m: Message }) {
  const list = useReagi(m.id);
  const total = m.reactions?.reduce((n, r) => n + r.n, 0) ?? 0;
  return (
    <Group title={plural(total, 'réaction')}>
      {(list ?? []).map(x => (
        <PersonRow key={x.id} name={`${x.prenom} ${x.nom}`} right={<Text style={s.reagi}>{x.emoji}</Text>} />
      ))}
    </Group>
  );
}

const PARTS = [
  { k: 'lus', title: 'Lu' },
  { k: 'recus', title: 'Reçu, pas encore ouvert' },
  { k: 'envoyes', title: 'Envoyé' },
] as const;

const LEGENDE =
  '« Reçu » : l’application s’est ouverte depuis l’envoi. « Envoyé » : pas encore, mais une notification a pu s’afficher. Qui a coupé les confirmations de lecture reste à « Reçu ».';

function Lecteurs({ m }: { m: Message }) {
  const l = useLectures(m.id);
  const nom = (x: Membre) => `${x.prenom} ${x.nom}`;
  if (!m.etat) return null;
  return (
    <>
      <Text style={txt.h2}>{etatLabel(m.etat, false)}</Text>
      {!l ? (
        <Loader style={s.load} />
      ) : (
        PARTS.map(
          ({ k, title }) =>
            l[k].length > 0 && (
              <View key={k}>
                <Text style={[txt.caption, txt.num]}>
                  {title} ({l[k].length})
                </Text>
                <Text style={[txt.body, s.noms]}>{l[k].map(nom).join(', ')}</Text>
              </View>
            ),
        )
      )}
      <Text style={[txt.sub, txt.para]}>{typo(LEGENDE)}</Text>
    </>
  );
}

const s = StyleSheet.create({
  scroll: { flexGrow: 0, marginHorizontal: -sp.lg },
  body: { gap: sp.lg, paddingHorizontal: sp.lg, paddingBottom: sp.sm },
  emojis: { flexWrap: 'wrap', rowGap: sp.xs },
  emoji: { width: `${100 / 7}%`, height: 46, borderRadius: rad.md },
  emojiOn: { backgroundColor: C.primaryMuted },
  emojiTxt: { fontSize: 27, lineHeight: 36 },
  plus: { color: C.textSub },
  reagi: { fontSize: 20, lineHeight: 26 },
  load: { paddingVertical: sp.lg },
  noms: { marginTop: sp.xxs },
});
