import { FlatList, StyleSheet, Text, View } from 'react-native';
import { Badge } from '@/components/ui/Badge';
import { Btn } from '@/components/ui/Btn';
import { Chip, ChipBar } from '@/components/ui/Chip';
import { Empty, Loader } from '@/components/ui/Empty';
import { edge } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { gs, sp, txt } from '@/constants/theme';
import { useJournal } from '@/hooks/useAdmin';
import { useRefresh } from '@/hooks/useStats';
import type { JournalEvt } from '@/types';
import { ago, cap } from '@/utils/fmt';

export default function SecuriteScreen() {
  const { j, err, isReady, type, pick, run, more, isMore } = useJournal();
  const { isRefresh, refresh } = useRefresh(run);
  const vus = Object.entries(j?.resume ?? {}).sort((a, b) => b[1] - a[1]);

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Sécurité" />
      <FlatList
        data={j?.evenements ?? []}
        keyExtractor={e => String(e.id)}
        renderItem={({ item, index }) => (
          <View style={edge(index, j?.evenements.length ?? 0)}>
            <EvtRow e={item} />
          </View>
        )}
        contentContainerStyle={s.list}
        refreshControl={pull(isRefresh, refresh)}
        ListHeaderComponent={
          <View style={s.head}>
            <Text style={[txt.sub, txt.para]}>
              Connexions refusées, rôles et mots de passe modifiés, requêtes trop nombreuses : chaque événement sensible est
              gardé 90 jours, avec l’adresse IP. Au-delà d’un plafond par heure, une ligne compte les événements non
              inscrits. Les alertes arrivent aussi en notification, au plus une par heure pour chaque type (une par jour
              quand l’auteur n’est pas connecté). Tu peux les couper dans les réglages des notifications.
            </Text>
            <Text style={txt.h2}>Dernières 24 heures</Text>
            <ChipBar>
              <Chip label="Tout" isDot={false} isOn={!type} onPress={() => pick(null)} />
              {vus.map(([k, n]) => (
                <Chip key={k} label={`${j?.types[k] ?? k} (${n})`} isDot={false} isOn={type === k} onPress={() => pick(k)} />
              ))}
              {!!type && !vus.some(([k]) => k === type) && (
                <Chip label={j?.types[type] ?? type} isDot={false} isOn onPress={() => pick(null)} />
              )}
            </ChipBar>
          </View>
        }
        ListEmptyComponent={
          !isReady ? (
            <Loader />
          ) : (
            <Empty
              icon={err ? 'cloud-offline-outline' : 'shield-checkmark-outline'}
              title={err ? 'Chargement impossible' : 'Aucun événement'}
              sub={err ?? 'Rien de sensible ces 90 derniers jours.'}
            />
          )
        }
        ListFooterComponent={
          j?.suite ? <Btn label="Plus anciens" variant="ghost" isLoad={isMore} onPress={more} /> : null
        }
      />
    </Screen>
  );
}

function EvtRow({ e }: { e: JournalEvt }) {
  const qui = [e.compte && `Par ${e.compte}`, e.cible && `pour ${e.cible}`].filter(Boolean).join(', ');
  return (
    <View style={s.row}>
      <View style={[gs.row, s.top]}>
        <Text style={[txt.body, gs.fill]}>{e.libelle}</Text>
        {e.alerte && <Badge label="Alerte" tone="danger" />}
      </View>
      {!!qui && <Text style={txt.sub}>{cap(qui)}</Text>}
      {!!e.detail && <Text style={[txt.sub, txt.para]}>{e.detail}</Text>}
      <Text style={[txt.sub, txt.num]}>{[ago(e.le), e.ip].filter(Boolean).join(', ')}</Text>
    </View>
  );
}

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl },
  head: { gap: sp.md, marginBottom: sp.lg },
  row: { gap: sp.xxs, paddingHorizontal: sp.lg, paddingVertical: sp.md },
  top: { gap: sp.sm },
});
