import { useRouter } from 'expo-router';
import { FlatList, StyleSheet, Text, View } from 'react-native';
import { TenueSvg } from '@/components/tenue/TenueSvg';
import { Badge } from '@/components/ui/Badge';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Empty, Loader } from '@/components/ui/Empty';
import { Fab } from '@/components/ui/Fab';
import { Header } from '@/components/ui/Header';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { C, gs, sp, txt } from '@/constants/theme';
import { useSession } from '@/hooks/useSession';
import { useRefresh } from '@/hooks/useStats';
import { useTenues } from '@/hooks/useVie';

const Gap = () => <View style={s.gap} />;

export default function TenuesScreen() {
  const router = useRouter();
  const { club, can } = useSession();
  const { tenues, isReady, err, reload } = useTenues();
  const { isRefresh, refresh } = useRefresh(() => reload(true));
  const open = (id?: number) => router.push({ pathname: '/studio', params: id ? { id: String(id) } : {} });

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back caption={club?.nom ?? 'Club'} title="Tenues du club" />
      <FlatList
        data={tenues}
        keyExtractor={t => String(t.id)}
        numColumns={2}
        columnWrapperStyle={s.cols}
        ItemSeparatorComponent={Gap}
        renderItem={({ item }) => (
          <Card onPress={() => open(item.id)} style={s.card}>
            <View style={[gs.center, s.stage]}>
              <TenueSvg m={item.modele} width={130} />
            </View>
            <Text style={txt.body} numberOfLines={1}>
              {item.nom}
            </Text>
            <View style={[gs.row, s.meta]}>
              {item.actuelle && <Badge label="Actuelle" tone="success" />}
              {!!item.periode && (
                <Text style={[txt.sub, gs.fill]} numberOfLines={1}>
                  {item.periode}
                </Text>
              )}
            </View>
          </Card>
        )}
        contentContainerStyle={s.list}
        refreshControl={pull(isRefresh, refresh)}
        ListHeaderComponent={
          <Text style={[txt.sub, txt.para, s.intro]}>
            La tenue actuelle et les anciennes, dessinées d’après les vraies. Touche une tenue pour la voir de face et de dos,
            avec ton nom et ton numéro.
          </Text>
        }
        ListEmptyComponent={
          !isReady ? (
            <Loader />
          ) : (
            <Empty
              icon={err ? 'cloud-offline-outline' : 'shirt-outline'}
              title={err ? 'Chargement impossible' : 'Aucune tenue pour l’instant.'}
              sub={err ?? 'Les tenues du club seront bientôt ajoutées.'}
              action={<Btn label="Essayer le studio" icon="color-palette-outline" variant="secondary" onPress={() => open()} />}
            />
          )
        }
      />
      {can('bureau') && <Fab icon="add" a11y="Nouvelle tenue" onPress={() => open()} />}
    </Screen>
  );
}

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl * 3 },
  intro: { marginHorizontal: sp.xs, marginBottom: sp.lg },
  cols: { gap: sp.md },
  gap: { height: sp.md },
  card: { flex: 1, gap: sp.sm },
  stage: { paddingVertical: sp.sm, borderRadius: sp.sm, backgroundColor: C.bgElevated },
  meta: { gap: sp.sm, minHeight: 22 },
});
