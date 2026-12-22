import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ActivityIndicator, ScrollView, StyleSheet, Text, View } from 'react-native';
import { PersonRow } from '@/components/ui/PersonRow';
import { Btn } from '@/components/ui/Btn';
import { Group, List, Row } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Screen } from '@/components/ui/Screen';
import { Sheet } from '@/components/ui/Sheet';
import { Toggle } from '@/components/ui/Toggle';
import { C, sp, txt } from '@/constants/theme';
import { useSecurite } from '@/hooks/useCompte';
import { MAJ, useMaj, VERSION } from '@/hooks/useMaj';
import { PERM_LABEL, usePerm } from '@/hooks/useNotifs';
import { useReglagesPrives } from '@/hooks/usePrives';
import { useSession } from '@/hooks/useSession';
import { plural } from '@/utils/fmt';
import { vib } from '@/utils/hap';
import { isWeb } from '@/utils/web';

export default function ReglagesScreen() {
  const router = useRouter();
  const { moi, logout } = useSession();
  const { perm } = usePerm();
  const prives = useReglagesPrives();
  const { others } = useSecurite();
  const maj = useMaj();
  const [isVib, setVib] = useState(vib.get);
  const [isList, setList] = useState(false);

  if (!moi) return null;

  const onVib = (v: boolean) => {
    setVib(v);
    vib.set(v);
  };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Réglages" />
      <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false}>
        <Group title="Ce que je reçois">
          <Row
            icon={perm === 'ok' ? 'notifications-outline' : 'notifications-off-outline'}
            label="Notifications"
            sub={PERM_LABEL[perm]}
            onPress={() => router.push('/notifications')}
          />
          {prives.isOpen && (
            <Row
              icon="lock-closed-outline"
              label="Messages privés"
              sub="Entre adultes du club, lus par vous deux seulement"
              right={<Toggle value={prives.isActif} label="Recevoir des messages privés" onChange={prives.setActif} />}
            />
          )}
          {prives.bloques.length > 0 && (
            <Row
              icon="remove-circle-outline"
              label="Personnes bloquées"
              sub={plural(prives.bloques.length, 'personne ne peut plus t’écrire en privé', 'personnes ne peuvent plus t’écrire en privé')}
              onPress={() => setList(true)}
            />
          )}
        </Group>

        <Group title="Compte et sécurité">
          <Row icon="person-circle-outline" label="Mon compte" sub={moi.email} onPress={() => router.push('/compte')} />
          <Row icon="key-outline" label="Changer de mot de passe" sub="Tes autres appareils seront déconnectés" onPress={() => router.push('/mdp')} />
          <Row
            icon="phone-portrait-outline"
            label="Déconnecter mes autres appareils"
            sub="Téléphone perdu, ordinateur partagé"
            onPress={others}
          />
          <Row
            icon="shield-checkmark-outline"
            label="Confidentialité"
            sub="Tes données, qui les voit, tes droits"
            onPress={() => router.push('/confidentialite')}
          />
        </Group>

        <Group title={isWeb ? 'Cet appareil' : 'Ce téléphone'}>
          {vib.has && (
            <Row
              icon="pulse-outline"
              label="Vibrations"
              sub="Au toucher, et quand une action réussit"
              right={<Toggle value={isVib} label="Vibrations" onChange={onVib} />}
            />
          )}
          <Row
            icon="refresh-outline"
            label={isWeb ? 'Recharger l’application' : 'Chercher une mise à jour'}
            sub={isWeb ? 'Pour obtenir la dernière version' : `Installée : ${MAJ}`}
            right={maj.isLoad ? <ActivityIndicator color={C.primary} /> : undefined}
            onPress={maj.check}
          />
        </Group>

        <Btn label="Se déconnecter" variant="secondary" onPress={logout} />

        <View>
          <Text style={[txt.sub, txt.num, s.foot]}>PingMaster {VERSION}</Text>
          {isWeb && <Text style={[txt.sub, txt.num, s.foot]}>{MAJ}</Text>}
        </View>
      </ScrollView>

      <Sheet visible={isList} onClose={() => setList(false)} title="Personnes bloquées" sub="Vous ne pouvez plus vous écrire en privé.">
        <List isFull>
          {prives.bloques.map(m => (
            <PersonRow
              key={m.id}
              name={`${m.prenom} ${m.nom}`}
              right={<Btn label="Débloquer" size="sm" variant="secondary" onPress={() => prives.unblock(m)} />}
            />
          ))}
        </List>
      </Sheet>
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl, gap: sp.xl },
  foot: { color: C.textMuted, textAlign: 'center' },
});
