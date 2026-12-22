import { useEffect, useMemo, useState } from 'react';
import { FlatList, StyleSheet, Text } from 'react-native';
import { PersonRow } from '@/components/ui/PersonRow';
import { SearchInput } from '@/components/ui/SearchInput';
import { Sheet } from '@/components/ui/Sheet';
import { gs, sp, txt } from '@/constants/theme';
import type { JoueurFFTT } from '@/types';
import { ptsLabel, search } from '@/utils/fmt';

type Props = { visible: boolean; title: string; joueurs: JoueurFFTT[]; onPick: (j: JoueurFFTT) => void; onClose: () => void };

// One player of the club, from the public FFTT list.
export function ChoixJoueur({ visible, title, joueurs, onPick, onClose }: Props) {
  const [q, setQ] = useState('');
  const list = useMemo(() => search(joueurs, q, j => `${j.nom} ${j.prenom}`), [joueurs, q]);

  useEffect(() => {
    if (visible) setQ('');
  }, [visible]);

  return (
    <Sheet visible={visible} onClose={onClose} title={title} full>
      <SearchInput placeholder="Rechercher un joueur" value={q} onChangeText={setQ} />
      <FlatList
        data={list}
        keyExtractor={j => j.id}
        keyboardShouldPersistTaps="handled"
        style={[gs.fill, s.list]}
        ListEmptyComponent={<Text style={[txt.sub, s.none]}>Aucun joueur trouvé.</Text>}
        renderItem={({ item: j }) => (
          <PersonRow
            name={`${j.prenom} ${j.nom}`}
            onPress={() => {
              onPick(j);
              onClose();
            }}
            right={<Text style={[txt.body, txt.num]}>{ptsLabel(j.points, true)}</Text>}
          />
        )}
      />
    </Sheet>
  );
}

const s = StyleSheet.create({
  list: { marginTop: sp.sm, marginHorizontal: -sp.lg },
  none: { textAlign: 'center', paddingVertical: sp.xl },
});
