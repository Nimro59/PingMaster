import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { FlatList, StyleSheet, Text, View } from 'react-native';
import { Badge } from '@/components/ui/Badge';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Empty, Loader } from '@/components/ui/Empty';
import { Header } from '@/components/ui/Header';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { C, gs, rad, sp, tone, txt } from '@/constants/theme';
import { CANAL, useCanaux } from '@/hooks/useCanaux';
import { useRefresh } from '@/hooks/useStats';
import { useSession } from '@/hooks/useSession';
import type { Canal } from '@/types';
import { ago } from '@/utils/fmt';

const Gap = () => <View style={s.gap} />;

export default function CanauxScreen() {
  const router = useRouter();
  const { club } = useSession();
  const { canaux, isReady, err, reload } = useCanaux();
  const { isRefresh, refresh } = useRefresh(() => reload(true));

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back caption={club?.nom ?? 'Club'} title="Discussion" />
      <FlatList
        data={canaux}
        keyExtractor={c => String(c.id)}
        renderItem={({ item }) => (
          <CanalRow c={item} onPress={() => router.push({ pathname: '/canal/[id]', params: { id: String(item.id) } })} />
        )}
        ItemSeparatorComponent={Gap}
        contentContainerStyle={s.list}
        refreshControl={pull(isRefresh, refresh)}
        ListEmptyComponent={
          !isReady ? (
            <Loader />
          ) : (
            <Empty
              icon="cloud-offline-outline"
              title="Serveur injoignable"
              sub={err ?? undefined}
              action={<Btn label="Réessayer" icon="refresh" variant="secondary" onPress={() => reload()} />}
            />
          )
        }
        ListFooterComponent={
          canaux.length ? (
            <Text style={[txt.sub, txt.para, s.foot]}>
              Les canaux suivent les équipes et les rôles : un canal d’équipe réunit ses joueurs, leurs parents, le capitaine
              et le bureau. La cloche barrée : pas de notification pour ce canal.
            </Text>
          ) : null
        }
      />
    </Screen>
  );
}

function CanalRow({ c, onPress }: { c: Canal; onPress: () => void }) {
  const k = CANAL[c.type];
  const t = tone[k.tone];
  const d = c.dernier;
  return (
    <Card onPress={onPress} style={[gs.row, s.row]}>
      <View style={[gs.center, s.tile, { backgroundColor: t.bg }]}>
        <Ionicons name={k.icon} size={20} color={t.fg} />
      </View>
      <View style={[gs.fill, s.info]}>
        <View style={[gs.row, s.top]}>
          <Text style={[txt.body, gs.fill]} numberOfLines={1}>
            {c.nom}
          </Text>
          {!!d && <Text style={[txt.sub, txt.num]}>{ago(d.date)}</Text>}
        </View>
        <Text style={[txt.sub, c.non_lus > 0 && s.unread]} numberOfLines={1}>
          {d ? `${d.auteur.split(' ')[0]} : ${d.contenu}` : k.sub}
        </Text>
      </View>
      {!c.suivi && <Ionicons name="notifications-off-outline" size={16} color={C.textMuted} accessibilityLabel="Non suivi" />}
      {c.non_lus > 0 && <Badge label={c.non_lus > 99 ? '99+' : c.non_lus} />}
    </Card>
  );
}

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl },
  gap: { height: sp.sm },
  row: { gap: sp.md },
  tile: { width: 44, height: 44, borderRadius: rad.md },
  info: { gap: sp.xxs },
  top: { gap: sp.sm },
  unread: { color: C.textMain },
  foot: { marginTop: sp.xl, marginHorizontal: sp.xs, color: C.textMuted },
});
