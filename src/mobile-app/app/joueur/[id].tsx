import { useLocalSearchParams, useRouter } from 'expo-router';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { StatGrid, type Stat } from '@/components/club/StatTile';
import { StatusBadge } from '@/components/tournoi/TournoiCard';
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
import { C, gs, rad, sp, tone, txt } from '@/constants/theme';
import { useFiche } from '@/hooks/useFiche';
import { assidTone, progTone } from '@/hooks/useStats';
import type { Assid, Fiche } from '@/types';
import {
  catLabel,
  cltLabel,
  dateLabel,
  deltaLabel,
  placeLabel,
  plural,
  ptsLabel,
  SEXE_LABEL,
  sourceFFTT,
  TYPE_LABEL,
} from '@/utils/fmt';

const rangLabel = (r: number | null) => (r == null ? '—' : r === 1 ? '1er' : `${r}e`);

// Points: the FFTT monthly situation; classement: the official points of the phase; progression: the difference.
function toStats(f: Fiche): Stat[] {
  return [
    {
      label: 'Points',
      value: ptsLabel(f.points),
      icon: 'stats-chart-outline',
      t: 'primary',
      sub: f.points == null ? 'Pas de points FFTT' : 'Situation du mois',
    },
    {
      label: 'Classement',
      value: cltLabel(f.clt),
      icon: 'ribbon-outline',
      t: 'accent',
      sub: f.classe ? 'Points officiels de la phase' : 'Non classé',
    },
    {
      label: 'Rang au club',
      value: rangLabel(f.rang),
      icon: 'trophy-outline',
      t: 'live',
      sub: f.classe ? 'Parmi les classés' : 'Non classé',
    },
    {
      label: 'Progression',
      value: deltaLabel(f.progression),
      icon: 'trending-up',
      t: progTone(f.progression),
      sub: !f.classe
        ? 'Non classé'
        : f.progression == null
          ? 'Situation du mois à venir'
          : `Depuis le début de la phase ${f.phase.numero}`,
    },
  ];
}

export default function JoueurScreen() {
  const { id, nom } = useLocalSearchParams<{ id: string; nom?: string }>();
  const { fiche, isLoad, isReady, isGone, err, retry, isRefresh, refresh } = useFiche(id);
  const title = fiche ? `${fiche.prenom} ${fiche.nom}` : nom || 'Joueur';

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back caption="Fiche joueur" title={title} />
      {fiche ? (
        <ScrollView
          contentContainerStyle={s.body}
          showsVerticalScrollIndicator={false}
          refreshControl={pull(isRefresh, refresh)}
        >
          <Body f={fiche} />
        </ScrollView>
      ) : (
        <LoadState isReady={isReady} err={isGone ? null : err} isLoad={isLoad} onRetry={retry} empty={GONE} />
      )}
    </Screen>
  );
}

function Body({ f }: { f: Fiche }) {
  const router = useRouter();
  const hasTags = !!f.licence || !!f.type_licence || !f.classe;

  return (
    <>
      <Card style={[gs.row, s.hero]}>
        <Avatar name={`${f.prenom} ${f.nom}`} size={56} />
        <View style={[gs.fill, s.who]}>
          <Text style={txt.h2} numberOfLines={1}>
            {catLabel(f.categorie) ?? 'Catégorie non renseignée'}
          </Text>
          {!!f.sexe && <Text style={txt.sub}>{SEXE_LABEL[f.sexe] ?? f.sexe}</Text>}
          {hasTags && (
            <View style={[gs.row, s.tags]}>
              {!!f.licence && <Badge label={`Licence ${f.licence}`} tone="muted" icon="card-outline" />}
              {!!f.type_licence && <Badge label={TYPE_LABEL[f.type_licence]} tone="accent" />}
              {!f.classe && <Badge label="Non classé" tone="muted" />}
            </View>
          )}
        </View>
      </Card>

      {!f.actif && (
        <Notice
          tone="live"
          icon="eye-off-outline"
          text="Ce joueur n’est plus licencié au club : sa fiche n’est visible que par le bureau, lui-même et ses parents rattachés."
        />
      )}

      <StatGrid stats={toStats(f)} />

      {(f.points != null || !!f.fftt_id) && (
        <Text style={[txt.sub, txt.num, s.source]}>{f.maj ? sourceFFTT(f.maj) : 'Données FFTT indisponibles'}</Text>
      )}

      {!!f.fftt_id && (
        <Group title="FFTT">
          <Row
            icon="stats-chart-outline"
            t="primary"
            label="Fiche FFTT"
            sub="Points par phase, parties de la saison, rangs"
            onPress={() =>
              router.push({
                pathname: '/public/joueur/[id]',
                params: { id: f.fftt_id ?? '', nom: `${f.prenom} ${f.nom}` },
              })
            }
          />
        </Group>
      )}

      {f.assiduite !== undefined && <AssidCard a={f.assiduite} />}

      {!!f.equipes.length && (
        <Group title="Championnat · saison en cours">
          {f.equipes.map(e => (
            <Row
              key={e.id}
              icon="people-circle-outline"
              t="primary"
              label={e.nom}
              sub={[`Phase ${e.phase}`, e.division, e.titulaire === null ? 'en renfort' : null, plural(e.rencontres, 'rencontre')]
                .filter(Boolean)
                .join(' · ')}
            />
          ))}
        </Group>
      )}

      {f.tournois.length ? (
        <Group title="Tournois joués">
          {f.tournois.map(t => (
            <Row
              key={t.id}
              icon="trophy-outline"
              t="accent"
              label={t.nom}
              sub={dateLabel(t.date)}
              right={t.place ? <Badge label={placeLabel(t.place)} tone={t.place <= 3 ? 'live' : 'muted'} /> : <StatusBadge status={t.status} />}
            />
          ))}
        </Group>
      ) : (
        <Section title="Tournois joués">
          <Card>
            <Text style={[txt.sub, s.none]}>Aucun tournoi interne joué pour l’instant.</Text>
          </Card>
        </Section>
      )}
    </>
  );
}

function AssidCard({ a }: { a: Assid | null }) {
  const t = a ? assidTone(a.pourcentage) : 'muted';
  return (
    <Section title="Assiduité">
      <Card style={s.assid}>
        {a ? (
          <>
            <View style={gs.between}>
              <Text style={[txt.h1, txt.num, { color: tone[t].fg }]}>{a.pourcentage}%</Text>
              <Text style={[txt.sub, txt.num]}>
                {a.present}/{a.total} séances
              </Text>
            </View>
            <View style={s.track}>
              <View style={[s.fill, { width: `${a.pourcentage}%`, backgroundColor: tone[t].fg }]} />
            </View>
          </>
        ) : (
          <Text style={[txt.sub, s.none]}>Aucune présence pointée pour l’instant.</Text>
        )}
      </Card>
    </Section>
  );
}

const GONE = (
  <Empty
    icon="person-remove-outline"
    title="Joueur introuvable"
    sub="Ce joueur n’existe pas ou sa fiche n’est plus visible."
  />
);

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingTop: sp.xs, paddingBottom: sp.xxl, gap: sp.lg },
  hero: { gap: sp.md },
  who: { gap: sp.xs },
  tags: { gap: sp.sm, flexWrap: 'wrap', marginTop: sp.xs },
  none: { textAlign: 'center', paddingVertical: sp.md },
  source: { textAlign: 'center', marginTop: -sp.sm },
  assid: { gap: sp.md },
  track: { height: 6, borderRadius: rad.full, backgroundColor: C.border, overflow: 'hidden' },
  fill: { height: '100%', borderRadius: rad.full },
});
