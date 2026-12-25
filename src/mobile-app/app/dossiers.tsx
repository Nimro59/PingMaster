import { useMemo, useState } from 'react';
import { FlatList, KeyboardAvoidingView, StyleSheet, Text, View } from 'react-native';
import { Badge } from '@/components/ui/Badge';
import { Btn } from '@/components/ui/Btn';
import { Check } from '@/components/ui/Check';
import { Chip, Chips } from '@/components/ui/Chip';
import { Empty, Loader } from '@/components/ui/Empty';
import { edge } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { SearchInput } from '@/components/ui/SearchInput';
import { Segmented } from '@/components/ui/Segmented';
import { gs, sp, tone, txt } from '@/constants/theme';
import { useRefresh } from '@/hooks/useStats';
import { PIECES, useDossiers, type Piece } from '@/hooks/useSuivi';
import type { DossierLigne } from '@/types';
import { tell } from '@/utils/ask';
import { catLabel, plural, search } from '@/utils/fmt';

type Vue = 'manque' | 'tous' | 'image';

const IMAGE: { v: boolean | null; label: string; t: 'success' | 'danger' | 'muted' }[] = [
  { v: true, label: 'Oui', t: 'success' },
  { v: false, label: 'Non', t: 'danger' },
  { v: null, label: 'Sans réponse', t: 'muted' },
];

export default function DossiersScreen() {
  const { dos, isReady, err, reload, busy, setPiece, setImage, relancer } = useDossiers(null);
  const { isRefresh, refresh } = useRefresh(() => reload(true));
  const [vue, setVue] = useState<Vue>('manque');
  const [q, setQ] = useState('');
  // A file completed here stays in « À faire » until the view changes: a wrong tick can be undone.
  const [faits, setFaits] = useState<number[]>([]);

  const joueurs = useMemo(() => dos?.joueurs ?? [], [dos]);
  const incomplets = joueurs.filter(j => j.dossier && !j.dossier.complet);
  const isSearch = !!q.trim();
  const rows = useMemo(() => {
    const isAll = vue !== 'manque' || isSearch;
    const base = isAll ? joueurs : joueurs.filter(j => j.dossier && (!j.dossier.complet || faits.includes(j.joueur_id)));
    return search(base, q, j => `${j.nom} ${j.prenom}`);
  }, [joueurs, vue, q, isSearch, faits]);
  const relancables = incomplets.filter(j => j.comptes > 0 && j.reprise !== 'non').map(j => j.joueur_id);

  const onRelance = async () => {
    const r = await relancer(relancables);
    if (r) tell('Relance envoyée', `${plural(r.relances, 'dossier relancé', 'dossiers relancés')} (déjà relancés aujourd’hui : ignorés).`);
  };

  const onPiece = (id: number, p: Piece, v: boolean) => {
    setFaits(l => (l.includes(id) ? l : [...l, id]));
    setPiece(id, p, v);
  };

  const empty = err
    ? { icon: 'cloud-offline-outline' as const, title: 'Chargement impossible', sub: err }
    : isSearch
      ? { icon: 'search' as const, title: 'Aucun licencié à ce nom', sub: 'Cherche par nom ou prénom, dans tous les dossiers du club.' }
      : { icon: 'checkmark-done-outline' as const, title: vue === 'manque' ? 'Tous les dossiers sont complets' : 'Aucun licencié' };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back sub={dos ? `Saison ${dos.saison}` : undefined} title="Suivi administratif">
        <Segmented
          opts={[
            { key: 'manque', label: 'À faire', count: incomplets.length },
            { key: 'tous', label: 'Tous', count: joueurs.length },
            { key: 'image', label: 'Image' },
          ]}
          value={vue}
          onChange={v => {
            setVue(v);
            setFaits([]);
          }}
        />
        {joueurs.length > 0 && <SearchInput value={q} onChangeText={setQ} placeholder="Chercher un licencié" />}
      </Header>
      <KeyboardAvoidingView style={gs.fill} behavior="padding">
        <FlatList
          data={rows}
          keyExtractor={j => String(j.joueur_id)}
          extraData={busy}
          removeClippedSubviews={false}
          renderItem={({ item, index }) => (
            <View style={edge(index, rows.length)}>
              <Ligne
                j={item}
                vue={vue}
                busy={busy}
                onPiece={(p, v) => onPiece(item.joueur_id, p, v)}
                onImage={v => setImage(item.joueur_id, v)}
              />
            </View>
          )}
          contentContainerStyle={s.list}
          keyboardShouldPersistTaps="handled"
          keyboardDismissMode="on-drag"
          refreshControl={pull(isRefresh, refresh)}
          ListHeaderComponent={
            !dos ? null : isSearch ? (
              <Text style={[txt.sub, txt.num, s.count]}>{plural(rows.length, 'résultat')} dans tous les dossiers</Text>
            ) : (
              <View style={s.head}>
                <Text style={[txt.sub, txt.para]}>
                  {vue === 'image'
                    ? `Droit à l’image : ${dos.resume.image_oui} oui, ${dos.resume.image_non} non, ${dos.resume.image_sans} sans réponse.`
                    : `${plural(dos.resume.complets, 'dossier complet', 'dossiers complets')} sur ${dos.resume.dossiers}. Coche ce que tu as reçu : c’est enregistré aussitôt.`}{' '}
                  L’application ne garde que ces cases : aucun document, aucun détail médical.
                </Text>
                {vue === 'manque' && relancables.length > 0 && (
                  <Btn
                    label={`Relancer ${plural(relancables.length, 'famille')}`}
                    variant="secondary"
                    isLoad={busy === 'relance'}
                    onPress={onRelance}
                  />
                )}
              </View>
            )
          }
          ListEmptyComponent={isReady ? <Empty {...empty} /> : <Loader />}
        />
      </KeyboardAvoidingView>
    </Screen>
  );
}

