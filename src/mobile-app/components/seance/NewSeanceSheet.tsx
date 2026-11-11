import { useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Chip, Chips } from '@/components/ui/Chip';
import { Input } from '@/components/ui/Input';
import { Notice } from '@/components/ui/Notice';
import { Sheet } from '@/components/ui/Sheet';
import { gs, sp, txt } from '@/constants/theme';
import { useGroupes } from '@/hooks/useGroupes';
import { seanceApi } from '@/hooks/useSeances';
import { frToIso, isHeure, todayFr } from '@/utils/fmt';

type Props = { visible: boolean; onClose: () => void; onDone: () => void };

export function NewSeanceSheet({ visible, onClose, onDone }: Props) {
  const { groupes } = useGroupes();
  const [titre, setTitre] = useState('');
  const [date, setDate] = useState(todayFr);
  const [debut, setDebut] = useState('18:00');
  const [fin, setFin] = useState('');
  const [lieu, setLieu] = useState('');
  const [groupe, setGroupe] = useState<number | null>(null);
  const [isLoad, setLoad] = useState(false);

  const iso = frToIso(date);
  const err = !iso
    ? 'Date au format JJ-MM-AAAA.'
    : !isHeure(debut) || (!!fin && !isHeure(fin))
      ? 'Heures au format HH:MM.'
      : fin && fin <= debut
        ? 'L’heure de fin doit suivre l’heure de début.'
        : null;

  const save = async () => {
    if (err || !iso) return;
    setLoad(true);
    const ok = await seanceApi.create({
      date: iso,
      heure_debut: debut,
      heure_fin: fin || null,
      lieu: lieu.trim() || null,
      titre: titre.trim() || null,
      groupe_id: groupe,
    });
    setLoad(false);
    if (!ok) return;
    setTitre('');
    onDone();
    onClose();
  };

  return (
    <Sheet visible={visible} onClose={onClose} title="Séance en plus" sub="Stage, séance exceptionnelle…">
      <ScrollView contentContainerStyle={s.body} keyboardShouldPersistTaps="handled" bounces={false}>
        <Input label="Titre (facultatif)" placeholder="Stage, séance libre…" value={titre} onChangeText={setTitre} maxLength={60} />
        <Input
          label="Date"
          icon="calendar-outline"
          placeholder="JJ-MM-AAAA"
          value={date}
          onChangeText={setDate}
          keyboardType="numbers-and-punctuation"
          maxLength={10}
        />
        <View style={[gs.row, s.pair]}>
          <Input
            label="Début"
            icon="time-outline"
            placeholder="HH:MM"
            value={debut}
            onChangeText={setDebut}
            keyboardType="numbers-and-punctuation"
            maxLength={5}
            wrapStyle={gs.fill}
          />
          <Input
            label="Fin"
            placeholder="HH:MM"
            value={fin}
            onChangeText={setFin}
            keyboardType="numbers-and-punctuation"
            maxLength={5}
            wrapStyle={gs.fill}
          />
        </View>
        <Input label="Lieu" icon="location-outline" value={lieu} onChangeText={setLieu} maxLength={120} />
        <View>
          <Text style={[txt.caption, s.label]}>Pour</Text>
          <Chips>
            <Chip label="Tout le club" isOn={groupe === null} onPress={() => setGroupe(null)} />
            {groupes.map(g => (
              <Chip key={g.id} label={g.nom} isOn={groupe === g.id} onPress={() => setGroupe(g.id)} />
            ))}
          </Chips>
        </View>
        {!!err && date.length >= 8 && <Notice text={err} tone="live" />}
        <Btn label="Créer la séance" icon="add" size="lg" isLoad={isLoad} disabled={!!err} onPress={save} />
      </ScrollView>
    </Sheet>
  );
}

const s = StyleSheet.create({
  body: { gap: sp.lg },
  pair: { gap: sp.md, alignItems: 'flex-start' },
  label: { marginBottom: sp.sm },
});
