import { Ionicons } from '@expo/vector-icons';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Avatar } from '@/components/ui/Avatar';
import { Badge } from '@/components/ui/Badge';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import { CANAL, matchQuand } from '@/hooks/useCanaux';
import type { Canal } from '@/types';
import { nomEquipe, quandCourt } from '@/utils/fmt';

const SIZE = 44;

type Props = { c: Canal; moi?: string; onPress: () => void };

// « Loïc : On part à quelle heure ? »; alone when it is the other one of a private conversation, or the news of a group.
const apercu = (d: NonNullable<Canal['dernier']>, moi: string | undefined, isDuo: boolean) => {
  const qui = d.auteur === moi ? 'Toi' : isDuo ? '' : d.auteur.split(' ')[0];
  return `${qui ? `${qui} : ` : ''}${d.contenu.replace(/\s+/g, ' ')}`;
};

// moi: « Prénom Nom » of this account, so that my own last message reads « Toi : … ».
export function CanalRow({ c, moi, onPress }: Props) {
  const d = c.dernier;
  const isNew = c.non_lus > 0;
  return (
    <Pressable onPress={onPress} accessibilityRole="button" style={({ pressed }) => [gs.row, s.row, pressed && s.pressed]}>
      {c.type === 'prive' ? (
        <Avatar name={c.nom} size={SIZE} />
      ) : (
        <View style={[gs.center, s.tile]}>
          <Ionicons name={CANAL[c.type].icon} size={21} color={C.primary} />
        </View>
      )}
      <View style={gs.fill}>
        <View style={[gs.row, s.top, s.title]}>
          <Text style={[txt.body, gs.fill, isNew && txt.strong]} numberOfLines={c.match ? 2 : 1}>
            {nomEquipe(c.nom)}
          </Text>
          {!c.suivi && <Ionicons name="notifications-off-outline" size={14} color={C.textMuted} accessibilityLabel="Sans notification" />}
          {!!d && <Text style={[txt.sub, txt.num]}>{quandCourt(d.date)}</Text>}
        </View>
        <View style={[gs.row, s.top]}>
          <Text style={[txt.sub, gs.fill, isNew && s.unread]} numberOfLines={1}>
            {d ? apercu(d, moi, c.type === 'prive') : c.match ? matchQuand(c.match) : CANAL[c.type].sub}
          </Text>
          {isNew && <Badge label={c.non_lus > 99 ? '99+' : c.non_lus} tone="live" />}
        </View>
      </View>
    </Pressable>
  );
}

const s = StyleSheet.create({
  row: { gap: sp.md, minHeight: 68, paddingHorizontal: sp.lg, paddingVertical: sp.md },
  pressed: { backgroundColor: C.bgElevated },
  tile: { width: SIZE, height: SIZE, borderRadius: rad.md, backgroundColor: C.bgElevated },
  top: { gap: sp.sm },
  title: { alignItems: 'flex-start' },
  unread: { color: C.textMain },
});
