import { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Input } from '@/components/ui/Input';
import { Sheet } from '@/components/ui/Sheet';
import { Toggle } from '@/components/ui/Toggle';
import { gs, sp, txt } from '@/constants/theme';
import type { RepriseBilan } from '@/types';
import { dmy, frToIso } from '@/utils/fmt';

type Props = {
  visible: boolean;
  bilan: RepriseBilan;
  isLoad: boolean;
  onOpen: (fin: string, mot: string, prevenir: boolean) => Promise<boolean>;
  onClose: () => void;
};

export function CampagneSheet({ visible, bilan, isLoad, onOpen, onClose }: Props) {
  const c = bilan.campagne;
  const [fin, setFin] = useState('');
  const [mot, setMot] = useState('');
  const [isPush, setPush] = useState(true);
  useEffect(() => {
    if (!visible) return;
    setFin(dmy(c?.fin ?? `${bilan.saison.slice(0, 4)}-06-30`));
    setMot(c?.mot ?? '');
    setPush(!c);
  }, [visible, c, bilan.saison]);
  const iso = frToIso(fin);

  const save = async () => {
    if (iso && (await onOpen(iso, mot.trim(), isPush))) onClose();
  };

  return (
    <Sheet visible={visible} onClose={onClose} title={c ? 'Date et message' : `Qui reprend en ${bilan.saison} ?`}>
      <View style={s.form}>
        <Input
          label="Répondre avant le"
          placeholder="JJ-MM-AAAA"
          value={fin}
          onChangeText={setFin}
          keyboardType="numbers-and-punctuation"
          maxLength={10}
          err={fin.length === 10 && !iso ? 'Cette date n’existe pas.' : null}
        />
        <Input
          label="Message (facultatif)"
          placeholder="Le club prépare la saison : dis-nous si tu reprends."
          value={mot}
          onChangeText={setMot}
          multiline
          maxLength={300}
        />
        <View style={[gs.row, s.push]}>
          <View style={gs.fill}>
            <Text style={txt.body}>Prévenir par une notification</Text>
            <Text style={txt.sub}>Ceux qui n’ont pas encore répondu</Text>
          </View>
          <Toggle value={isPush} label="Prévenir par une notification" onChange={setPush} />
        </View>
        <Btn label={c ? 'Enregistrer' : 'Demander au club'} isLoad={isLoad} disabled={!iso} onPress={save} />
      </View>
    </Sheet>
  );
}

const s = StyleSheet.create({
  form: { gap: sp.lg },
  push: { gap: sp.md },
});
