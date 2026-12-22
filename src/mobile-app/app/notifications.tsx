import { useRouter } from 'expo-router';
import { ScrollView, StyleSheet, Text } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Group, Row } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Notice } from '@/components/ui/Notice';
import { Screen } from '@/components/ui/Screen';
import { Toggle } from '@/components/ui/Toggle';
import { sp, txt } from '@/constants/theme';
import { PERM_LABEL, useNotifs } from '@/hooks/useNotifs';
import type { IconName } from '@/types';
import { isWeb } from '@/utils/web';

const ICON: Record<string, IconName> = {
  annonces: 'megaphone-outline',
  entrainements: 'fitness-outline',
  championnat: 'people-circle-outline',
  tournois: 'trophy-outline',
  agenda: 'hand-right-outline',
  sondages: 'checkbox-outline',
  evenements: 'calendar-outline',
  mentions: 'at-outline',
  messages: 'chatbubbles-outline',
  securite: 'shield-outline',
};

export default function NotificationsScreen() {
  const router = useRouter();
  const { prefs, perm, isTest, toggle, essai, enable, openSettings } = useNotifs();

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Notifications" />
      <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false}>
        <Group title={isWeb ? 'Cet appareil' : 'Ce téléphone'}>
          <Row
            icon={perm === 'ok' ? 'notifications' : 'notifications-off-outline'}
            label={PERM_LABEL[perm]}
            right={
              perm === 'ask' ? (
                <Btn label="Activer" size="sm" onPress={enable} />
              ) : perm === 'blocked' ? (
                <Btn label={isWeb ? 'Comment faire' : 'Réglages'} size="sm" variant="secondary" onPress={openSettings} />
              ) : perm === 'home' ? (
                <Btn label="Comment faire" size="sm" variant="secondary" onPress={() => router.push('/installer')} />
              ) : undefined
            }
          />
        </Group>

        <Group title="Me prévenir pour">
          {prefs.data.map(p => (
            <Row
              key={p.categorie}
              icon={ICON[p.categorie] ?? 'notifications-outline'}
              label={p.libelle}
              right={<Toggle value={p.active} label={p.libelle} onChange={v => toggle(p.categorie, v)} />}
            />
          ))}
        </Group>
        {!!prefs.err && <Notice text={prefs.err} />}
        <Text style={[txt.sub, txt.para]}>
          Tes choix suivent ton compte, sur tous tes appareils. Chaque canal se suit ou se coupe avec sa cloche (Général est
          coupé au départ). Le texte des messages n’apparaît jamais dans une notification.
        </Text>

        <Btn label="M’envoyer une notification d’essai" variant="secondary" isLoad={isTest} onPress={essai} />
      </ScrollView>
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl, gap: sp.xl },
});
