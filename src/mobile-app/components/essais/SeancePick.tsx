import { Ionicons } from '@expo/vector-icons';
import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { List } from '@/components/ui/Group';
import { C, gs, sp, txt } from '@/constants/theme';
import type { EssaiSeance } from '@/types';
import { dayLong, parseDay } from '@/utils/fmt';
import { hap } from '@/utils/hap';

const FIRST = 4;

type Props = { seances: EssaiSeance[]; value: number | null; onPick: (id: number) => void };

// The next sessions, one to choose; the later ones on demand.
export function SeancePick({ seances, value, onPick }: Props) {
  const [isAll, setAll] = useState(false);
  const shown = isAll ? seances : seances.slice(0, FIRST);

  return (
    <View style={s.wrap} accessibilityRole="radiogroup">
      <List isFull>
        {shown.map(x => {
          const isOn = x.id === value;
          const d = parseDay(x.date);
          return (
            <Pressable
              key={x.id}
              accessibilityRole="radio"
              aria-checked={isOn}
              onPress={() => {
                hap.tap();
                onPick(x.id);
              }}
              style={({ pressed }) => [gs.row, s.row, (isOn || pressed) && s.on]}
            >
              <Ionicons name={isOn ? 'radio-button-on' : 'radio-button-off'} size={22} color={isOn ? C.primary : C.textMuted} />
              <View style={gs.fill}>
                <Text style={txt.body}>{d ? dayLong(d) : x.date}</Text>
                <Text style={[txt.sub, txt.num]}>
                  {x.heure_debut}
                  {x.heure_fin ? ` à ${x.heure_fin}` : ''}
                  {x.nom ? `, ${x.nom}` : ''}
                </Text>
              </View>
            </Pressable>
          );
        })}
      </List>
      {!isAll && seances.length > FIRST && (
        <Btn label="Voir les séances suivantes" size="sm" variant="secondary" onPress={() => setAll(true)} />
      )}
    </View>
  );
}

const s = StyleSheet.create({
  wrap: { gap: sp.sm },
  row: { gap: sp.md, minHeight: 58, paddingHorizontal: sp.lg, paddingVertical: 10 },
  on: { backgroundColor: C.bgElevated },
});
