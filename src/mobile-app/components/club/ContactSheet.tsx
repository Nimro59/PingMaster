import { useMemo, useState } from 'react';
import { FlatList, StyleSheet, Text } from 'react-native';
import { Empty } from '@/components/ui/Empty';
import { LoadState } from '@/components/ui/LoadState';
import { PersonRow } from '@/components/ui/PersonRow';
import { SearchInput } from '@/components/ui/SearchInput';
import { Sheet } from '@/components/ui/Sheet';
import { gs, sp, txt } from '@/constants/theme';
import { useContacts } from '@/hooks/usePrives';
import type { ContactPrive } from '@/types';
import { search } from '@/utils/fmt';
import { roleLabel } from '@/utils/roles';

type Props = { visible: boolean; onClose: () => void; onPick: (c: ContactPrive) => void };

export function ContactSheet({ visible, onClose, onPick }: Props) {
  const { data, isReady, err, isLoad, run } = useContacts(visible);
  const [q, setQ] = useState('');
  const rows = useMemo(() => search(data, q, c => `${c.prenom} ${c.nom}`), [data, q]);

  return (
    <Sheet visible={visible} onClose={onClose} title="Écrire à" sub="Un message privé n’est lu que par vous deux." full>
      {data.length > 6 && <SearchInput placeholder="Rechercher un membre" value={q} onChangeText={setQ} />}
      <FlatList
        data={rows}
        keyExtractor={c => String(c.id)}
        keyboardShouldPersistTaps="handled"
        style={[gs.fill, s.list]}
        renderItem={({ item: c }) => (
          <PersonRow name={`${c.prenom} ${c.nom}`} sub={c.role === 'membre' ? null : roleLabel[c.role]} onPress={() => onPick(c)} />
        )}
        ListEmptyComponent={
          data.length ? (
            <Text style={[txt.sub, s.none]}>Aucun membre trouvé.</Text>
          ) : (
            <LoadState
              isReady={isReady}
              err={err}
              isLoad={isLoad}
              onRetry={() => run()}
              empty={
                <Empty
                  icon="people-outline"
                  title="Personne pour l’instant"
                  sub="Seuls les adultes du club qui ont un compte peuvent recevoir un message privé."
                />
              }
            />
          )
        }
      />
    </Sheet>
  );
}

const s = StyleSheet.create({
  list: { marginTop: sp.sm, marginHorizontal: -sp.lg },
  none: { textAlign: 'center', paddingVertical: sp.xl },
});
