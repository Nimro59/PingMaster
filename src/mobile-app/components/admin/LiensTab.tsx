import { FlatList, StyleSheet, Text, View } from 'react-native';
import { Avatar } from '@/components/ui/Avatar';
import { Badge } from '@/components/ui/Badge';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Empty } from '@/components/ui/Empty';
import { LoadState } from '@/components/ui/LoadState';
import { Notice } from '@/components/ui/Notice';
import { pull } from '@/components/ui/Pull';
import { C, gs, sp, txt } from '@/constants/theme';
import type { Decision, useRattachements } from '@/hooks/useAdmin';
import type { Rattachement } from '@/types';
import { ago, plural } from '@/utils/fmt';

type Props = ReturnType<typeof useRattachements>;

const NONE = (
  <Empty
    icon="checkmark-done-outline"
    title="Aucune demande en attente"
    sub="Quand un membre indique qui il est (ou ajoute ses enfants), sa demande apparaît ici."
  />
);

export function LiensTab({ list, isLoad, isReady, err, reload, busy, decide, isDupe }: Props) {
  return (
    <FlatList
      data={list}
      keyExtractor={r => r.id.toString()}
      renderItem={({ item }) => <LienCard r={item} busy={busy} isDupe={isDupe(item)} onDecide={decide} />}
      ItemSeparatorComponent={Gap}
      ListHeaderComponent={
        list.length > 0 ? (
          <View style={s.head}>
            {!!err && <Notice text={err} />}
            <Text style={[txt.caption, txt.num]}>{plural(list.length, 'demande')} en attente</Text>
          </View>
        ) : null
      }
      ListEmptyComponent={<LoadState isReady={isReady} err={err} isLoad={isLoad} onRetry={reload} empty={NONE} />}
      contentContainerStyle={s.list}
      showsVerticalScrollIndicator={false}
      refreshControl={pull(isLoad, () => reload())}
    />
  );
}

type CardProps = {
  r: Rattachement;
  busy: Decision | null;
  isDupe: boolean;
  onDecide: (r: Rattachement, accepte: boolean) => void;
};

function LienCard({ r, busy, isDupe, onDecide }: CardProps) {
  const isMoi = r.lien === 'moi';
  const isOk = busy?.id === r.id && busy.accepte;
  const isNo = busy?.id === r.id && !busy.accepte;
  return (
    <Card style={s.card}>
      <View style={[gs.row, s.top]}>
        <Avatar name={r.joueur} size={40} />
        <View style={[gs.fill, s.mid]}>
          <Text style={txt.body} numberOfLines={1}>
            {r.joueur}
          </Text>
          <Text style={[txt.sub, txt.num]} numberOfLines={1}>
            {r.licence ? `Licence ${r.licence}` : 'Sans n° de licence'}
          </Text>
        </View>
        <Badge label={isMoi ? 'Lui-même' : 'Parent'} tone={isMoi ? 'accent' : 'primary'} />
      </View>
      <View style={s.mid}>
        <Text style={txt.sub}>
          <Text style={s.strong}>{r.utilisateur}</Text>
          {isMoi ? ' indique être ce licencié.' : ' indique être un parent de ce licencié.'}
        </Text>
        <Text style={[txt.sub, s.muted]} numberOfLines={1}>
          {r.email} · {ago(r.cree_le)}
        </Text>
      </View>
      {isDupe && (
        <Notice tone="live" text="Plusieurs comptes disent être ce licencié : vérifie avant de valider." />
      )}
      <View style={[gs.row, s.btns]}>
        <Btn
          label="Refuser"
          icon="close"
          variant="danger"
          size="sm"
          isLoad={isNo}
          disabled={!!busy && !isNo}
          onPress={() => onDecide(r, false)}
          style={gs.fill}
        />
        <Btn
          label="Valider"
          icon="checkmark"
          size="sm"
          isLoad={isOk}
          disabled={!!busy && !isOk}
          onPress={() => onDecide(r, true)}
          style={gs.fill}
        />
      </View>
    </Card>
  );
}

const Gap = () => <View style={s.gap} />;

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl },
  head: { gap: sp.md, marginBottom: sp.md },
  gap: { height: sp.md },
  card: { gap: sp.md },
  top: { gap: sp.md },
  mid: { gap: sp.xxs },
  strong: { color: C.textMain, fontWeight: '700' },
  muted: { color: C.textMuted },
  btns: { gap: sp.sm },
});
