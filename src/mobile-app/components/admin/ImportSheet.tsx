import { Ionicons } from '@expo/vector-icons';
import { useState, type ReactNode } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { Badge } from '@/components/ui/Badge';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Row } from '@/components/ui/Group';
import { Notice } from '@/components/ui/Notice';
import { Sheet } from '@/components/ui/Sheet';
import { Toggle } from '@/components/ui/Toggle';
import { C, gs, sp, txt, type Tone } from '@/constants/theme';
import { inactifsLabel, isLost, type useImport } from '@/hooks/useLicencies';
import type { Changements, ChampLu, IconName, ImportApercu, ImportFichier, ImportMaj, ImportResume } from '@/types';
import { catLabel, dmy, plural, ptsLabel, TYPE_LABEL } from '@/utils/fmt';

type Imp = ReturnType<typeof useImport>;
type Props = Imp & { visible: boolean; onClose: () => void };

const OPEN_MAX = 5;
const MAX_ITEMS = 100;
const SLOW = 'Le serveur se réveille (jusqu’à une minute)…';

const CHAMP: Record<keyof Changements, string> = {
  licence: 'Licence',
  nom: 'Nom',
  prenom: 'Prénom',
  sexe: 'Sexe',
  categorie: 'Catégorie',
  type_licence: 'Type',
  points: 'Points',
  actif: 'État',
};

type Vals = { [K in keyof Changements]-?: NonNullable<Changements[K]>[0] };

const SHOW: { [K in keyof Vals]: (v: Vals[K]) => string } = {
  licence: v => v ?? '—',
  nom: v => v,
  prenom: v => v,
  sexe: v => v ?? '—',
  categorie: v => catLabel(v) ?? '—',
  type_licence: v => (v ? TYPE_LABEL[v] : '—'),
  points: v => ptsLabel(v),
  actif: v => (v ? 'actif' : 'inactif'),
};

const LU: Record<ChampLu, string> = {
  licence: 'Licence',
  nom: 'Nom',
  prenom: 'Prénom',
  sexe: 'Sexe',
  categorie: 'Catégorie',
  points: 'Points',
  classement: 'Classement',
  type_licence: 'Type',
  naissance: 'Naissance (pour la catégorie, non conservée)',
};

function diff<K extends keyof Vals>(k: K, [avant, apres]: [Vals[K], Vals[K]]) {
  const show = SHOW[k];
  return `${CHAMP[k]} : ${show(avant)} → ${show(apres)}`;
}

const diffs = (c: Changements) =>
  (Object.keys(c) as (keyof Changements)[]).flatMap(k => {
    const d = c[k];
    return d ? [diff(k, d)] : [];
  });

export function ImportSheet({ visible, onClose, ...imp }: Props) {
  const { asset, apercu, bilan, resume } = imp;
  return (
    <Sheet
      visible={visible}
      onClose={onClose}
      full={!!apercu && !bilan}
      title="Importer les licenciés"
      sub={asset?.name ?? 'Fichier du club (.xlsx ou .csv)'}
    >
      {bilan ? (
        <Bilan b={bilan} onClose={onClose} />
      ) : apercu && resume ? (
        <Preview a={apercu} r={resume} imp={imp} onClose={onClose} />
      ) : (
        <Choix imp={imp} />
      )}
    </Sheet>
  );
}

function Choix({ imp }: { imp: Imp }) {
  const { asset, isSend, isSlow, err } = imp;
  return (
    <View style={s.step}>
      <Text style={[txt.sub, txt.para]}>
        Fichier .xlsx ou .csv d’1 Mo au plus, avec au moins les colonnes numéro de licence, nom et prénom. Rien n’est
        modifié avant ta confirmation : un aperçu s’affiche d’abord.
      </Text>
      {isSlow && <Notice tone="live" icon="hourglass-outline" text={SLOW} />}
      {!!err && <Notice text={err} />}
      {isSend ? (
        <Btn label="Envoi" isLoad />
      ) : asset ? (
        <>
          <Btn label="Relancer l’aperçu" icon="refresh" onPress={imp.relancer} />
          <Btn label="Choisir un autre fichier" icon="document-outline" variant="secondary" onPress={imp.choisir} />
        </>
      ) : (
        <Btn label="Choisir un fichier" icon="document-outline" onPress={imp.choisir} />
      )}
    </View>
  );
}

type PreviewProps = { a: ImportApercu; r: ImportResume; imp: Imp; onClose: () => void };

