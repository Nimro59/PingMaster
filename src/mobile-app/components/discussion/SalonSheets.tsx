import { Ionicons } from '@expo/vector-icons';
import { useMemo, useState } from 'react';
import { FlatList, StyleSheet, Text } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Empty } from '@/components/ui/Empty';
import { Input } from '@/components/ui/Input';
import { LoadState } from '@/components/ui/LoadState';
import { PersonRow } from '@/components/ui/PersonRow';
import { SearchInput } from '@/components/ui/SearchInput';
import { Sheet } from '@/components/ui/Sheet';
import { C, gs, sp, txt } from '@/constants/theme';
import { useContacts } from '@/hooks/usePrives';
import { salonApi } from '@/hooks/useSalons';
import { plural, search } from '@/utils/fmt';
import { hap } from '@/utils/hap';
import { roleLabel } from '@/utils/roles';

const MAX_NOM = 60;

type NewProps = { visible: boolean; onClose: () => void; onDone: (id: number) => void };

// A new group: its name, then who is in it. Adults of the club only, like private messages.
export function NewSalonSheet({ visible, onClose, onDone }: NewProps) {
  return (
    <Sheet visible={visible} onClose={onClose} title="Nouveau groupe" sub="Seuls ses membres le voient, pas même le bureau." full>
      {visible && <NewSalon onDone={onDone} />}
    </Sheet>
  );
}

function NewSalon({ onDone }: Pick<NewProps, 'onDone'>) {
  const [nom, setNom] = useState('');
  return (
    <>
      <Input label="Nom du groupe" placeholder="Repas de fin d’année" value={nom} onChangeText={setNom} maxLength={MAX_NOM} wrapStyle={s.nom} />
      <Membres
        label={n => (n ? `Créer le groupe avec ${plural(n, 'membre')}` : 'Choisis au moins un membre')}
        disabled={!nom.trim()}
        onSave={async ids => {
          const id = await salonApi.create(nom.trim(), ids);
          if (id) onDone(id);
        }}
      />
    </>
  );
}

type AddProps = { visible: boolean; canal: number; dedans: number[]; onClose: () => void; onDone: () => void };

export function AddMembresSheet({ visible, canal, dedans, onClose, onDone }: AddProps) {
  return (
    <Sheet visible={visible} onClose={onClose} title="Ajouter des membres" sub="Ils voient ce qui s’écrit à partir de maintenant." full>
      {visible && (
        <Membres
          sauf={dedans}
          label={n => (n ? `Ajouter ${plural(n, 'membre')}` : 'Choisis au moins un membre')}
          onSave={async ids => {
            if (await salonApi.add(canal, ids)) onDone();
          }}
        />
      )}
    </Sheet>
  );
}

type NomProps = { visible: boolean; canal: number; nom: string; onClose: () => void; onDone: () => void };

export function NomSalonSheet({ visible, canal, nom, onClose, onDone }: NomProps) {
  return (
    <Sheet visible={visible} onClose={onClose} title="Renommer le groupe">
      {visible && <NomSalon canal={canal} nom={nom} onDone={onDone} />}
    </Sheet>
  );
}

function NomSalon({ canal, nom, onDone }: Pick<NomProps, 'canal' | 'nom' | 'onDone'>) {
  const [t, setT] = useState(nom);
  const [isLoad, setLoad] = useState(false);
  const save = async () => {
    setLoad(true);
    const ok = await salonApi.rename(canal, t.trim());
    setLoad(false);
    if (ok) onDone();
  };
  return (
    <>
      <Input label="Nom du groupe" value={t} onChangeText={setT} maxLength={MAX_NOM} autoFocus wrapStyle={s.nom} />
      <Btn label="Enregistrer" isLoad={isLoad} disabled={!t.trim() || t.trim() === nom} onPress={save} />
    </>
  );
}

type MembresProps = { sauf?: number[]; label: (n: number) => string; disabled?: boolean; onSave: (ids: number[]) => Promise<void> };

function Membres({ sauf = [], label, disabled, onSave }: MembresProps) {
  const { data, isReady, err, isLoad, run } = useContacts(true);
  const [q, setQ] = useState('');
  const [sel, setSel] = useState<number[]>([]);
  const [isSave, setSave] = useState(false);
  const rows = useMemo(() => search(data.filter(c => !sauf.includes(c.id)), q, c => `${c.prenom} ${c.nom}`), [data, sauf, q]);

  const flip = (id: number) => {
    hap.tap();
    setSel(l => (l.includes(id) ? l.filter(x => x !== id) : [...l, id]));
  };

  const save = async () => {
    setSave(true);
    await onSave(sel);
    setSave(false);
  };

  return (
    <>
      <SearchInput placeholder="Rechercher un membre" value={q} onChangeText={setQ} />
      <FlatList
        data={rows}
        keyExtractor={c => String(c.id)}
        keyboardShouldPersistTaps="handled"
        style={[gs.fill, s.list]}
        extraData={sel}
        renderItem={({ item: c }) => {
          const isOn = sel.includes(c.id);
          return (
            <PersonRow
              name={`${c.prenom} ${c.nom}`}
              sub={c.role === 'membre' ? null : roleLabel[c.role]}
              isOn={isOn}
              right={<Ionicons name={isOn ? 'checkbox' : 'square-outline'} size={22} color={isOn ? C.primary : C.textMuted} />}
              onPress={() => flip(c.id)}
            />
          );
        }}
        ListEmptyComponent={
          data.length ? (
            <Text style={[txt.sub, s.none]}>Aucun membre trouvé.</Text>
          ) : (
            <LoadState
              isReady={isReady}
              err={err}
              isLoad={isLoad}
              onRetry={() => run()}
              empty={<Empty icon="people-outline" title="Personne pour l’instant" sub="Seuls les adultes du club qui ont un compte et acceptent les messages privés peuvent être ajoutés." />}
            />
          )
        }
      />
      <Btn label={label(sel.length)} isLoad={isSave} disabled={disabled || !sel.length} onPress={save} />
    </>
  );
}

const s = StyleSheet.create({
  nom: { marginBottom: sp.md },
  list: { marginVertical: sp.sm, marginHorizontal: -sp.lg },
  none: { textAlign: 'center', paddingVertical: sp.xl },
});
