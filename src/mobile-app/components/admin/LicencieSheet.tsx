import { useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Row, Section } from '@/components/ui/Group';
import { Input } from '@/components/ui/Input';
import { Notice } from '@/components/ui/Notice';
import { Segmented, type SegOpt } from '@/components/ui/Segmented';
import { Sheet } from '@/components/ui/Sheet';
import { Toggle } from '@/components/ui/Toggle';
import { gs, sp, txt } from '@/constants/theme';
import { formOf, isFftt, patchOf, type LicForm, type Sexe } from '@/hooks/useLicencies';
import type { Licencie } from '@/types';
import { CAT_CODES, catLabel, dmy, ptsLabel, SEXE_LABEL, TYPE_LABEL } from '@/utils/fmt';

type Props = {
  l?: Licencie;
  isNew: boolean;
  isLoad: boolean;
  err: string | null;
  onSave: (l: Licencie, f: LicForm) => Promise<boolean>;
  onAdd: (f: LicForm) => Promise<boolean>;
  onFiche: (l: Licencie) => void;
  onClose: () => void;
};

const SEXES: SegOpt<Sexe>[] = [
  { key: 'F', label: SEXE_LABEL.F },
  { key: 'M', label: SEXE_LABEL.M },
  { key: '-', label: 'Non précisé' },
];

export function LicencieSheet({ l, isNew, ...rest }: Props) {
  if (!l && !isNew) return null;
  return <FicheForm key={l?.id ?? 'new'} l={l} {...rest} />;
}

function FicheForm({ l, isLoad, err, onSave, onAdd, onFiche, onClose }: Omit<Props, 'isNew'>) {
  const [f, setF] = useState(() => formOf(l));
  const canName = !l || !isFftt(l.licence);
  const hasNames = !!f.nom.trim() && !!f.prenom.trim();
  const isDirty = !l || Object.keys(patchOf(l, f)).length > 0;

  const set = <K extends keyof LicForm>(k: K, v: LicForm[K]) => setF(p => ({ ...p, [k]: v }));

  const onSub = async () => {
    if (await (l ? onSave(l, f) : onAdd(f))) onClose();
  };

  const sub = l
    ? [l.licence ? `Licence ${l.licence}` : 'Sans n° de licence', l.type_licence && TYPE_LABEL[l.type_licence]]
        .concat(ptsLabel(l.points, true))
        .filter(Boolean)
        .join(' · ')
    : 'Parent, joueur à l’essai… : une personne sans licence.';

  const cat = catLabel(f.categorie);
  const catHint = !f.categorie
    ? 'Aucune : son assiduité reste masquée aux autres membres, comme celle d’un mineur.'
    : CAT_CODES.includes(f.categorie)
      ? cat
      : `Valeur actuelle non reconnue : ${f.categorie}. Choisis un code.`;

  const etat = f.actif
    ? 'Apparaît dans le classement et l’appel.'
    : l && isFftt(l.licence)
      ? 'Masqué ; réactivé au prochain import s’il figure dans le fichier.'
      : 'Masqué du classement et de l’appel.';

  return (
    <Sheet visible onClose={onClose} title={l ? `${l.prenom} ${l.nom}` : 'Ajouter un non-licencié'} sub={sub}>
      <ScrollView
        style={s.scroll}
        bounces={false}
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
      >
        <View style={s.body}>
          {!!l?.maj_le && <Text style={[txt.sub, txt.num]}>Fiche mise à jour le {dmy(l.maj_le)}.</Text>}

          {canName ? (
            <Section title="Identité">
              <Input
                label="Nom"
                icon="person-outline"
                value={f.nom}
                onChangeText={v => set('nom', v)}
                autoCapitalize="words"
                maxLength={100}
              />
              <Input
                label="Prénom"
                icon="person-outline"
                value={f.prenom}
                onChangeText={v => set('prenom', v)}
                autoCapitalize="words"
                maxLength={100}
              />
            </Section>
          ) : (
            <Text style={[txt.sub, txt.para]}>
              Nom et prénom viennent du fichier d’import : pour les corriger, corrige le fichier puis réimporte.
            </Text>
          )}

          <Section title="Sexe">
            <Segmented opts={SEXES} value={f.sexe} onChange={v => set('sexe', v)} />
          </Section>

          <Section title="Catégorie">
            <View style={[gs.row, s.cats]}>
              {CAT_CODES.map(c => (
                <Btn
                  key={c}
                  label={c}
                  size="sm"
                  variant={f.categorie === c ? 'primary' : 'secondary'}
                  onPress={() => set('categorie', f.categorie === c ? null : c)}
                  style={s.cat}
                />
              ))}
            </View>
            <Text style={[txt.sub, txt.para, s.hint]}>{catHint}</Text>
          </Section>

          {!!l && (
            <Card pad={0} style={s.box}>
              <Row
                icon="power-outline"
                t={f.actif ? 'success' : 'muted'}
                label="Actif"
                sub={etat}
                right={<Toggle value={f.actif} onChange={v => set('actif', v)} label="Actif" />}
              />
            </Card>
          )}

          {!!l && (
            <Card pad={0} style={s.box}>
              <Row
                icon="stats-chart-outline"
                t="primary"
                label="Voir la fiche joueur"
                sub="Points, progression, assiduité et tournois"
                onPress={() => onFiche(l)}
              />
            </Card>
          )}
        </View>
      </ScrollView>
      <View style={s.foot}>
        {!!err && <Notice text={err} />}
        <Btn
          label={l ? 'Enregistrer' : 'Ajouter'}
          icon="checkmark"
          isLoad={isLoad}
          disabled={!isDirty || (canName && !hasNames)}
          onPress={onSub}
        />
      </View>
    </Sheet>
  );
}

const s = StyleSheet.create({
  scroll: { flexGrow: 0, flexShrink: 1 },
  body: { gap: sp.xl, paddingBottom: sp.lg },
  cats: { flexWrap: 'wrap', gap: sp.sm },
  cat: { minWidth: 56 },
  hint: { marginLeft: sp.xs },
  box: { overflow: 'hidden' },
  foot: { gap: sp.md, paddingTop: sp.md },
});
