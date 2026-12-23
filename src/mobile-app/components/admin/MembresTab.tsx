import { useState } from 'react';
import { FlatList, StyleSheet, Text, View } from 'react-native';
import { MembreSheet } from '@/components/admin/MembreSheet';
import { RoleBadge } from '@/components/club/RoleBadge';
import { Badge } from '@/components/ui/Badge';
import { Empty } from '@/components/ui/Empty';
import { edge } from '@/components/ui/Group';
import { LoadState } from '@/components/ui/LoadState';
import { Notice } from '@/components/ui/Notice';
import { PersonRow } from '@/components/ui/PersonRow';
import { pull } from '@/components/ui/Pull';
import { SearchInput } from '@/components/ui/SearchInput';
import { sp, txt } from '@/constants/theme';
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
        removeClippedSubviews={false}
        renderItem={({ item, index }) => (
          <View style={edge(index, m.rows.length)}>
            <CompteRow c={item} isMe={item.id === m.meId} onPress={() => setSel(item.id)} />
          </View>
        )}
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
              <Text style={[txt.sub, txt.num]}>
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
        tmp={sel && m.tmp?.id === sel.id ? m.tmp : null}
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
  const right = c.actif ? c.role !== 'membre' && <RoleBadge role={c.role} /> : <Badge label="Désactivé" tone="danger" />;
  return <PersonRow name={isMe ? `${name} (toi)` : name} sub={c.email} right={right} onPress={onPress} />;
}

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl },
  head: { gap: sp.md, marginBottom: sp.md },
});
