import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useMemo, useRef, useState } from 'react';
import { FlatList, StyleSheet, View } from 'react-native';
import { PostCard } from '@/components/club/PostCard';
import { Btn } from '@/components/ui/Btn';
import { Chip, ChipBar } from '@/components/ui/Chip';
import { Empty } from '@/components/ui/Empty';
import { Fab } from '@/components/ui/Fab';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { Sheet } from '@/components/ui/Sheet';
import { sp } from '@/constants/theme';
import { POST_TYPES, postCat, usePosts, usePublish } from '@/hooks/useFeed';
import { useSession } from '@/hooks/useSession';
import type { Post } from '@/types';
import { ask, tell } from '@/utils/ask';

type Cat = 'tous' | (typeof POST_TYPES)[number]['key'];

const CATS: { key: Cat; label: string }[] = [{ key: 'tous', label: 'Tout' }, ...POST_TYPES];

const Gap = () => <View style={s.gap} />;

// Every announcement; `post` (tapped notification, line of the home page) is brought into view and lit up.
export default function Actus() {
  const router = useRouter();
  const { post } = useLocalSearchParams<{ post?: string }>();
  const { moi, can } = useSession();
  const { posts, isLoad, isReady, err, reload, markRead } = usePosts();
  const pub = usePublish();
  const [cat, setCat] = useState<Cat>('tous');
  const [menu, setMenu] = useState<Post | null>(null);
  const [hot, setHot] = useState(Number(post) || null);
  const list = useRef<FlatList<Post>>(null);

  const isCoach = can('entraineur');
  const isMine = (p: Post) => can('bureau') || (isCoach && !!p.auteur_id && p.auteur_id === moi?.id);
  const shown = useMemo(() => (cat === 'tous' ? posts : posts.filter(p => postCat(p.type) === cat)), [posts, cat]);

  useEffect(() => markRead(), [markRead]);

  useEffect(() => {
    if (!hot || !isReady) return;
    const i = shown.findIndex(p => p.id === hot);
    if (i < 0) {
      setHot(null);
      if (!err) tell('Introuvable', 'Cette annonce n’existe plus.');
      return;
    }
    if (i) list.current?.scrollToIndex({ index: i, viewPosition: 0.1 });
    const id = setTimeout(() => setHot(null), 4000);
    return () => clearTimeout(id);
  }, [hot, isReady, err, shown]);

  const onDel = async (p: Post) => {
    setMenu(null);
    if (!(await ask('Supprimer l’annonce ?', 'Elle disparaît pour tout le club.', 'Supprimer', true))) return;
    if (await pub.delPost(p.id)) reload(true);
  };

  const onPin = async (p: Post) => {
    setMenu(null);
    if (await pub.pinPost(p.id, !p.epingle)) reload(true);
  };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Annonces">
        {posts.length > 0 && (
          <ChipBar>
            {CATS.map(c => (
              <Chip key={c.key} label={c.label} isOn={cat === c.key} isDot={false} onPress={() => setCat(c.key)} />
            ))}
          </ChipBar>
        )}
      </Header>
      <FlatList
        ref={list}
        data={shown}
        keyExtractor={p => String(p.id)}
        renderItem={({ item }) => (
          <PostCard
            post={item}
            isHot={hot === item.id}
            onMenu={isMine(item) ? () => setMenu(item) : undefined}
            onChanged={() => reload(true)}
          />
        )}
        onScrollToIndexFailed={({ index, averageItemLength }) =>
          list.current?.scrollToOffset({ offset: index * averageItemLength })
        }
        ItemSeparatorComponent={Gap}
        ListEmptyComponent={
          <LoadState
            isReady={isReady}
            err={err}
            isLoad={isLoad}
            onRetry={() => reload()}
            empty={
              posts.length ? (
                <Empty icon="filter-outline" title="Rien dans cette catégorie" />
              ) : (
                <Empty
                  icon="megaphone-outline"
                  title="Aucune annonce"
                  sub={isCoach ? 'Publie la première avec le bouton +.' : 'Les annonces du club apparaîtront ici.'}
                />
              )
            }
          />
        }
        contentContainerStyle={s.list}
        showsVerticalScrollIndicator={false}
        refreshControl={pull(isLoad, () => reload())}
      />
      {isCoach && (
        <Fab icon="add" a11y="Nouvelle annonce" onPress={() => router.push({ pathname: '/modal', params: { kind: 'post' } })} />
      )}
      <Sheet visible={!!menu} onClose={() => setMenu(null)} title="Annonce" sub={menu?.titre}>
        {!!menu && (
          <View style={s.menu}>
            <Btn
              label={menu.epingle ? 'Retirer l’épingle' : 'Épingler en tête des annonces'}
              variant="secondary"
              onPress={() => onPin(menu)}
            />
            <Btn label="Supprimer" variant="danger" onPress={() => onDel(menu)} />
          </View>
        )}
      </Sheet>
    </Screen>
  );
}

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl * 3 },
  gap: { height: sp.md },
  menu: { gap: sp.md },
});
