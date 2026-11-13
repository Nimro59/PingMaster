import { Ionicons } from '@expo/vector-icons';
import { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { C, gs, sp, txt } from '@/constants/theme';
import { useActiver, usePerm } from '@/hooks/useNotifs';
import { isLater, setLater } from '@/utils/later';

const LATER = 'pm_push_plus_tard';

// Never on first launch or on the login screen: shown on the home screen while the device can still ask.
export function NotifCard() {
  const { perm, setPerm } = usePerm();
  const activer = useActiver();
  const [isHidden, setHidden] = useState(true);

  useEffect(() => {
    isLater(LATER).then(setHidden);
  }, []);

  if (perm !== 'ask' || isHidden) return null;

  const later = () => {
    setHidden(true);
    setLater(LATER);
  };

  return (
    <Card elevated style={s.card}>
      <View style={[gs.row, s.head]}>
        <Ionicons name="notifications-outline" size={20} color={C.primary} />
        <Text style={txt.h2}>Reste informé</Text>
      </View>
      <Text style={txt.sub}>
        Les annonces importantes du club, directement sur ton téléphone. Événements, mentions et discussion : à activer
        dans Réglages → Notifications.
      </Text>
      <View style={[gs.row, s.actions]}>
        <Btn label="Plus tard" variant="ghost" size="sm" onPress={later} />
        <Btn label="Activer" size="sm" onPress={async () => setPerm(await activer())} />
      </View>
    </Card>
  );
}

const s = StyleSheet.create({
  card: { gap: sp.sm },
  head: { gap: sp.sm },
  actions: { justifyContent: 'flex-end', gap: sp.sm },
});
