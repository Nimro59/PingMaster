import { Ionicons } from '@expo/vector-icons';
import { useEffect, useMemo, useState } from 'react';
import { FlatList, Pressable, StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { SearchInput } from '@/components/ui/SearchInput';
import { Sheet } from '@/components/ui/Sheet';
import { C, gs, sp, txt } from '@/constants/theme';
import { byName } from '@/hooks/usePlayers';
import type { Joueur } from '@/types';
import { catLabel, plural, search } from '@/utils/fmt';

type Props = {
  visible: boolean;
  nom: string;
  joueurs: Joueur[];
  selected: number[];
  onSave: (ids: number[]) => Promise<boolean>;
  onClose: () => void;
};

export function JoueursSheet({ visible, nom, joueurs, selected, onSave, onClose }: Props) {
  const [ids, setIds] = useState<Set<number>>(new Set());
  const [q, setQ] = useState('');
  const [isLoad, setLoad] = useState(false);

  useEffect(() => {
    if (!visible) return;
    setIds(new Set(selected));
    setQ('');
  }, [visible, selected]);

  // Selected players first, then alphabetical.
  const list = useMemo(() => {
    const sorted = [...joueurs].sort((a, b) => Number(selected.includes(b.id)) - Number(selected.includes(a.id)) || byName(a, b));
    return search(sorted, q, j => `${j.nom} ${j.prenom}`);
  }, [joueurs, selected, q]);

  const flip = (id: number) =>
    setIds(cur => {
      const next = new Set(cur);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  const save = async () => {
    setLoad(true);
    const ok = await onSave([...ids]);
    setLoad(false);
    if (ok) onClose();
  };

  return (
    <Sheet visible={visible} onClose={onClose} title={nom} sub={plural(ids.size, 'joueur')} full>
      <SearchInput value={q} onChangeText={setQ} placeholder="Rechercher un licencié" />
      <FlatList
        data={list}
        keyExtractor={j => String(j.id)}
        style={s.list}
        keyboardShouldPersistTaps="handled"
        renderItem={({ item: j }) => {
          const isOn = ids.has(j.id);
          return (
            <Pressable
              onPress={() => flip(j.id)}
              accessibilityRole="checkbox"
              accessibilityState={{ checked: isOn }}
              style={({ pressed }) => [gs.row, s.row, pressed && s.pressed]}
            >
              <Ionicons name={isOn ? 'checkbox' : 'square-outline'} size={22} color={isOn ? C.primary : C.textMuted} />
              <View style={gs.fill}>
                <Text style={txt.body} numberOfLines={1}>
                  {j.nom} {j.prenom}
                </Text>
                {!!j.categorie && <Text style={txt.sub}>{catLabel(j.categorie)}</Text>}
              </View>
            </Pressable>
          );
        }}
      />
      <Btn label="Enregistrer" icon="checkmark" size="lg" isLoad={isLoad} onPress={save} style={s.save} />
    </Sheet>
  );
}

const s = StyleSheet.create({
  list: { flex: 1, marginTop: sp.md },
  row: { gap: sp.md, minHeight: 52, paddingHorizontal: sp.xs },
  pressed: { backgroundColor: C.bgElevated },
  save: { marginTop: sp.md },
});
