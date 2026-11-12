import { Ionicons } from '@expo/vector-icons';
import type { ReactElement } from 'react';
import { FlatList, RefreshControlProps, StyleSheet, Text, View } from 'react-native';
import { AddBar } from '@/components/tournoi/AddBar';
import { Avatar } from '@/components/ui/Avatar';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Empty } from '@/components/ui/Empty';
import { C, gs, sp, txt } from '@/constants/theme';
import { formatLabel, type Entry } from '@/hooks/useTournoi';
import type { IconName, Participant, Tournoi } from '@/types';
import { dmy, plural, ptsLabel, whenLabel } from '@/utils/fmt';

type Props = {
  t: Tournoi;
  parts: Participant[];
  isOrga: boolean;
  isAdd: boolean;
  isGen: boolean;
  onAdd: (e: Entry) => Promise<boolean>;
  onRemove: (p: Participant) => void;
  onLaunch: () => void;
  refresh: ReactElement<RefreshControlProps>;
};

export function Inscrits({ t, parts, isOrga, isAdd, isGen, onAdd, onRemove, onLaunch, refresh }: Props) {
  const isOpen = t.status === 'inscription';
  const isBar = isOpen && isOrga;
  const canAdd = isOpen && (isOrga || t.ouvert);
  const canDel = (p: Participant) => isOpen && (isOrga || (p.moi && t.ouvert));
  return (
    <View style={gs.fill}>
      <FlatList
        data={parts}
        keyExtractor={p => String(p.id)}
        renderItem={({ item, index }) => (
          <Row p={item} rank={index + 1} onRemove={canDel(item) ? () => onRemove(item) : undefined} />
        )}
        keyboardShouldPersistTaps="handled"
        keyboardDismissMode="on-drag"
        refreshControl={refresh}
        contentContainerStyle={[s.list, isBar && s.room]}
        ListHeaderComponent={
          <View style={s.head}>
            <Infos t={t} />
            {canAdd && <AddBar parts={parts} isOrga={isOrga} isDouble={t.double} isLoad={isAdd} onAdd={onAdd} />}
            {parts.length > 0 && (
              <View style={gs.between}>
                <Text style={[txt.caption, txt.num]}>{plural(parts.length, t.double ? 'paire' : 'inscrit')}</Text>
                <Text style={txt.caption}>Points</Text>
              </View>
            )}
          </View>
        }
        ListEmptyComponent={
          <Empty
            icon="people-outline"
            title="Aucun inscrit"
            sub={isBar ? 'Ajoutez un membre du club ou un invité externe.' : undefined}
          />
        }
      />
      {isBar && (
        <View style={s.bar}>
          <Btn label="Lancer les poules" icon="play" size="lg" onPress={onLaunch} isLoad={isGen} disabled={parts.length < 2} />
        </View>
      )}
    </View>
  );
}

function Infos({ t }: { t: Tournoi }) {
  const when = whenLabel(t.jour, t.heure);
  const clot = t.cloture ? `Inscriptions jusqu’au ${dmy(t.cloture)} à ${t.cloture.slice(11, 16)}` : null;
  const lines: [IconName, string][] = [
    ...(when ? [['calendar-outline', when] as [IconName, string]] : []),
    ['options-outline', formatLabel(t)],
    ...(t.status === 'inscription'
      ? [['time-outline', t.ouvert ? clot ?? 'Inscriptions ouvertes' : 'Inscriptions closes'] as [IconName, string]]
      : []),
  ];
  return (
    <Card style={s.infos}>
      {lines.map(([icon, label]) => (
        <View key={label} style={[gs.row, s.line]}>
          <Ionicons name={icon} size={16} color={C.textSub} />
          <Text style={[txt.sub, gs.fill]}>{label}</Text>
        </View>
      ))}
      {!!t.description && <Text style={[txt.body, txt.para]}>{t.description}</Text>}
    </Card>
  );
}

function Row({ p, rank, onRemove }: { p: Participant; rank: number; onRemove?: () => void }) {
  // A member without points is registered with 0 starting points.
  const pts = p.points || null;
  return (
    <Card pad={sp.md} style={[gs.row, s.row, p.moi && s.mine]}>
      <Text style={[s.rank, txt.num]}>#{rank}</Text>
      <Avatar name={p.nom} size={36} />
      <Text style={[txt.body, gs.fill]} numberOfLines={2}>
        {p.nom}
      </Text>
      <Text style={[s.pts, txt.num, pts == null && s.nc]}>
        {ptsLabel(pts)}
        {pts != null && <Text style={s.unit}> pts</Text>}
      </Text>
      {!!onRemove && <IconBtn icon="close" size={32} onPress={onRemove} label={`Retirer ${p.nom}`} />}
    </Card>
  );
}

const s = StyleSheet.create({
  list: { padding: sp.lg, gap: sp.sm, paddingBottom: sp.xxl },
  room: { paddingBottom: 112 },
  head: { gap: sp.lg, marginBottom: sp.xs },
  infos: { gap: sp.sm },
  line: { gap: sp.sm },
  row: { gap: sp.md },
  mine: { borderColor: C.primary },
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
