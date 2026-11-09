import type { ReactElement } from 'react';
import { FlatList, RefreshControlProps, StyleSheet, Text, View } from 'react-native';
import { AddBar } from '@/components/tournoi/AddBar';
import { Avatar } from '@/components/ui/Avatar';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Empty } from '@/components/ui/Empty';
import { C, gs, sp, txt } from '@/constants/theme';
import type { Joueur, Participant } from '@/types';
import { plural, ptsLabel } from '@/utils/fmt';

type Props = {
  parts: Participant[];
  isOpen: boolean;
  isOrga: boolean;
  isAdd: boolean;
  isGen: boolean;
  onMember: (j: Joueur) => Promise<boolean>;
  onGuest: (nom: string, pts: string) => Promise<boolean>;
  onLaunch: () => void;
  refresh: ReactElement<RefreshControlProps>;
};

export function Inscrits({ parts, isOpen, isOrga, isAdd, isGen, onMember, onGuest, onLaunch, refresh }: Props) {
  const isBar = isOpen && isOrga;
  return (
    <View style={gs.fill}>
      <FlatList
        data={parts}
        keyExtractor={p => String(p.id)}
        renderItem={({ item, index }) => <Row p={item} rank={index + 1} />}
        keyboardShouldPersistTaps="handled"
        keyboardDismissMode="on-drag"
        refreshControl={refresh}
        contentContainerStyle={[s.list, isBar && s.room]}
        ListHeaderComponent={
          <View style={s.head}>
            {isOpen && (
              <AddBar parts={parts} isOrga={isOrga} isLoad={isAdd} onMember={onMember} onGuest={onGuest} />
            )}
            {parts.length > 0 && (
              <View style={gs.between}>
                <Text style={[txt.caption, txt.num]}>{plural(parts.length, 'inscrit')}</Text>
                <Text style={txt.caption}>Points</Text>
              </View>
            )}
          </View>
        }
        ListEmptyComponent={
          <Empty
            icon="people-outline"
            title="Aucun inscrit"
            sub={isOpen && isOrga ? 'Ajoutez un membre du club ou un invité externe.' : undefined}
          />
        }
      />
      {isBar && (
        <View style={s.bar}>
          <Btn label="Lancer les poules" icon="play" size="lg" onPress={onLaunch} isLoad={isGen} />
        </View>
      )}
    </View>
  );
}

function Row({ p, rank }: { p: Participant; rank: number }) {
  // A member without points is registered with 0 starting points.
  const pts = p.points || null;
  return (
    <Card pad={sp.md} style={[gs.row, s.row]}>
      <Text style={[s.rank, txt.num]}>#{rank}</Text>
      <Avatar name={p.nom} size={36} />
      <Text style={[txt.body, gs.fill]} numberOfLines={1}>
        {p.nom}
      </Text>
      <Text style={[s.pts, txt.num, pts == null && s.nc]}>
        {ptsLabel(pts)}
        {pts != null && <Text style={s.unit}> pts</Text>}
      </Text>
    </Card>
  );
}

const s = StyleSheet.create({
  list: { padding: sp.lg, gap: sp.sm, paddingBottom: sp.xxl },
  room: { paddingBottom: 112 },
  head: { gap: sp.lg, marginBottom: sp.xs },
  row: { gap: sp.md },
  rank: { width: 36, color: C.textMuted, fontSize: 13, fontWeight: '700' },
  pts: { color: C.accent, fontSize: 15, fontWeight: '800' },
  unit: { color: C.textMuted, fontSize: 12, fontWeight: '600' },
  nc: { color: C.textMuted },
  bar: {
    position: 'absolute',
    left: 0,
    right: 0,
    bottom: 0,
    padding: sp.lg,
    backgroundColor: C.bgMain,
    borderTopWidth: 1,
    borderTopColor: C.divider,
  },
});