function Preview({ a, r, imp, onClose }: PreviewProps) {
  const { refus, isAJour, massif, isSend, isSlow, err } = imp;
  const globaux = a.avertissements.filter(w => w.ligne == null);
  const parLigne = a.avertissements.filter(w => w.ligne != null);

  return (
    <>
      <ScrollView style={gs.fill} contentContainerStyle={s.body} showsVerticalScrollIndicator={false}>
        {isAJour && <Notice tone="success" icon="checkmark-circle" text="La liste est déjà à jour : rien à modifier." />}
        <Resume r={r} />
        {globaux.map((w, i) => (
          <Notice key={i} tone="live" icon="warning-outline" text={w.motif} />
        ))}
        {massif != null && (
          <Notice
            tone="live"
            icon="warning-outline"
            text={`Avec les refus, ${inactifsLabel(r.absents)} (${massif} %) : vérifie que le fichier est complet et de la saison en cours.`}
          />
        )}

        <Part
          icon="person-add-outline"
          t="primary"
          title="Nouveaux"
          items={a.nouveaux}
          render={n => (
            <Item
              key={n.ligne}
              title={`${n.nom} ${n.prenom}`}
              lines={[
                `Ligne ${n.ligne} · licence ${n.licence}`,
                [catLabel(n.categorie) ?? 'Sans catégorie', n.type_licence && TYPE_LABEL[n.type_licence]]
                  .concat(ptsLabel(n.points, true))
                  .filter(Boolean)
                  .join(' · '),
              ]}
            />
          )}
        />

        <Part
          icon="create-outline"
          t="accent"
          title="Modifiés"
          items={a.modifies}
          render={m => <Item key={m.id} title={`${m.nom} ${m.prenom}`} lines={[`Ligne ${m.ligne}`, ...diffs(m.changements)]} />}
        />

        <Part
          icon="git-merge-outline"
          t="accent"
          title="Rapprochés par le nom"
          items={a.rapproches}
          isOpen
          note="Fiche existante sans numéro de licence et au même nom : elle garde ses présences et ses rattachements. Désactive « Même personne » si ce n’est pas le cas : une nouvelle fiche sera créée."
          render={m => (
            <Match key={m.id} m={m} isSame={!refus.includes(m.id)} isBusy={isSend} onToggle={imp.toggle} />
          )}
        />

        <Part
          icon="person-remove-outline"
          t="danger"
          title="Passent inactifs"
          items={a.absents}
          note="Licenciés actifs absents du fichier : ils passent inactifs, sans être supprimés."
          render={j => (
            <Item key={j.id} title={`${j.nom} ${j.prenom}`} lines={[`Licence ${j.licence}`]} />
          )}
        />

        <Part
          icon="close-circle-outline"
          t="danger"
          title="Erreurs"
          items={a.erreurs}
          isOpen
          note="Ces lignes ne sont pas importées."
          render={e => <Item key={`${e.ligne}-${e.motif}`} title={`Ligne ${e.ligne}`} lines={[e.motif]} />}
        />

        <Part
          icon="warning-outline"
          t="live"
          title="Avertissements"
          items={parLigne}
          note="Seul le champ concerné est ignoré ; la ligne est importée."
          render={w => <Item key={`${w.ligne}-${w.motif}`} title={`Ligne ${w.ligne}`} lines={[w.motif]} />}
        />

        <FichierInfo f={a.fichier} />
      </ScrollView>

      <View style={s.foot}>
        {isSlow && <Notice tone="live" icon="hourglass-outline" text={SLOW} />}
        {!!err && <Notice text={err} />}
        {isAJour ? (
          <Btn label="Fermer" variant="secondary" onPress={onClose} />
        ) : (
          <>
            {r.absents > 0 && <Notice icon="person-remove-outline" text={`${inactifsLabel(r.absents)}.`} />}
            <Btn
              label="Appliquer l’import"
              icon="checkmark"
              variant={r.absents > 0 ? 'danger' : 'primary'}
              isLoad={isSend}
              onPress={imp.appliquer}
            />
          </>
        )}
        <Btn label="Choisir un autre fichier" variant="ghost" size="sm" disabled={isSend} onPress={imp.choisir} />
      </View>
    </>
  );
}

function Bilan({ b, onClose }: { b: ImportApercu; onClose: () => void }) {
  return (
    <View style={s.step}>
      <Notice
        tone="success"
        icon="checkmark-circle"
        text={`Import appliqué le ${dmy(b.date)} : la liste des licenciés est à jour.`}
      />
      <Resume r={b.resume} isDone />
      {b.erreurs.length > 0 && (
        <Text style={[txt.sub, txt.para]}>
          {plural(b.erreurs.length, 'ligne')} en erreur non importée{b.erreurs.length > 1 ? 's' : ''} : corrige-les dans
          le fichier puis réimporte.
        </Text>
      )}
      <Btn label="Fermer" onPress={onClose} />
    </View>
  );
}

function Resume({ r, isDone }: { r: ImportResume; isDone?: boolean }) {
  const cells: [string, number, boolean?][] = [
    ['Nouveaux', r.nouveaux],
    ['Modifiés', r.modifies],
    ['Rapprochés', r.rapproches],
    ['Réactivés', r.reactives],
    [isDone ? 'Passés inactifs' : 'Passent inactifs', r.absents, true],
    ['Inchangés', r.inchanges],
    ['Erreurs', r.erreurs, true],
    ['Historique', r.historique],
  ];
  return (
    <Card style={[gs.row, s.grid]}>
      {cells.map(([label, n, isBad]) => (
        <View key={label} style={[gs.between, s.cell]}>
          <Text style={txt.sub} numberOfLines={1}>
            {label}
          </Text>
          <Text style={[txt.body, txt.num, n === 0 && s.zero, n > 0 && isBad && s.bad]}>{n}</Text>
        </View>
      ))}
    </Card>
  );
}

