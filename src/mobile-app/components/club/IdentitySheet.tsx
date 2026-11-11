import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { Avatar } from '@/components/ui/Avatar';
import { Badge } from '@/components/ui/Badge';
import { Btn } from '@/components/ui/Btn';
import { Sheet } from '@/components/ui/Sheet';
import { C, gs, sp, txt } from '@/constants/theme';
import { STATUT } from '@/hooks/useSeances';
import type { MonPointage } from '@/types';

type Props = {
  visible: boolean;
  mes: MonPointage[];
  busy: number | null;
  onCheck: (joueurId: number) => void;
  onClose: () => void;
};

export function IdentitySheet({ visible, mes, busy, onCheck, onClose }: Props) {
  return (
    <Sheet visible={visible} onClose={onClose} title="Qui est là ?" sub="Pointe la présence de chaque licencié.">
      <ScrollView style={s.list} bounces={false}>
        {mes.map((m, i) => (
          <Row key={m.joueur_id} m={m} isFirst={i === 0} isBusy={busy === m.joueur_id} onPress={() => onCheck(m.joueur_id)} />
        ))}
      </ScrollView>
      <Btn label="Terminer" variant="secondary" onPress={onClose} style={s.done} />
    </Sheet>
  );
}

type RowProps = { m: MonPointage; isFirst: boolean; isBusy: boolean; onPress: () => void };

function Row({ m, isFirst, isBusy, onPress }: RowProps) {
  const name = `${m.prenom} ${m.nom}`;
  const st = m.statut ? STATUT[m.statut] : null;
  return (
    <View style={[gs.row, s.row, !isFirst && s.sep]}>
      <Avatar name={name} />
      <View style={gs.fill}>
        <Text style={txt.body} numberOfLines={1}>
          {name}
        </Text>
        <Text style={txt.sub}>{st ? st.label : 'Pas encore de réponse'}</Text>
      </View>
      {m.statut === 'present' || m.par_encadrement ? (
        st && <Badge label={st.label} tone={st.tone} icon={st.icon} />
      ) : (
        <Btn label="Je suis là" icon="finger-print" size="sm" isLoad={isBusy} onPress={onPress} />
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
