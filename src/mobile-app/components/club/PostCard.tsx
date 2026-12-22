import { StyleSheet, Text, View } from 'react-native';
import { PhotoGrid } from '@/components/club/PhotoGrid';
import { Badge, Ball } from '@/components/ui/Badge';
import { IconBtn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { C, gs, sp, txt } from '@/constants/theme';
import { postCat, postTypeOf } from '@/hooks/useFeed';
import type { Post } from '@/types';
import { ago } from '@/utils/fmt';

type Props = { post: Post; isHot?: boolean; onMenu?: () => void; onChanged?: () => void };

export function PostCard({ post, isHot, onMenu, onChanged }: Props) {
  const { auteur, date, titre, contenu, important, epingle, nouveau } = post;
  const cat = postTypeOf(post.type);
  const isTagged = !!epingle || !!important || postCat(post.type) !== 'info';
  return (
    <Card style={[s.card, isHot && s.hot]}>
      <View style={[gs.row, s.head]}>
        <View style={gs.fill}>
          <Text style={txt.h2}>{titre}</Text>
          <View style={[gs.row, s.when]}>
            {!!nouveau && <Ball size={8} />}
            <Text style={[txt.sub, txt.num]}>
              {auteur}, {ago(date).toLowerCase()}
            </Text>
          </View>
        </View>
        {!!onMenu && (
          <IconBtn icon="ellipsis-horizontal" size={36} bg="transparent" label="Actions sur l’annonce" onPress={onMenu} />
        )}
      </View>
      {isTagged && (
        <View style={[gs.row, s.tags]}>
          {!!epingle && <Badge label="Épinglée" tone="live" icon="pin" />}
          {!!important && <Badge label="Importante" tone="live" icon="megaphone-outline" />}
          {postCat(post.type) !== 'info' && <Badge label={cat.label} tone="muted" />}
        </View>
      )}
      <Text style={s.body}>{contenu}</Text>
      {!!post.photos?.length && <PhotoGrid photos={post.photos} onRemoved={onChanged} />}
    </Card>
  );
}

const s = StyleSheet.create({
  card: { gap: sp.md },
  hot: { borderColor: C.primary },
  head: { gap: sp.md, alignItems: 'flex-start' },
  when: { gap: 6 },
  tags: { gap: sp.xs, flexWrap: 'wrap' },
  body: { color: C.textMain, fontSize: 15, lineHeight: 23 },
});
