import { useRouter } from 'expo-router';
import { useMemo, useState } from 'react';
import { ScrollView, StyleSheet, View } from 'react-native';
import { CanalRow } from '@/components/club/CanalRow';
import { ContactSheet } from '@/components/club/ContactSheet';
import { Resultats } from '@/components/discussion/Resultats';
import { NewSalonSheet } from '@/components/discussion/SalonSheets';
import { Btn } from '@/components/ui/Btn';
import { Chip, ChipBar } from '@/components/ui/Chip';
import { Empty } from '@/components/ui/Empty';
import { Fab } from '@/components/ui/Fab';
import { Group, List, Row } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { SearchInput } from '@/components/ui/SearchInput';
import { Sheet } from '@/components/ui/Sheet';
import { sp } from '@/constants/theme';
import { useConversations, type Conv } from '@/hooks/useConversations';
import { openPrive } from '@/hooks/usePrives';
import { useSession } from '@/hooks/useSession';
import { useRefresh } from '@/hooks/useStats';
import type { ContactPrive } from '@/types';
import { search } from '@/utils/fmt';

type Filtre = 'toutes' | 'neuves' | 'club' | 'salon' | 'prive';

const GARDE: Record<Filtre, (c: Conv) => boolean> = {
  toutes: () => true,
  neuves: c => c.non_lus > 0,
  club: c => c.type !== 'prive' && c.type !== 'salon',
  salon: c => c.type === 'salon',
  prive: c => c.type === 'prive',
};

const VIDE: Record<Filtre, { title: string; sub: string }> = {
  toutes: { title: 'Aucune conversation', sub: 'Celles de tes équipes et du club s’affichent ici.' },
  neuves: { title: 'Tout est lu', sub: 'Aucun nouveau message.' },
  club: { title: 'Aucun canal', sub: 'Les canaux du club s’affichent ici.' },
  salon: { title: 'Aucun groupe', sub: 'Crée un groupe avec les personnes de ton choix : un repas, un covoiturage, un tournoi.' },
  prive: { title: 'Aucun message privé', sub: 'Écris à un adulte du club : vous seuls lirez la conversation.' },
};

export default function DiscussionScreen() {
  const router = useRouter();
  const { moi } = useSession();
  const { list, prives, isReady, err, reload } = useConversations();
  const { isRefresh, refresh } = useRefresh(reload);
  const [q, setQ] = useState('');
  const [filtre, setFiltre] = useState<Filtre>('toutes');
  const [sheet, setSheet] = useState<'choix' | 'membre' | 'groupe' | null>(null);
  const name = moi ? `${moi.prenom} ${moi.nom}` : '';
  const canWrite = prives.disponible && prives.actif;
  const neuves = list.filter(GARDE.neuves).length;

  const isSearch = q.trim().length > 1;
  // On the first view, the matches near today have a place of their own: found at once, even before anyone writes.
  const isAccueil = filtre === 'toutes' && !isSearch;
  const matchs = isAccueil ? list.filter(c => c.match).sort((a, b) => (a.match?.date ?? '').localeCompare(b.match?.date ?? '')) : [];
  const rows = useMemo(
    () => (isSearch ? search(list, q, c => c.nom) : list.filter(c => GARDE[filtre](c) && !(filtre === 'toutes' && c.match))),
    [isSearch, list, q, filtre],
  );

  const open = (id: number) => {
    setSheet(null);
    router.push({ pathname: '/canal/[id]', params: { id: String(id) } });
  };

  const onPick = async (c: ContactPrive) => {
    const id = await openPrive(c.id);
    if (id) open(id);
  };

  const row = (c: Conv) => <CanalRow key={c.id} c={c} moi={name} onPress={() => open(c.id)} />;

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Discussion" />
      <ScrollView
        contentContainerStyle={s.body}
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
        refreshControl={pull(isRefresh, refresh)}
      >
        <View style={s.tete}>
          <SearchInput placeholder="Rechercher une conversation, un message" value={q} onChangeText={setQ} />
          {!isSearch && (
            <ChipBar>
              <Chip label="Toutes" isDot={false} isOn={filtre === 'toutes'} onPress={() => setFiltre('toutes')} />
              <Chip label={neuves ? `Non lues (${neuves})` : 'Non lues'} isDot={false} isOn={filtre === 'neuves'} onPress={() => setFiltre('neuves')} />
              <Chip label="Club" isDot={false} isOn={filtre === 'club'} onPress={() => setFiltre('club')} />
              {prives.disponible && (
                <>
                  <Chip label="Groupes" isDot={false} isOn={filtre === 'salon'} onPress={() => setFiltre('salon')} />
                  <Chip label="Privés" isDot={false} isOn={filtre === 'prive'} onPress={() => setFiltre('prive')} />
                </>
              )}
            </ChipBar>
          )}
        </View>

        {matchs.length > 0 && (
          <Group title="Les matchs" sub="Une discussion par rencontre, et une pour toute la journée">
            {matchs.map(row)}
          </Group>
        )}
        {rows.length > 0 ? (
          matchs.length || isSearch ? (
            <Group title="Conversations">{rows.map(row)}</Group>
          ) : (
            <List>{rows.map(row)}</List>
          )
        ) : (
          !isSearch &&
          !matchs.length && (
            <LoadState
              isReady={isReady}
              err={err}
              onRetry={reload}
              empty={
                <Empty
                  icon="chatbubbles-outline"
                  {...VIDE[filtre]}
                  action={
                    canWrite && (filtre === 'salon' || filtre === 'prive') ? (
                      <Btn
                        label={filtre === 'salon' ? 'Créer un groupe' : 'Écrire à un membre'}
                        variant="secondary"
                        onPress={() => setSheet(filtre === 'salon' ? 'groupe' : 'membre')}
                      />
                    ) : undefined
                  }
                />
              }
            />
          )
        )}
        {isSearch && <Resultats q={q} />}

        {prives.disponible && !prives.actif && !isSearch && (
          <List>
            <Row
              icon="lock-closed-outline"
              label="Tu as coupé les messages privés"
              sub="Tu peux les rouvrir dans les réglages"
              onPress={() => router.push('/reglages')}
            />
          </List>
        )}
      </ScrollView>
      {canWrite && !isSearch && <Fab icon="create-outline" label="Écrire" onPress={() => setSheet('choix')} />}

      <Sheet visible={sheet === 'choix'} onClose={() => setSheet(null)} title="Écrire">
        <List>
          <Row icon="person-outline" label="À un membre" sub="Un message privé, lu par vous deux seulement" onPress={() => setSheet('membre')} />
          <Row icon="people-outline" label="Créer un groupe" sub="Avec les adultes du club de ton choix" onPress={() => setSheet('groupe')} />
        </List>
      </Sheet>
      <ContactSheet visible={sheet === 'membre'} onClose={() => setSheet(null)} onPick={onPick} />
      <NewSalonSheet visible={sheet === 'groupe'} onClose={() => setSheet(null)} onDone={open} />
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl * 3, gap: sp.xl },
  tete: { gap: sp.md },
});
