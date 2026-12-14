import { Ionicons } from '@expo/vector-icons';
import { FlatList, StyleSheet, Text, View } from 'react-native';
import { Badge } from '@/components/ui/Badge';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Chip, Chips } from '@/components/ui/Chip';
import { Empty, Loader } from '@/components/ui/Empty';
import { Header } from '@/components/ui/Header';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { C, gs, rad, sp, tone, txt } from '@/constants/theme';
import { useJournal } from '@/hooks/useAdmin';
import { useRefresh } from '@/hooks/useStats';
import type { JournalEvt } from '@/types';
import { ago } from '@/utils/fmt';

const Gap = () => <View style={s.gap} />;

export default function SecuriteScreen() {
  const { j, err, isReady, type, pick, run, more, isMore } = useJournal();
  const { isRefresh, refresh } = useRefresh(run);
  const vus = Object.entries(j?.resume ?? {}).sort((a, b) => b[1] - a[1]);

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back caption="Administration" title="Sécurité" />
      <FlatList
        data={j?.evenements ?? []}
        keyExtractor={e => String(e.id)}
        renderItem={({ item }) => <EvtRow e={item} />}
        ItemSeparatorComponent={Gap}
        contentContainerStyle={s.list}
        refreshControl={pull(isRefresh, refresh)}
        ListHeaderComponent={
          <View style={s.head}>
            <Text style={[txt.sub, txt.para, s.intro]}>
              Connexions refusées, rôles et mots de passe modifiés, requêtes trop nombreuses : chaque événement sensible est
              gardé 90 jours, avec l’adresse IP. Au-delà d’un plafond par heure, une ligne compte les événements non
              inscrits. Les alertes arrivent aussi en notification, au plus une par heure pour chaque type (une par jour
              quand l’auteur n’est pas connecté) ; elles se coupent dans Réglages › Notifications.
            </Text>
            <Text style={[txt.caption, s.intro]}>Dernières 24 heures</Text>
            <Chips>
              <Chip label="Tout" isOn={!type} onPress={() => pick(null)} />
              {vus.map(([k, n]) => (
                <Chip key={k} label={`${j?.types[k] ?? k} · ${n}`} isOn={type === k} onPress={() => pick(k)} />
              ))}
              {!!type && !vus.some(([k]) => k === type) && <Chip label={j?.types[type] ?? type} isOn onPress={() => pick(null)} />}
            </Chips>
          </View>
        }
        ListEmptyComponent={
          !isReady ? (
            <Loader />
          ) : (
            <Empty
              icon={err ? 'cloud-offline-outline' : 'shield-checkmark-outline'}
              title={err ? 'Chargement impossible' : 'Aucun événement.'}
              sub={err ?? 'Rien de sensible ces 90 derniers jours.'}
            />
          )
        }
        ListFooterComponent={
          j?.suite ? <Btn label="Plus anciens" icon="time-outline" variant="ghost" isLoad={isMore} onPress={more} /> : null
        }
      />
    </Screen>
  );
}

function EvtRow({ e }: { e: JournalEvt }) {
  const t = e.alerte ? 'danger' : 'muted';
  const qui = [e.compte, e.cible].filter(Boolean).join(' → ');
  return (
    <Card style={[gs.row, s.row]}>
      <View style={[gs.center, s.tile, { backgroundColor: tone[t].bg }]}>
        <Ionicons name={e.alerte ? 'warning-outline' : 'shield-outline'} size={18} color={tone[t].fg} />
      </View>
      <View style={[gs.fill, s.info]}>
        <View style={[gs.row, s.top]}>
          <Text style={[txt.body, gs.fill]}>{e.libelle}</Text>
          {e.alerte && <Badge label="Alerte" tone="danger" />}
        </View>
        {!!qui && <Text style={txt.sub}>{qui}</Text>}
        {!!e.detail && <Text style={[txt.sub, txt.para]}>{e.detail}</Text>}
        <Text style={[txt.sub, s.meta]}>
          {ago(e.le)}
          {e.ip ? ` · ${e.ip}` : ''}
        </Text>
      </View>
    </Card>
  );
}

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl },
  head: { gap: sp.md, marginBottom: sp.lg },
  intro: { marginHorizontal: sp.xs },
  gap: { height: sp.sm },
  row: { gap: sp.md, alignItems: 'flex-start' },
  tile: { width: 36, height: 36, borderRadius: rad.sm },
  info: { gap: sp.xs },
  top: { gap: sp.sm },
  meta: { color: C.textMuted },
});
