import { useMemo, useState } from 'react';
import { FlatList, StyleSheet, Text, View } from 'react-native';
import { Badge } from '@/components/ui/Badge';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Chip, Chips } from '@/components/ui/Chip';
import { Empty, Loader } from '@/components/ui/Empty';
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

const Gap = () => <View style={s.gap} />;

export default function DossiersScreen() {
  const { dos, isReady, err, reload, busy, setPiece, setImage, relancer } = useDossiers(null);
  const { isRefresh, refresh } = useRefresh(() => reload(true));
  const [vue, setVue] = useState<Vue>('manque');
  const [q, setQ] = useState('');

  const joueurs = useMemo(() => dos?.joueurs ?? [], [dos]);
  const incomplets = joueurs.filter(j => j.dossier && !j.dossier.complet);
  const rows = useMemo(() => {
    const base = vue === 'manque' ? joueurs.filter(j => j.dossier && !j.dossier.complet) : joueurs;
    return search(base, q, j => `${j.nom} ${j.prenom}`);
  }, [joueurs, vue, q]);
  const relancables = incomplets.filter(j => j.comptes > 0).map(j => j.joueur_id);

  const onRelance = async () => {
    const r = await relancer(relancables);
    if (r) tell('Relance envoyée', `${plural(r.relances, 'dossier relancé', 'dossiers relancés')} (déjà relancés aujourd’hui : ignorés).`);
  };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back caption={dos ? `Saison ${dos.saison}` : 'Bureau'} title="Suivi administratif">
        <Segmented
          opts={[
            { key: 'manque', label: 'À compléter', count: incomplets.length },
            { key: 'tous', label: 'Tous', count: joueurs.length },
            { key: 'image', label: 'Image' },
          ]}
          value={vue}
          onChange={setVue}
        />
        {joueurs.length > 8 && <SearchInput value={q} onChangeText={setQ} placeholder="Nom du licencié" />}
      </Header>
      <FlatList
        data={rows}
        keyExtractor={j => String(j.joueur_id)}
        renderItem={({ item }) => (
          <Ligne j={item} vue={vue} busy={busy} onPiece={(p, v) => setPiece(item.joueur_id, p, v)} onImage={v => setImage(item.joueur_id, v)} />
        )}
        ItemSeparatorComponent={Gap}
        contentContainerStyle={s.list}
        refreshControl={pull(isRefresh, refresh)}
        ListHeaderComponent={
          dos ? (
            <View style={s.head}>
              <Text style={[txt.sub, txt.para]}>
                {dos.resume.complets} / {dos.resume.dossiers} dossiers complets · droit à l’image : {dos.resume.image_oui} oui,{' '}
                {dos.resume.image_non} non, {dos.resume.image_sans} sans réponse. Statuts seulement : aucun document, aucun
                détail médical.
              </Text>
              {vue === 'manque' && relancables.length > 0 && (
                <Btn
                  label={`Relancer ${plural(relancables.length, 'famille')}`}
                  icon="notifications-outline"
                  variant="secondary"
                  isLoad={busy === 'relance'}
                  onPress={onRelance}
                />
              )}
            </View>
          ) : null
        }
        ListEmptyComponent={
          !isReady ? (
            <Loader />
          ) : (
            <Empty
              icon={err ? 'cloud-offline-outline' : 'checkmark-done-outline'}
              title={err ? 'Chargement impossible' : vue === 'manque' ? 'Tous les dossiers sont complets.' : 'Aucun licencié.'}
              sub={err ?? undefined}
            />
          )
        }
      />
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
  return (
    <Card style={s.card}>
      <View style={[gs.row, s.top]}>
        <View style={gs.fill}>
          <Text style={txt.body} numberOfLines={1}>
            {j.nom} {j.prenom}
          </Text>
          <Text style={txt.sub}>
            {catLabel(j.categorie)}
            {j.comptes ? '' : ' · aucun compte rattaché'}
          </Text>
        </View>
        {vue !== 'image' && d && <Badge label={d.complet ? 'Complet' : 'Incomplet'} tone={d.complet ? 'success' : 'danger'} />}
      </View>
      {vue !== 'image' &&
        (d ? (
          <Chips>
            {PIECES.filter(p => p.key !== 'autorisation' || j.mineur).map(p => {
              const isFFTT = p.key === 'licence' && !!d.licence_fftt;
              return (
                <Chip
                  key={p.key}
                  label={isFFTT ? 'Licence · FFTT' : p.label}
                  tint={tone.success}
                  isOn={!!d[p.key]}
                  onPress={() => {
                    if (isFFTT) return tell('Licence validée', 'La FFTT l’a validée pour cette saison : rien à cocher.');
                    if (busy !== `${j.joueur_id}-${p.key}`) onPiece(p.key, !d[p.key]);
                  }}
                />
              );
            })}
          </Chips>
        ) : (
          <Text style={txt.sub}>Sans licence : pas de dossier d’inscription.</Text>
        ))}
      {vue === 'image' && (
        <View style={s.img}>
          <Text style={txt.sub}>Droit à l’image {j.image_source === 'papier' ? '(formulaire papier)' : j.image_source ? '(dans l’app)' : ''}</Text>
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
        </View>
      )}
    </Card>
  );
}

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl },
  head: { gap: sp.md, marginBottom: sp.lg },
  gap: { height: sp.sm },
  card: { gap: sp.md },
  top: { gap: sp.md },
  img: { gap: sp.sm },
});
