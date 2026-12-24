import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { FlatList, StyleSheet, Text } from 'react-native';
import { PersonRow } from '@/components/ui/PersonRow';
import { SearchInput } from '@/components/ui/SearchInput';
import { Sheet } from '@/components/ui/Sheet';
import { gs, sp, txt } from '@/constants/theme';
import { ptsLabel, search } from '@/utils/fmt';

type Fiche = { prenom: string; nom: string; points: number | null };

type Props<T extends Fiche> = {
  visible: boolean;
  title: string;
  joueurs: T[];
  idOf: (j: T) => string | number;
  subOf?: (j: T) => string | null;
  onPick: (j: T) => void;
  onClose: () => void;
  children?: ReactNode;
};

// One player of the club out of a list, with the FFTT points. children: another way out, above the list.
export function ChoixJoueur<T extends Fiche>({ visible, title, joueurs, idOf, subOf, onPick, onClose, children }: Props<T>) {
  const [q, setQ] = useState('');
  const list = useMemo(() => search(joueurs, q, j => `${j.nom} ${j.prenom}`), [joueurs, q]);

  useEffect(() => {
    if (visible) setQ('');
  }, [visible]);

  return (
    <Sheet visible={visible} onClose={onClose} title={title} full>
      {children}
      <SearchInput placeholder="Rechercher un joueur" value={q} onChangeText={setQ} />
      <FlatList
        data={list}
        keyExtractor={j => String(idOf(j))}
        keyboardShouldPersistTaps="handled"
        style={[gs.fill, s.list]}
        ListEmptyComponent={<Text style={[txt.sub, s.none]}>Aucun joueur trouvé.</Text>}
        renderItem={({ item: j }) => (
          <PersonRow
            name={`${j.prenom} ${j.nom}`}
            sub={subOf?.(j)}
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
