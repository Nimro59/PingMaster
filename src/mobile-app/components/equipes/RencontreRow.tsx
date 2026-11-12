import { StyleSheet, Text, View } from 'react-native';
import { Badge } from '@/components/ui/Badge';
import { Card } from '@/components/ui/Card';
import { C, gs, rad, sp, tone, txt } from '@/constants/theme';
import { lieuLabel, rencontreDay, RESULTAT, scoreOf } from '@/hooks/useEquipes';
import type { Rencontre } from '@/types';
import { monthShort } from '@/utils/fmt';

const JOUR = ['dim.', 'lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.'];

type Props = { r: Rencontre; equipe?: string; onPress?: () => void };

export function RencontreRow({ r, equipe, onPress }: Props) {
  const d = rencontreDay(r);
  const res = r.resultat ? RESULTAT[r.resultat] : null;
  const score = scoreOf(r);
  const isExempt = r.issue === 'exempt';
  return (
    <Card onPress={onPress} style={[gs.row, s.card]}>
      <View style={s.date}>
        <Text style={s.wd}>{JOUR[d.getDay()]}</Text>
        <Text style={[s.day, txt.num]}>{d.getDate()}</Text>
        <Text style={s.wd}>{monthShort(d)}</Text>
      </View>
      <View style={[gs.fill, s.mid]}>
        <Text style={txt.caption}>
          J{r.journee} · {lieuLabel(r)}
          {r.heure && !isExempt ? ` · ${r.heure}` : ''}
        </Text>
        <Text style={txt.body} numberOfLines={1}>
          {equipe ? `${equipe} – ${r.adversaire}` : r.adversaire}
        </Text>
        {!res && (r.statut === 'reportee' || r.publiee) && (
          <View style={[gs.row, s.chips]}>
            {r.statut === 'reportee' && <Badge label="Reportée" tone="live" icon="time-outline" />}
            {r.publiee && r.statut !== 'reportee' && <Badge label="Compo publiée" tone="primary" icon="people-outline" />}
          </View>
        )}
      </View>
      {!!res && (
        <View style={s.res}>
          <Text style={[s.score, txt.num, { color: tone[res.tone].fg }]}>{score ?? (r.resultat === 'nul' ? '=' : '·')}</Text>
          <Text style={[s.resTxt, { color: tone[res.tone].fg }]} numberOfLines={1}>
            {res.label}
          </Text>
        </View>
      )}
    </Card>
  );
}

const s = StyleSheet.create({
  card: { gap: sp.md },
  date: { width: 52, paddingVertical: sp.sm, borderRadius: rad.md, alignItems: 'center', backgroundColor: C.bgElevated },
  wd: { color: C.textSub, fontSize: 11, fontWeight: '700', textTransform: 'uppercase' },
  day: { color: C.textMain, fontSize: 22, fontWeight: '800' },
  mid: { gap: sp.xxs },
  chips: { gap: sp.xs, marginTop: sp.xs },
  res: { alignItems: 'flex-end', maxWidth: 110 },
  score: { fontSize: 20, fontWeight: '800' },
  resTxt: { fontSize: 11, fontWeight: '700' },
});
