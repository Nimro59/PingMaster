import { useEffect, useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Chip, Chips } from '@/components/ui/Chip';
import { Input } from '@/components/ui/Input';
import { Sheet } from '@/components/ui/Sheet';
import { sp } from '@/constants/theme';
import type { LigneProgramme } from '@/types';

const IDEES = ['Échauffement', 'Panier de balles', 'Matchs libres', 'Étirements'];

type Props = { visible: boolean; onAdd: (x: LigneProgramme) => void; onClose: () => void };

// Coach: what is not a drill of the library.
export function AutreSheet({ visible, onAdd, onClose }: Props) {
  const [nom, setNom] = useState('');
  useEffect(() => {
    if (visible) setNom('');
  }, [visible]);

  const add = (n: string) => {
    onAdd({ cle: null, nom: n, minutes: 10 });
    onClose();
  };

  return (
    <Sheet visible={visible} onClose={onClose} title="Ajouter autre chose">
      <View style={s.form}>
        <Chips>
          {IDEES.map(x => (
            <Chip key={x} label={x} isDot={false} isOn={false} onPress={() => add(x)} />
          ))}
        </Chips>
        <Input label="Ou écris-le" placeholder="Services à deux, relais par équipe…" value={nom} onChangeText={setNom} maxLength={80} />
        <Btn label="Ajouter" disabled={!nom.trim()} onPress={() => add(nom.trim())} />
      </View>
    </Sheet>
  );
}

const s = StyleSheet.create({ form: { gap: sp.lg } });
