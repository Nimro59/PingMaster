import { memo } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { MEDAL } from '@/components/club/Podium';
import { Avatar } from '@/components/ui/Avatar';
import { Badge } from '@/components/ui/Badge';
import { Card } from '@/components/ui/Card';
import { C, rad, sp, tone, txt, type Tone } from '@/constants/theme';
import { assidTone, progTone, type Ranked, type Tri } from '@/hooks/useStats';
import { catLabel, deltaLabel, ptsLabel } from '@/utils/fmt';

type Props = {
  p: Ranked;
  tri: Tri;
  onPress: (p: Ranked) => void;
};

type Look = { main: string; t: Tone; sub: string | null; subTone?: Tone };

function lookOf(p: Ranked, tri: Tri): Look {
  const prog = p.progression == null ? null : deltaLabel(p.progression);
  if (tri === 'prog') {
    return { main: prog ?? '—', t: progTone(p.progression), sub: p.since ?? ptsLabel(p.points, true) };
  }
  if (tri === 'assid') {
    const a = p.assiduite;
    return a
      ? { main: `${a.pourcentage}%`, t: assidTone(a.pourcentage), sub: `${a.present}/${a.total} séances` }
      : { main: '—', t: 'muted', sub: null };
  }
  return {
    main: ptsLabel(p.points, true),
    t: 'primary',
    sub: prog,
    subTone: progTone(p.progression),
  };
}

export const PlayerRow = memo(function PlayerRow({ p, tri, onPress }: Props) {
  const { rank } = p;
  const rankColor = rank <= 3 ? tone[MEDAL[rank - 1]].fg : C.textMuted;
  const look = lookOf(p, tri);
  const meta = [catLabel(p.categorie), p.clt != null && `Clt ${p.clt}`].filter(Boolean).join(' · ');
  const assid = tri === 'assid' ? p.assiduite : null;

  return (
    <Card pad={sp.md} onPress={() => onPress(p)} style={s.row}>
      <Text style={[txt.body, s.rank, txt.num, { color: rankColor }]}>{rank}</Text>
      <Avatar name={`${p.prenom} ${p.nom}`} size={36} />
      <View style={s.mid}>
        <Text style={txt.body} numberOfLines={1}>
          {p.nom.toUpperCase()} {p.prenom}
        </Text>
        {!!meta && (
          <Text style={[txt.sub, s.line, s.muted, txt.num]} numberOfLines={1}>
            {meta}
          </Text>
        )}
      </View>
      <View style={s.side}>
        <Badge label={look.main} tone={look.t} style={s.badge} />
        {!!assid && (
          <View style={s.track}>
            <View style={[s.fill, { width: `${assid.pourcentage}%`, backgroundColor: tone[look.t].fg }]} />
          </View>
        )}
        {!!look.sub && (
          <Text
            style={[txt.sub, s.line, txt.num, { color: look.subTone ? tone[look.subTone].fg : C.textMuted }]}
            numberOfLines={1}
          >
            {look.sub}
          </Text>
        )}
      </View>
    </Card>
  );
});

const s = StyleSheet.create({
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: sp.md,
    minHeight: 72,
    marginBottom: sp.sm,
  },
  rank: { width: 24, textAlign: 'center', fontWeight: '800' },
  mid: { flex: 1, gap: sp.xs },
  muted: { color: C.textMuted },
  side: { minWidth: 88, alignItems: 'flex-end', gap: sp.xs },
  badge: { alignSelf: 'flex-end' },
  line: { fontSize: 12, lineHeight: 14 },
  track: { width: 56, height: 4, borderRadius: rad.full, backgroundColor: C.border, overflow: 'hidden' },
  fill: { height: '100%', borderRadius: rad.full },
});
