import { useEffect, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Chip, Chips } from '@/components/ui/Chip';
import { Input } from '@/components/ui/Input';
import { Notice } from '@/components/ui/Notice';
import { Sheet } from '@/components/ui/Sheet';
import { gs, sp, txt } from '@/constants/theme';
import type { CovoitForm } from '@/hooks/useEquipes';
import { isHeure } from '@/utils/fmt';

type Props = { visible: boolean; onSave: (f: CovoitForm) => Promise<boolean>; onClose: () => void };

export function CovoitSheet({ visible, onSave, onClose }: Props) {
  const [places, setPlaces] = useState(3);
  const [heure, setHeure] = useState('');
  const [lieu, setLieu] = useState('');
  const [mot, setMot] = useState('');
  const [isLoad, setLoad] = useState(false);

  useEffect(() => {
    if (!visible) return;
    setPlaces(3);
    setHeure('');
    setLieu('');
    setMot('');
  }, [visible]);

  const err = heure && !isHeure(heure) ? 'Heure au format HH:MM.' : null;

  const save = async () => {
    setLoad(true);
    const ok = await onSave({
      places,
      depart_heure: heure || null,
      depart_lieu: lieu.trim() || null,
      commentaire: mot.trim() || null,
    });
    setLoad(false);
    if (ok) onClose();
  };

  return (
    <Sheet visible={visible} onClose={onClose} title="Je propose ma voiture" sub="Visible des convoqués, de leurs parents et du capitaine">
      <ScrollView contentContainerStyle={s.body} keyboardShouldPersistTaps="handled" bounces={false}>
        <View>
          <Text style={[txt.caption, s.label]}>Places libres</Text>
          <Chips>
            {[1, 2, 3, 4, 5, 6].map(n => (
              <Chip key={n} label={String(n)} isDot={false} isOn={places === n} onPress={() => setPlaces(n)} />
            ))}
          </Chips>
        </View>
        <View style={[gs.row, s.pair]}>
          <Input
            label="Départ"
            icon="time-outline"
            placeholder="HH:MM"
            value={heure}
            onChangeText={setHeure}
            keyboardType="numbers-and-punctuation"
            maxLength={5}
            wrapStyle={s.small}
          />
          <Input
            label="Rendez-vous"
            placeholder="Parking de la salle"
            value={lieu}
            onChangeText={setLieu}
            maxLength={120}
            wrapStyle={gs.fill}
          />
        </View>
        <Input label="Un mot" placeholder="Retour vers 19 h…" value={mot} onChangeText={setMot} maxLength={200} />
        {!!err && <Notice text={err} tone="live" />}
        <Btn label="Proposer" icon="car-outline" size="lg" isLoad={isLoad} disabled={!!err} onPress={save} />
      </ScrollView>
    </Sheet>
  );
}

const s = StyleSheet.create({
  body: { gap: sp.lg },
  pair: { gap: sp.md, alignItems: 'flex-start' },
  small: { width: 112 },
  label: { marginBottom: sp.sm },
});
