import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { C, gs, sp, txt } from '@/constants/theme';
import { isLater, setLater } from '@/utils/later';
import { isAndroidWeb, isIos, isStandalone } from '@/utils/web';

const LATER = 'pm_installer_plus_tard';

// Web version opened in a phone's browser tab. On the iPhone, the home screen app keeps its own storage:
// installing before logging in avoids a second login.
export function InstallCard({ canHide = true }: { canHide?: boolean }) {
  const router = useRouter();
  const [isHidden, setHidden] = useState(canHide);
  const isShown = !isStandalone && (isIos || isAndroidWeb);

  useEffect(() => {
    if (isShown && canHide) isLater(LATER).then(setHidden);
  }, [isShown, canHide]);

  if (!isShown || isHidden) return null;

  const later = () => {
    setHidden(true);
    setLater(LATER);
  };

  return (
    <Card elevated style={s.card}>
      <View style={[gs.row, s.head]}>
        <Ionicons name={isIos ? 'phone-portrait-outline' : 'logo-android'} size={20} color={C.primary} />
        <Text style={txt.h2}>{isIos ? 'Ajoute PingMaster à ton iPhone' : 'Installe l’application Android'}</Text>
      </View>
      <Text style={[txt.sub, txt.para]}>
        {isIos
          ? 'Dans Safari : bouton Partager, puis « Sur l’écran d’accueil ». L’app s’ouvre alors en plein écran, avec les notifications.'
          : 'Plus rapide qu’un onglet du navigateur, avec les notifications du club.'}
      </Text>
      <View style={[gs.row, s.actions]}>
        {canHide && <Btn label="Plus tard" variant="ghost" size="sm" onPress={later} />}
        <Btn label="Comment faire" size="sm" onPress={() => router.push('/installer')} />
      </View>
    </Card>
  );
}

const s = StyleSheet.create({
  card: { gap: sp.sm },
  head: { gap: sp.sm },
  actions: { justifyContent: 'flex-end', gap: sp.sm },
});
