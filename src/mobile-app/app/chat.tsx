import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet } from 'react-native';
import { CanalRow } from '@/components/club/CanalRow';
import { ContactSheet } from '@/components/club/ContactSheet';
import { Empty } from '@/components/ui/Empty';
import { Group, Row } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { sp } from '@/constants/theme';
import { useCanaux } from '@/hooks/useCanaux';
import { openPrive, usePrives } from '@/hooks/usePrives';
import { useSession } from '@/hooks/useSession';
import { useRefresh } from '@/hooks/useStats';
import type { ContactPrive } from '@/types';

export default function CanauxScreen() {
  const router = useRouter();
  const { moi } = useSession();
  const { canaux, isReady, err, reload } = useCanaux();
  const { prives, reload: reloadPrives } = usePrives();
  const { isRefresh, refresh } = useRefresh(() => Promise.all([reload(true), reloadPrives(true)]));
  const [isNew, setNew] = useState(false);
  const name = moi ? `${moi.prenom} ${moi.nom}` : '';
  const matchs = canaux.filter(c => c.match);
  const autres = canaux.filter(c => !c.match);
  const canWrite = prives.disponible && prives.actif;

  const open = (id: number) => router.push({ pathname: '/canal/[id]', params: { id: String(id) } });

  const onPick = async (c: ContactPrive) => {
    const id = await openPrive(c.id);
    if (!id) return;
    setNew(false);
    open(id);
  };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Discussion" />
      <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false} refreshControl={pull(isRefresh, refresh)}>
        {canaux.length > 0 && (
          <Group title="Les matchs" sub="Une discussion par rencontre, et une pour toute la journée">
            {matchs.map(c => (
              <CanalRow key={c.id} c={c} moi={name} onPress={() => open(c.id)} />
            ))}
            {!matchs.length && (
              <Row
                icon="chatbubbles-outline"
                label="Aucun match pour toi en ce moment"
                sub="Dès que le calendrier est connu, la discussion de ton prochain match s’ouvre ici."
              />
            )}
          </Group>
        )}
        {autres.length ? (
          <Group title="Canaux du club" sub="Chaque équipe et chaque rôle a le sien">
            {autres.map(c => (
              <CanalRow key={c.id} c={c} moi={name} onPress={() => open(c.id)} />
            ))}
          </Group>
        ) : (
          <LoadState isReady={isReady} err={err} onRetry={() => reload()} empty={<Empty icon="chatbubbles-outline" title="Aucun canal" />} />
        )}

        {prives.disponible && (
          <Group
            title="Messages privés"
            sub="Entre adultes du club, lus par vous deux seulement"
            more={canWrite && prives.conversations.length ? { label: 'Écrire', onPress: () => setNew(true) } : undefined}
          >
            {prives.conversations.map(c => (
              <CanalRow key={c.id} c={c} moi={name} onPress={() => open(c.id)} />
            ))}
            {canWrite && !prives.conversations.length && (
              <Row icon="create-outline" label="Écrire à un membre" onPress={() => setNew(true)} />
            )}
            {!canWrite && (
              <Row
                icon="lock-closed-outline"
                label="Tu as coupé les messages privés"
                sub="Tu peux les rouvrir dans les réglages"
                onPress={() => router.push('/reglages')}
              />
            )}
          </Group>
        )}
      </ScrollView>
      <ContactSheet visible={isNew} onClose={() => setNew(false)} onPick={onPick} />
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl, gap: sp.xl },
});
