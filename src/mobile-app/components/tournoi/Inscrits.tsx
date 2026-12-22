import type { ReactElement } from 'react';
import { FlatList, RefreshControlProps, StyleSheet, Text, View } from 'react-native';
import { AddBar } from '@/components/tournoi/AddBar';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Empty } from '@/components/ui/Empty';
import { edge } from '@/components/ui/Group';
import { C, gs, sp, txt } from '@/constants/theme';
import { formatLabel, type Entry } from '@/hooks/useTournoi';
import type { Participant, Tournoi } from '@/types';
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
          <View style={edge(index, parts.length)}>
            <Row p={item} rank={index + 1} onRemove={canDel(item) ? () => onRemove(item) : undefined} />
          </View>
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
                <Text style={txt.h2}>{plural(parts.length, t.double ? 'paire' : 'inscrit')}</Text>
                <Text style={txt.sub}>Points de départ</Text>
              </View>
            )}
          </View>
        }
        ListEmptyComponent={
          <Empty
            icon="people-outline"
            title="Aucun inscrit"
            sub={isBar ? 'Ajoute un membre du club ou un invité.' : undefined}
          />
        }
      />
      {isBar && (
        <View style={s.bar}>
          <Btn label="Lancer les poules" size="lg" onPress={onLaunch} isLoad={isGen} disabled={parts.length < 2} />
        </View>
      )}
    </View>
  );
}

function Infos({ t }: { t: Tournoi }) {
  const when = whenLabel(t.jour, t.heure);
  const clot = t.cloture ? `Inscriptions jusqu’au ${dmy(t.cloture)} à ${t.cloture.slice(11, 16)}` : 'Inscriptions ouvertes';
  return (
    <Card style={s.infos}>
      {!!when && <Text style={[txt.h3, txt.num]}>{when}</Text>}
      <Text style={txt.sub}>{formatLabel(t)}</Text>
      {t.status === 'inscription' && <Text style={[txt.sub, txt.num]}>{t.ouvert ? clot : 'Inscriptions closes'}</Text>}
      {!!t.description && <Text style={[txt.body, txt.para, s.desc]}>{t.description}</Text>}
    </Card>
  );
}

function Row({ p, rank, onRemove }: { p: Participant; rank: number; onRemove?: () => void }) {
  return (
    <View style={[gs.row, s.row, p.moi && s.mine]}>
      <Text style={[txt.h3, txt.num, s.rank]}>{rank}</Text>
      <Text style={[txt.body, gs.fill]} numberOfLines={2}>
        {p.nom}
      </Text>
      {/* A member without points is registered with 0 starting points. */}
      <Text style={[txt.body, txt.num]}>{ptsLabel(p.points || null)}</Text>
      {!!onRemove && <IconBtn icon="close" size={32} onPress={onRemove} label={`Retirer ${p.nom}`} />}
    </View>
  );
}

const s = StyleSheet.create({
  list: { padding: sp.lg, paddingTop: 0, paddingBottom: sp.xxl },
  room: { paddingBottom: 112 },
  head: { gap: sp.xl, marginBottom: 10 },
  infos: { gap: sp.xxs },
  desc: { marginTop: sp.sm },
  row: { gap: sp.md, minHeight: 52, paddingHorizontal: sp.lg, paddingVertical: sp.sm },
  mine: { backgroundColor: C.primaryMuted },
  rank: { width: 26, color: C.textSub },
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
