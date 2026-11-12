import { ReactNode, useEffect, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Group, Row } from '@/components/ui/Group';
import { Input } from '@/components/ui/Input';
import { Notice } from '@/components/ui/Notice';
import { Segmented, type SegOpt } from '@/components/ui/Segmented';
import { Sheet } from '@/components/ui/Sheet';
import { Toggle } from '@/components/ui/Toggle';
import { gs, sp, txt } from '@/constants/theme';
import type { Reglages } from '@/hooks/useTournoi';
import type { Arbitrage, Tournoi } from '@/types';
import { dmy, frToIso, isHeure } from '@/utils/fmt';

type Props = {
  visible: boolean;
  t: Tournoi | null;
  isLoad: boolean;
  onSave: (r: Reglages) => Promise<boolean>;
  onDelete?: () => void;
  onClose: () => void;
};

type Nb = '2' | '3' | '4';
type Format = 'simple' | 'double';

const ARBITRES: { key: Arbitrage; label: string }[] = [
  { key: 'aucun', label: 'Aucun' },
  { key: 'perdant', label: 'Le perdant' },
  { key: 'vainqueur', label: 'Le vainqueur' },
];

const toFr = (iso?: string | null) => (iso ? dmy(iso).replace(/\//g, '-') : '');

// The other options stay visible but locked once the step they rule is behind.
const lock = <K extends string>(opts: { key: K; label: string }[], value: K, isOn: boolean): SegOpt<K>[] =>
  opts.map(o => ({ ...o, disabled: !isOn && o.key !== value }));

export function ReglagesSheet({ visible, t, isLoad, onSave, onDelete, onClose }: Props) {
  const [nom, setNom] = useState('');
  const [jour, setJour] = useState('');
  const [heure, setHeure] = useState('');
  const [cJour, setCJour] = useState('');
  const [cHeure, setCHeure] = useState('');
  const [tables, setTables] = useState('4');
  const [desc, setDesc] = useState('');
  const [format, setFormat] = useState<Format>('simple');
  const [manches, setManches] = useState<Nb>('3');
  const [isPlaces, setPlaces] = useState(false);
  const [isConso, setConso] = useState(false);
  const [isDetail, setDetail] = useState(false);
  const [isHand, setHand] = useState(false);
  const [pas, setPas] = useState('100');
  const [max, setMax] = useState('7');
  const [arb, setArb] = useState<Arbitrage>('aucun');

  useEffect(() => {
    if (!visible) return;
    setNom(t?.nom ?? '');
    setJour(toFr(t?.jour));
    setHeure(t?.heure ?? '');
    setCJour(toFr(t?.cloture?.slice(0, 10)));
    setCHeure(t?.cloture?.slice(11, 16) ?? '');
    setTables(String(t?.nb_tables ?? 4));
    setDesc(t?.description ?? '');
    setFormat(t?.double ? 'double' : 'simple');
    setManches(String(t?.manches ?? 3) as Nb);
    setPlaces(t?.places ?? false);
    setConso(t?.consolante ?? false);
    setDetail(t?.detail ?? false);
    setHand(!!t?.handicap_pas);
    setPas(String(t?.handicap_pas ?? 100));
    setMax(String(t?.handicap_max ?? 7));
    setArb(t?.arbitrage ?? 'aucun');
  }, [visible, t]);

  const status = t?.status ?? 'inscription';
  const isOver = status === 'termine';
  const isOpen = status === 'inscription';
  const canTab = isOpen || status === 'poules';
  const canFormat = isOpen && !t?.nb_inscrits;
  const isoJour = jour ? frToIso(jour) : null;
  const isoClot = cJour ? frToIso(cJour) : null;
  const nTables = Number(tables);
  const err = !nom.trim()
    ? 'Donne un nom au tournoi.'
    : jour && !isoJour
      ? 'Date au format JJ-MM-AAAA.'
      : heure && !isHeure(heure)
        ? 'Heure au format HH:MM.'
        : cJour && !isoClot
          ? 'Clôture : date au format JJ-MM-AAAA.'
          : cHeure && (!isHeure(cHeure) || !cJour)
            ? 'Clôture : une date, puis l’heure au format HH:MM.'
            : !(nTables >= 1 && nTables <= 40)
              ? 'De 1 à 40 tables.'
              : isHand && !(Number(pas) >= 10 && Number(pas) <= 1000 && Number(max) >= 1 && Number(max) <= 20)
                ? 'Handicap : 1 point pour 10 à 1000 points d’écart, 20 points d’avance au plus.'
                : null;

  const save = async () => {
    const r: Reglages = { nom: nom.trim(), jour: isoJour, heure: heure || null, description: desc.trim() || null };
    if (!isOver) {
      Object.assign(r, {
        nb_tables: nTables,
        arbitrage: arb,
        cloture: isoClot ? `${isoClot}T${cHeure || '23:59'}` : null,
        handicap_pas: isHand ? Number(pas) : null,
        handicap_max: isHand ? Number(max) : null,
      });
    }
    if (isOpen) Object.assign(r, { manches: Number(manches), detail: isDetail });
    if (canFormat) r.double = format === 'double';
    if (canTab) Object.assign(r, { places: isPlaces, consolante: isConso || isPlaces });
    if (await onSave(r)) onClose();
  };

  return (
    <Sheet visible={visible} onClose={onClose} title={t ? 'Réglages du tournoi' : 'Nouveau tournoi'} full>
      <ScrollView contentContainerStyle={s.form} keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false}>
        <Input label="Nom" icon="trophy-outline" placeholder="Open du club" value={nom} onChangeText={setNom} />
        <View style={[gs.row, s.pair]}>
          <Input label="Date" placeholder="JJ-MM-AAAA" value={jour} onChangeText={setJour} wrapStyle={gs.fill} />
          <Input label="Heure" placeholder="14:00" value={heure} onChangeText={setHeure} wrapStyle={s.hour} />
        </View>
        {!isOver && (
          <>
            <View style={[gs.row, s.pair]}>
              <Input
                label="Inscriptions jusqu’au"
                placeholder="JJ-MM-AAAA"
                value={cJour}
                onChangeText={setCJour}
                wrapStyle={gs.fill}
              />
              <Input label="À" placeholder="23:59" value={cHeure} onChangeText={setCHeure} wrapStyle={s.hour} />
            </View>
            <Input
              label="Nombre de tables"
              icon="grid-outline"
              keyboardType="number-pad"
              maxLength={2}
              value={tables}
              onChangeText={setTables}
              style={txt.num}
            />
          </>
        )}
        <Input label="Description" placeholder="Horaires, lots, buvette…" value={desc} onChangeText={setDesc} multiline />
        {!isOver && (
          <>
            <Field label="Format" hint={canFormat ? undefined : 'Figé dès le premier inscrit.'}>
              <Segmented
                opts={lock<Format>([{ key: 'simple', label: 'Simple' }, { key: 'double', label: 'Double' }], format, canFormat)}
                value={format}
                onChange={setFormat}
              />
            </Field>
            <Field label="Manches gagnantes" hint="3 : au meilleur des 5 manches.">
              <Segmented
                opts={lock<Nb>([{ key: '2', label: '2' }, { key: '3', label: '3' }, { key: '4', label: '4' }], manches, isOpen)}
                value={manches}
                onChange={setManches}
              />
            </Field>
            <Group title="Tableaux et scores">
              <Row
                icon="podium-outline"
                t="primary"
                label="Tous classés"
                sub="Chacun joue toutes ses places, jusqu’à la dernière."
                right={<Toggle value={isPlaces} onChange={setPlaces} disabled={!canTab} label="Tous classés" />}
              />
              <Row
                icon="git-branch-outline"
                t="accent"
                label="Consolante"
                sub={isPlaces ? 'Comprise dans « tous classés ».' : 'Tableau des non-qualifiés des poules.'}
                right={
                  <Toggle value={isConso || isPlaces} onChange={setConso} disabled={!canTab || isPlaces} label="Consolante" />
                }
              />
              <Row
                icon="list-outline"
                t="muted"
                label="Détail des manches"
                sub="11-8, 9-11… pour départager aux points."
                right={<Toggle value={isDetail} onChange={setDetail} disabled={!isOpen} label="Détail des manches" />}
              />
              <Row
                icon="speedometer-outline"
                t="live"
                label="Handicap"
                sub="Points d’avance au moins bien classé, à chaque manche."
                right={<Toggle value={isHand} onChange={setHand} label="Handicap" />}
              />
            </Group>
            {isHand && (
              <View style={[gs.row, s.pair]}>
                <Input
                  label="1 point par"
                  keyboardType="number-pad"
                  maxLength={4}
                  value={pas}
                  onChangeText={setPas}
                  style={txt.num}
                  wrapStyle={gs.fill}
                  right={<Text style={txt.caption}>pts d’écart</Text>}
                />
                <Input
                  label="Au plus"
                  keyboardType="number-pad"
                  maxLength={2}
                  value={max}
                  onChangeText={setMax}
                  style={txt.num}
                  wrapStyle={s.max}
                  right={<Text style={txt.caption}>pts</Text>}
                />
              </View>
            )}
            <Field label="Arbitre proposé à l’appel" hint="Le perdant ou le vainqueur du match précédent sur la table.">
              <Segmented opts={ARBITRES} value={arb} onChange={setArb} />
            </Field>
          </>
        )}
        {!!err && <Notice text={err} tone="live" icon="information-circle-outline" />}
        <Btn label={t ? 'Enregistrer' : 'Créer le tournoi'} icon="checkmark" size="lg" onPress={save} isLoad={isLoad} disabled={!!err} />
        {!!onDelete && <Btn label="Supprimer le tournoi" icon="trash-outline" variant="danger" onPress={onDelete} />}
      </ScrollView>
    </Sheet>
  );
}

function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <View style={s.field}>
      <Text style={txt.caption}>{label}</Text>
      {children}
      {!!hint && <Text style={txt.sub}>{hint}</Text>}
    </View>
  );
}

const s = StyleSheet.create({
  form: { gap: sp.lg, paddingBottom: sp.lg },
  pair: { gap: sp.sm, alignItems: 'flex-start' },
  hour: { width: 104 },
  max: { width: 112 },
  field: { gap: sp.sm },
});
