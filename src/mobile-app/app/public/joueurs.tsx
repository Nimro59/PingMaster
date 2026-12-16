import { useRouter } from 'expo-router';
import { useCallback, useMemo, useState } from 'react';
import { FlatList, Keyboard, ListRenderItemInfo, StyleSheet, Text, View } from 'react-native';
import { Avatar } from '@/components/ui/Avatar';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Empty } from '@/components/ui/Empty';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { SearchInput } from '@/components/ui/SearchInput';
import { C, gs, sp, tone, txt } from '@/constants/theme';
import { useJoueursFFTT } from '@/hooks/useFiche';
import { progTone } from '@/hooks/useStats';
import type { JoueurFFTT } from '@/types';
import { catLabel, cltLabel, deltaLabel, plural, ptsLabel, search, sourceFFTT } from '@/utils/fmt';

type Ligne = JoueurFFTT & { rang: number | null };

// Rank among the classés (equal points share a rank); the others follow, unranked, as the server sorts them.
function classer(list: JoueurFFTT[]): Ligne[] {
  let cur = 0;
  let prev: number | null = null;
  return list.map((p, i) => {
    if (!p.classe || p.points == null) return { ...p, rang: null };
    if (p.points !== prev) cur = i + 1;
    prev = p.points;
    return { ...p, rang: cur };
  });
}

export default function JoueursPublics() {
  const router = useRouter();
  const [q, setQ] = useState('');
  const { liste, isLoad, isReady, err, retry, isRefresh, refresh } = useJoueursFFTT();
  const rows = useMemo(() => classer(liste?.joueurs ?? []), [liste]);
  const list = useMemo(() => search(rows, q, p => `${p.nom} ${p.prenom}`), [rows, q]);

  const open = useCallback(
    (p: JoueurFFTT) => {
      Keyboard.dismiss();
      router.push({ pathname: '/public/joueur/[id]', params: { id: p.id, nom: `${p.prenom} ${p.nom}` } });
    },
    [router],
  );

  const renderRow = useCallback(
    ({ item }: ListRenderItemInfo<Ligne>) => <JoueurRow p={item} onPress={open} />,
    [open],
  );

  const head = liste ? (
    <View style={s.head}>
      <Text style={[txt.sub, txt.para]}>
        Licenciés du club cette saison, par points. Touche un joueur pour sa fiche : points par phase et parties.
      </Text>
      <View style={[gs.row, s.links]}>
        <Btn label="Équipes du club" icon="people-circle-outline" variant="secondary" size="sm" onPress={() => router.push('/public/equipes')} />
        <Btn label="Critérium fédéral" icon="trophy-outline" variant="secondary" size="sm" onPress={() => router.push('/public/criterium')} />
      </View>
      <SearchInput placeholder="Rechercher un joueur" value={q} onChangeText={setQ} />
      <Text style={[txt.caption, txt.num]}>{plural(list.length, 'joueur')}</Text>
    </View>
  ) : null;

  const empty = liste ? (
    <Empty icon="search-outline" title="Aucun joueur trouvé" sub={q.trim() ? `Aucun résultat pour « ${q.trim()} ».` : ''} />
  ) : (
    <LoadState isReady={isReady} err={err} isLoad={isLoad} onRetry={retry} empty={null} />
  );

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back={router.canGoBack()} caption={liste?.club ?? 'Club'} title="Joueurs du club" />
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

function JoueurRow({ p, onPress }: { p: Ligne; onPress: (p: JoueurFFTT) => void }) {
  const name = `${p.prenom} ${p.nom}`;
  const meta = [catLabel(p.categorie) ?? 'Catégorie inconnue', p.classe ? `Clt ${cltLabel(p.clt)}` : 'Non classé'];
  const d = deltaLabel(p.progression);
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
        <Text style={[txt.body, txt.num, s.pts]}>{ptsLabel(p.points)}</Text>
        {p.progression != null && (
          <Text style={[txt.sub, txt.num, { color: tone[progTone(p.progression)].fg }]}>{d}</Text>
        )}
      </View>
    </Card>
  );
}

const Gap = () => <View style={s.gap} />;

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl },
  head: { gap: sp.md, paddingBottom: sp.md },
  links: { gap: sp.sm, flexWrap: 'wrap' },
  row: { gap: sp.md },
  rang: { width: 28, textAlign: 'center', color: C.textMuted },
  end: { alignItems: 'flex-end' },
  pts: { fontWeight: '700' },
  gap: { height: sp.sm },
  foot: { textAlign: 'center', paddingTop: sp.lg },
});
