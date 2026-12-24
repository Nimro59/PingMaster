import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet, Text } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Group, List, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { Notice } from '@/components/ui/Notice';
import { Screen } from '@/components/ui/Screen';
import { Toggle } from '@/components/ui/Toggle';
import { sp, txt } from '@/constants/theme';
import { CANAL } from '@/hooks/useCanaux';
import { PERM_LABEL, useNotifs } from '@/hooks/useNotifs';
import type { IconName, RoleNotif } from '@/types';
import { nomEquipe, typo } from '@/utils/fmt';
import { isWeb } from '@/utils/web';

const ROLE: Record<RoleNotif, IconName> = {
  joueur: 'tennisball-outline',
  membre: 'people-outline',
  capitaine: 'ribbon-outline',
  entraineur: 'fitness-outline',
  bureau: 'briefcase-outline',
  admin: 'shield-outline',
};

const SUJET: Record<string, IconName> = {
  annonces: 'megaphone-outline',
  entrainements: 'fitness-outline',
  championnat: 'people-circle-outline',
  tournois: 'trophy-outline',
  agenda: 'hand-right-outline',
  sondages: 'checkbox-outline',
  evenements: 'calendar-outline',
  mentions: 'at-outline',
  messages: 'chatbubbles-outline',
  prives: 'lock-closed-outline',
  organisation: 'clipboard-outline',
  affiliations: 'card-outline',
  materiel: 'construct-outline',
  securite: 'shield-outline',
};

// First by role, in one gesture (the treasurer keeps « Bureau » alone); then, for who wants it, subject by subject.
export default function NotificationsScreen() {
  const router = useRouter();
  const { reglages, isReady, err, reload, perm, isTest, setRole, setSujet, setCanal, essai, enable, openSettings } = useNotifs();
  const [isDetail, setDetail] = useState(false);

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

        {!reglages.roles.length ? (
          <LoadState isReady={isReady} err={err} onRetry={reload} empty={null} />
        ) : (
          <>
            <Section title="Me prévenir en tant que">
              <List>
                {reglages.roles.map(r => (
                  <Row
                    key={r.code}
                    icon={ROLE[r.code] ?? 'notifications-outline'}
                    label={r.libelle}
                    sub={typo(r.detail)}
                    right={<Toggle value={r.active} label={r.libelle} onChange={v => setRole(r.code, v)} />}
                  />
                ))}
              </List>
              <Text style={[txt.sub, txt.para]}>
                Un rôle coupé ne te prévient plus de rien : pour n’en garder qu’un, coupe les autres. Tes messages privés et tes groupes te
                préviennent toujours ; chaque conversation se coupe avec sa cloche.
              </Text>
            </Section>
            {!!err && <Notice text={err} />}

            {isDetail ? (
              <>
                <Group title="Sujet par sujet" sub="Un choix fait ici passe avant celui du rôle">
                  {reglages.categories.map(p => (
                    <Row
                      key={p.categorie}
                      icon={SUJET[p.categorie] ?? 'notifications-outline'}
                      label={typo(p.libelle)}
                      sub={typo(p.detail)}
                      right={<Toggle value={p.active} label={p.libelle} onChange={v => setSujet(p.categorie, v)} />}
                    />
                  ))}
                </Group>
                <Group title="Canaux du club" sub="Les nouveaux messages de chacun">
                  {reglages.canaux.map(c => (
                    <Row
                      key={c.id}
                      icon={CANAL[c.type].icon}
                      label={nomEquipe(c.nom)}
                      right={<Toggle value={c.suivi} label={c.nom} onChange={v => setCanal(c.id, v)} />}
                    />
                  ))}
                </Group>
              </>
            ) : (
              <Btn label="Choisir sujet par sujet" variant="secondary" onPress={() => setDetail(true)} />
            )}
          </>
        )}
        <Text style={[txt.sub, txt.para]}>
          Tes choix suivent ton compte, sur tous tes appareils. Le texte des messages n’apparaît jamais dans une notification.
        </Text>
        <Btn label="M’envoyer une notification d’essai" variant="ghost" isLoad={isTest} onPress={essai} />
      </ScrollView>
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl, gap: sp.xl },
});
