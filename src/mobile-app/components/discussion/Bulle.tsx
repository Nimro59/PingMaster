import { Ionicons } from '@expo/vector-icons';
import { memo, useState, type ReactNode } from 'react';
import { Image, Linking, Pressable, StyleSheet, Text, View } from 'react-native';
import { Citation } from '@/components/discussion/Citation';
import { Coches, etatLabel } from '@/components/discussion/Etat';
import { Glisser } from '@/components/discussion/Glisser';
import { Avatar } from '@/components/ui/Avatar';
import { IconBtn } from '@/components/ui/Btn';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import type { Citation as Cite, Message, Photo } from '@/types';
import type { Envoi } from '@/utils/envois';
import { colle, heureOf } from '@/utils/fmt';
import { bouts, isEmojis } from '@/utils/texte';
import { isTactile } from '@/utils/web';

const AVATAR = 28;
const LARGE = 240;

export type BulleActs = {
  onOpen: (m: Message, isLu?: boolean) => void;
  onReply: (m: Message) => void;
  onCite: (id: number) => void;
  onPhoto: (p: Photo) => void;
  onLink: (url: string) => void;
};

type Props = BulleActs & {
  m: Message;
  meId: number | null;
  isFirst: boolean;
  isLast: boolean;
  isDuo: boolean;
  isDernier: boolean;
  isVise: boolean;
  tags: string[];
  meTag: string | null;
};

const ratioOf = (p: Photo) => (p.largeur && p.hauteur ? Math.min(1.8, Math.max(0.7, p.largeur / p.hauteur)) : 4 / 3);

// isDuo: private, no name nor face needed. isDernier: my latest message, whose state is written in words. isVise: the one a
// quote, a pin or a search has just led to.
export const Bulle = memo(function Bulle({ m, meId, isFirst, isLast, isDuo, isDernier, isVise, tags, meTag, onOpen, onReply, onCite, onPhoto, onLink }: Props) {
  const [isOver, setOver] = useState(false);
  const isMe = m.auteur_id !== null && m.auteur_id === meId;
  const hasFace = !isMe && !isDuo;
  const isMeta = isLast || isDernier || !!m.epingle || !!m.modifie;

  return (
    <Glisser onReply={() => onReply(m)}>
      <View
        style={[gs.row, s.line, isMe && s.lineMe, isFirst && s.first, isVise && s.vise]}
        onPointerEnter={isTactile ? undefined : () => setOver(true)}
        onPointerLeave={isTactile ? undefined : () => setOver(false)}
      >
        {hasFace && <View style={s.face}>{isFirst && <Avatar name={m.auteur} size={AVATAR} />}</View>}
        <View style={[s.col, isMe && s.colMe]}>
          {hasFace && isFirst && <Text style={[txt.caption, s.author]}>{m.auteur}</Text>}
          <Corps
            texte={m.muet ? '' : m.contenu}
            isMe={isMe}
            cite={m.reponse}
            meId={meId}
            isTransfere={m.transfere}
            onLong={() => onOpen(m)}
            onCite={onCite}
            photo={
              m.photo && (
                <Pressable onPress={() => onPhoto(m.photo as Photo)} onLongPress={() => onOpen(m)} delayLongPress={350} accessibilityRole="imagebutton" accessibilityLabel="Voir la photo">
                  <Image source={{ uri: m.photo.url }} style={[s.photo, { aspectRatio: ratioOf(m.photo) }]} />
                </Pressable>
              )
            }
            tags={tags}
            meTag={meTag}
            onLink={onLink}
          />
          {!!m.reactions?.length && (
            <Pressable
              onPress={() => onOpen(m)}
              hitSlop={8}
              accessibilityRole="button"
              accessibilityLabel={`Réactions : ${m.reactions.map(r => `${r.emoji} ${r.n}`).join(', ')}`}
              style={[gs.row, s.reacs]}
            >
              {m.reactions.map(r => (
                <View key={r.emoji} style={[gs.row, s.reac, r.moi && s.reacMe]}>
                  <Text style={s.emoji}>{r.emoji}</Text>
                  {r.n > 1 && <Text style={[txt.sub, txt.num, r.moi && s.nMe]}>{r.n}</Text>}
                </View>
              ))}
            </Pressable>
          )}
          {isMeta && (
            <Pressable
              onPress={() => onOpen(m, true)}
              disabled={!isMe || !m.etat || isDuo}
              hitSlop={6}
              accessibilityRole={isMe && !isDuo ? 'button' : undefined}
              style={[gs.row, s.meta]}
            >
              {!!m.epingle && <Ionicons name="pin" size={12} color={C.live} accessibilityLabel="Épinglé" />}
              <Text style={[s.time, txt.num]}>
                {m.modifie ? 'modifié, ' : ''}
                {heureOf(m.date)}
              </Text>
              {isMe && !!m.etat && <Coches e={m.etat} />}
              {isDernier && !!m.etat && <Text style={s.time}>{etatLabel(m.etat, isDuo)}</Text>}
            </Pressable>
          )}
        </View>
        {isOver && <IconBtn icon="ellipsis-horizontal" size={32} label="Actions sur ce message" onPress={() => onOpen(m)} />}
      </View>
    </Glisser>
  );
});

type CorpsProps = {
  texte: string;
  isMe: boolean;
  cite?: Cite;
  meId: number | null;
  photo?: ReactNode;
  isTransfere?: boolean;
  tags: string[];
  meTag?: string | null;
  onLong?: () => void;
  onCite?: (id: number) => void;
  onLink: (url: string) => void;
};

