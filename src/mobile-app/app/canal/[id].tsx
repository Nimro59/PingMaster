import { Ionicons } from '@expo/vector-icons';
import { useLocalSearchParams, useRouter, type Href } from 'expo-router';
import { useEffect, useMemo, useState } from 'react';
import { KeyboardAvoidingView, Linking, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Viewer } from '@/components/club/PhotoGrid';
import { Fil } from '@/components/discussion/Fil';
import { MessageSheet } from '@/components/discussion/MessageSheet';
import { PhotoSheet } from '@/components/discussion/PhotoSheet';
import { Saisie } from '@/components/discussion/Saisie';
import { TransfertSheet } from '@/components/discussion/TransfertSheet';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Empty, Loader } from '@/components/ui/Empty';
import { Header } from '@/components/ui/Header';
import { Screen } from '@/components/ui/Screen';
import { Sheet } from '@/components/ui/Sheet';
import { WEB_URL } from '@/constants/config';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import { CANAL, matchQuand, setSuivi } from '@/hooks/useCanaux';
import { tagOf, useConversation } from '@/hooks/useConversation';
import { pickPhotos } from '@/hooks/usePhotos';
import { setBlocage } from '@/hooks/usePrives';
import { useStable } from '@/hooks/useStable';
import type { CanalVue, Message, Photo } from '@/types';
import { tell } from '@/utils/ask';
import { dropFile, type Fichier } from '@/utils/fichier';
import { ago, nomEquipe, plural } from '@/utils/fmt';

const MAX_PHOTOS = 10;

function videOf(canal?: CanalVue['canal']) {
  if (canal?.type === 'match') return 'Rendez-vous, covoiturage, retard : ce que tu écris ici est lu par les joueurs de ce match, leurs parents et le capitaine.';
  if (canal?.type === 'journee') return 'Pour toutes les équipes de la journée : qui peut dépanner, qui ouvre la salle, qui reste après les matchs ?';
  return canal?.type === 'prive' ? `Écris le premier message à ${canal.nom}.` : 'Écris le premier message.';
}

const ecritLabel = (noms: string[]) => (noms.length > 2 ? `${noms.length} personnes écrivent…` : noms.length ? `${noms.join(' et ')} ${noms.length > 1 ? 'écrivent' : 'écrit'}…` : null);

const subOf = (canal?: CanalVue['canal']) =>
  !canal ? 'Discussion' : canal.match ? matchQuand(canal.match) : canal.membres ? `${plural(canal.membres, 'membre')}, vu d’eux seuls` : CANAL[canal.type].sub;

