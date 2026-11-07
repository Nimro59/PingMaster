import { ReactNode } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { Avatar } from '@/components/ui/Avatar';
import { Badge } from '@/components/ui/Badge';
import { gs, sp, txt, type Tone } from '@/constants/theme';
import type { IconName, Lien } from '@/types';

const STATUT: Record<Lien['statut'], { label: string; tone: Tone; icon: IconName }> = {
  en_attente: { label: 'En attente', tone: 'live', icon: 'hourglass-outline' },
  valide: { label: 'Validé', tone: 'success', icon: 'checkmark' },
  refuse: { label: 'Refusé', tone: 'danger', icon: 'close' },
};

const MINE: Record<Lien['lien'], string> = { moi: 'Moi', enfant: 'Mon enfant' };
const THEIRS: Record<Lien['lien'], string> = { moi: 'Lui-même', enfant: 'Son enfant' };

export function LienBadge({ statut }: { statut: Lien['statut'] }) {
  const st = STATUT[statut] ?? STATUT.en_attente;
  return <Badge label={st.label} tone={st.tone} icon={st.icon} />;
}

type Props = { l: Lien; isMine?: boolean; right?: ReactNode };

export function LienRow({ l, isMine = true, right }: Props) {
  const name = `${l.prenom} ${l.nom}`;
  return (
    <View style={[gs.row, s.row]}>
      <Avatar name={name} size={36} />
      <View style={[gs.fill, s.mid]}>
        <Text style={txt.body} numberOfLines={1}>
          {name}
        </Text>
        <View style={[gs.row, s.meta]}>
          <Text style={txt.sub}>{(isMine ? MINE : THEIRS)[l.lien]}</Text>
          <LienBadge statut={l.statut} />
        </View>
      </View>
      {right}
    </View>
  );
}

const s = StyleSheet.create({
  row: { gap: sp.md, minHeight: 60, paddingHorizontal: sp.lg, paddingVertical: sp.md },
  mid: { gap: sp.xs },
  meta: { gap: sp.sm, flexWrap: 'wrap' },
});
