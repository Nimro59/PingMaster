import { useRouter } from 'expo-router';
import { useState } from 'react';
import { FlatList, StyleSheet, Text, View } from 'react-native';
import { ImportSheet } from '@/components/admin/ImportSheet';
import { LicencieSheet } from '@/components/admin/LicencieSheet';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Empty } from '@/components/ui/Empty';
import { edge } from '@/components/ui/Group';
import { LoadState } from '@/components/ui/LoadState';
import { Notice } from '@/components/ui/Notice';
import { PersonRow } from '@/components/ui/PersonRow';
import { pull } from '@/components/ui/Pull';
import { SearchInput } from '@/components/ui/SearchInput';
import { Segmented, type SegOpt } from '@/components/ui/Segmented';
import { sp, txt, type Tone } from '@/constants/theme';
import type { Filtre, useLicencies } from '@/hooks/useLicencies';
import type { DernierImport, Licencie } from '@/types';
import { catLabel, dmy, plural, ptsLabel } from '@/utils/fmt';

type Props = ReturnType<typeof useLicencies>;
type Cpt = Exclude<keyof DernierImport, 'id' | 'date' | 'par'>;

const FILTRES: SegOpt<Filtre>[] = [
  { key: 'actifs', label: 'Actifs' },
  { key: 'inactifs', label: 'Inactifs' },
  { key: 'sans', label: 'Non-licenciés' },
];

const NOUN: Record<Filtre, [string, string]> = {
  actifs: ['licencié actif', 'licenciés actifs'],
  inactifs: ['licencié inactif', 'licenciés inactifs'],
  sans: ['non-licencié', 'non-licenciés'],
};

const NONE: Record<Filtre, { title: string; sub: string }> = {
  actifs: { title: 'Aucun licencié actif', sub: 'Importe le fichier des licenciés du club pour remplir la liste.' },
  inactifs: { title: 'Aucun licencié inactif', sub: 'Un licencié absent du fichier importé passe inactif.' },
  sans: { title: 'Aucun non-licencié', sub: 'Parents, joueurs à l’essai : ajoute-les avec « Ajouter un non-licencié ».' },
};

const CPTS: [Cpt, string, string, Tone][] = [
  ['nouveaux', 'nouveau', 'nouveaux', 'primary'],
  ['modifies', 'modifié', 'modifiés', 'accent'],
  ['rapproches', 'rapproché', 'rapprochés', 'accent'],
  ['reactives', 'réactivé', 'réactivés', 'success'],
  ['desactives', 'désactivé', 'désactivés', 'live'],
  ['erreurs', 'erreur', 'erreurs', 'danger'],
];

