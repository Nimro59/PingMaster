import { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Chip, Chips } from '@/components/ui/Chip';
import { Input } from '@/components/ui/Input';
import { Sheet } from '@/components/ui/Sheet';
import { sp, tone, txt } from '@/constants/theme';
import { MOTIFS, STATUT, STATUTS, type Mark } from '@/hooks/useSeances';
import type { MonPointage, Motif, StatutP } from '@/types';

type Props = {
  visible: boolean;
  who: MonPointage | null;
  isCoach: boolean;
  onSave: (m: Mark) => Promise<boolean>;
  onClear?: () => Promise<boolean>;
  onClose: () => void;
};

// Member: announces an absence (a « Blessure » reason makes it « Blessé »). Coach: any status, reason optional.
export function PointageSheet({ visible, who, isCoach, onSave, onClear, onClose }: Props) {
  const [statut, setStatut] = useState<StatutP>('absent_prevenu');
  const [motif, setMotif] = useState<Motif | null>(null);
  const [texte, setTexte] = useState('');
  const [isLoad, setLoad] = useState(false);

  useEffect(() => {
    if (!visible) return;
    setStatut(isCoach ? (who?.statut ?? 'present') : 'absent_prevenu');
    setMotif(who?.statut === 'absent_prevenu' ? who.motif : null);
    setTexte(who?.motif_texte ?? '');
  }, [visible, who, isCoach]);

  if (!who) return null;
  const isAbs = statut === 'absent_prevenu';
  const isOk = !isAbs || isCoach || (!!motif && (motif !== 'autre' || !!texte.trim()));

  const run = async (job: () => Promise<boolean>) => {
    setLoad(true);
    const ok = await job();
    setLoad(false);
    if (ok) onClose();
  };

  const save = () =>
    run(() =>
      onSave({ statut, motif: isAbs ? motif : null, motif_texte: isAbs && motif === 'autre' ? texte.trim() : null }),
    );

  return (
    <Sheet
      visible={visible}
      onClose={onClose}
      title={`${who.prenom} ${who.nom}`}
      sub={isCoach ? 'Pointage de l’encadrement' : 'Prévenir d’une absence'}
    >
      <View style={s.body}>
        {isCoach && (
          <Chips>
            {STATUTS.map(k => (
              <Chip key={k} label={STATUT[k].label} tint={tone[STATUT[k].tone]} isOn={statut === k} onPress={() => setStatut(k)} />
            ))}
          </Chips>
        )}
        {isAbs && (
          <View>
            <Text style={[txt.caption, s.label]}>Motif{isCoach ? ' (facultatif)' : ''}</Text>
            <Chips>
              {MOTIFS.map(m => (
                <Chip key={m.key} label={m.label} isDot={false} isOn={motif === m.key} onPress={() => setMotif(m.key)} />
              ))}
            </Chips>
          </View>
        )}
        {isAbs && motif === 'autre' && (
          <Input placeholder="Précise en quelques mots" value={texte} onChangeText={setTexte} maxLength={200} />
        )}
        {isAbs && <Text style={txt.sub}>Le motif n’est visible que de l’encadrement et de la famille.</Text>}
        <Btn
          label={isCoach ? 'Enregistrer' : 'Prévenir de l’absence'}
          icon={isCoach ? 'checkmark' : 'mail-outline'}
          size="lg"
          isLoad={isLoad}
          disabled={!isOk}
          onPress={save}
        />
        {!!onClear && !!who.statut && (
          <Btn label="Effacer le pointage" icon="trash-outline" variant="ghost" onPress={() => run(onClear)} />
        )}
      </View>
    </Sheet>
  );
}

const s = StyleSheet.create({
  body: { gap: sp.lg },
  label: { marginBottom: sp.sm },
});
