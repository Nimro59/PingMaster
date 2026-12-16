import { useLocalSearchParams, useRouter } from 'expo-router';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { PtsBars } from '@/components/club/PtsBars';
import { StatGrid, type Stat } from '@/components/club/StatTile';
import { Avatar } from '@/components/ui/Avatar';
import { Badge } from '@/components/ui/Badge';
import { Card } from '@/components/ui/Card';
import { Empty } from '@/components/ui/Empty';
import { Group, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { Notice } from '@/components/ui/Notice';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { gs, sp, txt } from '@/constants/theme';
import { useFicheFFTT } from '@/hooks/useFiche';
import { progTone } from '@/hooks/useStats';
import type { CritTour, FicheFFTT, PartieFFTT } from '@/types';
import {
  catLabel,
  cltLabel,
  critPlace,
  deltaDec,
  deltaLabel,
  dmy,
  plural,
  ptsLabel,
  SEXE_LABEL,
  sourceFFTT,
  TYPE_LABEL,
} from '@/utils/fmt';

const MAX_PARTIES = 60;

const rangLabel = (r: number | null | undefined) => (r == null ? '—' : r === 1 ? '1er' : `${r}e`);

// Points: monthly situation; official: points of the phase (they give the classement); season: since the start.
function toStats(f: FicheFFTT): Stat[] {
  return [
    { label: 'Points', value: ptsLabel(f.points), icon: 'stats-chart-outline', t: 'primary', sub: 'Situation du mois' },
    {
      label: 'Classement',
      value: cltLabel(f.clt),
      icon: 'ribbon-outline',
      t: 'accent',
      sub: f.officiels == null ? 'Non classé' : `${ptsLabel(f.officiels, true)} officiels`,
    },
    {
      label: 'Progression',
      value: deltaLabel(f.progression),
      icon: 'trending-up',
      t: progTone(f.progression),
      sub: `Phase ${f.phase.numero}`,
    },
    {
      label: 'Saison',
      value: deltaLabel(f.saison),
      icon: 'calendar-outline',
      t: progTone(f.saison),
      sub: f.initiaux == null ? 'Pas de points de départ' : `Depuis ${ptsLabel(f.initiaux, true)}`,
    },
  ];
}

export default function FicheFFTTScreen() {
  const router = useRouter();
  const { id, nom } = useLocalSearchParams<{ id: string; nom?: string }>();
  const { fiche, isLoad, isReady, isGone, err, retry, isRefresh, refresh } = useFicheFFTT(id);
  const title = fiche ? `${fiche.prenom} ${fiche.nom}` : nom || 'Joueur';

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back={router.canGoBack()} caption="Fiche FFTT" title={title} />
      {fiche ? (
        <ScrollView
          contentContainerStyle={s.body}
          showsVerticalScrollIndicator={false}
          refreshControl={pull(isRefresh, refresh)}
        >
          <Body f={fiche} onTour={t => router.push({ pathname: '/public/criterium/[id]', params: { id: t.tableau } })} />
        </ScrollView>
      ) : (
        <LoadState isReady={isReady} err={isGone ? null : err} isLoad={isLoad} onRetry={retry} empty={GONE} />
      )}
    </Screen>
  );
}

function Body({ f, onTour }: { f: FicheFFTT; onTour: (t: CritTour) => void }) {
  const r = f.rangs;
  const jouees = f.parties.slice(0, MAX_PARTIES);
  return (
    <>
      <Card style={[gs.row, s.hero]}>
        <Avatar name={`${f.prenom} ${f.nom}`} size={56} />
        <View style={[gs.fill, s.who]}>
          <Text style={txt.h2} numberOfLines={1}>
            {catLabel(f.categorie) ?? 'Catégorie inconnue'}
          </Text>
          <Text style={txt.sub} numberOfLines={1}>
            {[f.sexe ? SEXE_LABEL[f.sexe] : null, f.club].filter(Boolean).join(' · ')}
          </Text>
          <View style={[gs.row, s.tags]}>
            {!!f.type_licence && <Badge label={TYPE_LABEL[f.type_licence]} tone="accent" />}
            {!f.classe && <Badge label="Non classé" tone="muted" />}
          </View>
        </View>
      </Card>

      {f.incomplet && (
        <Notice tone="live" icon="cloud-offline-outline" text="Une partie de la fiche FFTT est momentanément indisponible." />
      )}

      <StatGrid stats={toStats(f)} />

      {!!r && (
        <Group title="Rangs">
          <Row icon="map-outline" t="primary" label="Départemental" right={<Text style={[txt.body, txt.num]}>{rangLabel(r.departement)}</Text>} />
          <Row icon="flag-outline" t="accent" label="Régional" right={<Text style={[txt.body, txt.num]}>{rangLabel(r.region)}</Text>} />
          <Row icon="podium-outline" t="live" label="National" right={<Text style={[txt.body, txt.num]}>{rangLabel(r.national)}</Text>} />
        </Group>
      )}

      {f.phases.length > 0 && (
        <Section title="Points par phase">
          <Card>
            <PtsBars data={f.phases} />
          </Card>
        </Section>
      )}

      {!!f.criterium?.length && (
        <Group title="Critérium fédéral">
          {f.criterium.map(t => (
            <Row
              key={t.tableau}
              icon="trophy-outline"
              t="live"
              label={`Tour ${t.tour} · ${t.division}`}
              sub={[t.niveau, t.date ? dmy(t.date) : null, t.points != null ? `${t.points} pts` : null].filter(Boolean).join(' · ')}
              right={<Text style={[txt.body, txt.num]}>{critPlace(t.rang)}</Text>}
              onPress={() => onTour(t)}
            />
          ))}
        </Group>
      )}

      {jouees.length ? (
        <Group title={`Parties de la saison · ${plural(f.bilan.victoires, 'victoire')}, ${plural(f.bilan.defaites, 'défaite')}`}>
          {jouees.map((p, i) => (
            <PartieRow key={`${p.date}-${i}`} p={p} />
          ))}
        </Group>
      ) : (
        <Section title="Parties de la saison">
          <Card>
            <Text style={[txt.sub, s.none]}>Aucune partie enregistrée à la FFTT cette saison.</Text>
          </Card>
        </Section>
      )}

      <Text style={[txt.sub, txt.num, s.foot]}>{sourceFFTT(f.maj)}</Text>
    </>
  );
}

function PartieRow({ p }: { p: PartieFFTT }) {
  const sub = [p.date ? dmy(p.date) : null, p.epreuve || null, p.forfait ? 'forfait' : null].filter(Boolean).join(' · ');
  return (
    <Row
      icon={p.victoire ? 'checkmark-circle-outline' : 'close-circle-outline'}
      t={p.victoire ? 'success' : 'danger'}
      label={`${p.adversaire}${p.classement ? ` (${p.classement})` : ''}`}
      sub={sub}
      right={p.points == null ? undefined : <Badge label={deltaDec(p.points)} tone={progTone(p.points)} />}
    />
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
  body: { paddingHorizontal: sp.lg, paddingTop: sp.xs, paddingBottom: sp.xxl, gap: sp.lg },
  hero: { gap: sp.md },
  who: { gap: sp.xs },
  tags: { gap: sp.sm, flexWrap: 'wrap', marginTop: sp.xs },
  none: { textAlign: 'center', paddingVertical: sp.md },
  foot: { textAlign: 'center' },
});
