import { useRouter } from 'expo-router';
import { useMemo, useState } from 'react';
import { FlatList, Linking, StyleSheet, Text, View } from 'react-native';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Empty, Loader } from '@/components/ui/Empty';
import { edge } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { SearchInput } from '@/components/ui/SearchInput';
import { C, gs, sp, txt } from '@/constants/theme';
import { useAnnuaire } from '@/hooks/useDocs';
import { openPrive, useContacts } from '@/hooks/usePrives';
import { useSession } from '@/hooks/useSession';
import { useRefresh } from '@/hooks/useStats';
import type { Contact } from '@/types';
import { search } from '@/utils/fmt';

const digits = (t: string) => t.replace(/[^\d+]/g, '');

export default function AnnuaireScreen() {
  const router = useRouter();
  const { moi } = useSession();
  const { contacts, isReady, err, reload } = useAnnuaire();
  const { data: prives } = useContacts(true);
  const { isRefresh, refresh } = useRefresh(() => reload(true));
  const [q, setQ] = useState('');
  const joignables = useMemo(() => new Set(prives.map(p => p.id)), [prives]);
  const rows = useMemo(() => search(contacts, q, c => `${c.prenom} ${c.nom} ${c.equipes.join(' ')}`), [contacts, q]);

  const write = async (c: Contact) => {
    const id = await openPrive(c.id);
    if (id) router.push(`/canal/${id}`);
  };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Annuaire">
        {contacts.length > 6 && <SearchInput value={q} onChangeText={setQ} placeholder="Nom, équipe…" />}
      </Header>
      <FlatList
        data={rows}
        keyExtractor={c => String(c.id)}
        removeClippedSubviews={false}
        renderItem={({ item, index }) => (
          <View style={edge(index, rows.length)}>
            <ContactRow c={item} onWrite={joignables.has(item.id) ? () => write(item) : undefined} />
          </View>
        )}
        contentContainerStyle={s.list}
        refreshControl={pull(isRefresh, refresh)}
        ListHeaderComponent={
          <Text style={[txt.sub, txt.para, s.intro]}>
            Les membres qui ont choisi d’y figurer, depuis Mon compte. Pour organiser un covoiturage ou une rencontre, jamais
            pour de la publicité.
          </Text>
        }
        ListEmptyComponent={
          !isReady ? (
            <Loader />
          ) : (
            <Empty
              icon={err ? 'cloud-offline-outline' : 'call-outline'}
              title={err ? 'Chargement impossible' : 'Personne dans l’annuaire'}
              sub={err ?? (moi?.annuaire ? undefined : 'Ajoute ton numéro dans Mon compte pour y figurer.')}
              action={
                !err && !moi?.annuaire ? (
                  <Btn label="Mon compte" variant="secondary" onPress={() => router.push('/compte')} />
                ) : undefined
              }
            />
          )
        }
      />
    </Screen>
  );
}

function ContactRow({ c, onWrite }: { c: Contact; onWrite?: () => void }) {
  const name = `${c.prenom} ${c.nom}`;
  return (
    <View style={[gs.row, s.row]}>
      <View style={gs.fill}>
        <Text style={txt.body}>{name}</Text>
        <Text style={[txt.sub, txt.num]}>{c.telephone}</Text>
        {c.equipes.length > 0 && <Text style={txt.sub}>{c.equipes.join(', ')}</Text>}
      </View>
      {!!onWrite && <IconBtn icon="lock-closed-outline" label={`Message privé à ${name}`} onPress={onWrite} />}
      <IconBtn icon="chatbubble-outline" label={`SMS à ${name}`} onPress={() => Linking.openURL(`sms:${digits(c.telephone)}`)} />
      <IconBtn
        icon="call"
        label={`Appeler ${name}`}
        color={C.white}
        bg={C.action}
        onPress={() => Linking.openURL(`tel:${digits(c.telephone)}`)}
      />
    </View>
  );
}

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl },
  intro: { marginBottom: sp.lg },
  row: { gap: sp.sm, paddingLeft: sp.lg, paddingRight: sp.md, paddingVertical: sp.md },
});
