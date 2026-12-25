import { useEffect, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Input } from '@/components/ui/Input';
import { Sheet } from '@/components/ui/Sheet';
import { gs, sp, txt } from '@/constants/theme';
import type { ModeleTache } from '@/types';

const MAX = 20;

type Props = { visible: boolean; modele: ModeleTache[]; onSave: (l: ModeleTache[]) => Promise<boolean>; onClose: () => void };
type Ligne = ModeleTache & { k: number };

// The usual list of a home day, for the bureau: names, how many people, order.
export function ModeleSheet({ visible, modele, onSave, onClose }: Props) {
  const [lignes, setLignes] = useState<Ligne[]>([]);
  const [next, setNext] = useState(0);
  const [isLoad, setLoad] = useState(false);
  useEffect(() => {
    if (!visible) return;
    setLignes(modele.map((m, k) => ({ ...m, k })));
    setNext(modele.length);
  }, [visible, modele]);

  const set = (k: number, p: Partial<Ligne>) => setLignes(l => l.map(x => (x.k === k ? { ...x, ...p } : x)));
  const up = (i: number) => setLignes(l => [...l.slice(0, i - 1), l[i], l[i - 1], ...l.slice(i + 1)]);
  const add = () => {
    setLignes(l => [...l, { k: next, libelle: '', places: 1 }]);
    setNext(n => n + 1);
  };
  const pleines = lignes.filter(l => l.libelle.trim());

  const save = async () => {
    setLoad(true);
    const ok = await onSave(pleines.map(({ id, libelle, places }) => ({ id, libelle: libelle.trim(), places })));
    setLoad(false);
    if (ok) onClose();
  };

  return (
    <Sheet visible={visible} onClose={onClose} title="Liste habituelle" sub="Proposée d’office à chaque jour de rencontres à domicile">
      <ScrollView keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false}>
        <View style={s.body}>
          {lignes.map((l, i) => (
            <View key={l.k} style={s.ligne}>
              <Input
                placeholder="Ouvrir la salle"
                accessibilityLabel={`Tâche ${i + 1}`}
                value={l.libelle}
                onChangeText={libelle => set(l.k, { libelle })}
                maxLength={60}
              />
              <View style={[gs.row, s.acts]}>
                <Text style={[txt.sub, gs.fill]}>Personnes</Text>
                <IconBtn icon="remove" size={36} label="Une personne de moins" disabled={l.places <= 1} onPress={() => set(l.k, { places: l.places - 1 })} />
                <Text style={[txt.h3, txt.num, s.n]}>{l.places}</Text>
                <IconBtn icon="add" size={36} label="Une personne de plus" disabled={l.places >= MAX} onPress={() => set(l.k, { places: l.places + 1 })} />
                <IconBtn icon="arrow-up" size={36} label="Monter cette tâche" disabled={i === 0} onPress={() => up(i)} />
                <IconBtn icon="trash-outline" size={36} label="Supprimer cette tâche" onPress={() => setLignes(x => x.filter(y => y.k !== l.k))} />
              </View>
            </View>
          ))}
          {lignes.length < MAX && <Btn label="Ajouter une ligne" variant="secondary" onPress={add} />}
          <Text style={[txt.sub, txt.para]}>
            {pleines.length
              ? 'Chaque capitaine peut ensuite l’adapter pour un jour précis.'
              : 'Sans aucune ligne, plus rien n’est proposé pour les rencontres.'}
          </Text>
          <Btn label="Enregistrer" isLoad={isLoad} disabled={pleines.some(l => l.libelle.trim().length < 2)} onPress={save} />
        </View>
      </ScrollView>
    </Sheet>
  );
}

const s = StyleSheet.create({
  body: { gap: sp.lg },
  ligne: { gap: sp.sm },
  acts: { gap: sp.sm, paddingLeft: sp.xs },
  n: { minWidth: 22, textAlign: 'center' },
});
