import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { StyleSheet, Text, View } from 'react-native';
import { ConvocCard } from '@/components/equipes/ConvocCard';
import { Card } from '@/components/ui/Card';
import { Chip, Chips } from '@/components/ui/Chip';
import { gs, rad, sp, tone, txt } from '@/constants/theme';
import { DISPO, DISPOS, rencontreDay, useAnswer } from '@/hooks/useEquipes';
import type { Accueil, Dispo, MaRencontre } from '@/types';
import { dayLabel } from '@/utils/fmt';

type Props = { acc: Accueil | null; busy: number | null; onDispo: (joueurId: number, statut: Dispo) => void; reload: () => void };

// Home: the next call-up of my players; the next match of my teams, with my availability in one tap.
export function HomeChamp({ acc, busy, onDispo, reload }: Props) {
  const router = useRouter();
  const { busy: ans, answer } = useAnswer(reload);
  if (!acc) return null;
  const c = acc.convocation;
  const r = acc.rencontre;
  const open = (id: number) => router.push({ pathname: '/rencontre/[id]', params: { id: String(id) } });

  return (
    <>
      {!!c && <ConvocCard c={c} busy={ans} onAnswer={(jid, st) => answer(c.id, jid, st)} onOpen={() => open(c.id)} />}
      {!!r && r.id !== c?.id && <MatchCard r={r} busy={busy} onDispo={onDispo} onOpen={() => open(r.id)} />}
    </>
  );
}

type MatchProps = { r: MaRencontre; busy: number | null; onDispo: Props['onDispo']; onOpen: () => void };

function MatchCard({ r, busy, onDispo, onOpen }: MatchProps) {
  const many = r.mes.length > 1;
  return (
    <Card elevated onPress={onOpen} style={s.card}>
      <View style={[gs.row, s.top]}>
        <View style={[gs.center, s.tile]}>
          <Ionicons name="people-circle-outline" size={20} color={tone.accent.fg} />
        </View>
        <View style={gs.fill}>
          <Text style={txt.caption}>Prochaine rencontre · {r.equipe}</Text>
          <Text style={txt.body} numberOfLines={1}>
            J{r.journee} {r.domicile ? 'contre' : 'à'} {r.adversaire}
          </Text>
          <Text style={[txt.sub, txt.num]}>
            {dayLabel(rencontreDay(r))}
            {r.heure ? ` à ${r.heure}` : ''} · {r.domicile ? 'domicile' : 'extérieur'}
          </Text>
        </View>
      </View>
      {r.mes.map(m => (
        <View key={m.joueur_id} style={s.who}>
          <Text style={txt.sub}>{many ? `Dispo de ${m.prenom}` : m.dispo ? 'Ma dispo' : 'Ma dispo pour cette journée ?'}</Text>
          <Chips>
            {DISPOS.map(d => (
              <Chip
                key={d}
                label={DISPO[d].label}
                tint={tone[DISPO[d].tone]}
                isOn={m.dispo === d}
                onPress={() => busy === null && m.dispo !== d && onDispo(m.joueur_id, d)}
              />
            ))}
          </Chips>
        </View>
      ))}
    </Card>
  );
}

const s = StyleSheet.create({
  card: { gap: sp.md },
  top: { gap: sp.md, alignItems: 'flex-start' },
  tile: { width: 36, height: 36, borderRadius: rad.sm, backgroundColor: tone.accent.bg },
  who: { gap: sp.sm },
});
