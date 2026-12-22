import { useRouter } from 'expo-router';
import { useCallback, useState } from 'react';
import { FlatList, Keyboard, ListRenderItemInfo, StyleSheet, Text, View } from 'react-native';
import { PlayerRow } from '@/components/club/PlayerRow';
import { Podium } from '@/components/club/Podium';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Chip, ChipBar } from '@/components/ui/Chip';
import { Empty, Loader } from '@/components/ui/Empty';
import { Header } from '@/components/ui/Header';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { SearchInput } from '@/components/ui/SearchInput';
import { Segmented, type SegOpt } from '@/components/ui/Segmented';
import { sp, txt } from '@/constants/theme';
import { ECARTS, useStats, type Cat, type Ecart, type Ranked, type Sexe, type Tri } from '@/hooks/useStats';
import type { IconName } from '@/types';
import { hap } from '@/utils/hap';
import { plural, sourceFFTT } from '@/utils/fmt';

const TRIS: SegOpt<Tri>[] = [
  { key: 'pts', label: 'Points' },
  { key: 'prog', label: 'Progression' },
  { key: 'assid', label: 'Assiduité' },
];

const SEXES: { key: Exclude<Sexe, 'tous'>; label: string }[] = [
  { key: 'F', label: 'Femmes' },
  { key: 'M', label: 'Hommes' },
];

const CATS: { key: Exclude<Cat, 'toutes'>; label: string }[] = [
  { key: 'jeunes', label: 'Jeunes' },
  { key: 'seniors', label: 'Seniors' },
  { key: 'veterans', label: 'Vétérans' },
];

const NONE: Record<Tri, { icon: IconName; title: string; sub: string }> = {
  pts: {
    icon: 'people-outline',
    title: 'Aucun joueur classé',
    sub: 'Aucun joueur classé ne correspond à ces filtres. Les licences Loisir et les non-licenciés figurent dans Assiduité.',
  },
  prog: {
    icon: 'trending-up',
    title: 'Pas encore de progression',
    sub: 'La progression vient de la FFTT, pour les joueurs classés : elle apparaît avec la prochaine situation mensuelle.',
  },
  assid: {
    icon: 'pulse-outline',
    title: 'Aucune présence pointée',
    sub: 'Les présences aux entraînements apparaîtront ici.',
  },
};

export default function StatsScreen() {
  const router = useRouter();
  const [q, setQ] = useState('');
  const [tri, setTri] = useState<Tri>('pts');
  const [ecart, setEcart] = useState<Ecart>('progression');
  const [sexe, setSexe] = useState<Sexe>('tous');
  const [cat, setCat] = useState<Cat>('toutes');
  const { maj, joueurs, list, top, avg, isReady, err, isRefresh, refresh } = useStats({ tri, ecart, sexe, cat, q });
  const isSearch = !!q.trim();
  const isPodium = !isSearch && top.length === 3;
  const rows = isPodium ? list.slice(3) : list;

  const open = useCallback(
    (p: Ranked) => {
      Keyboard.dismiss();
      router.push({ pathname: '/joueur/[id]', params: { id: String(p.id), nom: `${p.prenom} ${p.nom}` } });
    },
    [router],
  );

  const renderRow = useCallback(
    ({ item, index }: ListRenderItemInfo<Ranked>) => <PlayerRow p={item} tri={tri} i={index} n={rows.length} onPress={open} />,
    [open, tri, rows.length],
  );

  const sub = !isReady
    ? undefined
    : tri === 'assid'
      ? avg === null
        ? undefined
        : `Présence moyenne : ${avg} %`
      : maj
        ? sourceFFTT(maj)
        : 'Points FFTT momentanément indisponibles';

  // A chip pressed again takes its filter away.
  const flip = <K extends string>(cur: K, key: K, all: K, set: (k: K) => void) => {
    hap.tap();
    set(cur === key ? all : key);
  };

  const none = NONE[tri];
  const empty = !isReady ? (
    <Loader />
  ) : isPodium ? null : err && !joueurs.length ? (
    <Empty
      icon="cloud-offline-outline"
      title="Connexion impossible"
      sub={err}
      action={<Btn label="Réessayer" variant="secondary" isLoad={isRefresh} onPress={refresh} />}
    />
  ) : isSearch ? (
    <Empty icon="search-outline" title="Aucun joueur trouvé" sub={`Aucun résultat pour « ${q.trim()} » dans ce classement.`} />
  ) : !joueurs.length ? (
    <Empty icon="people-outline" title="Aucun joueur" sub="L’effectif du club est vide." />
  ) : (
    <Empty icon={none.icon} title={none.title} sub={none.sub} />
  );

  return (
    <Screen>
      <Header
        title="Classement"
        sub={sub}
        right={<IconBtn icon="pie-chart-outline" label="Le club en chiffres" onPress={() => router.push('/public/club')} />}
      />
      <FlatList
        data={rows}
        keyExtractor={p => String(p.id)}
        renderItem={renderRow}
        ListHeaderComponent={
          <View style={s.head}>
            <Segmented opts={TRIS} value={tri} onChange={setTri} />
            {tri === 'prog' && <Segmented opts={ECARTS} value={ecart} onChange={setEcart} />}
            <SearchInput placeholder="Rechercher un joueur" value={q} onChangeText={setQ} />
            <ChipBar>
              {SEXES.map(x => (
                <Chip key={x.key} label={x.label} isDot={false} isOn={sexe === x.key} onPress={() => flip<Sexe>(sexe, x.key, 'tous', setSexe)} />
              ))}
              {CATS.map(x => (
                <Chip key={x.key} label={x.label} isDot={false} isOn={cat === x.key} onPress={() => flip<Cat>(cat, x.key, 'toutes', setCat)} />
              ))}
            </ChipBar>
            {isPodium && <Podium top={top} tri={tri} onPress={open} />}
            {isSearch && list.length > 0 && <Text style={[txt.sub, txt.num]}>{plural(list.length, 'résultat')}</Text>}
          </View>
        }
        ListEmptyComponent={empty}
        contentContainerStyle={s.list}
        keyboardShouldPersistTaps="handled"
        keyboardDismissMode="on-drag"
        showsVerticalScrollIndicator={false}
        refreshControl={pull(isRefresh, refresh)}
      />
    </Screen>
  );
}

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl },
  head: { gap: sp.md, paddingBottom: sp.sm },
});
