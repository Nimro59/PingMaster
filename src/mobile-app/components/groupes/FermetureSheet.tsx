import { useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Chip, Chips } from '@/components/ui/Chip';
import { Row } from '@/components/ui/Group';
import { Input } from '@/components/ui/Input';
import { Notice } from '@/components/ui/Notice';
import { Sheet } from '@/components/ui/Sheet';
import { Toggle } from '@/components/ui/Toggle';
import { gs, sp, txt } from '@/constants/theme';
import type { FermetureForm } from '@/hooks/useGroupes';
import type { Groupe } from '@/types';
import { frToIso } from '@/utils/fmt';

type Props = {
  visible: boolean;
  groupes: Groupe[];
  onSave: (f: FermetureForm) => Promise<boolean>;
  onClose: () => void;
};

export function FermetureSheet({ visible, groupes, onSave, onClose }: Props) {
  const [du, setDu] = useState('');
  const [au, setAu] = useState('');
  const [motif, setMotif] = useState('');
  const [groupe, setGroupe] = useState<number | null>(null);
  const [prevenir, setPrevenir] = useState(true);
  const [isLoad, setLoad] = useState(false);

  const isoDu = frToIso(du);
  const isoAu = frToIso(au || du);
  const err =
    !isoDu || !isoAu ? 'Dates au format JJ-MM-AAAA.' : isoAu < isoDu ? 'La fin doit suivre le début.' : null;

  const save = async () => {
    if (!isoDu || !isoAu) return;
    setLoad(true);
    const ok = await onSave({ du: isoDu, au: isoAu, groupe_id: groupe, motif: motif.trim(), prevenir });
    setLoad(false);
    if (!ok) return;
    setDu('');
    setAu('');
    setMotif('');
    onClose();
  };

  return (
    <Sheet
      visible={visible}
      onClose={onClose}
      title="Fermeture"
      sub="Vacances, salle indisponible : les séances des créneaux sont annulées."
    >
      <ScrollView contentContainerStyle={s.body} keyboardShouldPersistTaps="handled" bounces={false}>
        <Input label="Motif" placeholder="Vacances de Noël" value={motif} onChangeText={setMotif} maxLength={120} />
        <View style={[gs.row, s.pair]}>
          <Input
            label="Du"
            icon="calendar-outline"
            placeholder="JJ-MM-AAAA"
            value={du}
            onChangeText={setDu}
            keyboardType="numbers-and-punctuation"
            maxLength={10}
            wrapStyle={gs.fill}
          />
          <Input
            label="Au (inclus)"
            placeholder="JJ-MM-AAAA"
            value={au}
            onChangeText={setAu}
            keyboardType="numbers-and-punctuation"
            maxLength={10}
            wrapStyle={gs.fill}
          />
        </View>
        <View>
          <Text style={[txt.caption, s.label]}>Groupes</Text>
          <Chips>
            <Chip label="Tous" isOn={groupe === null} onPress={() => setGroupe(null)} />
            {groupes.map(g => (
              <Chip key={g.id} label={g.nom} isOn={groupe === g.id} onPress={() => setGroupe(g.id)} />
            ))}
          </Chips>
        </View>
        <Row
          icon="notifications-outline"
          t="primary"
          label="Prévenir les groupes"
          sub="Notification aux joueurs et aux parents"
          right={<Toggle value={prevenir} onChange={setPrevenir} label="Prévenir les groupes" />}
        />
        <Text style={txt.sub}>Les séances ponctuelles (stages) restent maintenues.</Text>
        {!!err && du.length >= 8 && <Notice text={err} tone="live" />}
        <Btn
          label="Fermer ces jours-là"
          icon="close-circle-outline"
          size="lg"
          isLoad={isLoad}
          disabled={!!err || !motif.trim()}
          onPress={save}
        />
      </ScrollView>
    </Sheet>
  );
}

const s = StyleSheet.create({
  body: { gap: sp.lg },
  pair: { gap: sp.md, alignItems: 'flex-start' },
  label: { marginBottom: sp.sm },
});
