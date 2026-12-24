import { Ionicons } from '@expo/vector-icons';
import { StyleSheet, Text, View } from 'react-native';
import { Card } from '@/components/ui/Card';
import { Notice } from '@/components/ui/Notice';
import { C, gs, sp, txt } from '@/constants/theme';
import type { Alerte } from '@/types';
import { typo } from '@/utils/fmt';

// Regulatory checks are warnings for the captain, never a block (rules validated by the club's JA1).
export function AlertesBox({ alertes }: { alertes: Alerte[] | null }) {
  if (alertes === null) return null;
  if (!alertes.length) {
    return <Notice text="Aucun avertissement réglementaire." tone="success" icon="shield-checkmark-outline" />;
  }
  return (
    <Card style={s.box}>
      {alertes.map((a, i) => {
        const hot = a.niveau === 'alerte';
        return (
          <View key={`${a.code}-${a.joueur_id ?? 'e'}-${i}`} style={[gs.row, s.line]}>
            <Ionicons name={hot ? 'warning' : 'information-circle-outline'} size={18} color={hot ? C.live : C.textMuted} />
            <Text style={[txt.sub, txt.para, gs.fill, hot && s.hot]}>{typo(a.message)}</Text>
          </View>
        );
      })}
    </Card>
  );
}

const s = StyleSheet.create({
  box: { gap: sp.md },
  line: { gap: sp.sm, alignItems: 'flex-start' },
  hot: { color: C.textMain },
});
