import { Ionicons } from '@expo/vector-icons';
import { StyleSheet, Text, View } from 'react-native';
import { Badge } from '@/components/ui/Badge';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { C, gs, rad, sp, tone, txt } from '@/constants/theme';
import { CONVOC, rencontreDay } from '@/hooks/useEquipes';
import type { Convocation } from '@/types';
import { dayLabel } from '@/utils/fmt';

type Props = {
  c: Convocation;
  busy: number | null;
  onAnswer: (joueurId: number, statut: 'confirme' | 'decline') => void;
  onOpen: () => void;
};

export function ConvocCard({ c, busy, onAnswer, onOpen }: Props) {
  const many = c.mes.length > 1;
  return (
    <Card elevated onPress={onOpen} style={s.card}>
      <View style={[gs.row, s.top]}>
        <View style={[gs.center, s.tile]}>
          <Ionicons name="people-circle-outline" size={20} color={tone.primary.fg} />
        </View>
        <View style={gs.fill}>
          <Text style={txt.caption}>Convocation · {c.equipe}</Text>
          <Text style={txt.body} numberOfLines={1}>
            J{c.journee} {c.domicile ? 'contre' : 'à'} {c.adversaire}
          </Text>
          <Text style={[txt.sub, txt.num]}>
            {dayLabel(rencontreDay(c))}
            {c.heure ? ` à ${c.heure}` : ''} · {c.domicile ? 'domicile' : 'extérieur'}
          </Text>
        </View>
      </View>
      {c.mes.map(m => {
        const st = CONVOC[m.statut];
        return (
          <View key={m.joueur_id} style={s.who}>
            <View style={[gs.row, s.line]}>
              {many && (
                <Text style={[txt.body, gs.fill]} numberOfLines={1}>
                  {m.prenom}
                </Text>
              )}
              <Badge label={st.label} tone={st.tone} icon={st.icon} />
            </View>
            <View style={[gs.row, s.acts]}>
              {m.statut !== 'confirme' && (
                <Btn
                  label={m.statut === 'decline' ? 'Finalement présent' : 'Je serai là'}
                  size="sm"
                  icon="checkmark"
                  isLoad={busy === m.joueur_id}
                  onPress={() => onAnswer(m.joueur_id, 'confirme')}
                  style={gs.fill}
                />
              )}
              {m.statut !== 'decline' && (
                <Btn
                  label="Je ne peux pas"
                  size="sm"
                  variant="secondary"
                  onPress={() => onAnswer(m.joueur_id, 'decline')}
                  style={gs.fill}
                />
              )}
            </View>
          </View>
        );
      })}
    </Card>
  );
}

const s = StyleSheet.create({
  card: { gap: sp.md },
  top: { gap: sp.md, alignItems: 'flex-start' },
  tile: { width: 36, height: 36, borderRadius: rad.sm, backgroundColor: tone.primary.bg },
  who: { gap: sp.sm, paddingTop: sp.md, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: C.border },
  line: { gap: sp.sm },
  acts: { gap: sp.sm },
});
