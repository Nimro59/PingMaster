import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { LiensFFTT, PartageBtn } from '@/components/fftt/Liens';
import { Card } from '@/components/ui/Card';
import { Empty } from '@/components/ui/Empty';
import { Group, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { Notice } from '@/components/ui/Notice';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { C, gs, rad, sp, tone, txt } from '@/constants/theme';
import { useCriteriumFFTT } from '@/hooks/useFiche';
import type { CriteriumFFTT, CritTour } from '@/types';
import { critPlace, plural, sourceFFTT, tourDates } from '@/utils/fmt';

type Joueur = CriteriumFFTT['joueurs'][number];

const TITRE = 'Critérium fédéral';

export default function CriteriumScreen() {
  const router = useRouter();
  const { liste, isLoad, isReady, err, retry, isRefresh, refresh } = useCriteriumFFTT();

  const openTour = (t: CritTour) => router.push({ pathname: '/public/criterium/[id]', params: { id: t.tableau } });
  const openFiche = (j: Joueur) =>
    j.id && router.push({ pathname: '/public/joueur/[id]', params: { id: j.id, nom: `${j.prenom} ${j.nom}` } });

  return (
    <Screen edges={['top', 'bottom']}>
      <Header
        back={router.canGoBack()}
        caption={liste?.club ?? 'Club'}
        title={TITRE}
        right={<PartageBtn path="/public/criterium" title={TITRE} />}
      />
      {liste ? (
        <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false} refreshControl={pull(isRefresh, refresh)}>
          <Text style={[txt.sub, txt.para]}>
            Parcours des joueurs du club cette saison, tour par tour. Touche un tour pour le classement de son groupe et les
            parties.
          </Text>
          <LiensFFTT sauf="criterium" />
          {!!liste.prochain && (
            <Card style={[gs.row, s.next]}>
              <View style={[gs.center, s.tile]}>
                <Ionicons name="calendar-outline" size={20} color={tone.live.fg} />
              </View>
              <View style={gs.fill}>
                <Text style={txt.caption}>Prochain tour</Text>
                <Text style={txt.body}>Tour {liste.prochain.tour}</Text>
                <Text style={[txt.sub, txt.num]}>{tourDates(liste.prochain.dates)}</Text>
              </View>
            </Card>
          )}
          {liste.incomplet && (
            <Notice tone="live" icon="cloud-offline-outline" text="Un tour est momentanément indisponible à la FFTT." />
          )}
          {liste.joueurs.length ? (
            <Section title={`${plural(liste.joueurs.length, 'joueur')} · ${liste.saison}`}>
              {liste.joueurs.map(j => (
                <JoueurCard key={`${j.nom}-${j.prenom}`} j={j} onFiche={j.id ? () => openFiche(j) : undefined} onTour={openTour} />
              ))}
            </Section>
          ) : (
            <Empty icon="trophy-outline" title="Aucun résultat" sub="Aucun joueur du club classé au critérium pour le moment." />
          )}
          {!!liste.generaux?.length && (
            <Group title="Classement général">
              {liste.generaux.map(g => (
                <Row
                  key={g.division}
                  icon="podium-outline"
                  t="accent"
                  label={g.libelle}
                  sub={[g.niveau, ...g.joueurs.map(j => `${j.nom} ${critPlace(j.rang).toLowerCase()}`)].join(' · ')}
                  onPress={() => router.push({ pathname: '/public/criterium/division/[id]', params: { id: g.division } })}
                />
              ))}
            </Group>
          )}
          <Text style={[txt.sub, txt.num, s.foot]}>{sourceFFTT(liste.maj)}</Text>
        </ScrollView>
      ) : (
        <LoadState isReady={isReady} err={err} isLoad={isLoad} onRetry={retry} empty={null} />
      )}
    </Screen>
  );
}

type CardProps = { j: Joueur; onFiche?: () => void; onTour: (t: CritTour) => void };

function JoueurCard({ j, onFiche, onTour }: CardProps) {
  return (
    <Card pad={0} style={s.box}>
      <Pressable
        disabled={!onFiche}
        onPress={onFiche}
        accessibilityRole={onFiche ? 'button' : undefined}
        accessibilityLabel={onFiche ? `Fiche FFTT de ${j.prenom} ${j.nom}` : undefined}
        style={({ pressed }) => [gs.row, s.line, pressed && s.pressed]}
      >
        <Text style={[txt.body, s.name, gs.fill]} numberOfLines={1}>
          {j.prenom} {j.nom}
        </Text>
        {!!onFiche && <Ionicons name="person-circle-outline" size={18} color={C.textMuted} />}
      </Pressable>
      {j.tours.map(t => (
        <Pressable
          key={t.tableau}
          onPress={() => onTour(t)}
          accessibilityRole="button"
          accessibilityLabel={`Tour ${t.tour}, ${t.division} : ${critPlace(t.rang)}`}
          style={({ pressed }) => [gs.row, s.line, s.sep, pressed && s.pressed]}
        >
          <Text style={[txt.caption, txt.num, s.tour]}>T{t.tour}</Text>
          <View style={gs.fill}>
            <Text style={txt.body} numberOfLines={1}>
              {t.division}
            </Text>
            <Text style={txt.sub} numberOfLines={1}>
              {t.niveau}
              {t.groupe ? ` · groupe ${t.groupe}` : ''}
            </Text>
          </View>
          <View style={s.end}>
            <Text style={[txt.body, txt.num, t.rang != null && s.rang]}>{critPlace(t.rang)}</Text>
            {t.points != null && <Text style={[txt.sub, txt.num]}>{t.points} pts</Text>}
          </View>
          <Ionicons name="chevron-forward" size={16} color={C.textMuted} />
        </Pressable>
      ))}
    </Card>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingTop: sp.xs, paddingBottom: sp.xxl, gap: sp.lg },
  next: { gap: sp.md },
  tile: { width: 36, height: 36, borderRadius: rad.sm, backgroundColor: tone.live.bg },
  box: { overflow: 'hidden' },
  line: { gap: sp.sm, paddingHorizontal: sp.md, paddingVertical: sp.sm },
  sep: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: C.border },
  pressed: { backgroundColor: C.bgElevated },
  name: { fontWeight: '700' },
  tour: { width: 24 },
  end: { alignItems: 'flex-end' },
  rang: { fontWeight: '700', color: C.primary },
  foot: { textAlign: 'center' },
});
