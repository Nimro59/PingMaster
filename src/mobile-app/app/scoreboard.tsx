import { Ionicons } from '@expo/vector-icons';
import { useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { Linking, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Badge } from '@/components/ui/Badge';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Empty, Loader } from '@/components/ui/Empty';
import { Fab } from '@/components/ui/Fab';
import { Group, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Input } from '@/components/ui/Input';
import { Board, MatchTable } from '@/components/ui/MatchTable';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { Sheet } from '@/components/ui/Sheet';
import { C, font, gs, sp, txt } from '@/constants/theme';
import { useLive, type Board as Tableau, type SetPts, type Side } from '@/hooks/useLive';
import { useSession } from '@/hooks/useSession';
import { saveLive } from '@/hooks/useTournoi';
import type { IconName, Live } from '@/types';
import { ask, tell } from '@/utils/ask';
import { plural } from '@/utils/fmt';

type LiveState = ReturnType<typeof useLive>;

// Official sites and channels only: nothing is read from them, they open outside the app.
const OFFICIELS: { icon: IconName; label: string; sub: string; url: string }[] = [
  {
    icon: 'globe-outline',
    label: 'World Table Tennis',
    sub: 'Tournois du circuit mondial : scores et calendrier',
    url: 'https://www.worldtabletennis.com',
  },
  { icon: 'logo-youtube', label: 'WTT en vidéo', sub: 'Chaîne YouTube officielle', url: 'https://www.youtube.com/@WTTGlobal' },
  {
    icon: 'logo-youtube',
    label: 'FFTT en vidéo',
    sub: 'Chaîne YouTube officielle de la Fédération',
    url: 'https://www.youtube.com/@ffttofficiel',
  },
];

const openSite = (url: string) => Linking.openURL(url).catch(() => tell('Ouverture impossible', url));

export default function LiveScreen() {
  const { j1, j2, tm, re } = useLocalSearchParams<{ j1?: string; j2?: string; tm?: string; re?: string }>();
  const { can } = useSession();

  const onEnd = async ({ st1, st2 }: Tableau, sets: SetPts[]) => {
    if (!tm || !can('entraineur') || st1 === st2) return;
    if (await ask('Résultat du tournoi', `Enregistrer ${st1}-${st2} pour ${j1} contre ${j2} ?`, 'Enregistrer')) {
      await saveLive(Number(tm), st1, st2, sets);
    }
  };

  const live = useLive({ j1, j2, tm, re: Number(re) || undefined, onEnd });
  return live.isArb ? <Arbitre live={live} /> : <Spectator live={live} isTournoi={!!tm} re={Number(re) || null} />;
}

function Spectator({ live, isTournoi, re }: { live: LiveState; isTournoi: boolean; re: number | null }) {
  const { isRefresh, refresh, j1, j2, setJ1, setJ2, canStart, start } = live;
  const [isOpen, setOpen] = useState(isTournoi || !!re);

  const onGo = () => {
    if (start()) setOpen(false);
  };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Score en direct" />
      <View style={gs.fill}>
        <ScrollView contentContainerStyle={s.list} showsVerticalScrollIndicator={false} refreshControl={pull(isRefresh, refresh)}>
          <Feed live={live} re={re} />
          <Group title="Le ping de haut niveau" sub="Sites et chaînes officiels, ouverts hors de l’application">
            {OFFICIELS.map(o => (
              <Row
                key={o.url}
                icon={o.icon}
                label={o.label}
                sub={o.sub}
                right={<Ionicons name="open-outline" size={18} color={C.textMuted} />}
                onPress={() => openSite(o.url)}
              />
            ))}
          </Group>
        </ScrollView>
        <Fab icon="radio" label="Diffuser un match" onPress={() => setOpen(true)} />
      </View>
      <Sheet
        visible={isOpen}
        onClose={() => setOpen(false)}
        title="Diffuser un match"
        sub={
          isTournoi
            ? 'À la fin du match, le score peut être enregistré dans le tournoi.'
            : re
              ? 'Le score apparaît aussi sur la page de la rencontre.'
              : 'Le club suit le score point par point.'
        }
      >
        <View style={s.form}>
          <Input label="À gauche" placeholder="Nom du joueur" value={j1} onChangeText={setJ1} />
          <Input label="À droite" placeholder="Nom de l’adversaire" value={j2} onChangeText={setJ2} />
          <Btn label="Commencer" onPress={onGo} disabled={!canStart} size="lg" />
        </View>
      </Sheet>
    </Screen>
  );
}