export function LicenciesTab(p: Props) {
  const { list, rows, counts, q, filtre, save, imp } = p;
  const router = useRouter();
  const [selId, setSel] = useState<number | null>(null);
  const [isAdd, setAdd] = useState(false);
  const [isImp, setImp] = useState(false);
  const sel = list.find(l => l.id === selId);
  const isSearch = !!q.trim();
  const isShown = list.length > 0 || (p.isReady && !p.err);

  const openFiche = (id: number) => {
    save.setErr(null);
    setSel(id);
  };

  const openAdd = () => {
    save.setErr(null);
    setAdd(true);
  };

  const closeFiche = () => {
    setSel(null);
    setAdd(false);
  };

  const closeImp = () => {
    imp.reset();
    setImp(false);
  };

  const openJoueur = (l: Licencie) => {
    closeFiche();
    router.push({ pathname: '/joueur/[id]', params: { id: String(l.id), nom: `${l.prenom} ${l.nom}` } });
  };

  const ailleurs = FILTRES.filter(f => f.key !== filtre && counts[f.key] > 0).map(f => `${f.label} (${counts[f.key]})`);
  const empty = isSearch ? (
    <Empty
      icon="search"
      title="Aucun résultat"
      sub={ailleurs.length ? `Trouvé dans : ${ailleurs.join(', ')}.` : 'Cherche par prénom, nom ou n° de licence.'}
    />
  ) : (
    <Empty icon="people-outline" title={NONE[filtre].title} sub={NONE[filtre].sub} />
  );

  return (
    <>
      <FlatList
        data={rows}
        keyExtractor={l => l.id.toString()}
        removeClippedSubviews={false}
        renderItem={({ item, index }) => (
          <View style={edge(index, rows.length)}>
            <LicRow l={item} onPress={() => openFiche(item.id)} />
          </View>
        )}
        ListHeaderComponent={
          isShown ? (
            <View style={s.head}>
              {!!p.err && <Notice text={p.err} />}
              <LastImport d={p.last} parFftt={p.parFftt} onImp={() => setImp(true)} onAdd={openAdd} />
              {p.sansCat > 0 && (
                <Notice
                  tone="live"
                  icon="pricetag-outline"
                  text={`${plural(p.sansCat, 'joueur actif', 'joueurs actifs')} sans catégorie : leur assiduité reste masquée aux autres membres. Complète-la depuis leur fiche.`}
                />
              )}
              <SearchInput
                placeholder="Prénom, nom ou n° de licence"
                value={q}
                onChangeText={p.setQ}
                autoCapitalize="none"
              />
              <Segmented opts={FILTRES} value={filtre} onChange={p.setFiltre} />
              {rows.length > 0 && (
                <Text style={[txt.sub, txt.num]}>
                  {isSearch ? plural(rows.length, 'résultat') : plural(rows.length, ...NOUN[filtre])}
                </Text>
              )}
            </View>
          ) : null
        }
        ListEmptyComponent={
          <LoadState isReady={p.isReady} err={p.err} isLoad={p.isLoad} onRetry={p.reload} empty={empty} />
        }
        contentContainerStyle={s.list}
        keyboardShouldPersistTaps="handled"
        keyboardDismissMode="on-drag"
        showsVerticalScrollIndicator={false}
        refreshControl={pull(p.isLoad, () => p.reload())}
      />
      <LicencieSheet
        l={sel}
        isNew={isAdd}
        isLoad={save.isLoad}
        err={save.err}
        onSave={p.modifier}
        onAdd={p.ajouter}
        onFiche={openJoueur}
        onClose={closeFiche}
      />
      <ImportSheet {...imp} visible={isImp} onClose={closeImp} />
    </>
  );
}

type LastProps = { d: DernierImport | null; parFftt: boolean; onImp: () => void; onAdd: () => void };

// Points always come from the FFTT; with the register held by the FFTT, its daily sync replaces the file import.
function LastImport({ d, parFftt, onImp, onAdd }: LastProps) {
  return (
    <Card style={s.card}>
      {d ? (
        <View style={s.mid}>
          <Text style={txt.h3}>{`${parFftt ? 'Mise à jour' : 'Dernier import'} du ${dmy(d.date)}`}</Text>
          <Text style={txt.sub}>{d.par ? `Par ${d.par}` : parFftt ? 'Par la FFTT' : 'Par un compte supprimé ou la FFTT'}</Text>
          <Text style={[txt.sub, txt.num]}>
            {[plural(d.lignes, 'ligne'), ...CPTS.filter(([k]) => d[k] > 0).map(([k, one, many]) => plural(d[k], one, many))].join(', ')}
          </Text>
        </View>
      ) : (
        <Text style={[txt.sub, txt.para]}>
          Aucun import pour l’instant. Le fichier des licenciés du club (.xlsx ou .csv) remplit la liste ; un aperçu
          s’affiche avant toute modification.
        </Text>
      )}
      <Text style={[txt.sub, txt.para]}>
        {parFftt
          ? 'La liste suit celle de la FFTT chaque nuit : l’import de fichier est désactivé. Points et classements viennent de la FFTT.'
          : 'Points et classements viennent de la FFTT : ceux du fichier sont ignorés.'}
      </Text>
      {!parFftt && <Btn label="Importer un fichier" onPress={onImp} />}
      <Btn label="Ajouter un non-licencié" variant="secondary" onPress={onAdd} />
    </Card>
  );
}

function LicRow({ l, onPress }: { l: Licencie; onPress: () => void }) {
  const name = `${l.nom} ${l.prenom}`;
  const meta = [l.licence ? `N° ${l.licence}` : 'Sans n° de licence', catLabel(l.categorie) ?? 'Sans catégorie'];
  if (l.type_licence === 'loisir') meta.push('loisir');
  if (!l.actif) meta.push('inactif');
  return <PersonRow name={name} sub={meta.join(', ')} right={<Text style={[txt.body, txt.num]}>{ptsLabel(l.points)}</Text>} onPress={onPress} />;
}

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl },
  head: { gap: sp.md, marginBottom: sp.md },
  card: { gap: sp.md },
  mid: { gap: sp.xxs },
});
