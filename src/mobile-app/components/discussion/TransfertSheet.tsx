import { Ionicons } from '@expo/vector-icons';
import { useMemo, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { List } from '@/components/ui/Group';
import { SearchInput } from '@/components/ui/SearchInput';
import { Sheet } from '@/components/ui/Sheet';
import { C, gs, sp, txt } from '@/constants/theme';
import { CANAL, transferer } from '@/hooks/useCanaux';
import { useConversations } from '@/hooks/useConversations';
import type { Message } from '@/types';
import { nomEquipe, search } from '@/utils/fmt';
import { hap } from '@/utils/hap';

const MAX = 5;

type Props = { m: Message | null; onClose: () => void; onDone: (ids: number[]) => void };

export function TransfertSheet({ m, onClose, onDone }: Props) {
  return (
    <Sheet visible={!!m} onClose={onClose} title="Transférer à" sub={`${MAX} conversations au plus`} full>
      {!!m && <Choix key={m.id} m={m} onClose={onClose} onDone={onDone} />}
    </Sheet>
  );
}

function Choix({ m, onClose, onDone }: Props & { m: Message }) {
  const { list } = useConversations();
  const [q, setQ] = useState('');
  const [sel, setSel] = useState<number[]>([]);
  const [isLoad, setLoad] = useState(false);
  const hits = useMemo(() => search(list.filter(c => c.type !== 'prive' || c.ouvert), q, c => c.nom), [list, q]);

  const flip = (id: number) => {
    hap.tap();
    setSel(l => (l.includes(id) ? l.filter(x => x !== id) : l.length < MAX ? [...l, id] : l));
  };

  const send = async () => {
    setLoad(true);
    const ok = await transferer(m.id, sel);
    setLoad(false);
    if (!ok) return;
    onClose();
    onDone(sel);
  };

  return (
    <>
      <SearchInput placeholder="Rechercher une conversation" value={q} onChangeText={setQ} />
      <ScrollView style={[gs.fill, s.list]} keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false}>
        <List isFull>
          {hits.map(c => {
            const isOn = sel.includes(c.id);
            return (
              <Pressable
                key={c.id}
                onPress={() => flip(c.id)}
                accessibilityRole="checkbox"
                aria-checked={isOn}
                aria-disabled={!isOn && sel.length >= MAX}
                style={({ pressed }) => [gs.row, s.row, pressed && s.pressed]}
              >
                <Ionicons name={isOn ? 'checkbox' : 'square-outline'} size={22} color={isOn ? C.primary : C.textMuted} />
                <View style={gs.fill}>
                  <Text style={txt.body}>{nomEquipe(c.nom)}</Text>
                  <Text style={txt.sub}>{CANAL[c.type].sub}</Text>
                </View>
              </Pressable>
            );
          })}
        </List>
      </ScrollView>
      <Btn label={sel.length > 1 ? `Transférer à ${sel.length} conversations` : 'Transférer'} isLoad={isLoad} disabled={!sel.length} onPress={send} />
    </>
  );
}

const s = StyleSheet.create({
  list: { marginVertical: sp.md },
  row: { gap: sp.md, minHeight: 58, paddingHorizontal: sp.lg, paddingVertical: 10 },
  pressed: { backgroundColor: C.bgElevated },
});
