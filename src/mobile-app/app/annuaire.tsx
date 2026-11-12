import { useRouter } from 'expo-router';
import { useMemo, useState } from 'react';
import { FlatList, Linking, StyleSheet, Text, View } from 'react-native';
import { Avatar } from '@/components/ui/Avatar';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Empty, Loader } from '@/components/ui/Empty';
import { Header } from '@/components/ui/Header';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { SearchInput } from '@/components/ui/SearchInput';
import { C, gs, sp, txt } from '@/constants/theme';
import { useAnnuaire } from '@/hooks/useDocs';
import { useSession } from '@/hooks/useSession';
import { useRefresh } from '@/hooks/useStats';
import type { Contact } from '@/types';
import { search } from '@/utils/fmt';

const Gap = () => <View style={s.gap} />;
const digits = (t: string) => t.replace(/[^\d+]/g, '');

export default function AnnuaireScreen() {
  const router = useRouter();
  const { club, moi } = useSession();
  const { contacts, isReady, err, reload } = useAnnuaire();
  const { isRefresh, refresh } = useRefresh(() => reload(true));
  const [q, setQ] = useState('');
  const rows = useMemo(() => search(contacts, q, c => `${c.prenom} ${c.nom} ${c.equipes.join(' ')}`), [contacts, q]);

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back caption={club?.nom ?? 'Club'} title="Annuaire">
        {contacts.length > 6 && <SearchInput value={q} onChangeText={setQ} placeholder="Nom, équipe…" />}
      </Header>
      <FlatList
        data={rows}
        keyExtractor={c => String(c.id)}
        renderItem={({ item }) => <ContactRow c={item} />}
        ItemSeparatorComponent={Gap}
        contentContainerStyle={s.list}
        refreshControl={pull(isRefresh, refresh)}
        ListHeaderComponent={
          <Text style={[txt.sub, txt.para, s.intro]}>
            Les membres qui ont choisi d’y figurer, depuis Mon compte. Pour le covoiturage, l’organisation d’une rencontre…
            jamais pour de la publicité.
          </Text>
        }
        ListEmptyComponent={
          !isReady ? (
            <Loader />
          ) : (
            <Empty
              icon={err ? 'cloud-offline-outline' : 'call-outline'}
              title={err ? 'Chargement impossible' : 'Personne dans l’annuaire pour l’instant.'}
              sub={err ?? (moi?.annuaire ? undefined : 'Ajoute ton numéro dans Mon compte pour y figurer.')}
              action={
                !err && !moi?.annuaire ? (
                  <Btn label="Mon compte" icon="person-circle-outline" variant="secondary" onPress={() => router.push('/compte')} />
                ) : undefined
              }
            />
          )
        }
      />
    </Screen>
  );
}

function ContactRow({ c }: { c: Contact }) {
  const name = `${c.prenom} ${c.nom}`;
  return (
    <Card style={[gs.row, s.row]}>
      <Avatar name={name} />
      <View style={gs.fill}>
        <Text style={txt.body} numberOfLines={1}>
          {name}
        </Text>
        <Text style={[txt.sub, txt.num]} numberOfLines={1}>
          {c.telephone}
          {c.equipes.length ? ` · ${c.equipes.join(', ')}` : ''}
        </Text>
      </View>
      <IconBtn icon="chatbubble-outline" label={`SMS à ${name}`} onPress={() => Linking.openURL(`sms:${digits(c.telephone)}`)} />
      <IconBtn
        icon="call"
        label={`Appeler ${name}`}
        color={C.white}
        bg={C.success}
        border={C.success}
        onPress={() => Linking.openURL(`tel:${digits(c.telephone)}`)}
      />
    </Card>
  );
}

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl },
  intro: { marginHorizontal: sp.xs, marginBottom: sp.lg },
  gap: { height: sp.sm },
  row: { gap: sp.md },
});
