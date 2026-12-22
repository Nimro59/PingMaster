import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Ball } from '@/components/ui/Badge';
import { DateTile } from '@/components/ui/DateTile';
import { C, gs, sp, txt } from '@/constants/theme';
import { evtOf, rsvpLabel, type Agenda } from '@/hooks/useFeed';

type Props = { evt: Agenda; isHot?: boolean; onPress: () => void };

// One line of the agenda; the ball marks an answer still expected from me.
export function EventRow({ evt, isHot, onPress }: Props) {
  const { titre, date, heure, lieu, at, isPast, statut, motif_annulation } = evt;
  const isOff = statut === 'annule';
  const isTodo = !!evt.reponse && !evt.ma_reponse && !isOff && !isPast;
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="button"
      style={({ pressed }) => [gs.row, s.row, isHot && s.hot, pressed && s.pressed]}
    >
      <DateTile d={at} />
      <View style={[gs.fill, isPast && s.past]}>
        <Text style={[txt.body, isOff && s.off]} numberOfLines={2}>
          {titre}
        </Text>
        <Text style={[txt.sub, txt.num]} numberOfLines={2}>
          {[evtOf(evt.type).label, at ? heure.toLowerCase() : `${date} ${heure}`, lieu].filter(Boolean).join(', ')}
        </Text>
        {isOff ? (
          <Text style={[txt.sub, s.annule]}>Annulé{motif_annulation ? ` : ${motif_annulation}` : ''}</Text>
        ) : (
          !!evt.reponse && <Text style={[txt.sub, txt.num, isTodo && s.todo]}>{rsvpLabel(evt)}</Text>
        )}
      </View>
      {isTodo && <Ball />}
    </Pressable>
  );
}

const s = StyleSheet.create({
  row: { gap: sp.md, paddingLeft: sp.md, paddingRight: sp.lg, paddingVertical: sp.md },
  hot: { backgroundColor: C.primaryMuted },
  pressed: { backgroundColor: C.bgElevated },
  past: { opacity: 0.7 },
  off: { textDecorationLine: 'line-through', color: C.textMuted },
  annule: { color: C.danger },
  todo: { color: C.live },
});
