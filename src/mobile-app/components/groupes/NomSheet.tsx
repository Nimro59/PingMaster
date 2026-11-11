import { useEffect, useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Input } from '@/components/ui/Input';
import { Sheet } from '@/components/ui/Sheet';
import { sp } from '@/constants/theme';

type Props = {
  visible: boolean;
  nom: string;
  onSave: (nom: string) => Promise<boolean>;
  onDelete?: () => void;
  onClose: () => void;
};

export function NomSheet({ visible, nom, onSave, onDelete, onClose }: Props) {
  const [val, setVal] = useState(nom);
  const [isLoad, setLoad] = useState(false);

  useEffect(() => {
    if (visible) setVal(nom);
  }, [visible, nom]);

  const save = async () => {
    setLoad(true);
    const ok = await onSave(val.trim());
    setLoad(false);
    if (ok) onClose();
  };

  return (
    <Sheet visible={visible} onClose={onClose} title={nom ? 'Renommer le groupe' : 'Nouveau groupe'}>
      <View style={s.body}>
        <Input
          label="Nom"
          placeholder="Jeunes, Adultes compétition, Loisirs…"
          value={val}
          onChangeText={setVal}
          maxLength={60}
          autoFocus
        />
        <Btn label="Enregistrer" icon="checkmark" size="lg" isLoad={isLoad} disabled={!val.trim()} onPress={save} />
        {!!onDelete && <Btn label="Supprimer le groupe" icon="trash-outline" variant="ghost" onPress={onDelete} />}
      </View>
    </Sheet>
  );
}

const s = StyleSheet.create({
  body: { gap: sp.lg },
});
