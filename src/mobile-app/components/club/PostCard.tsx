import { StyleSheet, Text, View } from 'react-native';
import { PhotoGrid } from '@/components/club/PhotoGrid';
import { Avatar } from '@/components/ui/Avatar';
import { Badge, Dot } from '@/components/ui/Badge';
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
    <Card style={[s.card, isHot && s.hot, epingle && s.pinned]}>
      <View style={[gs.row, s.head]}>
        <Avatar name={auteur} />
        <View style={gs.fill}>
          <Text style={txt.body} numberOfLines={1}>
            {auteur}
          </Text>
          <View style={[gs.row, s.when]}>
            {!!nouveau && <Dot color={C.primary} />}
            <Text style={[txt.sub, nouveau && s.new]}>{nouveau ? `Nouveau · ${ago(date)}` : ago(date)}</Text>
          </View>
        </View>
        {!!onMenu && <IconBtn icon="ellipsis-horizontal" size={32} label="Actions sur l’annonce" onPress={onMenu} />}
      </View>
      {isTagged && (
        <View style={[gs.row, s.tags]}>
          {!!epingle && <Badge label="Épinglée" tone="live" icon="pin" />}
          {!!important && <Badge label="Importante" tone="live" icon="megaphone-outline" />}
          {postCat(post.type) !== 'info' && <Badge label={cat.label} tone={cat.tone} />}
        </View>
      )}
      <View style={s.text}>
        <Text style={txt.h2}>{titre}</Text>
        <Text style={s.body}>{contenu}</Text>
      </View>
      {!!post.photos?.length && <PhotoGrid photos={post.photos} onRemoved={onChanged} />}
    </Card>
  );
}

const s = StyleSheet.create({
  card: { gap: sp.md },
  hot: { borderColor: C.primary },
  pinned: { borderColor: C.liveMuted },
  head: { gap: sp.md },
  when: { gap: sp.xs },
  new: { color: C.primary },
  tags: { gap: sp.xs, flexWrap: 'wrap' },
  text: { gap: sp.xs },
  body: { color: C.textSub, fontSize: 15, lineHeight: 22 },
});
