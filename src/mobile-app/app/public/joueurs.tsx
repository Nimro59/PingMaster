import { useRouter } from 'expo-router';
import { useCallback, useMemo, useState } from 'react';
import { FlatList, Keyboard, ListRenderItemInfo, StyleSheet, Text, View } from 'react-native';
import { LiensFFTT, PartageBtn } from '@/components/fftt/Liens';
import { Avatar } from '@/components/ui/Avatar';
import { Card } from '@/components/ui/Card';
import { Empty } from '@/components/ui/Empty';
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
import { catLabel, cltLabel, deltaLabel, plural, ptsLabel, search, sourceFFTT } from '@/utils/fmt';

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
    ({ item }: ListRenderItemInfo<Ligne>) => <JoueurRow p={item} tri={tri} onPress={open} />,
    [open, tri],
  );

  const head = liste ? (
    <View style={s.head}>
      <Text style={[txt.sub, txt.para]}>
        Licenciés du club cette saison, par points ou par progression. Touche un joueur pour sa fiche : parcours, saison et
        parties.
      </Text>
      <LiensFFTT sauf="joueurs" />
      <SearchInput placeholder="Rechercher un joueur" value={q} onChangeText={setQ} />
      <Segmented opts={TRIS} value={tri} onChange={setTri} />
      <Text style={[txt.caption, txt.num]}>{plural(list.length, 'joueur')}</Text>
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
        back={router.canGoBack()}
        caption={liste?.club ?? 'Club'}
        title={TITRE}
        right={<PartageBtn path="/public/joueurs" title={TITRE} />}
      />
      <FlatList
        data={list}
        keyExtractor={p => p.id}
        renderItem={renderRow}
        ListHeaderComponent={head}
        ListEmptyComponent={empty}
        ListFooterComponent={liste ? <Text style={[txt.sub, txt.num, s.foot]}>{sourceFFTT(liste.maj)}</Text> : null}
        ItemSeparatorComponent={Gap}
        contentContainerStyle={s.list}
        keyboardShouldPersistTaps="handled"
        keyboardDismissMode="on-drag"
        refreshControl={pull(isRefresh, refresh)}
      />
    </Screen>
  );
}

function JoueurRow({ p, tri, onPress }: { p: Ligne; tri: Tri; onPress: (p: JoueurFFTT) => void }) {
  const name = `${p.prenom} ${p.nom}`;
  const meta = [catLabel(p.categorie) ?? 'Catégorie inconnue', p.classe ? `Clt ${cltLabel(p.clt)}` : 'Non classé'];
  const isPts = tri === 'points';
  const ecart = isPts ? p.progression : p[tri];
  const gain = ecart != null && (
    <Text style={[isPts ? txt.sub : txt.body, txt.num, { color: tone[progTone(ecart)].fg }]}>{deltaLabel(ecart)}</Text>
  );
  return (
    <Card pad={sp.md} onPress={() => onPress(p)} style={[gs.row, s.row]}>
      <Text style={[txt.body, txt.num, s.rang]}>{p.rang ?? '–'}</Text>
      <Avatar name={name} size={36} />
      <View style={gs.fill}>
        <Text style={txt.body} numberOfLines={1}>
          {name}
        </Text>
        <Text style={txt.sub} numberOfLines={1}>
          {meta.join(' · ')}
        </Text>
      </View>
      <View style={s.end}>
        {!isPts && gain}
        <Text style={[isPts ? txt.body : txt.sub, txt.num]}>{ptsLabel(p.points, !isPts)}</Text>
        {isPts && gain}
      </View>
    </Card>
  );
}

const Gap = () => <View style={s.gap} />;

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl },
  head: { gap: sp.md, paddingBottom: sp.md },
  row: { gap: sp.md },
  rang: { width: 28, textAlign: 'center', color: C.textMuted },
  end: { alignItems: 'flex-end' },
  gap: { height: sp.sm },
  foot: { textAlign: 'center', paddingTop: sp.lg },
});
