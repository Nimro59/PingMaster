import { useLocalSearchParams, useRouter } from 'expo-router';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { Card } from '@/components/ui/Card';
import { Empty } from '@/components/ui/Empty';
import { Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { C, gs, sp, txt } from '@/constants/theme';
import { useFeuilleFFTT } from '@/hooks/useFiche';
import type { FeuilleFFTT } from '@/types';
import { dmy, ptsLabel, sourceFFTT } from '@/utils/fmt';

// id: FFTT id of the match; e: key of the club team, whose poule lists it.
export default function FeuilleScreen() {
  const router = useRouter();
  const { id, e } = useLocalSearchParams<{ id: string; e: string }>();
  const { fiche, isLoad, isReady, isGone, err, retry, isRefresh, refresh } = useFeuilleFFTT(e, id);

  return (
    <Screen edges={['top', 'bottom']}>
      <Header
        back={router.canGoBack()}
        caption={fiche ? `${fiche.equipe.libelle} · J${fiche.journee}` : 'Rencontre'}
        title="Feuille de match"
      />
      {fiche ? (
        <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false} refreshControl={pull(isRefresh, refresh)}>
          <Body f={fiche} />
        </ScrollView>
      ) : (
        <LoadState isReady={isReady} err={isGone ? null : err} isLoad={isLoad} onRetry={retry} empty={GONE} />
      )}
    </Screen>
  );
}

function Body({ f }: { f: FeuilleFFTT }) {
  let a = 0;
  let b = 0;
  const parties = f.parties.map(p => {
    if (p.vainqueur === 'a') a += 1;
    if (p.vainqueur === 'b') b += 1;
    return { ...p, cumul: `${a}-${b}` };
  });
  const win = (k: 'a' | 'b') => (f.score_a != null && f.score_b != null && (k === 'a' ? f.score_a > f.score_b : f.score_b > f.score_a));

  return (
    <>
      <Card style={s.hero}>
        <View style={[gs.row, s.teams]}>
          <Text style={[txt.body, gs.fill, s.center, win('a') && s.win]} numberOfLines={3}>
            {f.a}
          </Text>
          <Text style={[s.score, txt.num]}>{f.score_a != null && f.score_b != null ? `${f.score_a} - ${f.score_b}` : '–'}</Text>
          <Text style={[txt.body, gs.fill, s.center, win('b') && s.win]} numberOfLines={3}>
            {f.b}
          </Text>
        </View>
        {!!f.date && <Text style={[txt.sub, txt.num, s.center]}>Journée {f.journee} · {dmy(f.date)}</Text>}
      </Card>

      {!!f.joueurs.length && (
        <Section title="Joueurs">
          <Card pad={0} style={s.box}>
            {f.joueurs.map((j, i) => (
              <View key={`${j.a}-${j.b}-${i}`} style={[gs.row, s.line, i > 0 && s.sep]}>
                <Joueur nom={j.a} pts={j.a_points} />
                <Joueur nom={j.b} pts={j.b_points} right />
              </View>
            ))}
          </Card>
        </Section>
      )}

      {parties.length ? (
        <Section title="Parties">
          <Card pad={0} style={s.box}>
            {parties.map((p, i) => (
              <View key={`${p.a}-${p.b}-${i}`} style={[s.partie, i > 0 && s.sep]}>
                <View style={[gs.row, s.duel]}>
                  <Text style={[txt.sub, gs.fill, p.vainqueur === 'a' && s.win]} numberOfLines={2}>
                    {p.a || '—'}
                  </Text>
                  <Text style={[txt.body, txt.num, s.cumul]}>{p.cumul}</Text>
                  <Text style={[txt.sub, gs.fill, s.right, p.vainqueur === 'b' && s.win]} numberOfLines={2}>
                    {p.b || '—'}
                  </Text>
                </View>
                {!!p.manches.length && <Text style={[txt.sub, txt.num, s.center]}>{p.manches.join('   ')}</Text>}
              </View>
            ))}
          </Card>
        </Section>
      ) : (
        <Text style={txt.sub}>Détail des parties pas encore saisi à la FFTT.</Text>
      )}

      <Text style={[txt.sub, txt.num, s.foot]}>{sourceFFTT(f.maj)}</Text>
    </>
  );
}

function Joueur({ nom, pts, right }: { nom: string; pts: number | null; right?: boolean }) {
  return (
    <View style={[gs.fill, right && s.end]}>
      <Text style={[txt.body, right && s.right]} numberOfLines={1}>
        {nom || '—'}
      </Text>
      <Text style={[txt.sub, txt.num]}>{ptsLabel(pts, true)}</Text>
    </View>
  );
}

const GONE = (
  <Empty icon="document-text-outline" title="Feuille introuvable" sub="Seules les rencontres jouées par les équipes du club ont leur feuille." />
);

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingTop: sp.xs, paddingBottom: sp.xxl, gap: sp.lg },
  hero: { gap: sp.sm },
  teams: { gap: sp.md },
  score: { color: C.textMain, fontSize: 30, fontWeight: '800' },
  center: { textAlign: 'center' },
  win: { color: C.textMain, fontWeight: '800' },
  box: { overflow: 'hidden' },
  line: { gap: sp.md, paddingHorizontal: sp.lg, paddingVertical: sp.sm },
  sep: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: C.border },
  end: { alignItems: 'flex-end' },
  right: { textAlign: 'right' },
  partie: { gap: sp.xs, paddingHorizontal: sp.lg, paddingVertical: sp.sm },
  duel: { gap: sp.sm },
  cumul: { minWidth: 44, textAlign: 'center', color: C.textSub },
  foot: { textAlign: 'center' },
});
