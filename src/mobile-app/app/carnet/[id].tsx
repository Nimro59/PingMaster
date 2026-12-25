import { useLocalSearchParams, useRouter } from 'expo-router';
import { useState } from 'react';
import { KeyboardAvoidingView, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { TexteSheet } from '@/components/carnet/TexteSheet';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Chip, Chips } from '@/components/ui/Chip';
import { Empty, Loader } from '@/components/ui/Empty';
import { Group, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Input } from '@/components/ui/Input';
import { Screen } from '@/components/ui/Screen';
import { Sheet } from '@/components/ui/Sheet';
import { C, gs, sp, txt } from '@/constants/theme';
import { newFiche, useCarnet } from '@/hooks/useCarnet';
import type { Main, Style } from '@/types';
import { MAX_NOTE, newId, type CarnetFiche, type CarnetNote } from '@/utils/carnet';
import { dayLong, isoDay, parseDay } from '@/utils/fmt';
import { MAIN, STYLE } from '@/utils/jeu';

const VU = 'Ses services, son point fort, ce qui a marché contre lui…';

const dateOf = (n: CarnetNote) => {
  const d = parseDay(n.le);
  if (!d) return 'Sans date';
  return `${dayLong(d, false)}${d.getFullYear() === new Date().getFullYear() ? '' : ` ${d.getFullYear()}`}`;
};

// id: a sheet of the notebook, or « nouveau » (nom, club: from the page where the opponent shows up).
export default function FicheScreen() {
  const router = useRouter();
  const p = useLocalSearchParams<{ id: string; nom?: string; club?: string }>();
  const { isReady, fiches, find, saveFiche, removeFiche } = useCarnet();
  const [draft, setDraft] = useState(() => (p.nom ? newFiche(p.nom, p.club) : null));
  const f = (p.id === 'nouveau' ? draft && (find(draft.nom) ?? draft) : fiches.find(x => x.id === p.id)) ?? null;

  if (!isReady) {
    return (
      <Screen edges={['top', 'bottom']}>
        <Header back title="Mon carnet" />
        <Loader />
      </Screen>
    );
  }
  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title={f?.nom ?? 'Nouvel adversaire'} sub={f ? f.club || 'Dans ton carnet' : 'Dans ton carnet'} />
      {f ? (
        <Fiche f={f} onSave={saveFiche} onRemove={async () => (await removeFiche(f)) && router.back()} />
      ) : p.id === 'nouveau' ? (
        <View style={s.body}>
          <Identite onSave={(nom, club) => setDraft(newFiche(nom, club))} label="Continuer" />
        </View>
      ) : (
        <Empty icon="book-outline" title="Fiche introuvable" sub="Elle a été supprimée, ou écrite sur un autre appareil." />
      )}
    </Screen>
  );
}

type FicheProps = { f: CarnetFiche; onSave: (f: CarnetFiche) => Promise<boolean>; onRemove: () => void };

function Fiche({ f, onSave, onRemove }: FicheProps) {
  const [texte, setTexte] = useState('');
  const [note, setNote] = useState<CarnetNote | null>(null);
  const [isNom, setNom] = useState(false);

  const add = async () => {
    const n = { id: newId(), le: isoDay(new Date()), texte: texte.trim() };
    if (await onSave({ ...f, notes: [n, ...f.notes] })) setTexte('');
  };
  const pick = (x: { main?: Main | null; style?: Style | null }) => onSave({ ...f, ...x });

  return (
    <KeyboardAvoidingView style={gs.fill} behavior="padding">
      <ScrollView contentContainerStyle={s.body} keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false}>
        <Section title="Ce que tu as vu">
          <Input accessibilityLabel="Une nouvelle note" placeholder={VU} value={texte} onChangeText={setTexte} multiline maxLength={MAX_NOTE} />
          {!!texte.trim() && <Btn label="Ajouter au carnet" onPress={add} />}
        </Section>
        {!!f.notes.length && (
          <Group title="Mes notes" isFull>
            {f.notes.map(n => (
              <Pressable
                key={n.id}
                accessibilityRole="button"
                accessibilityHint="Pour la corriger ou la supprimer"
                onPress={() => setNote(n)}
                style={({ pressed }) => [s.note, pressed && s.pressed]}
              >
                <Text style={[txt.sub, txt.num]}>{dateOf(n)}</Text>
                <Text style={[txt.body, txt.para]}>{n.texte}</Text>
              </Pressable>
            ))}
          </Group>
        )}
        <Section title="Son jeu">
          <Card style={s.jeu}>
            <Chips>
              {(Object.keys(MAIN) as Main[]).map(m => (
                <Chip key={m} label={MAIN[m]} isDot={false} isFill isOn={f.main === m} onPress={() => pick({ main: f.main === m ? null : m })} />
              ))}
            </Chips>
            <Chips>
              {(Object.keys(STYLE) as Style[]).map(x => (
                <Chip key={x} label={STYLE[x]} isDot={false} isFill isOn={f.style === x} onPress={() => pick({ style: f.style === x ? null : x })} />
              ))}
            </Chips>
          </Card>
        </Section>
        <Group title="La fiche">
          <Row
            icon="create-outline"
            label="Nom et club"
            sub={f.club ? 'Ses fiches ressortent aussi avant une rencontre contre son club' : 'Ajoute son club : la fiche ressortira avant une rencontre contre lui'}
            onPress={() => setNom(true)}
          />
          {!!f.maj && <Row icon="trash-outline" t="danger" label="Supprimer la fiche" sub="Et toutes ses notes" right={false} onPress={onRemove} />}
        </Group>
      </ScrollView>
      <TexteSheet
        visible={!!note}
        title="Ta note"
        sub={note ? dateOf(note) : undefined}
        value={note?.texte ?? ''}
        placeholder={VU}
        max={MAX_NOTE}
        onSave={t => note && onSave({ ...f, notes: f.notes.map(n => (n.id === note.id ? { ...n, texte: t } : n)) })}
        onRemove={() => {
          if (note) onSave({ ...f, notes: f.notes.filter(n => n.id !== note.id) });
          setNote(null);
        }}
        onClose={() => setNote(null)}
      />
      <Sheet visible={isNom} onClose={() => setNom(false)} title="Nom et club">
        <Identite
          f={f}
          label="Enregistrer"
          onSave={(nom, club) => {
            onSave({ ...f, nom, club });
            setNom(false);
          }}
        />
      </Sheet>
    </KeyboardAvoidingView>
  );
}

function Identite({ f, label, onSave }: { f?: CarnetFiche; label: string; onSave: (nom: string, club: string) => void }) {
  const [nom, setNom] = useState(f?.nom ?? '');
  const [club, setClub] = useState(f?.club ?? '');
  return (
    <View style={s.form}>
      <Input label="Son prénom et son nom" value={nom} onChangeText={setNom} autoCapitalize="words" autoComplete="off" maxLength={80} autoFocus />
      <Input
        label="Son club (facultatif)"
        value={club}
        onChangeText={setClub}
        autoCapitalize="words"
        autoComplete="off"
        maxLength={80}
        hint="La fiche ressortira avant une rencontre contre ce club."
      />
      <Btn label={label} disabled={nom.trim().length < 2} onPress={() => onSave(nom.trim(), club.trim())} />
    </View>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl * 2, gap: sp.xl },
  form: { gap: sp.lg },
  jeu: { gap: sp.sm },
  note: { gap: sp.xs, paddingHorizontal: sp.lg, paddingVertical: sp.md },
  pressed: { backgroundColor: C.bgElevated },
});
