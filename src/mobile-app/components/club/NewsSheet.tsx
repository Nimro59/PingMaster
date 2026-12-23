import AsyncStorage from '@react-native-async-storage/async-storage';
import { useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Sheet } from '@/components/ui/Sheet';
import { C, gs, sp, txt } from '@/constants/theme';
import { NOUVEAUTES, type Nouveaute } from '@/constants/nouveautes';

const VU = 'nouveautes_vues';

// Shown once per new entry, on this phone only: a convenience, nothing to keep on the server. Someone who has just joined
// has nothing to catch up on: he only sees the entries that come after.
export function NewsSheet() {
  const router = useRouter();
  const last = NOUVEAUTES[0];
  const [isOpen, setOpen] = useState(false);

  useEffect(() => {
    AsyncStorage.getItem(VU).then(
      v => {
        if (v === null) AsyncStorage.setItem(VU, last.cle).catch(() => {});
        else if (v !== last.cle) setOpen(true);
      },
      () => {},
    );
  }, [last.cle]);

  const close = () => {
    setOpen(false);
    AsyncStorage.setItem(VU, last.cle).catch(() => {});
  };

  return (
    <Sheet visible={isOpen} onClose={close} title={last.titre} sub={`Mise à jour du ${last.date}`}>
      <View style={s.body}>
        <Items n={last} />
        <Btn label="C’est noté" onPress={close} />
        <Btn
          label="Toutes les nouveautés"
          variant="ghost"
          onPress={() => {
            close();
            router.push('/nouveautes');
          }}
        />
      </View>
    </Sheet>
  );
}

export function Items({ n }: { n: Nouveaute }) {
  return (
    <View style={s.items}>
      {n.items.map(it => (
        <View key={it} style={[gs.row, s.item]}>
          <View style={s.dot} />
          <Text style={[txt.body, gs.fill, s.itemTxt]}>{it}</Text>
        </View>
      ))}
    </View>
  );
}

const s = StyleSheet.create({
  body: { gap: sp.md },
  items: { gap: sp.md, marginBottom: sp.sm },
  item: { gap: sp.md, alignItems: 'flex-start' },
  itemTxt: { fontWeight: '400', color: C.textSub },
  dot: { width: 5, height: 5, borderRadius: 3, marginTop: 8, backgroundColor: C.textMuted },
});
