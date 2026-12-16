import { StyleSheet, Text, View } from 'react-native';
import { Badge } from '@/components/ui/Badge';
import { Card } from '@/components/ui/Card';
import { C, gs, sp, txt } from '@/constants/theme';
import { RESULTAT, rencontreDay, scoreOf } from '@/hooks/useEquipes';
import type { EquipeVue } from '@/types';
import { dayLabel, placeLabel } from '@/utils/fmt';

type Props = { e: EquipeVue; onPress: () => void };

export const divLabel = (e: { division: string | null; poule: string | null }) =>
  [e.division, e.poule ? `poule ${e.poule}` : null].filter(Boolean).join(' · ') || 'Division à préciser';

export function EquipeCard({ e, onPress }: Props) {
  const { bilan: b, prochaine: p, derniere: d } = e;
  const res = d?.resultat ? RESULTAT[d.resultat] : null;
  const rang = e.fftt?.rang ?? e.rang;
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
        <View style={s.pts}>
          <Text style={[s.big, txt.num]}>{b.points}</Text>
          <Text style={[txt.sub, txt.num]}>{rang ? `${placeLabel(rang)} · pts` : 'pts'}</Text>
        </View>
      </View>
      <View style={[gs.row, s.chips]}>
        {e.capitaine_moi && <Badge label="Capitaine" tone="accent" icon="star-outline" />}
        {e.mienne && <Badge label="Mon équipe" tone="primary" icon="person-outline" />}
        <Text style={[txt.sub, txt.num]}>
          {b.joues ? `${b.victoires} V · ${b.nuls} N · ${b.defaites} D` : 'Aucune rencontre jouée'}
        </Text>
      </View>
      {(!!p || !!res) && (
        <View style={s.foot}>
          {!!res && d && (
            <Text style={[txt.sub, txt.num]} numberOfLines={1}>
              Dernière : {res.label.toLowerCase()}
              {scoreOf(d) ? ` ${scoreOf(d)}` : ''} contre {d.adversaire}
            </Text>
          )}
          {!!p && (
            <Text style={[txt.body, txt.num]} numberOfLines={1}>
              J{p.journee} · {dayLabel(rencontreDay(p))}
              {p.issue === 'exempt' ? ' · exempt' : ` · ${p.domicile ? 'contre' : 'à'} ${p.adversaire}`}
            </Text>
          )}
        </View>
      )}
    </Card>
  );
}

const s = StyleSheet.create({
  card: { gap: sp.md },
  top: { gap: sp.md },
  pts: { alignItems: 'flex-end' },
  big: { color: C.textMain, fontSize: 24, fontWeight: '800' },
  chips: { gap: sp.sm, flexWrap: 'wrap' },
  foot: { gap: sp.xxs, paddingTop: sp.md, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: C.border },
});
