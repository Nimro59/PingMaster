import { StyleSheet, Text, View } from 'react-native';
import { Dot } from '@/components/ui/Badge';
import { C, gs, sp, txt } from '@/constants/theme';
import type { Srv } from '@/hooks/useServer';

const LOOK: Record<Exclude<Srv, 'on'>, { color: string; label: string }> = {
  wake: { color: C.live, label: 'Réveil du serveur, une minute au plus' },
  off: { color: C.danger, label: 'Hors ligne' },
};

// Under the club name: today's date, or what is wrong with the server.
export function ServerStatus({ srv, date }: { srv: Srv; date: string }) {
  if (srv === 'on') return <Text style={txt.sub}>{date}</Text>;
  const { color, label } = LOOK[srv];
  return (
    <View style={[gs.row, s.wrap]} accessibilityLiveRegion="polite">
      <Dot color={color} pulse={srv === 'wake'} />
      <Text style={[txt.sub, { color }]} numberOfLines={1}>
        {label}
      </Text>
    </View>
  );
}

const s = StyleSheet.create({
  wrap: { gap: sp.sm },
});