type PartProps<T> = {
  icon: IconName;
  t: Tone;
  title: string;
  items: T[];
  isOpen?: boolean;
  note?: string;
  render: (x: T) => ReactNode;
};

function Part<T>({ icon, t, title, items, isOpen: open, note, render }: PartProps<T>) {
  const n = items.length;
  const [isOpen, setOpen] = useState(open ?? n <= OPEN_MAX);
  if (!n) return null;
  return (
    <Card pad={0} style={s.box}>
      <Row
        icon={icon}
        t={t}
        label={title}
        onPress={() => setOpen(o => !o)}
        right={
          <View style={[gs.row, s.side]}>
            <Badge label={n} tone={t} />
            <Ionicons name={isOpen ? 'chevron-up' : 'chevron-down'} size={18} color={C.textMuted} />
          </View>
        }
      />
      {isOpen && (
        <>
          {!!note && <Text style={[txt.sub, txt.para, s.note]}>{note}</Text>}
          {items.slice(0, MAX_ITEMS).map(render)}
          {n > MAX_ITEMS && (
            <Text style={[txt.sub, txt.num, s.note]}>… et {plural(n - MAX_ITEMS, 'autre')}</Text>
          )}
        </>
      )}
    </Card>
  );
}

function Item({ title, lines, right }: { title: string; lines: string[]; right?: ReactNode }) {
  return (
    <View style={[gs.row, s.item]}>
      <View style={[gs.fill, s.mid]}>
        <Text style={txt.body} numberOfLines={1}>
          {title}
        </Text>
        {lines.map((l, i) => (
          <Text key={i} style={[txt.sub, txt.num]}>
            {l}
          </Text>
        ))}
      </View>
      {right}
    </View>
  );
}

type MatchProps = { m: ImportMaj; isSame: boolean; isBusy: boolean; onToggle: (id: number) => void };

function Match({ m, isSame, isBusy, onToggle }: MatchProps) {
  const old = isLost(m) ? 'passera inactive' : 'reste telle quelle';
  const lines = isSame
    ? [`Ligne ${m.ligne}`, ...diffs(m.changements)]
    : [`Ligne ${m.ligne}`, `Nouvelle fiche créée ; la fiche existante ${old}.`];
  return (
    <Item
      title={`${m.nom} ${m.prenom}`}
      lines={lines}
      right={
        <View style={s.same}>
          <Text style={txt.caption}>Même personne</Text>
          <Toggle value={isSame} onChange={() => onToggle(m.id)} disabled={isBusy} label={`Même personne : ${m.prenom} ${m.nom}`} />
        </View>
      }
    />
  );
}

function FichierInfo({ f }: { f: ImportFichier }) {
  const lues = (Object.keys(f.colonnes) as ChampLu[]).map(k => `${LU[k]} « ${f.colonnes[k]} »`);
  const format = f.format === 'csv' ? `CSV${f.separateur ? ` (séparateur ${f.separateur})` : ''}` : 'Excel (.xlsx)';
  return (
    <View style={s.file}>
      <Text style={[txt.sub, txt.num, s.small]}>
        {format} · en-tête ligne {f.ligne_entete} · {plural(f.lignes, 'ligne')}
      </Text>
      <Text style={[txt.sub, s.small]}>Colonnes lues : {lues.join(', ')}.</Text>
      {f.ignorees.length > 0 && (
        <Text style={[txt.sub, s.small]}>Colonnes non importées : {f.ignorees.join(', ')}.</Text>
      )}
    </View>
  );
}

const s = StyleSheet.create({
  step: { gap: sp.md },
  body: { gap: sp.md, paddingBottom: sp.lg },
  foot: { gap: sp.sm, paddingTop: sp.md },
  grid: { flexWrap: 'wrap', rowGap: sp.sm, columnGap: sp.lg },
  cell: { flexBasis: '40%', flexGrow: 1, gap: sp.sm },
  zero: { color: C.textMuted },
  bad: { color: C.danger },
  box: { overflow: 'hidden' },
  side: { gap: sp.sm },
  note: { paddingHorizontal: sp.lg, paddingBottom: sp.sm },
  item: {
    gap: sp.md,
    paddingHorizontal: sp.lg,
    paddingVertical: sp.md,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: C.border,
  },
  mid: { gap: sp.xxs },
  same: { alignItems: 'center', gap: sp.xs },
  file: { gap: sp.xs, paddingHorizontal: sp.xs },
  small: { color: C.textMuted },
});
