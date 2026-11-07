import { useState } from 'react';
import { FlatList, StyleSheet, Text, View } from 'react-native';
import { MembreSheet } from '@/components/admin/MembreSheet';
import { RoleBadge } from '@/components/club/RoleBadge';
import { Avatar } from '@/components/ui/Avatar';
import { Badge } from '@/components/ui/Badge';
import { Card } from '@/components/ui/Card';
import { Empty } from '@/components/ui/Empty';
import { LoadState } from '@/components/ui/LoadState';
import { Notice } from '@/components/ui/Notice';
import { pull } from '@/components/ui/Pull';
import { SearchInput } from '@/components/ui/SearchInput';
import { gs, sp, txt } from '@/constants/theme';
import type { useComptes } from '@/hooks/useAdmin';
import type { Compte } from '@/types';
import { plural } from '@/utils/fmt';

type Props = { m: ReturnType<typeof useComptes>; q: string; onQ: (q: string) => void };

export function MembresTab({ m, q, onQ }: Props) {
  const [selId, setSel] = useState<number | null>(null);
  const sel = m.list.find(c => c.id === selId);
  const isSearch = !!q.trim();

  const empty = isSearch ? (
    <Empty icon="search" title="Aucun compte trouvé" sub="Cherche par prénom, nom ou e-mail." />
  ) : (
    <Empty icon="people-outline" title="Aucun compte" sub="Les comptes créés à l’inscription apparaîtront ici." />
  );

  return (
    <>
      <FlatList
        data={m.rows}
        keyExtractor={c => c.id.toString()}
        renderItem={({ item }) => <CompteRow c={item} isMe={item.id === m.meId} onPress={() => setSel(item.id)} />}
        ItemSeparatorComponent={Gap}
        ListHeaderComponent={
          <View style={s.head}>
            {!!m.err && m.list.length > 0 && <Notice text={m.err} />}
            <SearchInput
              placeholder="Prénom, nom ou e-mail"
              value={q}
              onChangeText={onQ}
              autoCapitalize="none"
            />
            {m.list.length > 0 && (
              <Text style={[txt.caption, txt.num]}>
                {isSearch ? plural(m.rows.length, 'résultat') : plural(m.list.length, 'compte')}
              </Text>
            )}
          </View>
        }
        ListEmptyComponent={
          <LoadState isReady={m.isReady} err={m.err} isLoad={m.isLoad} onRetry={m.reload} empty={empty} />
        }
        contentContainerStyle={s.list}
        keyboardShouldPersistTaps="handled"
        keyboardDismissMode="on-drag"
        showsVerticalScrollIndicator={false}
        refreshControl={pull(m.isLoad, () => m.reload())}
      />
      <MembreSheet
        c={sel}
        isMe={!!sel && sel.id === m.meId}
        isBusy={m.isBusy}
        tmp={sel && m.tmp?.id === sel.id ? m.tmp.mdp : null}
        onRole={m.setRole}
        onActif={m.setActif}
        onMdp={m.resetMdp}
        onClose={() => setSel(null)}
      />
    </>
  );
}

function CompteRow({ c, isMe, onPress }: { c: Compte; isMe: boolean; onPress: () => void }) {
  const name = `${c.prenom} ${c.nom}`;
  return (
    <Card pad={sp.md} onPress={onPress} style={[gs.row, s.row]}>
      <View style={!c.actif && s.off}>
        <Avatar name={name} size={40} />
      </View>
      <View style={[gs.fill, s.mid, !c.actif && s.off]}>
        <Text style={txt.body} numberOfLines={1}>
          {name}
          {isMe ? ' (toi)' : ''}
        </Text>
        <Text style={txt.sub} numberOfLines={1}>
          {c.email}
        </Text>
      </View>
      <View style={s.side}>
        <RoleBadge role={c.role} style={s.end} />
        {!c.actif && <Badge label="Désactivé" tone="muted" icon="ban-outline" style={s.end} />}
      </View>
    </Card>
  );
}

const Gap = () => <View style={s.gap} />;

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl },
  head: { gap: sp.md, marginBottom: sp.md },
  gap: { height: sp.sm },
  row: { gap: sp.md },
  mid: { gap: sp.xxs },
  side: { gap: sp.xs },
  end: { alignSelf: 'flex-end' },
  off: { opacity: 0.5 },
});
