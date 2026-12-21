import { Ionicons } from '@expo/vector-icons';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { divLabel } from '@/components/equipes/EquipeCard';
import { PouleTable } from '@/components/equipes/PouleTable';
import { PartageBtn } from '@/components/fftt/Liens';
import { Card } from '@/components/ui/Card';
import { Empty } from '@/components/ui/Empty';
import { Group, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { C, gs, sp, txt } from '@/constants/theme';
import { usePouleFFTT } from '@/hooks/useFiche';
import type { PouleFFTT, RencontreFFTT } from '@/types';
import { dayLabel, ddmm, isoDay, parseDay, sourceFFTT } from '@/utils/fmt';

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
        back={router.canGoBack()}
        caption={fiche ? divLabel(fiche) : 'Poule'}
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
  const day = parseDay(next?.date);
  return (
    <>
      <Text style={txt.sub}>{[p.epreuve, p.phase ? `phase ${p.phase}` : null].filter(Boolean).join(' · ')}</Text>
      {!!next && day && (
        <Group title="Prochain adversaire">
          <Row
            icon="people-circle-outline"
            t="live"
            label={adversaire(next) ?? ''}
            sub={[`J${next.journee}`, dayLabel(day), next.heure, next.club === 'a' ? 'domicile' : 'extérieur'].filter(Boolean).join(' · ')}
            onPress={() => onOpen(next)}
          />
        </Group>
      )}
      <Section title="Classement">
        {p.classement.length ? (
          <PouleTable rows={p.classement} />
        ) : (
          <Text style={txt.sub}>Classement pas encore publié.</Text>
        )}
      </Section>
      {journees.map(j => {
        const list = p.rencontres.filter(x => x.journee === j);
        const date = list.find(x => x.date)?.date;
        return (
          <Section key={j} title={`Journée ${j}${date ? ` · ${ddmm(date)}` : ''}`}>
            <Card pad={0} style={s.box}>
              {list.map((x, i) => (
                <Match
                  key={`${x.a}-${x.b}-${i}`}
                  x={x}
                  isFirst={i === 0}
                  onPress={x.id || adversaire(x) ? () => onOpen(x) : undefined}
                />
              ))}
            </Card>
          </Section>
        );
      })}
      {!p.rencontres.length && <Text style={txt.sub}>Aucune rencontre au calendrier de la poule.</Text>}
      <Text style={[txt.sub, s.foot]}>
        Rencontres du club : la feuille de match s’ouvre une fois jouée ; avant, la fiche de l’adversaire.
      </Text>
      <Text style={[txt.sub, txt.num, s.foot]}>{sourceFFTT(p.maj)}</Text>
    </>
  );
}

function Match({ x, isFirst, onPress }: { x: RencontreFFTT; isFirst: boolean; onPress?: () => void }) {
  const isPlayed = x.score_a != null && x.score_b != null;
  const side = (k: 'a' | 'b') => [txt.body, x.club === k ? { color: C.primary } : txt.sub];
  return (
    <Pressable
      disabled={!onPress}
      onPress={onPress}
      accessibilityRole={onPress ? 'button' : undefined}
      accessibilityLabel={onPress ? `${x.id ? 'Feuille de match' : 'Adversaire'} : ${x.a} contre ${x.b}` : undefined}
      style={({ pressed }) => [gs.row, s.line, !isFirst && s.sep, pressed && s.pressed]}
    >
      <Text style={[...side('a'), gs.fill]} numberOfLines={2}>
        {x.a}
      </Text>
      <Text style={[txt.body, txt.num, s.score]}>{isPlayed ? `${x.score_a} - ${x.score_b}` : x.heure ?? '–'}</Text>
      <Text style={[...side('b'), gs.fill, s.right]} numberOfLines={2}>
        {x.b}
      </Text>
      {onPress ? <Ionicons name="chevron-forward" size={16} color={C.textMuted} /> : <View style={s.icon} />}
    </Pressable>
  );
}

const GONE = <Empty icon="people-circle-outline" title="Équipe introuvable" sub="Cette équipe n’est pas engagée par le club cette saison." />;

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingTop: sp.xs, paddingBottom: sp.xxl, gap: sp.lg },
  box: { overflow: 'hidden' },
  line: { gap: sp.sm, paddingHorizontal: sp.md, paddingVertical: sp.sm },
  sep: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: C.border },
  score: { minWidth: 56, textAlign: 'center' },
  right: { textAlign: 'right' },
  icon: { width: 16 },
  pressed: { backgroundColor: C.bgElevated },
  foot: { textAlign: 'center' },
});