function Corps({ texte, isMe, cite, meId, photo, isTransfere, tags, meTag, onLong, onCite, onLink }: CorpsProps) {
  const isBig = !!texte && !photo && !cite && !isTransfere && isEmojis(texte);
  return (
    <Pressable
      onLongPress={onLong}
      delayLongPress={350}
      accessibilityHint={onLong ? 'Appui long pour répondre, réagir et les autres actions' : undefined}
      style={({ pressed }) => [isBig ? null : [s.bubble, isMe ? s.bubbleMe : s.bubbleThem, !!photo && s.withPhoto], pressed && !!onLong && s.pressed]}
    >
      {isTransfere && (
        <View style={[gs.row, s.transfere]}>
          <Ionicons name="arrow-redo-outline" size={13} color={isMe ? C.tableSub : C.textSub} />
          <Text style={[txt.sub, isMe && s.subMe]}>Transféré</Text>
        </View>
      )}
      {!!cite && (
        <Pressable onPress={() => onCite?.(cite.id)} onLongPress={onLong} delayLongPress={350} disabled={!cite.auteur} accessibilityHint="Aller au message d’origine">
          <Citation c={cite} meId={meId} isMe={isMe} />
        </Pressable>
      )}
      {photo}
      {!!texte && (
        <Text style={[isBig ? s.big : s.text, isMe && !isBig && s.textMe, !!photo && s.legende]}>
          {bouts(texte, tags).map((b, i) =>
            b.url ? (
              <Text key={i} style={[s.link, isMe && s.linkMe]} onPress={() => onLink(b.url as string)} accessibilityRole="link">
                {b.t}
              </Text>
            ) : b.tag ? (
              <Text key={i} style={[s.tag, isMe && s.tagMine, b.t === meTag && s.tagMe]}>
                {b.t}
              </Text>
            ) : (
              colle(b.t)
            ),
          )}
        </Text>
      )}
    </Pressable>
  );
}

type EnvoiProps = { e: Envoi; isFirst: boolean; meId: number | null; tags: string[]; onRetry: () => void; onCancel: (e: Envoi) => void };

// A message not received by the server yet: same bubble, with what it is waiting for.
export function BulleEnvoi({ e, isFirst, meId, tags, onRetry, onCancel }: EnvoiProps) {
  const isWait = e.etat === 'echec';
  return (
    <View style={[gs.row, s.line, s.lineMe, isFirst && s.first, s.wait]}>
      <View style={[s.col, s.colMe]}>
        <Corps
          texte={e.contenu}
          isMe
          cite={e.reponse}
          meId={meId}
          tags={tags}
          photo={!!e.photo && <Image source={{ uri: e.photo.uri }} style={[s.photo, s.apercu]} />}
          onLong={isWait ? () => onCancel(e) : undefined}
          onLink={url => Linking.openURL(url)}
        />
        <Pressable onPress={onRetry} disabled={!isWait} hitSlop={6} accessibilityRole={isWait ? 'button' : undefined} style={[gs.row, s.meta]}>
          <Ionicons name={isWait ? 'cloud-offline-outline' : 'time-outline'} size={13} color={isWait ? C.live : C.textMuted} />
          <Text style={[s.time, isWait && s.late]}>{isWait ? 'En attente du réseau. Touche pour réessayer' : 'Envoi…'}</Text>
        </Pressable>
      </View>
    </View>
  );
}

const s = StyleSheet.create({
  line: { gap: sp.sm, alignItems: 'flex-start', marginTop: sp.xs, borderRadius: rad.md },
  lineMe: { flexDirection: 'row-reverse' },
  first: { marginTop: sp.md },
  vise: { backgroundColor: C.primaryMuted },
  face: { width: AVATAR },
  col: { maxWidth: '82%', alignItems: 'flex-start' },
  colMe: { alignItems: 'flex-end' },
  author: { marginBottom: sp.xs, marginLeft: sp.xs },
  bubble: { gap: 6, paddingHorizontal: sp.md, paddingVertical: sp.sm, borderRadius: rad.lg },
  bubbleMe: { backgroundColor: C.action, borderBottomRightRadius: rad.xs },
  bubbleThem: { backgroundColor: C.bgElevated, borderBottomLeftRadius: rad.xs },
  withPhoto: { padding: sp.xs, width: LARGE + 2 * sp.xs },
  pressed: { opacity: 0.85 },
  photo: { width: '100%', borderRadius: rad.md, backgroundColor: C.bgCard },
  apercu: { width: LARGE, aspectRatio: 4 / 3 },
  legende: { paddingHorizontal: sp.sm, paddingBottom: sp.xs },
  transfere: { gap: sp.xs },
  subMe: { color: C.tableSub },
  text: { color: C.textMain, fontSize: 15, lineHeight: 21, fontWeight: '500' },
  textMe: { color: C.white },
  big: { fontSize: 38, lineHeight: 48 },
  link: { color: C.primary, textDecorationLine: 'underline' },
  linkMe: { color: C.white },
  tag: { fontWeight: '700', color: C.accent },
  tagMine: { color: C.white, textDecorationLine: 'underline' },
  tagMe: { color: C.live },
  reacs: { gap: sp.xs, flexWrap: 'wrap', marginTop: -6, marginHorizontal: sp.sm },
  reac: {
    gap: sp.xs,
    minHeight: 26,
    paddingHorizontal: 7,
    borderRadius: rad.full,
    borderWidth: 1,
    borderColor: C.border,
    backgroundColor: C.bgCard,
  },
  reacMe: { borderColor: C.primary },
  emoji: { fontSize: 14, lineHeight: 20 },
  nMe: { color: C.primary },
  meta: { gap: sp.xs, marginTop: sp.xs, marginHorizontal: sp.xs },
  time: { color: C.textMuted, fontSize: 12, lineHeight: 16 },
  wait: { opacity: 0.9 },
  late: { color: C.live },
});
