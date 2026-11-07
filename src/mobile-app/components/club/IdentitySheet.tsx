import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { Avatar } from '@/components/ui/Avatar';
import { Badge } from '@/components/ui/Badge';
import { Btn } from '@/components/ui/Btn';
import { Sheet } from '@/components/ui/Sheet';
import { C, gs, sp, txt } from '@/constants/theme';
import type { Lien } from '@/types';

type Props = {
  visible: boolean;
  liens: Lien[];
  isDone: (joueurId: number) => boolean;
  onCheck: (joueurId: number) => void;
  onClose: () => void;
};

export function IdentitySheet({ visible, liens, isDone, onCheck, onClose }: Props) {
  return (
    <Sheet visible={visible} onClose={onClose} title="Qui est là ?" sub="Pointe la présence de chaque licencié.">
      <ScrollView style={s.list} bounces={false}>
        {liens.map((l, i) => (
          <Row key={l.id} l={l} isFirst={i === 0} isDone={isDone(l.joueur_id)} onPress={() => onCheck(l.joueur_id)} />
        ))}
      </ScrollView>
      <Btn label="Terminer" variant="secondary" onPress={onClose} style={s.done} />
    </Sheet>
  );
}

type RowProps = { l: Lien; isFirst: boolean; isDone: boolean; onPress: () => void };

function Row({ l, isFirst, isDone, onPress }: RowProps) {
  const name = `${l.prenom} ${l.nom}`;
  return (
    <View style={[gs.row, s.row, !isFirst && s.sep]}>
      <Avatar name={name} />
      <View style={gs.fill}>
        <Text style={txt.body} numberOfLines={1}>
          {name}
        </Text>
        <Text style={txt.sub}>{l.lien === 'moi' ? 'Moi' : 'Enfant'}</Text>
      </View>
      {isDone ? (
        <Badge label="Présent" tone="success" icon="checkmark" />
      ) : (
        <Btn label="Je suis là" icon="finger-print" size="sm" onPress={onPress} />
      )}
    </View>
  );
}

const s = StyleSheet.create({
  list: { flexGrow: 0 },
  row: { gap: sp.md, minHeight: 64, paddingVertical: sp.sm },
  sep: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: C.border },
  done: { marginTop: sp.md },
});
