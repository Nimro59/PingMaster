import AsyncStorage from '@react-native-async-storage/async-storage';
import { useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Section } from '@/components/ui/Group';
import { Sheet } from '@/components/ui/Sheet';
import { C, gs, sp, txt } from '@/constants/theme';
import { NOUVEAUTES, type Nouveaute } from '@/constants/nouveautes';
import { colle } from '@/utils/fmt';

const VU = 'nouveautes_vues';
const LAST = NOUVEAUTES[0].cle;
const MAX = 2;

// Those that came since the last one read, two at most; only the last one after a key that is gone.
const depuis = (vu: string) => NOUVEAUTES.slice(0, Math.min(MAX, Math.max(1, NOUVEAUTES.findIndex(n => n.cle === vu))));

// Shown once per new entry, on this phone only: a convenience, nothing to keep on the server. Someone who has just joined
// has nothing to catch up on: he only sees the entries that come after.
export function NewsSheet() {
  const router = useRouter();
  const [news, setNews] = useState<Nouveaute[]>([]);
  const [isOpen, setOpen] = useState(false);

  useEffect(() => {
    AsyncStorage.getItem(VU).then(
      v => {
        if (v === null) AsyncStorage.setItem(VU, LAST).catch(() => {});
        else if (v !== LAST) {
          setNews(depuis(v));
          setOpen(true);
        }
      },
      () => {},
    );
  }, []);

  const close = () => {
    setOpen(false);
    AsyncStorage.setItem(VU, LAST).catch(() => {});
  };

  const [last, ...others] = news;
  return (
    <Sheet visible={isOpen} onClose={close} title={last?.titre} sub={last && `Mise à jour du ${last.date}`}>
      <View style={s.body}>
        <ScrollView style={s.scroll} contentContainerStyle={s.news} showsVerticalScrollIndicator={false}>
          {!!last && <Items n={last} />}
          {others.map(n => (
            <Section key={n.cle} title={n.titre}>
              <Items n={n} />
            </Section>
          ))}
        </ScrollView>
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
          <Text style={[txt.body, gs.fill, s.itemTxt]}>{colle(it)}</Text>
        </View>
      ))}
    </View>
  );
}

const s = StyleSheet.create({
  body: { flexShrink: 1, gap: sp.md },
  scroll: { flexGrow: 0, flexShrink: 1 },
  news: { gap: sp.xl },
  items: { gap: sp.md, marginBottom: sp.sm },
  item: { gap: sp.md, alignItems: 'flex-start' },
  itemTxt: { fontWeight: '400', color: C.textSub },
  dot: { width: 5, height: 5, borderRadius: 3, marginTop: 8, backgroundColor: C.textMuted },
});
