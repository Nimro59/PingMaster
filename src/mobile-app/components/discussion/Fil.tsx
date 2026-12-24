import { memo, useEffect, useRef, useState, type ReactElement } from 'react';
import { FlatList, StyleSheet, Text, View, type NativeScrollEvent, type NativeSyntheticEvent } from 'react-native';
import { GestureHandlerRootView } from 'react-native-gesture-handler';
import { Bulle, BulleEnvoi, type BulleActs } from '@/components/discussion/Bulle';
import { Badge } from '@/components/ui/Badge';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import type { Item } from '@/hooks/useConversation';
import type { Envoi } from '@/utils/envois';
import { typo } from '@/utils/fmt';

const LOIN = 320; // px from the latest message before the way back down is offered
const VISE = 1800; // ms the message just reached stays lit

type Props = BulleActs & {
  items: Item[];
  meId: number | null;
  isDuo: boolean;
  dernierId: number | null;
  // A message to go to; a new object each time, even for the same message.
  cible: { id: number } | null;
  tagsOf: (ids?: number[]) => string[];
  meTag: string | null;
  hasMore: boolean;
  isOld: boolean;
  onOlder: () => void;
  onRetry: () => void;
  onCancel: (e: Envoi) => void;
  empty: ReactElement;
};

const idOf = (x: Item) => (x.type === 'message' ? x.m.id : 0);

// The conversation, drawn upside down: the list starts at the latest message, and older ones join it without moving anything.
export const Fil = memo(function Fil({ items, meId, isDuo, dernierId, cible, tagsOf, meTag, hasMore, isOld, onOlder, onRetry, onCancel, empty, ...acts }: Props) {
  const ref = useRef<FlatList<Item>>(null);
  const [vise, setVise] = useState<{ id: number } | null>(null);
  const [isLoin, setLoin] = useState(false);
  // Latest message when I left the bottom of the list: what came since is counted on the way back.
  const [repere, setRepere] = useState(0);
  const last = items.reduce((n, x) => Math.max(n, idOf(x)), 0);
  const neufs = isLoin ? items.filter(x => x.type === 'message' && x.m.id > repere && x.m.auteur_id !== meId).length : 0;

  const faite = useRef<{ id: number } | null>(null);
  useEffect(() => {
    if (!cible || faite.current === cible) return;
    const index = items.findIndex(x => idOf(x) === cible.id);
    if (index < 0) return;
    faite.current = cible;
    ref.current?.scrollToIndex({ index, viewPosition: 0.5, animated: true });
    setVise(cible);
  }, [cible, items]);

  // On its own: messages coming in meanwhile must not leave it lit.
  useEffect(() => {
    if (!vise) return;
    const t = setTimeout(() => setVise(null), VISE);
    return () => clearTimeout(t);
  }, [vise]);

  const onScroll = (e: NativeSyntheticEvent<NativeScrollEvent>) => {
    const next = e.nativeEvent.contentOffset.y > LOIN;
    if (next === isLoin) return;
    if (next) setRepere(last);
    setLoin(next);
  };

  // Not drawn yet, so of unknown height: close first, then exactly.
  const onFail = ({ index, averageItemLength }: { index: number; averageItemLength: number }) => {
    ref.current?.scrollToOffset({ offset: averageItemLength * index, animated: false });
    setTimeout(() => ref.current?.scrollToIndex({ index, viewPosition: 0.5, animated: true }), 120);
  };

  const line = (x: Item) => {
    if (x.type === 'jour') return <Text style={[txt.caption, s.jour]}>{x.label}</Text>;
    if (x.type === 'annonce') return <Text style={[txt.sub, s.annonce]}>{typo(x.m.contenu)}</Text>;
    if (x.type === 'neufs') {
      return (
        <View style={[gs.row, s.neufs]} accessible accessibilityLabel="Nouveaux messages">
          <View style={s.trait} />
          <Text style={[txt.caption, s.neufsTxt]}>Nouveaux messages</Text>
          <View style={s.trait} />
        </View>
      );
    }
    if (x.type === 'envoi') {
      return <BulleEnvoi e={x.e} isFirst={x.isFirst} meId={meId} tags={tagsOf(x.e.mentions)} onRetry={onRetry} onCancel={onCancel} />;
    }
    return (
      <Bulle
        m={x.m}
        meId={meId}
        isFirst={x.isFirst}
        isLast={x.isLast}
        isDuo={isDuo}
        isDernier={x.m.id === dernierId}
        isVise={x.m.id === vise?.id}
        tags={tagsOf(x.m.mentions)}
        meTag={meTag}
        {...acts}
      />
    );
  };

  return (
    <GestureHandlerRootView style={gs.fill}>
      <FlatList
        ref={ref}
        inverted={items.length > 0}
        data={items}
        extraData={[vise, dernierId]}
        keyExtractor={x => x.key}
        renderItem={({ item }) => line(item)}
        contentContainerStyle={[s.list, !items.length && s.grow]}
        ListEmptyComponent={empty}
        ListFooterComponent={hasMore ? <Btn label="Messages plus anciens" variant="ghost" size="sm" isLoad={isOld} onPress={onOlder} /> : null}
        onEndReached={hasMore ? onOlder : undefined}
        onEndReachedThreshold={0.4}
        onScroll={onScroll}
        scrollEventThrottle={64}
        onScrollToIndexFailed={onFail}
        initialNumToRender={24}
        windowSize={15}
        removeClippedSubviews={false}
        maintainVisibleContentPosition={{ minIndexForVisible: 0, autoscrollToTopThreshold: LOIN / 2 }}
        keyboardShouldPersistTaps="handled"
        keyboardDismissMode="interactive"
        showsVerticalScrollIndicator={false}
      />
      {isLoin && (
        <View style={s.bas}>
          {neufs > 0 && <Badge label={neufs} tone="live" style={s.compte} />}
          <IconBtn
            icon="chevron-down"
            size={42}
            bg={C.bgElevated}
            border={C.border}
            label={neufs ? `Revenir en bas, ${neufs} nouveaux messages` : 'Revenir en bas'}
            onPress={() => ref.current?.scrollToOffset({ offset: 0, animated: true })}
          />
        </View>
      )}
    </GestureHandlerRootView>
  );
});

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingVertical: sp.md },
  grow: { flexGrow: 1, justifyContent: 'center' },
  jour: {
    alignSelf: 'center',
    marginTop: sp.lg,
    marginBottom: sp.xs,
    paddingHorizontal: sp.md,
    paddingVertical: 3,
    borderRadius: rad.full,
    backgroundColor: C.bgCard,
    overflow: 'hidden',
  },
  annonce: { textAlign: 'center', marginTop: sp.md, marginHorizontal: sp.xl },
  neufs: { gap: sp.sm, marginTop: sp.lg },
  neufsTxt: { color: C.live },
  trait: { flex: 1, height: 1, backgroundColor: C.liveMuted },
  bas: { position: 'absolute', right: sp.lg, bottom: sp.md, alignItems: 'center', gap: sp.xs },
  compte: { alignSelf: 'center' },
});
