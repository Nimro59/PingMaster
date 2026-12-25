import { useEffect, useMemo, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { PlayerPicker } from '@/components/club/PlayerPicker';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Chip, Chips } from '@/components/ui/Chip';
import { Input } from '@/components/ui/Input';
import { List } from '@/components/ui/Group';
import { PersonRow } from '@/components/ui/PersonRow';
import { Sheet } from '@/components/ui/Sheet';
import { Stepper } from '@/components/ui/Stepper';
import { sp, txt } from '@/constants/theme';
import { manqueOf, mienne, SUGGESTIONS, titreOf, type Liste, type useTaches } from '@/hooks/useEntraide';
import { usePlayers } from '@/hooks/usePlayers';
import type { Tache } from '@/types';

const MAX = 20;

type Props = {
  t: Tache | null;
  liste: Liste;
  act: ReturnType<typeof useTaches>;
  onClose: () => void;
};

export function TacheSheet({ t, liste, act, onClose }: Props) {
  return (
    <Sheet visible={!!t} onClose={onClose} title={t?.libelle} sub={titreOf(liste).titre}>
      {!!t && (
        <ScrollView keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false}>
          <Detail t={t} liste={liste} act={act} onClose={onClose} />
        </ScrollView>
      )}
    </Sheet>
  );
}

function Detail({ t, liste, act, onClose }: Props & { t: Tache }) {
  const moi = mienne(t);
  const [mot, setMot] = useState(moi?.mot ?? '');
  const [nom, setNom] = useState(t.libelle);
  useEffect(() => setMot(moi?.mot ?? ''), [moi?.id, moi?.mot]);
  const isBusy = act.busy === t.cle;
  const isNom = nom.trim().length > 1 && nom.trim() !== t.libelle;

  const leave = async (id: number) => {
    if ((await act.leave(t, id)) && !liste.gerer) onClose();
  };

  return (
    <View style={s.body}>
      {t.inscrits.length > 0 && (
        <List>
          {t.inscrits.map(i => (
            <PersonRow
              key={i.id}
              name={i.nom}
              sub={i.mot}
              right={
                liste.gerer && !i.moi ? (
                  <IconBtn icon="close" size={36} label={`Retirer ${i.nom}`} disabled={isBusy} onPress={() => leave(i.id)} />
                ) : undefined
              }
            />
          ))}
        </List>
      )}
      {!!moi && (
        <>
          <Input label="Un mot (facultatif)" placeholder="Tarte aux pommes, j’arrive à 13 h…" value={mot} onChangeText={setMot} maxLength={60} />
          {mot.trim() !== (moi.mot ?? '') && <Btn label="Enregistrer ce mot" isLoad={isBusy} onPress={() => act.note(t, moi.id, mot)} />}
          <Btn label="Retirer mon nom" variant="danger" disabled={isBusy} onPress={() => leave(moi.id)} />
        </>
      )}
      {liste.gerer && (
        <>
          {manqueOf(t) > 0 && <Inscrire isBusy={isBusy} onPick={id => act.take(t, id)} />}
          <Stepper
            label="Personnes à trouver"
            value={t.places}
            min={Math.max(1, t.inscrits.length)}
            max={MAX}
            less="Une personne de moins"
            more="Une personne de plus"
            onChange={places => act.edit(t, { places })}
          />
          <Input label="Nom de la tâche, pour cette liste" value={nom} onChangeText={setNom} maxLength={60} />
          {isNom && <Btn label="Renommer" variant="secondary" isLoad={isBusy} onPress={() => act.edit(t, { libelle: nom.trim() })} />}
          <Btn label="Inutile cette fois-ci" variant="ghost" onPress={async () => (await act.drop(t)) && onClose()} />
        </>
      )}
    </View>
  );
}

function Inscrire({ isBusy, onPick }: { isBusy: boolean; onPick: (id: number) => Promise<boolean> }) {
  const { list } = usePlayers();
  const data = useMemo(() => list.filter(j => j.actif !== false), [list]);
  const [key, setKey] = useState(0);
  return (
    <View style={s.pick}>
      <Text style={txt.caption}>Inscrire quelqu’un : une notification le prévient</Text>
      <PlayerPicker
        data={data}
        placeholder="Chercher un licencié"
        icon="person-add-outline"
        resetKey={key}
        onSelect={async j => {
          if (!j || isBusy) return;
          await onPick(j.id);
          setKey(k => k + 1);
        }}
      />
    </View>
  );
}

type NewProps = {
  visible: boolean;
  liste: Liste;
  isLoad: boolean;
  onAdd: (libelle: string, places: number) => Promise<boolean>;
  onClose: () => void;
};

export function NewTacheSheet({ visible, liste, isLoad, onAdd, onClose }: NewProps) {
  const [nom, setNom] = useState('');
  const [places, setPlaces] = useState(1);
  useEffect(() => {
    if (!visible) return;
    setNom('');
    setPlaces(1);
  }, [visible]);
  const pris = new Set(liste.taches.map(t => t.libelle));

  const add = async () => {
    if (await onAdd(nom.trim(), places)) onClose();
  };

  return (
    <Sheet visible={visible} onClose={onClose} title="Une tâche en plus" sub={titreOf(liste).titre}>
      <View style={s.body}>
        <Chips>
          {SUGGESTIONS.filter(x => !pris.has(x)).map(x => (
            <Chip key={x} label={x} isOn={nom === x} isDot={false} onPress={() => setNom(x)} />
          ))}
        </Chips>
        <Input label="Quoi" placeholder="Arbitrer, tenir la buvette…" value={nom} onChangeText={setNom} maxLength={60} />
        <Stepper
          label="Personnes à trouver"
          value={places}
          min={1}
          max={MAX}
          less="Une personne de moins"
          more="Une personne de plus"
          onChange={setPlaces}
        />
        <Btn label="Ajouter" isLoad={isLoad} disabled={nom.trim().length < 2} onPress={add} />
      </View>
    </Sheet>
  );
}

const s = StyleSheet.create({
  body: { gap: sp.lg },
  pick: { gap: 6 },
});
