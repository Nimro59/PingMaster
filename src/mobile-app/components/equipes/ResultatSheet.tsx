import { useEffect, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Chip, Chips } from '@/components/ui/Chip';
import { Input } from '@/components/ui/Input';
import { Notice } from '@/components/ui/Notice';
import { Sheet } from '@/components/ui/Sheet';
import { font, gs, sp, txt } from '@/constants/theme';
import type { ResultatForm } from '@/hooks/useEquipes';
import type { RencontreDetail } from '@/types';

type Mode = 'score' | 'forfait_pour' | 'forfait_contre' | 'penalite';

const MODES: { key: Mode; label: string }[] = [
  { key: 'score', label: 'Score' },
  { key: 'forfait_pour', label: 'Victoire par forfait' },
  { key: 'forfait_contre', label: 'Forfait de l’équipe' },
  { key: 'penalite', label: 'Pénalité' },
];

type Props = {
  visible: boolean;
  r: RencontreDetail | null;
  onSave: (f: ResultatForm) => Promise<boolean>;
  onClose: () => void;
};

const num = (v: string) => (/^\d{1,2}$/.test(v) ? Number(v) : null);

export function ResultatSheet({ visible, r, onSave, onClose }: Props) {
  const [mode, setMode] = useState<Mode>('score');
  const [pour, setPour] = useState('');
  const [contre, setContre] = useState('');
  const [cr, setCr] = useState('');
  const [isLoad, setLoad] = useState(false);

  useEffect(() => {
    if (!visible || !r) return;
    setMode(r.issue && r.issue !== 'exempt' ? r.issue : 'score');
    setPour(r.score_pour == null ? '' : String(r.score_pour));
    setContre(r.score_contre == null ? '' : String(r.score_contre));
    setCr(r.compte_rendu ?? '');
  }, [visible, r]);

  if (!r) return null;
  const isScore = mode === 'score';
  const err = isScore && (num(pour) === null || num(contre) === null) ? 'Indique le score des deux équipes.' : null;

  const save = async () => {
    setLoad(true);
    const ok = await onSave({
      issue: isScore ? null : mode,
      score_pour: num(pour),
      score_contre: num(contre),
      compte_rendu: cr.trim() || null,
    });
    setLoad(false);
    if (ok) onClose();
  };

  return (
    <Sheet visible={visible} onClose={onClose} title="Résultat" sub={`${r.equipe.nom} contre ${r.adversaire}, journée ${r.journee}`}>
      <ScrollView contentContainerStyle={s.body} keyboardShouldPersistTaps="handled" bounces={false}>
        <Chips>
          {MODES.map(m => (
            <Chip key={m.key} label={m.label} isDot={false} isOn={mode === m.key} onPress={() => setMode(m.key)} />
          ))}
        </Chips>
        <View style={[gs.row, s.pair]}>
          <Input
            label={r.equipe.nom}
            placeholder="0"
            value={pour}
            onChangeText={setPour}
            keyboardType="number-pad"
            maxLength={2}
            wrapStyle={gs.fill}
            style={[txt.num, s.score]}
          />
          <Text style={[txt.h1, s.dash]}>–</Text>
          <Input
            label={r.adversaire}
            placeholder="0"
            value={contre}
            onChangeText={setContre}
            keyboardType="number-pad"
            maxLength={2}
            wrapStyle={gs.fill}
            style={[txt.num, s.score]}
          />
        </View>
        {!isScore && <Text style={txt.sub}>Score facultatif pour un forfait ou une pénalité.</Text>}
        <Input
          label="Compte rendu"
          placeholder="Les faits marquants, pour l’annonce des résultats du week-end"
          value={cr}
          onChangeText={setCr}
          multiline
          maxLength={2000}
        />
        <Text style={txt.sub}>Quand toutes les équipes de la journée ont leur résultat, l’annonce part dans le fil du club.</Text>
        {!!err && <Notice text={err} tone="live" />}
        <Btn label="Enregistrer le résultat" size="lg" isLoad={isLoad} disabled={!!err} onPress={save} />
      </ScrollView>
    </Sheet>
  );
}

const s = StyleSheet.create({
  body: { gap: sp.lg },
  pair: { gap: sp.md, alignItems: 'flex-end' },
  dash: { paddingBottom: sp.md },
  score: { fontFamily: font.bold, fontSize: 24, textAlign: 'center' },
});
