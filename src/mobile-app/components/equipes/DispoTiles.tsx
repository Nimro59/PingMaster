import { Ionicons } from '@expo/vector-icons';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { C, gs, rad, sp, tone } from '@/constants/theme';
import { DISPO, DISPOS } from '@/hooks/useEquipes';
import type { Dispo, IconName } from '@/types';
import { hap } from '@/utils/hap';

type Props = { value: Dispo | null; onPick: (d: Dispo) => void; isBusy?: boolean; label?: string };

// The four answers side by side, always in the same place: one tap, wherever availability is asked.
export function DispoTiles({ value, onPick, isBusy, label = 'Disponibilité' }: Props) {
  return (
    <View style={[gs.row, s.tiles, isBusy && s.busy]} accessibilityRole="radiogroup" accessibilityLabel={label}>
      {DISPOS.map(d => {
        const { court, label: nom, icon, tone: t } = DISPO[d];
        const isOn = value === d;
        const { fg, bg } = tone[t];
        return (
          <Pressable
            key={d}
            onPress={() => {
              if (isBusy) return;
              hap.tap();
              onPick(d);
            }}
            accessibilityRole="radio"
            accessibilityLabel={nom}
            accessibilityState={{ checked: isOn, busy: !!isBusy }}
            style={({ pressed }) => [gs.center, gs.fill, s.tile, pressed && s.pressed, isOn && { backgroundColor: bg, borderColor: fg }]}
          >
            <Ionicons name={isOn ? icon : (`${icon}-outline` as IconName)} size={20} color={isOn ? fg : C.textMuted} />
            <Text style={[s.txt, isOn && { color: fg }]} numberOfLines={1}>
              {court}
            </Text>
          </Pressable>
        );
      })}
    </View>
  );
}

const s = StyleSheet.create({
  tiles: { gap: 6 },
  busy: { opacity: 0.5 },
  tile: { gap: sp.xxs, height: 56, borderRadius: rad.md, borderWidth: 1, borderColor: C.border },
  pressed: { backgroundColor: C.bgElevated },
  txt: { color: C.textSub, fontSize: 13, lineHeight: 17, fontWeight: '600' },
});
