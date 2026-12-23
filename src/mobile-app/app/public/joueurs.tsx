import { useRouter } from 'expo-router';
import { useCallback, useMemo, useState } from 'react';
import { FlatList, Keyboard, ListRenderItemInfo, Pressable, StyleSheet, Text, View } from 'react-native';
import { LiensFFTT, PartageBtn } from '@/components/fftt/Liens';
import { Source } from '@/components/fftt/Source';
import { Empty } from '@/components/ui/Empty';
import { edge } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { SearchInput } from '@/components/ui/SearchInput';
import { Segmented, type SegOpt } from '@/components/ui/Segmented';
import { C, gs, sp, tone, txt } from '@/constants/theme';
import { useJoueursFFTT } from '@/hooks/useFiche';
import { ECARTS, progTone, type Ecart } from '@/hooks/useStats';
import type { JoueurFFTT } from '@/types';
import { catLabel, cltLabel, deltaLabel, plural, ptsLabel, search } from '@/utils/fmt';

type Tri = 'points' | Ecart;
type Ligne = JoueurFFTT & { rang: number | null };

const TITRE = 'Joueurs du club';
const TRIS: SegOpt<Tri>[] = [{ key: 'points', label: 'Points' }, ...ECARTS];

// Rank among the classés (equal values share a rank). By points, the others follow, unranked, as the server sorts them;
// by progression they are left out.
function classer(list: JoueurFFTT[], tri: Tri): Ligne[] {
  const val = (p: JoueurFFTT) => (p.classe ? p[tri] : null);
  const rows =
    tri === 'points' ? list : list.filter(p => val(p) != null).sort((a, b) => (val(b) ?? 0) - (val(a) ?? 0));
  let cur = 0;
  let prev: number | null = null;
  return rows.map((p, i) => {
    const v = val(p);
    if (v == null) return { ...p, rang: null };
    if (v !== prev) cur = i + 1;
    prev = v;
    return { ...p, rang: cur };
  });
}

export default function JoueursPublics() {
  const router = useRouter();
  const [q, setQ] = useState('');
  const [tri, setTri] = useState<Tri>('points');
  const { liste, isLoad, isReady, err, retry, isRefresh, refresh } = useJoueursFFTT();
  const rows = useMemo(() => classer(liste?.joueurs ?? [], tri), [liste, tri]);
  const list = useMemo(() => search(rows, q, p => `${p.nom} ${p.prenom}`), [rows, q]);

  const open = useCallback(
    (p: JoueurFFTT) => {
      Keyboard.dismiss();
      router.push({ pathname: '/public/joueur/[id]', params: { id: p.id, nom: `${p.prenom} ${p.nom}` } });
    },
    [router],
  );

  const renderRow = useCallback(
    ({ item, index }: ListRenderItemInfo<Ligne>) => <JoueurRow p={item} tri={tri} i={index} n={list.length} onPress={open} />,
    [open, tri, list.length],
  );

  const head = liste ? (
    <View style={s.head}>
      <LiensFFTT sauf="joueurs" />
      <Segmented opts={TRIS} value={tri} onChange={setTri} />
      <SearchInput placeholder="Rechercher un joueur" value={q} onChangeText={setQ} />
    </View>
  ) : null;

  const empty = liste ? (
    <Empty
      icon="search-outline"
      title="Aucun joueur trouvé"
      sub={q.trim() ? `Aucun résultat pour « ${q.trim()} ».` : tri === 'points' ? '' : 'Pas encore de progression à comparer.'}
    />
  ) : (
    <LoadState isReady={isReady} err={err} isLoad={isLoad} onRetry={retry} empty={null} />
  );

  return (
    <Screen edges={['top', 'bottom']}>
      <Header
        back
        sub={liste ? `${liste.club}, ${plural(liste.joueurs.length, 'licencié')}` : undefined}
        title={TITRE}
        right={<PartageBtn path="/public/joueurs" title={TITRE} />}
      />
      <FlatList
        data={list}
        keyExtractor={p => p.id}
        removeClippedSubviews={false}
        renderItem={renderRow}
        ListHeaderComponent={head}
        ListEmptyComponent={empty}
        ListFooterComponent={liste ? <Source maj={liste.maj} /> : null}
        ListFooterComponentStyle={s.foot}
        contentContainerStyle={s.list}
        keyboardShouldPersistTaps="handled"
        keyboardDismissMode="on-drag"
        refreshControl={pull(isRefresh, refresh)}
      />
    </Screen>
  );
}

type RowProps = { p: Ligne; tri: Tri; i: number; n: number; onPress: (p: JoueurFFTT) => void };

function JoueurRow({ p, tri, i, n, onPress }: RowProps) {
  const name = `${p.prenom} ${p.nom}`;
  const meta = [catLabel(p.categorie) ?? 'Catégorie inconnue', p.classe ? `classé ${cltLabel(p.clt)}` : 'non classé'];
  const isPts = tri === 'points';
  const ecart = isPts ? p.progression : p[tri];
  const gain = ecart != null && (
    <Text style={[isPts ? txt.sub : txt.h3, txt.num, { color: tone[progTone(ecart)].fg }]}>{deltaLabel(ecart)}</Text>
  );
  return (
    <Pressable
      onPress={() => onPress(p)}
      accessibilityRole="button"
      style={({ pressed }) => [edge(i, n), gs.row, s.row, pressed && s.pressed]}
    >
      <Text style={[txt.h3, txt.num, s.rang, p.rang != null && p.rang <= 3 && s.top]}>{p.rang ?? '–'}</Text>
      <View style={gs.fill}>
        <Text style={txt.body} numberOfLines={1}>
          {name}
        </Text>
        <Text style={txt.sub} numberOfLines={1}>
          {meta.join(', ')}
        </Text>
      </View>
      <View style={s.end}>
        {!isPts && gain}
        <Text style={[isPts ? txt.h3 : txt.sub, txt.num]}>{ptsLabel(p.points, !isPts)}</Text>
        {isPts && gain}
      </View>
    </Pressable>
  );
}

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl },
  head: { gap: sp.md, paddingBottom: sp.md },
  row: { gap: sp.md, minHeight: 60, paddingHorizontal: sp.lg, paddingVertical: sp.sm },
  pressed: { backgroundColor: C.bgElevated },
  rang: { width: 28, color: C.textSub },
  top: { color: C.live },
  end: { alignItems: 'flex-end' },
  foot: { paddingTop: sp.lg },
});
