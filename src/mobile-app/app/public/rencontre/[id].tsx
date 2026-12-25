import { Ionicons } from '@expo/vector-icons';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { campOf } from '@/components/equipes/MatchHero';
import { Source } from '@/components/fftt/Source';
import { Card } from '@/components/ui/Card';
import { Empty } from '@/components/ui/Empty';
import { Group } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { MatchTable, type Side } from '@/components/ui/MatchTable';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { C, gs, sp, txt } from '@/constants/theme';
import { useCarnet } from '@/hooks/useCarnet';
import { useFeuilleFFTT } from '@/hooks/useFiche';
import type { FeuilleFFTT } from '@/types';
import { dayLong, fold, parseDay, ptsLabel } from '@/utils/fmt';

// id: FFTT id of the match; e: key of the club team, whose poule lists it.
export default function FeuilleScreen() {
  const { id, e } = useLocalSearchParams<{ id: string; e: string }>();
  const { fiche, isLoad, isReady, isGone, err, retry, isRefresh, refresh } = useFeuilleFFTT(e, id);
  const d = parseDay(fiche?.date);

  return (
    <Screen edges={['top', 'bottom']}>
      <Header
        back
        sub={fiche ? `Journée ${fiche.journee}${d ? `, ${dayLong(d, false).toLowerCase()}` : ''}` : undefined}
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
  const isClub = (nom: string) => fold(nom) === fold(f.equipe.libelle);
  const router = useRouter();
  const { isOn, find } = useCarnet();
  // Our players and theirs share the lines of the sheet: only theirs open the notebook.
  const eux: Side = isClub(f.a) ? 'b' : 'a';
  const noter = (k: Side, nom: string) =>
    isOn && k === eux && nom
      ? { isNoted: !!find(nom)?.notes.length, onPress: () => router.push({ pathname: '/carnet/[id]', params: { id: 'nouveau', nom, club: f[k] } }) }
      : {};
  const camp = (k: Side) => ({ ...campOf(f[k], null, isClub(f[k])), big: String((k === 'a' ? f.score_a : f.score_b) ?? '–') });

  return (
    <>
      <Card style={s.hero}>
        <MatchTable isScore a={camp('a')} b={camp('b')} label={`${f.a} ${f.score_a ?? ''}, ${f.b} ${f.score_b ?? ''}`} />
      </Card>

      {!!f.joueurs.length && (
        <Group title="Joueurs" sub={isOn ? 'Touche un adversaire pour noter son jeu, dans ton carnet' : undefined} isFull>
          {f.joueurs.map((j, i) => (
            <View key={`${j.a}-${j.b}-${i}`} style={[gs.row, s.line]}>
              <Joueur nom={j.a} pts={j.a_points} {...noter('a', j.a)} />
              <Joueur nom={j.b} pts={j.b_points} right {...noter('b', j.b)} />
            </View>
          ))}
        </Group>
      )}

      {parties.length ? (
        <Group title="Parties" sub="Au centre, le score de la rencontre après chaque partie" isFull>
          {parties.map((p, i) => (
            <View key={`${p.a}-${p.b}-${i}`} style={s.partie}>
              <View style={[gs.row, s.duel]}>
                <Text style={[txt.body, gs.fill, p.vainqueur !== 'a' && s.perdu]} numberOfLines={2}>
                  {p.a || '–'}
                </Text>
                <Text style={[txt.h3, txt.num, s.cumul]}>{p.cumul}</Text>
                <Text style={[txt.body, gs.fill, s.right, p.vainqueur !== 'b' && s.perdu]} numberOfLines={2}>
                  {p.b || '–'}
                </Text>
              </View>
              {!!p.manches.length && <Text style={[txt.sub, txt.num, s.center]}>{p.manches.join('   ')}</Text>}
            </View>
          ))}
        </Group>
      ) : (
        <Text style={txt.sub}>Détail des parties pas encore saisi à la FFTT.</Text>
      )}

      <Source maj={f.maj} />
    </>
  );
}

type JoueurProps = { nom: string; pts: number | null; right?: boolean; isNoted?: boolean; onPress?: () => void };

function Joueur({ nom, pts, right, isNoted, onPress }: JoueurProps) {
  return (
    <Pressable
      disabled={!onPress}
      onPress={onPress}
      accessibilityRole={onPress ? 'button' : undefined}
      style={({ pressed }) => [gs.fill, right && s.end, pressed && s.pressed]}
    >
      <View style={[gs.row, s.nom]}>
        <Text style={[txt.body, s.shrink, !!onPress && s.link, right && s.right]} numberOfLines={1}>
          {nom || '–'}
        </Text>
        {isNoted && <Ionicons name="book" size={14} color={C.primary} accessibilityLabel="Dans ton carnet" />}
      </View>
      <Text style={[txt.sub, txt.num]}>{ptsLabel(pts, true)}</Text>
    </Pressable>
  );
}

const GONE = (
  <Empty icon="document-text-outline" title="Feuille introuvable" sub="Seules les rencontres jouées par les équipes du club ont leur feuille." />
);

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingTop: sp.xs, paddingBottom: sp.xxl, gap: sp.xl },
  hero: { padding: sp.md },
  center: { textAlign: 'center' },
  perdu: { color: C.textSub, fontWeight: '400' },
  line: { gap: sp.md, paddingHorizontal: sp.lg, paddingVertical: 10 },
  end: { alignItems: 'flex-end' },
  nom: { gap: sp.xs },
  shrink: { flexShrink: 1 },
  link: { color: C.primary },
  pressed: { opacity: 0.6 },
  right: { textAlign: 'right' },
  partie: { gap: sp.xs, paddingHorizontal: sp.lg, paddingVertical: 10 },
  duel: { gap: sp.sm },
  cumul: { minWidth: 48, textAlign: 'center', color: C.primary },
});
