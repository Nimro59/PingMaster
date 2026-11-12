import { useEffect, useMemo, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Chip, Chips } from '@/components/ui/Chip';
import { Input } from '@/components/ui/Input';
import { Notice } from '@/components/ui/Notice';
import { SearchInput } from '@/components/ui/SearchInput';
import { Sheet } from '@/components/ui/Sheet';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import type { EquipeForm } from '@/hooks/useEquipes';
import type { CompteMini, EquipeVue, PhaseRef } from '@/types';
import { search } from '@/utils/fmt';

type Props = {
  visible: boolean;
  e: EquipeVue | null;
  phase: PhaseRef;
  numero: number;
  comptes: CompteMini[];
  onSave: (f: EquipeForm) => Promise<boolean>;
  onDelete?: () => void;
  onClose: () => void;
};

export function EquipeSheet({ visible, e, phase, numero, comptes, onSave, onDelete, onClose }: Props) {
  const [num, setNum] = useState('1');
  const [nom, setNom] = useState('');
  const [div, setDiv] = useState('');
  const [poule, setPoule] = useState('');
  const [nb, setNb] = useState(4);
  const [fem, setFem] = useState(false);
  const [cap, setCap] = useState<number | null>(null);
  const [q, setQ] = useState('');
  const [isLoad, setLoad] = useState(false);

  useEffect(() => {
    if (!visible) return;
    setNum(String(e?.numero ?? numero));
    setNom(e?.nom ?? '');
    setDiv(e?.division ?? '');
    setPoule(e?.poule ?? '');
    setNb(e?.nb_joueurs ?? 4);
    setFem(e?.championnat === 'feminin');
    setCap(e?.capitaine?.id ?? null);
    setQ('');
  }, [visible, e, numero]);

  const hits = useMemo(() => (q.trim() ? search(comptes, q, c => `${c.nom} ${c.prenom}`).slice(0, 6) : []), [comptes, q]);
  const capNom = cap === null ? null : (comptes.find(c => c.id === cap) ?? null);
  const n = Number(num);
  const err = !(n >= 1 && n <= 99) ? 'Numéro de 1 à 99.' : null;

  const save = async () => {
    setLoad(true);
    const ok = await onSave({
      saison: phase.saison,
      phase: phase.phase,
      championnat: fem ? 'feminin' : 'masculin',
      numero: n,
      nom: nom.trim() || null,
      division: div.trim() || null,
      poule: poule.trim() || null,
      nb_joueurs: nb,
      capitaine_id: cap,
    });
    setLoad(false);
    if (ok) onClose();
  };

  return (
    <Sheet visible={visible} onClose={onClose} title={e ? 'Modifier l’équipe' : 'Nouvelle équipe'} sub={`Phase ${phase.phase} · ${phase.saison}`}>
      <ScrollView contentContainerStyle={s.body} keyboardShouldPersistTaps="handled" bounces={false}>
        <View style={[gs.row, s.pair]}>
          <Input label="Numéro" value={num} onChangeText={setNum} keyboardType="number-pad" maxLength={2} wrapStyle={s.small} />
          <Input label="Nom affiché" placeholder="Ouroux 1" value={nom} onChangeText={setNom} maxLength={60} wrapStyle={gs.fill} />
        </View>
        <View style={[gs.row, s.pair]}>
          <Input label="Division" placeholder="R3, D1…" value={div} onChangeText={setDiv} maxLength={60} wrapStyle={gs.fill} />
          <Input label="Poule" placeholder="A" value={poule} onChangeText={setPoule} maxLength={60} wrapStyle={gs.fill} />
        </View>
        <View>
          <Text style={[txt.caption, s.label]}>Joueurs par rencontre</Text>
          <Chips>
            {[2, 3, 4, 5, 6].map(k => (
              <Chip key={k} label={String(k)} isDot={false} isOn={nb === k} onPress={() => setNb(k)} />
            ))}
          </Chips>
        </View>
        {!e && (
          <Chips>
            <Chip label="Championnat masculin" isDot={false} isOn={!fem} onPress={() => setFem(false)} />
            <Chip label="Féminin" isDot={false} isOn={fem} onPress={() => setFem(true)} />
          </Chips>
        )}
        <View style={s.cap}>
          <Text style={txt.caption}>Capitaine (compte de l’app)</Text>
          {capNom ? (
            <View style={[gs.row, s.capOn]}>
              <Text style={[txt.body, gs.fill]}>
                {capNom.prenom} {capNom.nom}
              </Text>
              <Btn label="Retirer" size="sm" variant="ghost" onPress={() => setCap(null)} />
            </View>
          ) : (
            <Text style={txt.sub}>Aucun : le bureau compose et saisit les résultats.</Text>
          )}
          <SearchInput value={q} onChangeText={setQ} placeholder="Chercher un compte" />
          {hits.map(c => (
            <Pressable
              key={c.id}
              onPress={() => {
                setCap(c.id);
                setQ('');
              }}
              style={({ pressed }) => [s.hit, pressed && s.pressed]}
            >
              <Text style={txt.body}>
                {c.prenom} {c.nom}
              </Text>
            </Pressable>
          ))}
        </View>
        {!!err && <Notice text={err} tone="live" />}
        <Btn label="Enregistrer" icon="checkmark" size="lg" isLoad={isLoad} disabled={!!err} onPress={save} />
        {!!onDelete && <Btn label="Supprimer l’équipe" icon="trash-outline" variant="ghost" onPress={onDelete} />}
      </ScrollView>
    </Sheet>
  );
}

const s = StyleSheet.create({
  body: { gap: sp.lg },
  pair: { gap: sp.md, alignItems: 'flex-start' },
  small: { width: 96 },
  label: { marginBottom: sp.sm },
  cap: { gap: sp.sm },
  capOn: { gap: sp.sm },
  hit: { paddingVertical: sp.md, paddingHorizontal: sp.md, borderRadius: rad.sm },
  pressed: { backgroundColor: C.bgElevated },
});