type LigneProps = {
  j: DossierLigne;
  vue: Vue;
  busy: string | null;
  onPiece: (p: Piece, v: boolean) => void;
  onImage: (v: boolean | null) => void;
};

function Ligne({ j, vue, busy, onPiece, onImage }: LigneProps) {
  const d = j.dossier;
  const pieces = PIECES.filter(p => p.key !== 'autorisation' || j.mineur);
  const n = pieces.filter(p => !d?.[p.key]).length;
  return (
    <View style={s.card}>
      <View style={[gs.row, s.top]}>
        <View style={gs.fill}>
          <Text style={txt.body}>
            {j.prenom} {j.nom}
          </Text>
          <Text style={txt.sub}>
            {catLabel(j.categorie) ?? 'Catégorie inconnue'}
            {j.comptes ? '' : ', aucun compte rattaché'}
            {vue === 'image' || !j.reprise || j.reprise === 'oui' ? '' : j.reprise === 'non' ? ', a dit qu’il arrêtait' : ', hésitait à reprendre'}
          </Text>
        </View>
        {vue !== 'image' && d && <Badge label={n ? `Reste ${n}` : 'Complet'} tone={n ? 'live' : 'success'} />}
      </View>
      {vue === 'image' ? (
        <>
          <Chips>
            {IMAGE.map(o => (
              <Chip
                key={String(o.v)}
                label={o.label}
                tint={tone[o.t]}
                isOn={j.image === o.v}
                onPress={() => busy !== `${j.joueur_id}-image` && j.image !== o.v && onImage(o.v)}
              />
            ))}
          </Chips>
          {!!j.image_source && (
            <Text style={txt.sub}>{j.image_source === 'papier' ? 'D’après le formulaire papier.' : 'Répondu dans l’application.'}</Text>
          )}
        </>
      ) : d ? (
        <View style={s.pieces}>
          {pieces.map(p => {
            const isFFTT = p.key === 'licence' && !!d.licence_fftt;
            return (
              <Check
                key={p.key}
                label={isFFTT ? 'Licence (FFTT)' : p.label}
                isOn={!!d[p.key]}
                isLoad={busy === `${j.joueur_id}-${p.key}`}
                onPress={() =>
                  isFFTT
                    ? tell('Licence validée', 'La FFTT l’a validée pour cette saison : rien à cocher.')
                    : onPiece(p.key, !d[p.key])
                }
                style={s.piece}
              />
            );
          })}
        </View>
      ) : (
        <Text style={txt.sub}>Sans licence : pas de dossier d’inscription.</Text>
      )}
    </View>
  );
}

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl },
  head: { gap: sp.md, marginBottom: sp.lg },
  count: { marginBottom: sp.md },
  card: { gap: sp.md, padding: sp.lg },
  top: { gap: sp.md },
  pieces: { flexDirection: 'row', flexWrap: 'wrap', gap: sp.sm },
  piece: { flexGrow: 1, flexBasis: '46%' },
});
