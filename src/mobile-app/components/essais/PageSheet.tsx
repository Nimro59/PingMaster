import { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Input } from '@/components/ui/Input';
import { Sheet } from '@/components/ui/Sheet';
import { sp, txt } from '@/constants/theme';
import type { EssaiReglage } from '@/types';

type Props = {
  visible: boolean;
  value: EssaiReglage;
  isLoad: boolean;
  onSave: (r: EssaiReglage) => Promise<boolean>;
  onClose: () => void;
};

// Bureau: what the public page says. The hours come from « Groupes et créneaux », the hall from « Administration ».
export function PageSheet({ visible, value, isLoad, onSave, onClose }: Props) {
  const [texte, setTexte] = useState('');
  const [contact, setContact] = useState('');
  useEffect(() => {
    if (!visible) return;
    setTexte(value.texte ?? '');
    setContact(value.contact ?? '');
  }, [visible, value]);

  const save = async () => {
    if (await onSave({ ouvert: true, texte: texte.trim() || null, contact: contact.trim() || null })) onClose();
  };

  return (
    <Sheet visible={visible} onClose={onClose} title="La page « Viens essayer »" sub="Visible de tous, sans compte">
      <View style={s.form}>
        <Input
          label="Quelques mots d’accueil (facultatif)"
          placeholder="Ce qu’il faut apporter, si le club prête une raquette, combien d’essais avant la licence…"
          value={texte}
          onChangeText={setTexte}
          multiline
          maxLength={400}
        />
        <Input
          label="Contact affiché (facultatif)"
          placeholder="Une adresse ou un numéro du club"
          value={contact}
          onChangeText={setContact}
          autoCapitalize="none"
          autoCorrect={false}
          maxLength={120}
          hint="Tout le monde pourra le lire : évite un numéro personnel."
        />
        <Text style={[txt.sub, txt.para]}>
          Les horaires viennent de « Groupes et créneaux », la salle et son adresse de « Administration ».
        </Text>
        <Btn label={value.ouvert ? 'Enregistrer' : 'Ouvrir la page'} isLoad={isLoad} onPress={save} />
      </View>
    </Sheet>
  );
}

const s = StyleSheet.create({ form: { gap: sp.lg } });
