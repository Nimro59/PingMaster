import { Ionicons } from '@expo/vector-icons';
import { useMemo, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { BracketView } from '@/components/tournoi/BracketView';
import { Empty } from '@/components/ui/Empty';
import { Segmented, type SegOpt } from '@/components/ui/Segmented';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import { blocs, winnerOf } from '@/hooks/useTournoi';
import type { Match, Tableau } from '@/types';
import { placeLabel } from '@/utils/fmt';

type Key = Tableau['cle'];

type Props = {
  tableaux: Tableau[];
  isPlaces: boolean;
  onMatch?: (m: Match) => void;
};

const range = (a: number, b: number) => (a === b ? placeLabel(a) : `Places ${a} à ${b}`);

export function TableauView({ tableaux, isPlaces, onMatch }: Props) {
  const [cle, setCle] = useState<Key>('Tableau');
  const tb = tableaux.find(x => x.cle === cle) ?? tableaux[0];
  const list = useMemo(() => (tb ? blocs(tb) : []), [tb]);

  if (!tb || !list.length) {
    return <Empty icon="git-network-outline" title="Tableau indisponible" sub="Les tableaux naissent à la fin des poules." />;
  }

  const name = (x: Tableau) =>
    x.cle === 'Tableau' ? 'Tableau final' : isPlaces ? range(x.debut, x.fin) : 'Consolante';
  const opts: SegOpt<Key>[] = tableaux.map(x => ({ key: x.cle, label: name(x) }));
  const [main, ...rest] = list;
  const last = main.cols[main.cols.length - 1]?.matchs[0];
  const champ = last && last.taille === 2 ? winnerOf(last) : null;

  return (
    <View style={s.wrap}>
      {tableaux.length > 1 && <Segmented opts={opts} value={tb.cle} onChange={setCle} style={s.seg} />}
      {!!champ && (
        <View style={[gs.row, s.champ]}>
          <View style={[gs.center, s.cup]}>
            <Ionicons name="trophy" size={22} color={C.live} />
          </View>
          <View style={gs.fill}>
            <Text style={txt.caption}>
              {tb.cle === 'Tableau' ? 'Vainqueur du tournoi' : isPlaces ? placeLabel(tb.debut) : 'Vainqueur de la consolante'}
            </Text>
            <Text style={txt.h2} numberOfLines={1}>
              {champ}
            </Text>
          </View>
        </View>
      )}
      <Text style={[txt.caption, s.title]}>{name(tb)}</Text>
      <BracketView cols={main.cols} onMatch={onMatch} />
      {rest.map(b => (
        <View key={b.key} style={s.bloc}>
          <Text style={[txt.caption, s.title]}>{range(b.place, Math.min(b.place + b.size - 1, tb.fin))}</Text>
          <BracketView cols={b.cols} onMatch={onMatch} />
        </View>
      ))}
    </View>
  );
}

const s = StyleSheet.create({
  wrap: { gap: sp.md },
  seg: { marginHorizontal: sp.lg },
  champ: {
    gap: sp.md,
    marginHorizontal: sp.lg,
    padding: sp.lg,
    borderRadius: rad.lg,
    borderWidth: 1,
    borderColor: C.live,
    backgroundColor: C.liveMuted,
  },
  cup: { width: 44, height: 44, borderRadius: rad.full, backgroundColor: C.bgCard },
  title: { paddingHorizontal: sp.lg },
  bloc: { gap: sp.md, marginTop: sp.md },
});