function Feed({ live, re }: { live: LiveState; re: number | null }) {
  const { lives, isReady, err } = live;
  if (!isReady) return <Loader />;
  if (err && !lives.length) return <Empty icon="cloud-offline-outline" title="Serveur injoignable" sub={err} />;
  if (!lives.length) {
    return (
      <Empty
        icon="radio-outline"
        title="Aucun match en direct"
        sub="Diffuse le tien : compte les points ici, le club suit le score depuis son téléphone."
      />
    );
  }
  const ici = re ? lives.filter(m => m.rencontre_id === re) : [];
  const autres = lives.filter(m => !ici.includes(m));
  return (
    <>
      {ici.length > 0 && <Lives title="Cette rencontre" list={ici} />}
      {autres.length > 0 && <Lives title={plural(autres.length, 'match en direct', 'matchs en direct')} list={autres} />}
    </>
  );
}

const Lives = ({ title, list }: { title: string; list: Live[] }) => (
  <Section title={title}>
    {list.map(m => (
      <Card key={m.match_id} pad={sp.md}>
        <MatchTable
          a={{ nom: m.joueur1, big: String(m.score1), sub: [plural(m.set1, 'set')], isClub: true }}
          b={{ nom: m.joueur2, big: String(m.score2), sub: [plural(m.set2, 'set')], isClub: true }}
          isScore
          ball={m.service === 2 ? 'b' : 'a'}
          label={`${m.joueur1} ${m.score1}, ${m.joueur2} ${m.score2}. Sets : ${m.set1} à ${m.set2}. Service à ${m.service === 2 ? m.joueur2 : m.joueur1}`}
        />
      </Card>
    ))}
  </Section>
);

// The referee's table: a touch on a half gives the point, the ball lies on the server's side.
function Arbitre({ live }: { live: LiveState }) {
  const { j1, j2, board, point, addSet, flip, undoSet, manches, gagnant, stop } = live;
  return (
    <Screen edges={['top', 'bottom']}>
      <View style={s.arb}>
        <View style={[gs.row, s.top]}>
          <Badge label="En direct" tone="live" pulse />
          <Text style={[txt.sub, txt.num, gs.fill, s.manches]} numberOfLines={1}>
            {manches.length ? manches.map(m => m.join('-')).join(', ') : 'Touche un côté pour donner le point'}
          </Text>
        </View>
        <Board ball={board.srv === 1 ? 'a' : 'b'} at={0.88} style={gs.fill}>
          <Moitie nom={j1} score={board.s1} sets={board.st1} onPress={() => point(1, 1)} />
          <Moitie nom={j2} score={board.s2} sets={board.st2} isEnd onPress={() => point(2, 1)} />
        </Board>
        <View style={[gs.row, s.pads]}>
          {([1, 2] as Side[]).map(p => (
            <View key={p} style={[gs.fill, s.pad]}>
              <Btn
                label="Set gagné"
                variant={gagnant === p ? 'primary' : 'secondary'}
                onPress={() => addSet(p)}
              />
              <Btn label="Retirer un point" variant="ghost" size="sm" onPress={() => point(p, -1)} />
            </View>
          ))}
        </View>
        <View style={[gs.row, s.pads]}>
          <Btn label="Changer le service" size="sm" variant="secondary" onPress={flip} style={gs.fill} />
          <Btn label="Annuler le set" size="sm" variant="secondary" disabled={!manches.length} onPress={undoSet} style={gs.fill} />
        </View>
        <Btn label="Terminer la diffusion" variant="danger" onPress={stop} />
      </View>
    </Screen>
  );
}

type MoitieProps = { nom: string; score: number; sets: number; isEnd?: boolean; onPress: () => void };

function Moitie({ nom, score, sets, isEnd, onPress }: MoitieProps) {
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="button"
      accessibilityLabel={`${nom} : ${score}, ${plural(sets, 'set')}. Ajouter un point`}
      style={({ pressed }) => [gs.fill, s.half, isEnd && s.end, pressed && s.pressed]}
    >
      <View style={gs.fill}>
        <Text style={[s.nom, isEnd && s.right]} numberOfLines={3}>
          {nom}
        </Text>
      </View>
      <Text style={s.score} numberOfLines={1} adjustsFontSizeToFit>
        {score}
      </Text>
      <View style={[gs.fill, s.bas]}>
        <Text style={s.sets}>{plural(sets, 'set')}</Text>
      </View>
    </Pressable>
  );
}

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl * 3, gap: sp.xl },
  form: { gap: sp.lg },
  arb: { flex: 1, padding: sp.lg, gap: sp.md },
  top: { gap: sp.md, minHeight: 28 },
  manches: { textAlign: 'right' },
  pads: { gap: sp.md },
  pad: { gap: sp.xs },
  half: { padding: sp.lg },
  bas: { justifyContent: 'flex-end' },
  end: { alignItems: 'flex-end' },
  right: { textAlign: 'right' },
  pressed: { backgroundColor: C.tablePress },
  nom: { color: C.white, fontFamily: font.bold, fontSize: 26, lineHeight: 28 },
  score: { color: C.white, fontFamily: font.bold, fontSize: 128, lineHeight: 132, fontVariant: ['tabular-nums'] },
  sets: { color: C.tableSub, fontFamily: font.semi, fontSize: 24, lineHeight: 28, fontVariant: ['tabular-nums'] },
});
