import { useEffect, useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Chip, Chips } from '@/components/ui/Chip';
import { Sheet } from '@/components/ui/Sheet';
import { sp } from '@/constants/theme';

type Props = { visible: boolean; rang: number | null; onSave: (rang: number | null) => Promise<boolean>; onClose: () => void };

// Typed by hand from the league's standings, until FFTT data is available.
export function RangSheet({ visible, rang, onSave, onClose }: Props) {
  const [val, setVal] = useState<number | null>(null);
  const [isLoad, setLoad] = useState(false);

  useEffect(() => {
    if (visible) setVal(rang);
  }, [visible, rang]);

  const save = async () => {
    setLoad(true);
    const ok = await onSave(val);
    setLoad(false);
    if (ok) onClose();
  };

  return (
    <Sheet visible={visible} onClose={onClose} title="Classement de la poule" sub="Saisi d’après le site de la ligue ou du comité">
      <View style={s.body}>
        <Chips>
          <Chip label="Non renseigné" isDot={false} isOn={val === null} onPress={() => setVal(null)} />
          {Array.from({ length: 10 }, (_, i) => i + 1).map(n => (
            <Chip key={n} label={`${n}e`} isDot={false} isOn={val === n} onPress={() => setVal(n)} />
          ))}
        </Chips>
        <Btn label="Enregistrer" icon="checkmark" size="lg" isLoad={isLoad} onPress={save} />
      </View>
    </Sheet>
  );
}

const s = StyleSheet.create({ body: { gap: sp.lg } });
