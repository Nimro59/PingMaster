import { useRouter } from 'expo-router';
import { ScrollView, StyleSheet, Text } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Group, Row } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Notice } from '@/components/ui/Notice';
import { Screen } from '@/components/ui/Screen';
import { Toggle } from '@/components/ui/Toggle';
import { C, sp, type Tone } from '@/constants/theme';
import { PERM_LABEL, useNotifs } from '@/hooks/useNotifs';
import type { IconName } from '@/types';
import { isWeb } from '@/utils/web';

const ICON: Record<string, [IconName, Tone]> = {
  annonces: ['megaphone-outline', 'live'],
  entrainements: ['fitness-outline', 'success'],
  championnat: ['people-circle-outline', 'primary'],
  tournois: ['trophy-outline', 'accent'],
  agenda: ['hand-right-outline', 'success'],
  sondages: ['stats-chart-outline', 'primary'],
  evenements: ['calendar-outline', 'primary'],
  mentions: ['at-outline', 'accent'],
  messages: ['chatbubbles-outline', 'muted'],
  securite: ['shield-outline', 'danger'],
};

export default function NotificationsScreen() {
  const router = useRouter();
  const { prefs, perm, isTest, toggle, essai, enable, openSettings } = useNotifs();

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back caption="Réglages" title="Notifications" />
      <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false}>
        <Group title={isWeb ? 'Cet appareil' : 'Ce téléphone'}>
          <Row
            icon={perm === 'ok' ? 'notifications' : 'notifications-off-outline'}
            t={perm === 'ok' ? 'success' : 'muted'}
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
          {prefs.data.map(p => {
            const [icon, t] = ICON[p.categorie] ?? ['notifications-outline', 'muted'];
            return (
              <Row
                key={p.categorie}
                icon={icon}
                t={t}
                label={p.libelle}
                right={<Toggle value={p.active} label={p.libelle} onChange={v => toggle(p.categorie, v)} />}
              />
            );
          })}
        </Group>
        {!!prefs.err && <Notice text={prefs.err} />}
        <Text style={s.hint}>
          Tes choix suivent ton compte, sur tous tes appareils. Chaque canal de la discussion se suit ou se coupe avec sa
          cloche (Général est coupé au départ). Le texte des messages n’apparaît jamais dans une notification.
        </Text>

        <Btn
          label="M’envoyer une notification d’essai"
          icon="paper-plane-outline"
          variant="secondary"
          isLoad={isTest}
          onPress={essai}
        />
      </ScrollView>
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl, gap: sp.xl },
  hint: { color: C.textMuted, fontSize: 13, lineHeight: 19 },
});
