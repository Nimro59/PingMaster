import { useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Row } from '@/components/ui/Group';
import { Input } from '@/components/ui/Input';
import { Sheet } from '@/components/ui/Sheet';
import { Toggle } from '@/components/ui/Toggle';
import { sp } from '@/constants/theme';

type Props = { visible: boolean; onClose: () => void; onConfirm: (motif: string, prevenir: boolean) => Promise<boolean> };

export function AnnulSheet({ visible, onClose, onConfirm }: Props) {
  const [motif, setMotif] = useState('');
  const [prevenir, setPrevenir] = useState(true);
  const [isLoad, setLoad] = useState(false);

  const go = async () => {
    setLoad(true);
    const ok = await onConfirm(motif, prevenir);
    setLoad(false);
    if (!ok) return;
    setMotif('');
    onClose();
  };

  return (
    <Sheet visible={visible} onClose={onClose} title="Annuler la séance" sub="Le motif s’affiche dans l’app, pas dans la notification.">
      <View style={s.body}>
        <Input label="Motif (facultatif)" placeholder="Salle indisponible…" value={motif} onChangeText={setMotif} maxLength={200} />
        <Row
          icon="notifications-outline"
          t="primary"
          label="Prévenir le groupe"
          sub="Notification aux joueurs et aux parents"
          right={<Toggle value={prevenir} onChange={setPrevenir} label="Prévenir le groupe" />}
        />
        <Btn label="Annuler la séance" icon="close-circle-outline" variant="danger" size="lg" isLoad={isLoad} onPress={go} />
      </View>
    </Sheet>
  );
}

const s = StyleSheet.create({
  body: { gap: sp.lg },
});
