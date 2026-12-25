import { Ionicons } from '@expo/vector-icons';
import { FlatList, StyleSheet, View } from 'react-native';
import { ExerciceRow } from '@/components/exercices/ExerciceRow';
import { Btn } from '@/components/ui/Btn';
import { Chip, ChipBar } from '@/components/ui/Chip';
import { edge } from '@/components/ui/Group';
import { Sheet } from '@/components/ui/Sheet';
import type { Exercice } from '@/constants/exercices';
import { C, sp } from '@/constants/theme';
import { exercicesText, FILTRES, useFiltre, useMaMain } from '@/hooks/useExercices';

type Props = { visible: boolean; cles: (string | null)[]; onToggle: (e: Exercice) => void; onClose: () => void };

// Coach: the library again, to tick.
export function ChoixExercices({ visible, cles, onToggle, onClose }: Props) {
  const { f, setF, list } = useFiltre();
  const { isGaucher } = useMaMain();
  const n = cles.filter(Boolean).length;

  return (
    <Sheet visible={visible} onClose={onClose} full title="Choisir des exercices">
      <View style={s.wrap}>
        <ChipBar>
          {FILTRES.map(x => (
            <Chip key={x.key} label={x.label} isDot={false} isOn={f === x.key} onPress={() => setF(x.key)} />
          ))}
        </ChipBar>
        <FlatList
          key={f}
          data={list}
          extraData={cles}
          keyExtractor={e => e.cle}
          removeClippedSubviews={false}
          style={s.list}
          renderItem={({ item: e, index }) => {
            const isOn = cles.includes(e.cle);
            return (
              <View style={edge(index, list.length)}>
                <ExerciceRow
                  e={e}
                  isGaucher={isGaucher}
                  isOn={isOn}
                  right={<Ionicons name={isOn ? 'checkbox' : 'square-outline'} size={24} color={isOn ? C.success : C.textMuted} />}
                  onPress={() => onToggle(e)}
                />
              </View>
            );
          }}
        />
        <Btn label={n ? `Garder ${exercicesText(n)}` : 'Fermer'} onPress={onClose} />
      </View>
    </Sheet>
  );
}

const s = StyleSheet.create({
  wrap: { flex: 1, gap: sp.md },
  list: { flex: 1 },
});
