import { useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { DispoTiles } from '@/components/equipes/DispoTiles';
import { Btn } from '@/components/ui/Btn';
import { Check } from '@/components/ui/Check';
import { Input } from '@/components/ui/Input';
import { Notice } from '@/components/ui/Notice';
import { Sheet } from '@/components/ui/Sheet';
import { sp, txt } from '@/constants/theme';
import { DISPO } from '@/hooks/useEquipes';
import type { Creno, Dispo, JourneeDispo, MaDispo, ReponseDispo } from '@/types';
import { dayLong, nomEquipe, parseDay, plural } from '@/utils/fmt';

const quand = (c: Creno) => {
  const day = parseDay(c.date);
  return `${day ? dayLong(day, false) : c.date}${c.heure ? ` à ${c.heure}` : ''}`;
};

// « Pas samedi 16 janvier à 14:00. Peut conduire. « J’arrive à 14 h 30 » »
export function resume(r: ReponseDispo, k: JourneeDispo) {
  const pas = k.creneaux.filter(c => r.sauf.includes(c.code)).map(c => quand(c).toLowerCase());
  return [
    pas.length ? `Pas ${pas.join(', ni ')}.` : null,
    r.voiture ? 'Peut conduire.' : null,
    r.commentaire ? `« ${r.commentaire} »` : null,
  ]
    .filter(Boolean)
    .join(' ');
}

type DetailProps = {
  journee: JourneeDispo;
  cur?: MaDispo;
  onSave: (statut: Dispo, plus: Omit<ReponseDispo, 'statut'>) => Promise<boolean>;
  onClose: () => void;
};

// What an answer leaves out: the moments of the day when I am free, a car, a word for the captains.
export function DetailSheet({ journee, cur, onSave, onClose }: DetailProps) {
  const [sauf, setSauf] = useState(cur?.sauf ?? []);
  const [voiture, setVoiture] = useState(!!cur?.voiture);
  const [mot, setMot] = useState(cur?.commentaire ?? '');
  const [isLoad, setLoad] = useState(false);
  const statut = cur?.statut ?? 'dispo';
  const isNon = statut === 'indispo';
  const isRien = journee.creneaux.length > 0 && journee.creneaux.every(c => sauf.includes(c.code));

  const save = async () => {
    setLoad(true);
    const ok = await onSave(isRien ? 'indispo' : statut, { sauf, voiture, commentaire: mot.trim() || null });
    setLoad(false);
    if (ok) onClose();
  };

  return (
    <Sheet visible onClose={onClose} title={`Journée ${journee.journee}`} sub={DISPO[statut].label}>
      <ScrollView contentContainerStyle={s.sheet} keyboardShouldPersistTaps="handled">
        {!isNon && journee.creneaux.length > 1 && (
          <View style={s.bloc}>
            <Text style={txt.caption}>Le club joue à plusieurs moments : décoche ceux où tu n’es pas libre</Text>
            {journee.creneaux.map(c => (
              <Check
                key={c.code}
                label={`${quand(c)} (${c.equipes.map(nomEquipe).join(', ')})`}
                isOn={!sauf.includes(c.code)}
                onPress={() => setSauf(l => (l.includes(c.code) ? l.filter(x => x !== c.code) : [...l, c.code]))}
              />
            ))}
            {isRien && <Notice tone="live" icon="information-circle" text="Aucun moment coché : tu seras compté indisponible." />}
          </View>
        )}
        {!isNon && <Check label="Je peux prendre ma voiture" isOn={voiture} onPress={() => setVoiture(v => !v)} />}
        <Input label="Un mot pour les capitaines" placeholder="J’arrive à 14 h 30…" value={mot} onChangeText={setMot} maxLength={200} />
        <Btn label="Enregistrer" size="lg" isLoad={isLoad} onPress={save} />
      </ScrollView>
    </Sheet>
  );
}

type PhaseProps = { nom: string; nb: number; onSave: (statut: Dispo, toutes: boolean) => Promise<boolean>; onClose: () => void };

// The same answer for every journée to come, then adjusted one by one.
export function PhaseSheet({ nom, nb, onSave, onClose }: PhaseProps) {
  const [statut, setStatut] = useState<Dispo | null>(null);
  const [isAll, setAll] = useState(false);
  const [isLoad, setLoad] = useState(false);

  const save = async () => {
    if (!statut) return;
    setLoad(true);
    const ok = await onSave(statut, isAll);
    setLoad(false);
    if (ok) onClose();
  };

  return (
    <Sheet visible onClose={onClose} title="Toute la phase" sub={`${nom}, ${plural(nb, 'journée')} à venir`}>
      <View style={s.sheet}>
        <Text style={[txt.sub, txt.para]}>
          La même réponse partout. Tu changeras ensuite les journées où c’est différent.
        </Text>
        <DispoTiles value={statut} onPick={setStatut} />
        <Check label="Remplacer aussi les réponses déjà données" isOn={isAll} onPress={() => setAll(v => !v)} />
        <Btn
          label={statut ? `Répondre « ${DISPO[statut].label} »` : 'Choisis une réponse'}
          size="lg"
          disabled={!statut}
          isLoad={isLoad}
          onPress={save}
        />
      </View>
    </Sheet>
  );
}

const s = StyleSheet.create({
  sheet: { gap: sp.lg },
  bloc: { gap: sp.sm },
});
