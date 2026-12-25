import { useEffect, useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Input } from '@/components/ui/Input';
import { Sheet } from '@/components/ui/Sheet';
import { sp } from '@/constants/theme';

type Props = {
  visible: boolean;
  title: string;
  sub?: string;
  value: string;
  placeholder: string;
  max: number;
  onSave: (t: string) => void;
  onRemove?: () => void;
  onClose: () => void;
};

// One text of the notebook, to write or to correct.
export function TexteSheet({ visible, title, sub, value, placeholder, max, onSave, onRemove, onClose }: Props) {
  const [v, setV] = useState(value);
  useEffect(() => {
    if (visible) setV(value);
  }, [visible, value]);

  return (
    <Sheet visible={visible} onClose={onClose} title={title} sub={sub}>
      <View style={s.form}>
        <Input accessibilityLabel={title} placeholder={placeholder} value={v} onChangeText={setV} multiline maxLength={max} autoFocus />
        <Btn
          label="Enregistrer"
          disabled={v.trim() === value || (!!onRemove && !v.trim())}
          onPress={() => {
            onSave(v.trim());
            onClose();
          }}
        />
        {!!onRemove && <Btn label="Supprimer cette note" variant="ghost" onPress={onRemove} />}
      </View>
    </Sheet>
  );
}

const s = StyleSheet.create({ form: { gap: sp.md } });
