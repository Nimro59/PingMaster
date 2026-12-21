import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { useCallback, useState } from 'react';
import { FlatList, Keyboard, ListRenderItemInfo, StyleSheet, Text, View } from 'react-native';
import { PlayerRow } from '@/components/club/PlayerRow';
import { Podium } from '@/components/club/Podium';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Empty, Loader } from '@/components/ui/Empty';
import { Header } from '@/components/ui/Header';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { SearchInput } from '@/components/ui/SearchInput';
import { Segmented, type SegOpt } from '@/components/ui/Segmented';
import { C, gs, sp, tone, txt, type Tone } from '@/constants/theme';
import { assidTone, ECARTS, useStats, type Cat, type Ecart, type Ranked, type Sexe, type Tri } from '@/hooks/useStats';
import type { IconName } from '@/types';
import { plural, sourceFFTT } from '@/utils/fmt';

const TRIS: SegOpt<Tri>[] = [
  { key: 'pts', label: 'Points' },
  { key: 'prog', label: 'Progression' },
  { key: 'assid', label: 'Assiduité' },
];

const SEXES: SegOpt<Sexe>[] = [
  { key: 'tous', label: 'Tous' },
  { key: 'F', label: 'Femmes' },
  { key: 'M', label: 'Hommes' },
];

const CATS: SegOpt<Cat>[] = [
  { key: 'toutes', label: 'Toutes' },
  { key: 'jeunes', label: 'Jeunes' },
  { key: 'seniors', label: 'Seniors' },
  { key: 'veterans', label: 'Vétérans' },
];

const NONE: Record<Tri, { icon: IconName; title: string; sub: string }> = {
  pts: {
    icon: 'people-outline',
    title: 'Aucun joueur classé',
    sub: 'Aucun joueur classé ne correspond à ces filtres. Les licences Loisir et les non-licenciés figurent dans le tri Assiduité.',
  },
  prog: {
    icon: 'trending-up',
    title: 'Pas encore de progression',
    sub: 'La progression vient de la FFTT, pour les joueurs classés : elle apparaît avec la prochaine situation mensuelle.',
  },
  assid: {
    icon: 'pulse-outline',
    title: 'Aucune assiduité à afficher',
    sub: 'Les présences pointées aux entraînements apparaîtront ici.',
  },
};

export default function StatsScreen() {
  const router = useRouter();
  const [q, setQ] = useState('');
  const [tri, setTri] = useState<Tri>('pts');
  const [ecart, setEcart] = useState<Ecart>('progression');
  const [sexe, setSexe] = useState<Sexe>('tous');
  const [cat, setCat] = useState<Cat>('toutes');
  const { phase, maj, joueurs, list, top, total, avg, isReady, err, isRefresh, refresh } = useStats({
    tri,
    ecart,
    sexe,
    cat,
    q,
  });
  const isSearch = !!q.trim();

  const open = useCallback(
    (p: Ranked) => {
      Keyboard.dismiss();
      router.push({ pathname: '/joueur/[id]', params: { id: String(p.id), nom: `${p.prenom} ${p.nom}` } });
    },
    [router],
  );

  const renderRow = useCallback(
    ({ item }: ListRenderItemInfo<Ranked>) => <PlayerRow p={item} tri={tri} onPress={open} />,
    [open, tri],
  );

  const depuis = { mois: 'mois', progression: phase ? `phase ${phase.numero}` : 'phase', saison: 'saison' }[ecart];
  const caption =
    tri === 'pts' ? 'Classement points' : tri === 'prog' ? `Progression · ${depuis}` : 'Classement assiduité';

  const head = (
    <View style={s.head}>
      <View style={[gs.row, s.kpis]}>
        <Kpi icon="people-outline" label="Joueurs" value={isReady ? `${total}` : '—'} />
        <Kpi
          icon="pulse-outline"
          label="Assiduité moy."
          value={avg === null ? '—' : `${avg}%`}
          t={avg === null ? undefined : assidTone(avg)}
        />
      </View>
      <SearchInput placeholder="Rechercher un joueur" value={q} onChangeText={setQ} />
      <Segmented opts={TRIS} value={tri} onChange={setTri} />
      {tri === 'prog' && <Segmented opts={ECARTS} value={ecart} onChange={setEcart} />}
      <View style={s.filters}>
        <Segmented opts={SEXES} value={sexe} onChange={setSexe} />
        <Segmented opts={CATS} value={cat} onChange={setCat} />
        {tri !== 'assid' && (
          <View style={[gs.row, s.maj]}>
            <Ionicons name="cloud-download-outline" size={14} color={C.textMuted} />
            <Text style={[txt.sub, txt.num]}>{maj ? sourceFFTT(maj) : 'Points FFTT momentanément indisponibles'}</Text>
          </View>
        )}
      </View>
      {!isSearch && top.length > 0 && <Podium top={top} tri={tri} onPress={open} />}
      {isSearch
        ? list.length > 0 && <Text style={[txt.caption, txt.num]}>{plural(list.length, 'résultat')}</Text>
        : top.length > 0 && <Text style={txt.caption}>{caption}</Text>}
    </View>
  );

  const none = NONE[tri];
  const empty = !isReady ? (
    <Loader />
  ) : err && !joueurs.length ? (
    <Empty
      icon="cloud-offline-outline"
      title="Connexion impossible"
      sub={err}
      action={<Btn label="Réessayer" icon="refresh" variant="secondary" isLoad={isRefresh} onPress={refresh} />}
    />
  ) : isSearch ? (
    <Empty
      icon="search-outline"
      title="Aucun joueur trouvé"
      sub={`Aucun résultat pour « ${q.trim()} » dans ce classement.`}
    />
  ) : !joueurs.length ? (
    <Empty icon="people-outline" title="Aucun joueur" sub="L’effectif du club est vide." />
  ) : (
    <Empty icon={none.icon} title={none.title} sub={none.sub} />
  );

  return (
    <Screen>
      <Header
        caption="Club"
        title="Classement"
        right={<IconBtn icon="bar-chart-outline" label="Le club en chiffres" onPress={() => router.push('/public/club')} />}
      />
      <FlatList
        data={list}
        keyExtractor={p => String(p.id)}
        renderItem={renderRow}
        ListHeaderComponent={head}
        ListEmptyComponent={empty}
        contentContainerStyle={s.list}
        keyboardShouldPersistTaps="handled"
        keyboardDismissMode="on-drag"
        refreshControl={pull(isRefresh, refresh)}
      />
    </Screen>
  );
}

type KpiProps = { icon: IconName; label: string; value: string; t?: Tone };

function Kpi({ icon, label, value, t }: KpiProps) {
  return (
    <Card pad={sp.md} style={gs.fill}>
      <View style={[gs.row, s.kpiHead]}>
        <Ionicons name={icon} size={14} color={C.textMuted} />
        <Text style={txt.caption} numberOfLines={1}>
          {label}
        </Text>
      </View>
      <Text style={[txt.h1, s.kpi, txt.num, !!t && { color: tone[t].fg }]}>{value}</Text>
    </Card>
  );
}

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl },
  head: { gap: sp.lg, paddingBottom: sp.md },
  kpis: { gap: sp.md },
  kpiHead: { gap: sp.xs },
  kpi: { marginTop: sp.xs },
  filters: { gap: sp.sm },
  maj: { gap: sp.xs, paddingHorizontal: sp.xs },
});
