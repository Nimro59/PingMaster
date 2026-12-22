import { useLocalSearchParams, useRouter } from 'expo-router';
import { Pressable, ScrollView, StyleSheet, Text } from 'react-native';
import { divLabel } from '@/components/equipes/EquipeCard';
import { campOf, quand } from '@/components/equipes/MatchHero';
import { PouleTable } from '@/components/equipes/PouleTable';
import { PartageBtn } from '@/components/fftt/Liens';
import { Source } from '@/components/fftt/Source';
import { Card } from '@/components/ui/Card';
import { Empty } from '@/components/ui/Empty';
import { Group, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { MatchTable } from '@/components/ui/MatchTable';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { C, gs, sp, txt } from '@/constants/theme';
import { usePouleFFTT } from '@/hooks/useFiche';
import type { PouleFFTT, RencontreFFTT } from '@/types';
import { dayLong, fold, isoDay, parseDay, teamLabel } from '@/utils/fmt';

// Opponent of the club's team in a match still to play.
const adversaire = (x: RencontreFFTT) => {
  const nom = x.club && x.score_a == null ? x[x.club === 'a' ? 'b' : 'a'] : null;
  return nom && nom.toLowerCase() !== 'exempt' ? nom : null;
};

export default function PouleScreen() {
  const router = useRouter();
  const { id, nom } = useLocalSearchParams<{ id: string; nom?: string }>();
  const { fiche, isLoad, isReady, isGone, err, retry, isRefresh, refresh } = usePouleFFTT(id);
  const title = fiche?.libelle ?? nom ?? 'Équipe';

  const open = (x: RencontreFFTT) => {
    if (x.id) return router.push({ pathname: '/public/rencontre/[id]', params: { id: x.id, e: id } });
    router.push({ pathname: '/public/adversaire/[id]', params: { id, j: String(x.journee), nom: adversaire(x) ?? '' } });
  };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header
        back
        sub={fiche ? [divLabel(fiche), fiche.phase ? `phase ${fiche.phase}` : null].filter(Boolean).join(', ') : undefined}
        title={title}
        right={fiche ? <PartageBtn path={`/public/equipe/${id}`} title={title} /> : undefined}
      />
      {fiche ? (
        <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false} refreshControl={pull(isRefresh, refresh)}>
          <Body p={fiche} onOpen={open} />
        </ScrollView>
      ) : (
        <LoadState isReady={isReady} err={isGone ? null : err} isLoad={isLoad} onRetry={retry} empty={GONE} />
      )}
    </Screen>
  );
}

function Body({ p, onOpen }: { p: PouleFFTT; onOpen: (x: RencontreFFTT) => void }) {
  const journees = [...new Set(p.rencontres.map(x => x.journee))];
  const jour = isoDay(new Date());
  const next = p.rencontres.find(x => adversaire(x) && !!x.date && x.date >= jour);
  const camp = (nom: string, isClub: boolean) => campOf(nom, p.classement.find(c => fold(c.equipe) === fold(nom)), isClub);
  return (
    <>
      {!!next?.date && (
        <Section title="Prochaine rencontre">
          <Card style={s.next}>
            <MatchTable
              a={camp(next.a, next.club === 'a')}
              b={camp(next.b, next.club === 'b')}
              label={`${next.a} contre ${next.b}, ${quand({ date: next.date, heure: next.heure })}. Voir l’adversaire`}
              onPress={() => onOpen(next)}
            />
            <Text style={txt.h3}>{quand({ date: next.date, heure: next.heure })}</Text>
          </Card>
        </Section>
      )}
      <Section title="Classement">
        {p.classement.length ? (
          <PouleTable rows={p.classement} egalites={p.egalites} />
        ) : (
          <Text style={txt.sub}>Classement pas encore publié.</Text>
        )}
      </Section>
      {journees.map(j => {
        const list = p.rencontres.filter(x => x.journee === j);
        const d = parseDay(list.find(x => x.date)?.date);
        return (
          <Group key={j} title={`Journée ${j}`} sub={d ? dayLong(d, false) : undefined} isFull>
            {list.map((x, i) => (
              <Match key={`${x.a}-${x.b}-${i}`} x={x} onPress={x.id || adversaire(x) ? () => onOpen(x) : undefined} />
            ))}
          </Group>
        );
      })}
      {!p.rencontres.length && <Text style={txt.sub}>Aucune rencontre au calendrier de la poule.</Text>}
      <Source maj={p.maj} />
    </>
  );
}

function Match({ x, onPress }: { x: RencontreFFTT; onPress?: () => void }) {
  const isPlayed = x.score_a != null && x.score_b != null;
  const side = (k: 'a' | 'b') => [txt.body, x.club === k ? s.club : s.autre];
  return (
    <Pressable
      disabled={!onPress}
      onPress={onPress}
      accessibilityRole={onPress ? 'button' : undefined}
      accessibilityLabel={`${x.a} contre ${x.b}${isPlayed ? `, ${x.score_a} à ${x.score_b}` : ''}${
        onPress ? `. ${x.id ? 'Feuille de match' : 'Voir l’adversaire'}` : ''
      }`}
      style={({ pressed }) => [gs.row, s.line, pressed && s.pressed]}
    >
      <Text style={[...side('a'), gs.fill]} numberOfLines={2}>
        {teamLabel(x.a)}
      </Text>
      <Text style={[isPlayed ? txt.fig : txt.sub, txt.num, s.score]}>{isPlayed ? `${x.score_a}-${x.score_b}` : (x.heure ?? '–')}</Text>
      <Text style={[...side('b'), gs.fill, s.right]} numberOfLines={2}>
        {teamLabel(x.b)}
      </Text>
    </Pressable>
  );
}

const GONE = <Empty icon="people-circle-outline" title="Équipe introuvable" sub="Cette équipe n’est pas engagée par le club cette saison." />;

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingTop: sp.xs, paddingBottom: sp.xxl, gap: sp.xl },
  next: { gap: sp.md, padding: sp.md },
  line: { gap: sp.sm, minHeight: 56, paddingHorizontal: sp.lg, paddingVertical: sp.sm },
  score: { minWidth: 60, textAlign: 'center' },
  right: { textAlign: 'right' },
  club: { color: C.primary },
  autre: { color: C.textSub },
  pressed: { backgroundColor: C.bgElevated },
});
