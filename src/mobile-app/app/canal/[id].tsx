import { Ionicons } from '@expo/vector-icons';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useRef, useState } from 'react';
import { FlatList, KeyboardAvoidingView, Pressable, StyleSheet, Text, View } from 'react-native';
import { Bubble, who } from '@/components/club/Bubble';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Empty, Loader } from '@/components/ui/Empty';
import { Header } from '@/components/ui/Header';
import { Input } from '@/components/ui/Input';
import { Screen } from '@/components/ui/Screen';
import { Sheet } from '@/components/ui/Sheet';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import { CANAL, MAX_MSG, matchQuand, tagOf, useCanal } from '@/hooks/useCanaux';
import { setBlocage } from '@/hooks/usePrives';
import type { Membre, Message } from '@/types';
import { ago } from '@/utils/fmt';

export default function CanalScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const c = useCanal(Number(id));
  const { vue, msgs, membres, meId } = c;
  const [act, setAct] = useState<Message | null>(null);
  const [isPins, setPins] = useState(false);
  const [isMore, setMore] = useState(false);
  const router = useRouter();
  const ref = useRef<FlatList<Message>>(null);
  const keep = useRef(false);

  const byId = new Map(membres.map(m => [m.id, m]));
  const tagsOf = (m: Message) => (m.mentions ?? []).flatMap(i => (byId.has(i) ? [tagOf(byId.get(i) as Membre)] : []));
  const me = meId !== null ? byId.get(meId) : undefined;
  const canal = vue?.canal;
  const canPin = !!canal?.epingler;
  const canDel = (m: Message) => !!canal?.moderer || (m.auteur_id !== null && m.auteur_id === meId);
  const pins = vue?.epingles ?? [];
  const isPrive = canal?.type === 'prive';
  const isClosed = isPrive && !canal.ouvert;
  const autre = canal?.autre ? { id: canal.autre, prenom: canal.nom, nom: '' } : null;

  const matchId = canal?.match?.rencontre_id;
  const vide =
    canal?.type === 'match'
      ? 'Rendez-vous, covoiturage, retard : ce que tu écris ici est lu par les joueurs de ce match, leurs parents et le capitaine.'
      : canal?.type === 'journee'
        ? 'Pour toutes les équipes de la journée : qui peut dépanner, qui ouvre la salle, qui reste après les matchs ?'
        : isPrive
          ? `Écris le premier message à ${canal.nom}.`
          : 'Écris le premier message du canal.';

  const block = async (bloque: boolean) => {
    setMore(false);
    if (autre && (await setBlocage(autre, bloque))) c.reload();
  };

  // Loading older messages must not jump back to the latest one.
  const onSize = () => {
    if (keep.current) keep.current = false;
    else ref.current?.scrollToEnd({ animated: true });
  };

  const older = () => {
    keep.current = true;
    c.loadOlder();
  };

  const empty = !c.isReady ? (
    <Loader />
  ) : c.err && !vue ? (
    <Empty icon="cloud-offline-outline" title="Canal indisponible" sub={c.err} />
  ) : (
    <Empty
      icon={canal ? CANAL[canal.type].icon : 'chatbubbles-outline'}
      title="Aucun message"
      sub={vide}
    />
  );

  return (
    <Screen edges={['top', 'bottom']}>
      <Header
        back
        sub={!canal ? 'Discussion' : canal.match ? matchQuand(canal.match) : CANAL[canal.type].sub}
        title={canal?.nom ?? 'Canal'}
        right={
          canal && (
            <>
              {!!matchId && (
                <IconBtn
                  icon="information-circle-outline"
                  label="Voir le match"
                  onPress={() => router.push({ pathname: '/rencontre/[id]', params: { id: String(matchId) } })}
                />
              )}
              <IconBtn
                icon={canal.suivi ? 'notifications' : 'notifications-off-outline'}
                label={canal.suivi ? 'Couper les notifications' : 'Recevoir les notifications'}
                selected={canal.suivi}
                onPress={() => c.follow(!canal.suivi)}
              />
              {isPrive && <IconBtn icon="ellipsis-vertical" label="Autres actions" onPress={() => setMore(true)} />}
            </>
          )
        }
      />
      {pins.length > 0 && (
        <Pressable
          onPress={() => setPins(true)}
          accessibilityRole="button"
          style={({ pressed }) => [gs.row, s.pin, pressed && s.pressed]}
        >
          <Ionicons name="pin" size={16} color={C.live} />
          <View style={gs.fill}>
            <Text style={[txt.caption, s.pinCap]}>
              {pins.length > 1 ? `${pins.length} messages épinglés` : 'Message épinglé'}
            </Text>
            <Text style={txt.sub} numberOfLines={1}>
              {pins[0].contenu}
            </Text>
          </View>
          <Ionicons name="chevron-forward" size={16} color={C.textMuted} />
        </Pressable>
      )}
      <KeyboardAvoidingView style={gs.fill} behavior="padding">
        <FlatList
          ref={ref}
          data={msgs}
          keyExtractor={m => m.id.toString()}
          renderItem={({ item, index }) => (
            <Bubble
              m={item}
              isMe={item.auteur_id !== null && item.auteur_id === meId}
              isFirst={who(msgs[index - 1]) !== who(item)}
              isLast={who(msgs[index + 1]) !== who(item) || ago(msgs[index + 1].date) !== ago(item.date)}
              isDuo={isPrive}
              tags={tagsOf(item)}
              meTag={me && item.mentions?.includes(me.id) ? tagOf(me) : null}
              onLong={canPin || canDel(item) ? () => setAct(item) : undefined}
            />
          )}
          ListHeaderComponent={
            c.hasMore ? (
              <Btn
                label="Messages plus anciens"
                variant="ghost"
                size="sm"
                isLoad={c.isOld}
                onPress={older}
              />
            ) : null
          }
          contentContainerStyle={[s.list, !msgs.length && s.grow]}
          onContentSizeChange={onSize}
          onLayout={onSize}
          ListEmptyComponent={empty}
          keyboardShouldPersistTaps="handled"
          keyboardDismissMode="interactive"
        />
        {c.sugg.length > 0 && (
          <View style={s.sugg}>
            {c.sugg.map(m => (
              <Pressable
                key={m.id}
                onPress={() => c.pick(m)}
                accessibilityRole="button"
                style={({ pressed }) => [s.suggRow, pressed && s.pressed]}
              >
                <Text style={txt.body}>{`${m.prenom} ${m.nom}`}</Text>
              </Pressable>
            ))}
          </View>
        )}
        {isClosed ? (
          <View style={[s.bar, s.closed]}>
            <Text style={[txt.sub, txt.para, gs.fill]}>
              {canal.bloque
                ? `Tu as bloqué ${canal.nom} : vous ne pouvez plus vous écrire.`
                : `${canal.nom} ne reçoit plus tes messages privés. Tu peux toujours relire la conversation.`}
            </Text>
            {canal.bloque && <Btn label="Débloquer" size="sm" variant="secondary" onPress={() => block(false)} />}
          </View>
        ) : (
          <View style={[gs.row, s.bar]}>
            <Input
              value={c.draft}
              onChangeText={c.setDraft}
              placeholder={!canal ? 'Écrire un message…' : isPrive ? `Écrire à ${canal.nom}…` : `Écrire dans ${canal.nom}…`}
              maxLength={MAX_MSG}
              wrapStyle={gs.fill}
              returnKeyType="send"
              submitBehavior="submit"
              onSubmitEditing={c.send}
            />
            <IconBtn
              icon="send"
              size={48}
              color={C.white}
              bg={C.action}
              label="Envoyer"
              onPress={c.send}
              disabled={!c.draft.trim() || !canal}
            />
          </View>
        )}
      </KeyboardAvoidingView>

      <Sheet
        visible={!!act}
        onClose={() => setAct(null)}
        title="Message"
        sub={act ? `${act.auteur}, ${ago(act.date)}` : undefined}
      >
        {!!act && (
          <View style={s.acts}>
            <Text style={[txt.sub, txt.para]} numberOfLines={4}>
              {act.contenu}
            </Text>
            {canPin && (
              <Btn
                label={act.epingle ? 'Retirer l’épingle' : 'Épingler en haut du canal'}
                variant="secondary"
                onPress={() => {
                  c.pin(act);
                  setAct(null);
                }}
              />
            )}
            {canDel(act) && (
              <Btn
                label="Supprimer"
                variant="danger"
                onPress={() => {
                  setAct(null);
                  c.remove(act);
                }}
              />
            )}
          </View>
        )}
      </Sheet>

      <Sheet visible={isMore} onClose={() => setMore(false)} title={canal?.nom} sub="Messages privés">
        <View style={s.acts}>
          <Text style={[txt.sub, txt.para]}>
            Seuls {canal?.nom} et toi lisez cette conversation. Les messages s’effacent après un an, ou avec l’un de vos deux
            comptes.
          </Text>
          <Btn
            label="Réglages des messages privés"
            variant="secondary"
            onPress={() => {
              setMore(false);
              router.push('/reglages');
            }}
          />
          {canal?.bloque ? (
            <Btn label="Débloquer" variant="secondary" onPress={() => block(false)} />
          ) : (
            <Btn label="Bloquer" variant="danger" onPress={() => block(true)} />
          )}
        </View>
      </Sheet>

      <Sheet visible={isPins} onClose={() => setPins(false)} title="Messages épinglés" sub={canal?.nom}>
        <View style={s.acts}>
          {pins.map(m => (
            <View key={m.id} style={s.pinned}>
              <Text style={txt.caption}>
                {m.auteur}, {ago(m.date)}
              </Text>
              <Text style={[txt.body, s.pinTxt]}>{m.contenu}</Text>
              {canPin && (
                <Btn label="Retirer l’épingle" variant="ghost" size="sm" onPress={() => c.pin(m)} />
              )}
            </View>
          ))}
        </View>
      </Sheet>
    </Screen>
  );
}

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingBottom: sp.md },
  grow: { flexGrow: 1, justifyContent: 'center' },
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
  pinned: { gap: sp.xs, paddingBottom: sp.md, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: C.border },
  pinTxt: { fontWeight: '500', lineHeight: 21 },
  acts: { gap: sp.md },
  sugg: { borderTopWidth: 1, borderTopColor: C.divider, backgroundColor: C.bgCard },
  suggRow: { paddingHorizontal: sp.lg, paddingVertical: sp.md },
  pressed: { backgroundColor: C.bgElevated },
  bar: {
    gap: sp.sm,
    paddingHorizontal: sp.lg,
    paddingVertical: sp.sm,
    borderTopWidth: 1,
    borderTopColor: C.divider,
    backgroundColor: C.bgMain,
  },
  closed: { flexDirection: 'row', alignItems: 'center', paddingVertical: sp.md },
});
