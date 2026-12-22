import { StyleSheet, Text, View } from 'react-native';
import { BilanEquipe, egaliteTxt } from '@/components/equipes/Bilan';
import { Badge } from '@/components/ui/Badge';
import { Card } from '@/components/ui/Card';
import { C, gs, sp, tone, txt } from '@/constants/theme';
import { RESULTAT, rencontreDay, scoreOf } from '@/hooks/useEquipes';
import type { EquipeVue } from '@/types';
import { dayLabel } from '@/utils/fmt';

type Props = { e: EquipeVue; onPress: () => void };

export const divLabel = (e: { division: string | null; poule: string | null }) =>
  [e.division, e.poule ? `poule ${e.poule}` : null].filter(Boolean).join(', ') || 'Division à préciser';

export function EquipeCard({ e, onPress }: Props) {
  const { bilan: b, prochaine: p, derniere: d } = e;
  const res = d?.resultat ? RESULTAT[d.resultat] : null;
  const egalite = egaliteTxt(e.fftt);
  return (
    <Card onPress={onPress} style={s.card}>
      <View style={[gs.row, s.top]}>
        <View style={gs.fill}>
          <Text style={txt.h2} numberOfLines={1}>
            {e.nom}
          </Text>
          <Text style={txt.sub} numberOfLines={1}>
            {divLabel(e)}
          </Text>
        </View>
        {(e.capitaine_moi || e.mienne) && <Badge label={e.capitaine_moi ? 'Capitaine' : 'Ton équipe'} tone="primary" />}
      </View>
      {b.joues || e.fftt?.rang ? (
        <BilanEquipe bilan={b} place={e.fftt} rang={e.rang} />
      ) : (
        <Text style={txt.sub}>Aucune rencontre jouée.</Text>
      )}
      {!!egalite && <Text style={[txt.sub, txt.num]}>{egalite}</Text>}
      {(!!p || !!res) && (
        <View style={s.foot}>
          {!!res && d && (
            <Text style={[txt.sub, txt.num]} numberOfLines={1}>
              <Text style={{ color: tone[res.tone].fg }}>{res.label}</Text>
              {scoreOf(d) ? ` ${scoreOf(d)}` : ''} contre {d.adversaire}
            </Text>
          )}
          {!!p && (
            <Text style={[txt.body, txt.num]} numberOfLines={1}>
              {dayLabel(rencontreDay(p))}, {p.issue === 'exempt' ? 'exempt' : `${p.domicile ? 'contre' : 'à'} ${p.adversaire}`}
            </Text>
          )}
        </View>
      )}
    </Card>
  );
}

const s = StyleSheet.create({
  card: { gap: sp.md },
  top: { gap: sp.md, alignItems: 'flex-start' },
  foot: { gap: sp.xxs, paddingTop: sp.md, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: C.border },
});
