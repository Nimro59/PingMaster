import { useEffect, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Chip, Chips } from '@/components/ui/Chip';
import { Input } from '@/components/ui/Input';
import { Notice } from '@/components/ui/Notice';
import { Sheet } from '@/components/ui/Sheet';
import { gs, sp, txt } from '@/constants/theme';
import type { CreneauForm } from '@/hooks/useGroupes';
import { JOURS } from '@/hooks/useSeances';
import type { Creneau, Entraineur } from '@/types';
import { isHeure } from '@/utils/fmt';

type Props = {
  visible: boolean;
  groupe: { id: number; nom: string } | null;
  creneau: Creneau | null;
  entraineurs: Entraineur[];
  onSave: (c: CreneauForm) => Promise<boolean>;
  onDelete?: () => void;
  onClose: () => void;
};

export function CreneauSheet({ visible, groupe, creneau, entraineurs, onSave, onDelete, onClose }: Props) {
  const [jour, setJour] = useState(1);
  const [debut, setDebut] = useState('18:00');
  const [fin, setFin] = useState('19:30');
  const [lieu, setLieu] = useState('');
  const [coach, setCoach] = useState<number | null>(null);
  const [isLoad, setLoad] = useState(false);

  useEffect(() => {
    if (!visible) return;
    setJour(creneau?.jour_semaine ?? 1);
    setDebut(creneau?.heure_debut ?? '18:00');
    setFin(creneau?.heure_fin ?? '19:30');
    setLieu(creneau?.lieu ?? '');
    setCoach(creneau?.entraineur_id ?? null);
  }, [visible, creneau]);

  if (!groupe) return null;
  const err = !isHeure(debut) || !isHeure(fin) ? 'Heures au format HH:MM.' : fin <= debut ? 'La fin doit suivre le début.' : null;

  const save = async () => {
    setLoad(true);
    const ok = await onSave({
      groupe_id: groupe.id,
      jour_semaine: jour,
      heure_debut: debut,
      heure_fin: fin,
      lieu: lieu.trim() || null,
      entraineur_id: coach,
    });
    setLoad(false);
    if (ok) onClose();
  };

  return (
    <Sheet
      visible={visible}
      onClose={onClose}
      title={creneau ? 'Modifier le créneau' : 'Nouveau créneau'}
      sub={`${groupe.nom} · séances créées 8 semaines à l’avance`}
    >
      <ScrollView contentContainerStyle={s.body} keyboardShouldPersistTaps="handled" bounces={false}>
        <View>
          <Text style={[txt.caption, s.label]}>Jour</Text>
          <Chips>
            {JOURS.map((j, i) => (
              <Chip key={j} label={j.slice(0, 3)} isDot={false} isOn={jour === i} onPress={() => setJour(i)} />
            ))}
          </Chips>
        </View>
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
        <Input label="Lieu" icon="location-outline" placeholder="Salle du club" value={lieu} onChangeText={setLieu} maxLength={120} />
        <View>
          <Text style={[txt.caption, s.label]}>Entraîneur</Text>
          <Chips>
            <Chip label="Aucun" isDot={false} isOn={coach === null} onPress={() => setCoach(null)} />
            {entraineurs.map(e => (
              <Chip key={e.id} label={`${e.prenom} ${e.nom}`} isDot={false} isOn={coach === e.id} onPress={() => setCoach(e.id)} />
            ))}
          </Chips>
        </View>
        {!!creneau && (
          <Text style={txt.sub}>
            Les séances à venir suivent le changement, sauf celle d’aujourd’hui et celles déjà modifiées à la main.
          </Text>
        )}
        {!!err && <Notice text={err} tone="live" />}
        <Btn label="Enregistrer" icon="checkmark" size="lg" isLoad={isLoad} disabled={!!err} onPress={save} />
        {!!onDelete && <Btn label="Supprimer le créneau" icon="trash-outline" variant="ghost" onPress={onDelete} />}
      </ScrollView>
    </Sheet>
  );
}

const s = StyleSheet.create({
  body: { gap: sp.lg },
  pair: { gap: sp.md, alignItems: 'flex-start' },
  label: { marginBottom: sp.sm },
});
