import { Ionicons } from '@expo/vector-icons';
import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Chip, Chips } from '@/components/ui/Chip';
import { Input } from '@/components/ui/Input';
import { Sheet } from '@/components/ui/Sheet';
import { C, gs, sp, tone, txt } from '@/constants/theme';
import { salleApi } from '@/hooks/usePhotos';
import { viennentText } from '@/hooks/useSeances';
import type { SalleEtat } from '@/types';
import { hhmm, parseTs } from '@/utils/fmt';

type Statut = SalleEtat['statut'];
// viennent: how many players said they come today (key holders only).
type Props = { etat: SalleEtat | null; annoncer: boolean; viennent: number; onChanged: () => void };

const ETAT: Record<Statut, { titre: string; icon: 'lock-open-outline' | 'lock-closed-outline'; t: 'success' | 'danger' }> = {
  ouverte: { titre: 'Salle ouverte', icon: 'lock-open-outline', t: 'success' },
  fermee: { titre: 'Pas d’entraînement ce soir', icon: 'lock-closed-outline', t: 'danger' },
};

// Home: the hall of the day as told by a key holder. Without news, nothing for members (open as usual on club days).
export function SalleCard({ etat, annoncer, viennent, onChanged }: Props) {
  const [isOpen, setOpen] = useState(false);
  const [statut, setStatut] = useState<Statut>('ouverte');
  const [mot, setMot] = useState('');
  const [isBusy, setBusy] = useState(false);
  if (!etat && !annoncer) return null;

  const run = async (job: () => Promise<boolean>) => {
    setBusy(true);
    const ok = await job();
    setBusy(false);
    if (!ok) return;
    setOpen(false);
    onChanged();
  };

  const edit = () => {
    setStatut(etat?.statut ?? 'ouverte');
    setMot(etat?.message ?? '');
    setOpen(true);
  };

  const e = etat ? ETAT[etat.statut] : null;
  const at = etat ? parseTs(etat.le) : null;
  const { fg } = tone[e?.t ?? 'muted'];

  return (
    <>
      <Card pad={sp.md} onPress={annoncer && etat ? edit : undefined} style={s.card}>
        <View style={[gs.row, s.top]}>
          <View style={[gs.center, s.icon]}>
            <Ionicons name={e?.icon ?? 'key-outline'} size={22} color={fg} />
          </View>
          <View style={gs.fill}>
            <Text style={[txt.body, !!e && { color: fg }]}>{e?.titre ?? 'Tu ouvres la salle aujourd’hui ?'}</Text>
            <Text style={[txt.sub, txt.num]}>
              {etat
                ? `Dit par ${etat.par}${at ? ` à ${hhmm(at)}` : ''}${etat.message ? `. ${etat.message}` : ''}`
                : 'Tu as une clé : ta réponse s’affiche sur l’accueil de tout le club.'}
            </Text>
            {viennent > 0 && <Text style={[txt.sub, txt.num, s.viennent]}>{viennentText(viennent)} aujourd’hui.</Text>}
          </View>
        </View>
        {annoncer && !etat && (
          <View style={[gs.row, s.acts]}>
            <Btn label="J’ouvre la salle" size="sm" isLoad={isBusy} onPress={() => run(() => salleApi.annoncer('ouverte'))} style={gs.fill} />
            <Btn label="Pas d’entraînement" size="sm" variant="secondary" onPress={() => run(() => salleApi.annoncer('fermee'))} style={gs.fill} />
          </View>
        )}
      </Card>
      <Sheet visible={isOpen} onClose={() => setOpen(false)} title="Salle aujourd’hui" sub="Affiché sur l’accueil de tous, jusqu’à ce soir">
        <View style={s.form}>
          <Chips>
            {(Object.keys(ETAT) as Statut[]).map(k => (
              <Chip key={k} label={ETAT[k].titre} tint={tone[ETAT[k].t]} isOn={statut === k} onPress={() => setStatut(k)} />
            ))}
          </Chips>
          <Input label="Un mot (facultatif)" placeholder="Jusqu’à 22 h, salle B…" value={mot} onChangeText={setMot} maxLength={120} />
          <Btn label="Enregistrer" isLoad={isBusy} onPress={() => run(() => salleApi.annoncer(statut, mot))} />
          {!!etat && <Btn label="Revenir à « comme d’habitude »" variant="ghost" onPress={() => run(salleApi.effacer)} />}
        </View>
      </Sheet>
    </>
  );
}

const s = StyleSheet.create({
  card: { gap: sp.md },
  top: { gap: sp.md },
  icon: { width: 44 },
  acts: { gap: sp.sm },
  form: { gap: sp.md },
  viennent: { color: C.textMain },
});
