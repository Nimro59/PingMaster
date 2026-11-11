import { StyleSheet, Text, View } from 'react-native';
import { Avatar } from '@/components/ui/Avatar';
import { Badge } from '@/components/ui/Badge';
import { IconBtn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { C, gs, sp, txt } from '@/constants/theme';
import type { Post } from '@/types';
import { ago } from '@/utils/fmt';

type Props = { post: Post; isHot?: boolean; onDelete?: () => void };

export function PostCard({ post, isHot, onDelete }: Props) {
  const { auteur, date, titre, contenu, important } = post;
  return (
    <Card style={[s.card, isHot && s.hot]}>
      <View style={[gs.row, s.head]}>
        <Avatar name={auteur} />
        <View style={gs.fill}>
          <Text style={txt.body} numberOfLines={1}>
            {auteur}
          </Text>
          <Text style={txt.sub}>{ago(date)}</Text>
        </View>
        {!!onDelete && <IconBtn icon="trash-outline" size={32} label="Supprimer l’annonce" onPress={onDelete} />}
      </View>
      {!!important && <Badge label="Importante" tone="live" icon="megaphone-outline" />}
      <View style={s.text}>
        <Text style={txt.h2}>{titre}</Text>
        <Text style={s.body}>{contenu}</Text>
      </View>
    </Card>
  );
}

const s = StyleSheet.create({
  card: { gap: sp.md },
  hot: { borderColor: C.primary },
  head: { gap: sp.md },
  text: { gap: sp.xs },
  body: { color: C.textSub, fontSize: 15, lineHeight: 22 },
});
