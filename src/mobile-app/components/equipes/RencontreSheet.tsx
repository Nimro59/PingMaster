import { useEffect, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Chip, Chips } from '@/components/ui/Chip';
import { Row } from '@/components/ui/Group';
import { Input } from '@/components/ui/Input';
import { Notice } from '@/components/ui/Notice';
import { Sheet } from '@/components/ui/Sheet';
import { Toggle } from '@/components/ui/Toggle';
import { gs, sp, txt } from '@/constants/theme';
import type { RencontreForm } from '@/hooks/useEquipes';
import type { Officiel, RencontreDetail } from '@/types';
import { dmy, frToIso, isHeure } from '@/utils/fmt';

export type RencontreSave = Partial<RencontreForm> & {
  statut?: 'prevue' | 'reportee';
  juge_arbitre_id?: number | null;
  prevenir?: boolean;
};

type Props = {
  visible: boolean;
  r: RencontreDetail | null;
  equipe: string;
  isBureau: boolean;
  journee?: number;
  officiels?: Officiel[];
  onSave: (f: RencontreSave) => Promise<boolean>;
  onDelete?: () => void;
  onClose: () => void;
};

// New match (bureau) or edit: the captain changes the date, time, place or postpones; the bureau changes everything.
export function RencontreSheet({ visible, r, equipe, isBureau, journee = 1, officiels = [], onSave, onDelete, onClose }: Props) {
  const [j, setJ] = useState('1');
  const [date, setDate] = useState('');
  const [heure, setHeure] = useState('');
  const [dom, setDom] = useState(true);
  const [adv, setAdv] = useState('');
  const [lieu, setLieu] = useState('');
  const [adresse, setAdresse] = useState('');
  const [isReport, setReport] = useState(false);
  const [ja, setJa] = useState<number | null>(null);
  const [isLoad, setLoad] = useState(false);
  const isNew = !r;
  const jas = officiels.filter(o => o.grade.startsWith('JA'));

  useEffect(() => {
    if (!visible) return;
    setJ(String(r?.journee ?? journee));
    setDate(r ? dmy(r.date).replace(/\//g, '-') : '');
    setHeure(r?.heure ?? '');
    setDom(r?.domicile ?? true);
    setAdv(r?.adversaire ?? '');
    setLieu(r?.lieu ?? '');
    setAdresse(r?.adresse ?? '');
    setReport(r?.statut === 'reportee');
    setJa(r?.juge_arbitre?.joueur_id ?? null);
  }, [visible, r, journee]);

  const iso = frToIso(date);
  const err = !iso
    ? 'Date au format JJ-MM-AAAA.'
    : heure && !isHeure(heure)
      ? 'Heure au format HH:MM.'
      : isBureau && !adv.trim()
        ? 'Indique l’adversaire (ou « Exempt »).'
        : isBureau && !(Number(j) >= 1 && Number(j) <= 30)
          ? 'Journée de 1 à 30.'
          : null;

  const save = async () => {
    if (!iso) return;
    const base: RencontreSave = { date: iso, heure: heure || null, lieu: lieu.trim() || null, adresse: adresse.trim() || null };
    const f: RencontreSave = isBureau ? { ...base, journee: Number(j), domicile: dom, adversaire: adv.trim() } : base;
    if (!isNew) {
      f.statut = isReport ? 'reportee' : 'prevue';
      if (isBureau) f.juge_arbitre_id = ja;
    }
    setLoad(true);
    const ok = await onSave(f);
    setLoad(false);
    if (ok) onClose();
  };

  return (
    <Sheet visible={visible} onClose={onClose} title={isNew ? 'Nouvelle rencontre' : 'Modifier la rencontre'} sub={equipe}>
      <ScrollView contentContainerStyle={s.body} keyboardShouldPersistTaps="handled" bounces={false}>
        {isBureau && (
          <View style={[gs.row, s.pair]}>
            <Input label="Journée" value={j} onChangeText={setJ} keyboardType="number-pad" maxLength={2} wrapStyle={s.small} />
            <Input
              label="Adversaire"
              placeholder="TT Mâcon 2"
              value={adv}
              onChangeText={setAdv}
              maxLength={80}
              wrapStyle={gs.fill}
            />
          </View>
        )}
        <View style={[gs.row, s.pair]}>
          <Input
            label="Date"
            icon="calendar-outline"
            placeholder="JJ-MM-AAAA"
            value={date}
            onChangeText={setDate}
            keyboardType="numbers-and-punctuation"
            maxLength={10}
            wrapStyle={gs.fill}
          />
          <Input
            label="Heure"
            placeholder="HH:MM"
            value={heure}
            onChangeText={setHeure}
            keyboardType="numbers-and-punctuation"
            maxLength={5}
            wrapStyle={s.small}
          />
        </View>
        {isBureau && (
          <Chips>
            <Chip label="Domicile" isDot={false} isOn={dom} onPress={() => setDom(true)} />
            <Chip label="Extérieur" isDot={false} isOn={!dom} onPress={() => setDom(false)} />
          </Chips>
        )}
        <Input label="Salle" icon="location-outline" placeholder="Nom de la salle" value={lieu} onChangeText={setLieu} maxLength={120} />
        <Input label="Adresse" placeholder="Pour l’itinéraire" value={adresse} onChangeText={setAdresse} maxLength={200} />
        {!isNew && (
          <Row
            icon="time-outline"
            t="live"
            label="Rencontre reportée"
            sub="Nouvelle date à venir"
            right={<Toggle value={isReport} onChange={setReport} label="Rencontre reportée" />}
          />
        )}
        {!isNew && isBureau && dom && (
          <View>
            <Text style={[txt.caption, s.label]}>Juge-arbitre du club</Text>
            {jas.length ? (
              <Chips>
                <Chip label="Aucun" isDot={false} isOn={ja === null} onPress={() => setJa(null)} />
                {jas.map(o => (
                  <Chip
                    key={`${o.joueur_id}-${o.grade}`}
                    label={`${o.prenom} ${o.nom} · ${o.grade}`}
                    isDot={false}
                    isOn={ja === o.joueur_id}
                    onPress={() => setJa(o.joueur_id)}
                  />
                ))}
              </Chips>
            ) : (
              <Text style={txt.sub}>Ajoute les JA du club dans « Gérer le championnat » → Officiels.</Text>
            )}
          </View>
        )}
        {!isNew && <Text style={txt.sub}>Composition publiée : les convoqués sont prévenus du changement.</Text>}
        {!!err && <Notice text={err} tone="live" />}
        <Btn label="Enregistrer" icon="checkmark" size="lg" isLoad={isLoad} disabled={!!err} onPress={save} />
        {!!onDelete && <Btn label="Supprimer la rencontre" icon="trash-outline" variant="ghost" onPress={onDelete} />}
      </ScrollView>
    </Sheet>
  );
}

const s = StyleSheet.create({
  body: { gap: sp.lg },
  pair: { gap: sp.md, alignItems: 'flex-start' },
  small: { width: 96 },
  label: { marginBottom: sp.sm },
});
