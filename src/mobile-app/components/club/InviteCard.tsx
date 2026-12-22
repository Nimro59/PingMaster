import { Ionicons } from '@expo/vector-icons';
import { StyleSheet, Text, View } from 'react-native';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { C, gs, sp, txt } from '@/constants/theme';
import type { IconName } from '@/types';

type Props = { icon: IconName; title: string; text: string; action: string; onAction: () => void; onLater?: () => void };

// Home: a one-off suggestion (notifications, installation) that can be put off.
export function InviteCard({ icon, title, text, action, onAction, onLater }: Props) {
  return (
    <Card style={s.card}>
      <View style={[gs.row, s.head]}>
        <Ionicons name={icon} size={22} color={C.primary} />
        <Text style={[txt.h3, gs.fill]}>{title}</Text>
        {!!onLater && <IconBtn icon="close" size={32} bg="transparent" color={C.textSub} label="Plus tard" onPress={onLater} />}
      </View>
      <Text style={[txt.sub, txt.para]}>{text}</Text>
      <Btn label={action} size="sm" variant="secondary" onPress={onAction} />
    </Card>
  );
}

const s = StyleSheet.create({
  card: { gap: sp.sm },
  head: { gap: sp.sm },
});
