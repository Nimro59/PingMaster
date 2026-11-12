import { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Empty, Loader } from '@/components/ui/Empty';
import { Group, Row } from '@/components/ui/Group';
import { Input } from '@/components/ui/Input';
import { Notice } from '@/components/ui/Notice';
import { Sheet } from '@/components/ui/Sheet';
import { Toggle } from '@/components/ui/Toggle';
import { C, sp, txt } from '@/constants/theme';
import { champApi, useRegles } from '@/hooks/useEquipes';
import type { Regle } from '@/types';

type Edit = { r: Regle; division: string | null } | null;

const valLabel = (v: number | null | undefined) => (v == null ? 'sans limite' : String(v));

// FFTT values (rules validated by the club's JA1 on 12/11/2026) as defaults; the bureau adapts them here.
export function ReglesTab() {
  const { regles, isReady, err, reload } = useRegles();
  const [edit, setEdit] = useState<Edit>(null);

  if (!isReady) return <Loader />;
  if (err) return <Empty icon="cloud-offline-outline" title="Chargement impossible" sub={err} />;

  const toggles = regles.filter(r => !r.nombre);
  const nombres = regles.filter(r => r.nombre && !r.divisions);
  const divs = regles.filter(r => !!r.divisions);

  const flip = async (r: Regle, v: boolean) => {
    if (await champApi.rule(r.code, v ? 1 : 0)) reload(true);
  };

  const drop = async (r: Regle, division: string) => {
    if (await champApi.dropRule(r.code, division)) reload(true);
  };

  return (
    <View style={s.wrap}>
      <Group title="Contrôles">
        {toggles.map(r => (
          <Row
            key={r.code}
            icon="shield-checkmark-outline"
            t={r.valeur ? 'success' : 'muted'}
            label={r.libelle}
            sub={r.article || undefined}
            right={<Toggle value={!!r.valeur} onChange={v => flip(r, v)} label={r.libelle} />}
          />
        ))}
      </Group>
      <Group title="Limites">
        {nombres.map(r => (
          <Row
            key={r.code}
            icon="options-outline"
            t="primary"
            label={r.libelle}
            sub={`${r.article} · FFTT : ${valLabel(r.defaut)}`}
            right={<Text style={[txt.body, txt.num]}>{valLabel(r.valeur)}</Text>}
            onPress={() => setEdit({ r, division: null })}
          />
        ))}
      </Group>
      {divs.map(r => (
        <Group key={r.code} title={`${r.libelle} par division`}>
          {(r.divisions ?? []).map(d => (
            <Row
              key={d.division}
              icon="podium-outline"
              t="accent"
              label={d.division || 'Toutes divisions'}
              sub={`${valLabel(d.valeur)} points`}
              right={<IconBtn icon="trash-outline" size={32} label="Retirer" onPress={() => drop(r, d.division)} />}
            />
          ))}
          <Row icon="add" t="muted" label="Ajouter une division" onPress={() => setEdit({ r, division: '' })} />
        </Group>
      ))}
      <Text style={txt.sub}>
        Ce ne sont que des avertissements pour le capitaine, jamais un blocage. Valeurs par défaut : règlements FFTT 2025 ; les
        règles du comité (ex. D4 : 550 points au plus) s’ajoutent par division.
      </Text>
      <RegleSheet
        edit={edit}
        onSave={async (code, valeur, division) => {
          const ok = await champApi.rule(code, valeur, division ?? undefined);
          if (ok) reload(true);
          return ok;
        }}
        onClose={() => setEdit(null)}
      />
    </View>
  );
}

type SheetProps = {
  edit: Edit;
  onSave: (code: string, valeur: number | null, division: string | null) => Promise<boolean>;
  onClose: () => void;
};

function RegleSheet({ edit, onSave, onClose }: SheetProps) {
  const [val, setVal] = useState('');
  const [div, setDiv] = useState('');
  const [isLoad, setLoad] = useState(false);
  const isDiv = edit?.division !== null && edit?.division !== undefined;

  useEffect(() => {
    if (!edit) return;
    setVal(edit.r.valeur == null ? '' : String(edit.r.valeur));
    setDiv(edit.division ?? '');
  }, [edit]);

  if (!edit) return null;
  const n = val.trim() === '' ? null : /^\d{1,4}$/.test(val.trim()) ? Number(val.trim()) : NaN;
  const err = Number.isNaN(n) ? 'Un nombre entier (vide : sans limite).' : isDiv && !div.trim() ? 'Indique la division.' : null;

  const save = async () => {
    setLoad(true);
    const ok = await onSave(edit.r.code, Number.isNaN(n) ? null : n, isDiv ? div.trim() : null);
    setLoad(false);
    if (ok) onClose();
  };

  return (
    <Sheet visible={!!edit} onClose={onClose} title={edit.r.libelle} sub={edit.r.article}>
      <View style={s.sheet}>
        {isDiv && <Input label="Division" placeholder="D4" value={div} onChangeText={setDiv} maxLength={60} />}
        <Input
          label="Valeur"
          placeholder="Vide : sans limite"
          value={val}
          onChangeText={setVal}
          keyboardType="number-pad"
          maxLength={4}
        />
        {!!err && <Notice text={err} tone="live" />}
        <Btn label="Enregistrer" icon="checkmark" size="lg" isLoad={isLoad} disabled={!!err} onPress={save} />
      </View>
    </Sheet>
  );
}

const s = StyleSheet.create({
  wrap: { gap: sp.xl },
  sheet: { gap: sp.lg, paddingBottom: sp.md, borderColor: C.border },
});
