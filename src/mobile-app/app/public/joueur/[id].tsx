import { Ionicons } from '@expo/vector-icons';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { FichePoints } from '@/components/fftt/FichePoints';
import { FicheSaison } from '@/components/fftt/FicheSaison';
import { Source } from '@/components/fftt/Source';
import { Empty } from '@/components/ui/Empty';
import { Group } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { Notice } from '@/components/ui/Notice';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { Segmented } from '@/components/ui/Segmented';
import { C, gs, sp, tone, txt } from '@/constants/theme';
import { useCarnet } from '@/hooks/useCarnet';
import { useFicheFFTT } from '@/hooks/useFiche';
import type { CritTour, FicheFFTT, PartieFFTT } from '@/types';
import { catLabel, deltaDec, dmy, SEXE_LABEL, TYPE_LABEL, vdLabel } from '@/utils/fmt';

type Vue = 'points' | 'saison' | 'parties';

const PERF = { perf: 'Performance', contre: 'Contre-perf.' } as const;

const identite = (f: FicheFFTT) =>
  [
    catLabel(f.categorie),
    f.sexe ? SEXE_LABEL[f.sexe].toLowerCase() : null,
    f.classe ? (f.type_licence ? `licence ${TYPE_LABEL[f.type_licence].toLowerCase()}` : null) : 'non classé',
  ]
    .filter(Boolean)
    .join(', ');

export default function FicheFFTTScreen() {
  const router = useRouter();
  const { id, nom } = useLocalSearchParams<{ id: string; nom?: string }>();
  const { fiche, isLoad, isReady, isGone, err, retry, isRefresh, refresh } = useFicheFFTT(id);
  const [vue, setVue] = useState<Vue>('points');
  const title = fiche ? `${fiche.prenom} ${fiche.nom}` : nom || 'Joueur';
  const onTour = (t: CritTour) => router.push({ pathname: '/public/criterium/[id]', params: { id: t.tableau } });

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back sub={fiche ? identite(fiche) : undefined} title={title}>
        {!!fiche && (
          <Segmented
            opts={[
              { key: 'points', label: 'Points' },
              { key: 'saison', label: 'Saison' },
              { key: 'parties', label: 'Parties', count: fiche.parties.length },
            ]}
            value={vue}
            onChange={setVue}
          />
        )}
      </Header>
      {fiche ? (
        <ScrollView
          key={vue}
          contentContainerStyle={s.body}
          showsVerticalScrollIndicator={false}
          refreshControl={pull(isRefresh, refresh)}
        >
          {fiche.incomplet && (
            <Notice tone="live" icon="cloud-offline-outline" text="Une partie de la fiche FFTT est momentanément indisponible." />
          )}
          {vue === 'points' && <FichePoints f={fiche} />}
          {vue === 'saison' && <FicheSaison f={fiche} onTour={onTour} />}
          {vue === 'parties' && <Parties f={fiche} />}
          <Source maj={fiche.maj} />
        </ScrollView>
      ) : (
        <LoadState isReady={isReady} err={isGone ? null : err} isLoad={isLoad} onRetry={retry} empty={GONE} />
      )}
    </Screen>
  );
}

function Parties({ f }: { f: FicheFFTT }) {
  const router = useRouter();
  const { isOn, find } = useCarnet();
  if (!f.parties.length) {
    return <Empty icon="tennisball-outline" title="Aucune partie" sub="Aucune partie enregistrée à la FFTT cette saison." />;
  }
  return (
    <Group title={vdLabel(f.bilan)} sub={isOn ? 'Touche une partie pour noter ce que tu as vu, dans ton carnet' : undefined} isFull>
      {f.parties.map((p, i) => (
        <PartieRow
          key={`${p.date}-${i}`}
          p={p}
          isNoted={!!find(p.adversaire)?.notes.length}
          onPress={isOn ? () => router.push({ pathname: '/carnet/[id]', params: { id: 'nouveau', nom: p.adversaire } }) : undefined}
        />
      ))}
    </Group>
  );
}

function PartieRow({ p, isNoted, onPress }: { p: PartieFFTT; isNoted: boolean; onPress?: () => void }) {
  const sub = [p.date ? dmy(p.date) : null, p.epreuve || null, p.forfait ? 'forfait' : null];
  return (
    <Pressable
      disabled={!onPress}
      onPress={onPress}
      accessibilityRole={onPress ? 'button' : undefined}
      style={({ pressed }) => [gs.row, s.partie, pressed && s.pressed]}
    >
      <View style={gs.fill}>
        <View style={[gs.row, s.nom]}>
          <Text style={[txt.body, s.shrink]} numberOfLines={1}>
            {p.adversaire}
            {p.classement ? ` (${p.classement})` : ''}
          </Text>
          {isNoted && <Ionicons name="book" size={14} color={C.primary} accessibilityLabel="Dans ton carnet" />}
        </View>
        <Text style={[txt.sub, txt.num]} numberOfLines={2}>
          {sub.filter(Boolean).join(', ')}
        </Text>
      </View>
      <View style={s.end}>
        <Text style={[txt.body, { color: tone[p.victoire ? 'success' : 'danger'].fg }]}>
          {p.perf ? PERF[p.perf] : p.victoire ? 'Victoire' : 'Défaite'}
        </Text>
        <Text style={[txt.sub, txt.num]}>{p.points != null ? `${deltaDec(p.points)} pts` : p.validee ? '' : 'En attente'}</Text>
      </View>
    </Pressable>
  );
}

const GONE = (
  <Empty
    icon="person-remove-outline"
    title="Joueur introuvable"
    sub="Ce joueur n’est pas licencié au club cette saison."
  />
);

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingTop: sp.xs, paddingBottom: sp.xxl, gap: sp.xl },
  partie: { gap: sp.md, minHeight: 58, paddingHorizontal: sp.lg, paddingVertical: 10 },
  pressed: { backgroundColor: C.bgElevated },
  nom: { gap: sp.xs },
  shrink: { flexShrink: 1 },
  end: { alignItems: 'flex-end' },
});
