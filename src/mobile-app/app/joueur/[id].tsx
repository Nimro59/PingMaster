import { useLocalSearchParams, useRouter } from 'expo-router';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { MonthBars } from '@/components/club/MonthBars';
import { StatGrid, type Stat } from '@/components/club/StatTile';
import { CountBars } from '@/components/fftt/CountBars';
import { StatusBadge } from '@/components/tournoi/TournoiRow';
import { Card } from '@/components/ui/Card';
import { Empty } from '@/components/ui/Empty';
import { Group, List, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { Notice } from '@/components/ui/Notice';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { gs, sp, tone, txt } from '@/constants/theme';
import { useFiche } from '@/hooks/useFiche';
import { MOTIF_LABEL } from '@/hooks/useSeances';
import { assidTone, progTone } from '@/hooks/useStats';
import type { Assid, Fiche, Motif, PresencesJoueur } from '@/types';
import { catLabel, cltLabel, dateLabel, deltaLabel, placeLabel, plural, ptsLabel, SEXE_LABEL, sourceFFTT, TYPE_LABEL } from '@/utils/fmt';

// Points: the FFTT monthly situation; classement: the official points of the phase; progression: the difference.
function toStats(f: Fiche): Stat[] {
  return [
    { label: 'Points', value: ptsLabel(f.points), sub: f.points == null ? 'Pas de points FFTT' : 'Situation du mois' },
    { label: 'Classement', value: cltLabel(f.clt), sub: f.classe ? 'Points officiels de la phase' : 'Non classé' },
    { label: 'Rang au club', value: f.rang == null ? '–' : placeLabel(f.rang), sub: f.classe ? 'Parmi les classés' : 'Non classé' },
    {
      label: 'Progression',
      value: deltaLabel(f.progression),
      t: f.progression ? progTone(f.progression) : undefined,
      sub: !f.classe
        ? 'Non classé'
        : f.progression == null
          ? 'Situation du mois à venir'
          : `Depuis le début de la phase ${f.phase.numero}`,
    },
  ];
}

const identite = (f: Fiche) =>
  [
    catLabel(f.categorie),
    f.sexe ? (SEXE_LABEL[f.sexe] ?? f.sexe).toLowerCase() : null,
    f.type_licence ? (f.type_licence === 'non_licencie' ? 'non licencié' : `licence ${TYPE_LABEL[f.type_licence].toLowerCase()}`) : null,
    f.licence ? `n° ${f.licence}` : null,
  ]
    .filter(Boolean)
    .join(', ');

export default function JoueurScreen() {
  const { id, nom } = useLocalSearchParams<{ id: string; nom?: string }>();
  const { fiche, isLoad, isReady, isGone, err, retry, isRefresh, refresh } = useFiche(id);
  const title = fiche ? `${fiche.prenom} ${fiche.nom}` : nom || 'Joueur';

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back sub={fiche ? identite(fiche) : undefined} title={title} />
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

  return (
    <>
      {!f.actif && (
        <Notice
          tone="live"
          icon="eye-off-outline"
          text="Ce joueur n’est plus licencié au club : sa fiche n’est visible que par le bureau, lui-même et ses parents rattachés."
        />
      )}

      <Section
        title="À la FFTT"
        sub={f.points != null || f.fftt_id ? (f.maj ? sourceFFTT(f.maj) : 'Données FFTT momentanément indisponibles') : undefined}
      >
        <StatGrid stats={toStats(f)} />
        {!!f.fftt_id && (
          <List>
            <Row
              icon="stats-chart-outline"
              label="Fiche complète"
              sub="Parcours, forme du moment, bête noire, parties, rangs"
              onPress={() =>
                router.push({
                  pathname: '/public/joueur/[id]',
                  params: { id: f.fftt_id ?? '', nom: `${f.prenom} ${f.nom}` },
                })
              }
            />
            <Row
              icon="git-compare-outline"
              label="Prévoir un match"
              sub="Ses chances contre un joueur du club ou un adversaire"
              onPress={() => router.push({ pathname: '/public/duel', params: { a: f.fftt_id ?? '' } })}
            />
          </List>
        )}
      </Section>

      {f.assiduite !== undefined && <Presence a={f.assiduite} p={f.presences ?? null} />}

      {!!f.equipes.length && (
        <Group title="Championnat cette saison" isFull>
          {f.equipes.map(e => (
            <Row
              key={e.id}
              label={e.nom}
              sub={[`Phase ${e.phase}`, e.division, e.titulaire === null ? 'en renfort' : null].filter(Boolean).join(', ')}
              right={<Text style={[txt.sub, txt.num]}>{plural(e.rencontres, 'rencontre')}</Text>}
              onPress={() => router.push({ pathname: '/equipe/[id]', params: { id: String(e.id) } })}
            />
          ))}
        </Group>
      )}

      {f.tournois.length ? (
        <Group title="Tournois du club" isFull>
          {f.tournois.map(t => (
            <Row
              key={t.id}
              label={t.nom}
              sub={dateLabel(t.date)}
              right={
                t.place ? (
                  <Text style={[txt.h3, txt.num, t.place === 1 && { color: tone.live.fg }]}>{placeLabel(t.place)}</Text>
                ) : (
                  <StatusBadge status={t.status} />
                )
              }
              onPress={() => router.push({ pathname: '/tournoi/[id]', params: { id: String(t.id) } })}
            />
          ))}
        </Group>
      ) : (
        <Section title="Tournois du club">
          <Text style={txt.sub}>Aucun tournoi interne joué pour l’instant.</Text>
        </Section>
      )}
    </>
  );
}

const detailOf = (p: PresencesJoueur) =>
  [
    plural(p.present, 'présence'),
    p.absent_prevenu ? plural(p.absent_prevenu, 'absence prévenue', 'absences prévenues') : null,
    p.absent ? plural(p.absent, 'absence') : null,
    p.sans_reponse ? `${p.sans_reponse} sans réponse` : null,
    p.blesse ? `${plural(p.blesse, 'séance')} blessé` : null,
  ]
    .filter(Boolean)
    .join(', ');

function Presence({ a, p }: { a: Assid | null; p: PresencesJoueur | null }) {
  const motifs = Object.entries(p?.motifs ?? {}) as [Motif, number][];
  if (!a) {
    return (
      <Section title="Présence aux entraînements">
        <Text style={txt.sub}>Aucune présence pointée pour l’instant.</Text>
      </Section>
    );
  }
  return (
    <Section title="Présence aux entraînements">
      <Card style={s.card}>
        <View style={[gs.row, s.taux]}>
          <Text style={[txt.h1, txt.num, { color: tone[assidTone(a.pourcentage)].fg }]}>{a.pourcentage} %</Text>
          <Text style={[txt.sub, txt.num, gs.fill]}>
            {p ? detailOf(p) : `${a.present} présences sur ${plural(a.total, 'séance')}`}
          </Text>
        </View>
        {!!p && p.mois.length > 1 && <MonthBars mois={p.mois} />}
        {!!motifs.length && (
          <View style={s.motifs}>
            <Text style={txt.body}>Motifs donnés</Text>
            <CountBars title="Motifs d’absence" data={motifs.map(([k, n]) => ({ label: MOTIF_LABEL[k], n }))} />
          </View>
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
  body: { paddingHorizontal: sp.lg, paddingTop: sp.xs, paddingBottom: sp.xxl, gap: sp.xl },
  card: { gap: sp.lg },
  taux: { gap: sp.md },
  motifs: { gap: sp.sm },
});