// m: a message to open the conversation at (search, pinned message).
export default function CanalScreen() {
  const { id, m: viseId } = useLocalSearchParams<{ id: string; m?: string }>();
  const cid = Number(id) || 0;
  const router = useRouter();
  const c = useConversation(cid);
  const { vue, items, msgs, membres, meId } = c;
  const [ouvert, setOuvert] = useState<{ m: Message; isLu: boolean } | null>(null);
  const [envoi, setEnvoi] = useState<Message | null>(null);
  const [photo, setPhoto] = useState<Photo | null>(null);
  const [choix, setChoix] = useState<Fichier[]>([]);
  const [isPins, setPins] = useState(false);
  const [cible, setCible] = useState<{ id: number } | null>(null);

  const canal = vue?.canal;
  const isPrive = canal?.type === 'prive';
  const isClosed = isPrive && !canal.ouvert;
  const pins = vue?.epingles ?? [];
  const isMine = (m: Message) => m.auteur_id !== null && m.auteur_id === meId;

  const byId = useMemo(() => new Map(membres.map(m => [m.id, tagOf(m)])), [membres]);
  const tagsOf = useStable((ids?: number[]) => (ids ?? []).flatMap(i => byId.get(i) ?? []));
  const dernierId = useMemo(() => msgs.reduce((n, m) => (m.auteur_id === meId && m.auteur_id !== null ? m.id : n), 0), [msgs, meId]);

  const goTo = useStable(async (mid: number) => {
    setPins(false);
    if (msgs.some(m => m.id === mid) || (await c.loadOlder(mid))) setCible({ id: mid });
    else tell('Message introuvable', 'Il a été supprimé, ou il est trop ancien pour être affiché ici.');
  });

  const isReady = !!vue;
  useEffect(() => {
    if (isReady && Number(viseId)) goTo(Number(viseId));
  }, [isReady, viseId, goTo]);

  const onOpen = useStable((m: Message, isLu?: boolean) => setOuvert({ m, isLu: !!isLu }));
  const onReply = useStable((m: Message) => !isClosed && c.reply(m));
  const onOlder = useStable(() => c.loadOlder());
  const onRetry = useStable(c.retry);
  const onCancel = useStable(c.cancel);
  // A link to the app opens here, not in a browser.
  const onLink = useStable((url: string) => {
    if (url.startsWith(`${WEB_URL}/`)) router.push(url.slice(WEB_URL.length) as Href);
    else Linking.openURL(url).catch(() => tell('Lien', 'Aucune application n’a pu ouvrir ce lien.'));
  });

  const openInfos = () => router.push({ pathname: '/canal/infos/[id]', params: { id: String(cid) } });

  const onPick = async () => setChoix(await pickPhotos(MAX_PHOTOS));
  const closePhotos = () => {
    choix.forEach(dropFile);
    setChoix([]);
  };

  const follow = async () => {
    if (canal && (await setSuivi(cid, !canal.suivi))) c.reload();
  };

  const unblock = async () => {
    if (canal?.autre && (await setBlocage({ id: canal.autre, prenom: canal.nom, nom: '' }, false))) c.reload();
  };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header
        back
        sub={ecritLabel(c.ecrivent) ?? subOf(canal)}
        title={canal ? nomEquipe(canal.nom) : 'Conversation'}
        onTitle={canal ? openInfos : undefined}
        right={
          canal && (
            <>
              <IconBtn
                icon={canal.suivi ? 'notifications' : 'notifications-off-outline'}
                label={canal.suivi ? 'Couper les notifications' : 'Recevoir les notifications'}
                selected={canal.suivi}
                onPress={follow}
              />
              <IconBtn icon="information-circle-outline" label="Infos de la conversation" onPress={openInfos} />
            </>
          )
        }
      />
      {pins.length > 0 && (
        <Pressable
          onPress={() => (pins.length > 1 ? setPins(true) : goTo(pins[0].id))}
          accessibilityRole="button"
          style={({ pressed }) => [gs.row, s.pin, pressed && s.pressed]}
        >
          <Ionicons name="pin" size={16} color={C.live} />
          <View style={gs.fill}>
            <Text style={[txt.caption, s.pinCap]}>{pins.length > 1 ? `${pins.length} messages épinglés` : 'Message épinglé'}</Text>
            <Text style={txt.sub} numberOfLines={1}>
              {pins[0].contenu}
            </Text>
          </View>
          <Ionicons name="chevron-forward" size={16} color={C.textMuted} />
        </Pressable>
      )}
      <KeyboardAvoidingView style={gs.fill} behavior="padding">
        <Fil
          items={items}
          meId={meId}
          isDuo={!!isPrive}
          dernierId={dernierId}
          cible={cible}
          tagsOf={tagsOf}
          meTag={(meId !== null && byId.get(meId)) || null}
          hasMore={c.hasMore}
          isOld={c.isOld}
          onOlder={onOlder}
          onRetry={onRetry}
          onCancel={onCancel}
          onOpen={onOpen}
          onReply={onReply}
          onCite={goTo}
          onPhoto={setPhoto}
          onLink={onLink}
          empty={
            !c.isReady ? (
              <Loader />
            ) : c.err && !vue ? (
              <Empty icon="cloud-offline-outline" title="Conversation indisponible" sub={c.err} />
            ) : (
              <Empty icon={canal ? CANAL[canal.type].icon : 'chatbubbles-outline'} title="Aucun message" sub={videOf(canal)} />
            )
          }
        />
        {isClosed ? (
          <View style={[gs.row, s.closed]}>
            <Text style={[txt.sub, gs.fill]}>
              {canal.bloque
                ? `Tu as bloqué ${canal.nom} : vous ne pouvez plus vous écrire.`
                : `${canal.nom} ne reçoit plus tes messages privés. Tu peux toujours relire la conversation.`}
            </Text>
            {canal.bloque && <Btn label="Débloquer" size="sm" variant="secondary" onPress={unblock} />}
          </View>
        ) : (
          !!canal && <Saisie c={c} placeholder={isPrive ? `Écrire à ${canal.nom}…` : 'Écrire un message…'} onPhoto={canal.photos ? onPick : undefined} />
        )}
      </KeyboardAvoidingView>

      <MessageSheet
        m={ouvert?.m ?? null}
        isLu={!!ouvert?.isLu}
        isMe={!!ouvert && isMine(ouvert.m)}
        isDuo={!!isPrive}
        isOuvert={!isClosed}
        canPin={!!canal?.epingler}
        canDel={!!ouvert && (!!canal?.moderer || isMine(ouvert.m))}
        onClose={() => setOuvert(null)}
        onReact={c.react}
        onReply={c.reply}
        onEdit={c.startEdit}
        onForward={setEnvoi}
        onPin={c.pin}
        onRemove={c.remove}
      />
      <TransfertSheet
        m={envoi}
        onClose={() => setEnvoi(null)}
        onDone={ids => (ids.length === 1 && ids[0] !== cid ? router.push({ pathname: '/canal/[id]', params: { id: String(ids[0]) } }) : c.reload())}
      />
      <PhotoSheet
        photos={choix}
        ou={canal?.nom ?? ''}
        onClose={closePhotos}
        onSend={legende => {
          c.sendPhotos(choix, legende);
          setChoix([]);
        }}
      />
      {!!photo && <Viewer photos={[photo]} start={0} onClose={() => setPhoto(null)} />}

      <Sheet visible={isPins} onClose={() => setPins(false)} title="Messages épinglés" sub={canal?.nom}>
        <ScrollView style={s.pins} contentContainerStyle={s.pinsIn}>
          {pins.map(m => (
            <Pressable key={m.id} onPress={() => goTo(m.id)} accessibilityRole="button" style={({ pressed }) => [s.pinned, pressed && s.pressed]}>
              <Text style={txt.caption}>
                {m.auteur}, {ago(m.date)}
              </Text>
              <Text style={txt.body} numberOfLines={4}>
                {m.contenu}
              </Text>
            </Pressable>
          ))}
        </ScrollView>
      </Sheet>
    </Screen>
  );
}

const s = StyleSheet.create({
  pin: {
    gap: sp.md,
    marginHorizontal: sp.lg,
    marginBottom: sp.sm,
    paddingHorizontal: sp.md,
    paddingVertical: sp.sm,
    borderRadius: rad.md,
    backgroundColor: C.liveMuted,
  },
  pinCap: { color: C.live },
  pins: { flexGrow: 0, marginHorizontal: -sp.lg },
  pinsIn: { paddingBottom: sp.sm },
  pinned: { gap: sp.xs, paddingHorizontal: sp.lg, paddingVertical: sp.md, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: C.border },
  pressed: { backgroundColor: C.bgElevated },
  closed: { gap: sp.sm, paddingHorizontal: sp.lg, paddingVertical: sp.md, borderTopWidth: 1, borderTopColor: C.divider },
});
