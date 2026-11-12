import { useEffect, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Notice } from '@/components/ui/Notice';
import { Sheet } from '@/components/ui/Sheet';
import { gs, sp, txt } from '@/constants/theme';
import { champApi } from '@/hooks/useEquipes';
import { errMsg } from '@/hooks/useApi';
import type { CalLigne, ImportCal, PhaseRef } from '@/types';
import { type Fichier, dropFile, pickFile } from '@/utils/fichier';
import { ddmm, plural } from '@/utils/fmt';

type Props = { visible: boolean; phase: PhaseRef; onDone: () => void; onClose: () => void };

const ligne = (l: CalLigne) =>
  `${l.equipe} · J${l.journee} · ${ddmm(l.date)}${l.heure ? ` ${l.heure}` : ''} · ${l.domicile ? 'contre' : 'à'} ${l.adversaire}`;

// Preview first, then the same file is sent again to apply it; the phone's cache copy is dropped at the end.
export function CalendrierSheet({ visible, phase, onDone, onClose }: Props) {
  const [file, setFile] = useState<Fichier | null>(null);
  const [res, setRes] = useState<ImportCal | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [isLoad, setLoad] = useState(false);

  useEffect(() => {
    if (visible) return;
    setFile(f => {
      dropFile(f);
      return null;
    });
    setRes(null);
    setErr(null);
  }, [visible]);

  const choose = async () => {
    setErr(null);
    try {
      const a = await pickFile();
      if (!a) return;
      setLoad(true);
      setFile(a);
      setRes(await champApi.importCal(a, phase.saison, phase.phase, true));
    } catch (e) {
      setErr(errMsg(e));
    } finally {
      setLoad(false);
    }
  };

  const apply = async () => {
    if (!file) return;
    setLoad(true);
    const r = await champApi.importCal(file, phase.saison, phase.phase, false);
    setLoad(false);
    if (r) {
      onDone();
      onClose();
    }
  };

  const changes = res ? res.nouvelles.length + res.modifiees.length : 0;

  return (
    <Sheet visible={visible} onClose={onClose} title="Importer le calendrier" sub={`Phase ${phase.phase} · ${phase.saison}`} full>
      <ScrollView contentContainerStyle={s.body} bounces={false}>
        <Text style={[txt.sub, txt.para]}>
          Un tableur (.xlsx ou CSV), une ligne par rencontre, avec les colonnes : Équipe (numéro), Journée, Date, Dom/Ext (D ou
          E), Adversaire ; et si besoin Heure, Salle, Adresse, Championnat. « Exempt » en adversaire pour une journée sans
          rencontre. Les équipes doivent déjà exister ; une rencontre jouée n’est jamais modifiée.
        </Text>
        <Btn label={file ? 'Choisir un autre fichier' : 'Choisir le fichier'} icon="document-outline" variant="secondary" onPress={choose} />
        {!!err && <Notice text={err} />}
        {!!res && (
          <>
            <Card style={s.sum}>
              <Text style={[txt.body, txt.num]}>
                {plural(res.nouvelles.length, 'nouvelle rencontre', 'nouvelles rencontres')} ·{' '}
                {plural(res.modifiees.length, 'modifiée', 'modifiées')} · {plural(res.inchangees, 'inchangée', 'inchangées')}
              </Text>
              {[...res.nouvelles, ...res.modifiees].slice(0, 30).map(l => (
                <Text key={`${l.ligne}`} style={[txt.sub, txt.num]} numberOfLines={1}>
                  {ligne(l)}
                </Text>
              ))}
            </Card>
            {!!res.erreurs.length && (
              <Card style={s.sum}>
                <Text style={txt.body}>{plural(res.erreurs.length, 'ligne ignorée', 'lignes ignorées')}</Text>
                {res.erreurs.slice(0, 30).map(e => (
                  <Text key={e.ligne} style={[txt.sub, txt.num]}>
                    Ligne {e.ligne} : {e.motif}
                  </Text>
                ))}
              </Card>
            )}
            <View style={gs.fill} />
            <Btn
              label={changes ? `Appliquer (${changes})` : 'Rien à changer'}
              icon="checkmark"
              size="lg"
              isLoad={isLoad}
              disabled={!changes}
              onPress={apply}
            />
          </>
        )}
      </ScrollView>
    </Sheet>
  );
}

const s = StyleSheet.create({
  body: { gap: sp.lg, paddingBottom: sp.xl },
  sum: { gap: sp.xs },
});
