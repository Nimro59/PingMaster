import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { LiensFFTT, PartageBtn } from '@/components/fftt/Liens';
import { Source } from '@/components/fftt/Source';
import { Empty } from '@/components/ui/Empty';
import { Group, List, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { Notice } from '@/components/ui/Notice';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { C, gs, sp, txt } from '@/constants/theme';
import { useCriteriumFFTT } from '@/hooks/useFiche';
import type { CriteriumFFTT, CritTour } from '@/types';
import { critPlace, plural, tourDates } from '@/utils/fmt';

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
        back
        sub={liste ? `${liste.club}, saison ${liste.saison}` : undefined}
        title={TITRE}
        right={<PartageBtn path="/public/criterium" title={TITRE} />}
      />
      {liste ? (
        <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false} refreshControl={pull(isRefresh, refresh)}>
          <LiensFFTT sauf="criterium" />
          {!!liste.prochain && (
            <List>
              <Row
                icon="calendar-outline"
                label={`Prochain tour : tour ${liste.prochain.tour}`}
                sub={tourDates(liste.prochain.dates)}
              />
            </List>
          )}
          {liste.incomplet && (
            <Notice tone="live" icon="cloud-offline-outline" text="Un tour est momentanément indisponible à la FFTT." />
          )}
          {liste.joueurs.length ? (
            <Section title={`${plural(liste.joueurs.length, 'joueur')} du club`} sub="Touche un tour : classement du groupe et parties">
              {liste.joueurs.map(j => (
                <JoueurCard key={`${j.nom}-${j.prenom}`} j={j} onFiche={j.id ? () => openFiche(j) : undefined} onTour={openTour} />
              ))}
            </Section>
          ) : (
            <Empty icon="trophy-outline" title="Aucun résultat" sub="Aucun joueur du club classé au critérium pour le moment." />
          )}
          {!!liste.generaux?.length && (
            <Group title="Classement général" isFull>
              {liste.generaux.map(g => (
                <Row
                  key={g.division}
                  label={`${g.libelle} (${g.niveau.toLowerCase()})`}
                  sub={g.joueurs.map(j => `${j.nom} ${critPlace(j.rang).toLowerCase()}`).join(', ')}
                  onPress={() => router.push({ pathname: '/public/criterium/division/[id]', params: { id: g.division } })}
                />
              ))}
            </Group>
          )}
          <Source maj={liste.maj} />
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
    <List isFull>
      <Pressable
        disabled={!onFiche}
        onPress={onFiche}
        accessibilityRole={onFiche ? 'button' : undefined}
        accessibilityLabel={onFiche ? `Fiche FFTT de ${j.prenom} ${j.nom}` : undefined}
        style={({ pressed }) => [gs.row, s.line, pressed && s.pressed]}
      >
        <Text style={[txt.h3, gs.fill]} numberOfLines={1}>
          {j.prenom} {j.nom}
        </Text>
        {!!onFiche && <Text style={s.fiche}>Fiche</Text>}
      </Pressable>
      {j.tours.map(t => (
        <Pressable
          key={t.tableau}
          onPress={() => onTour(t)}
          accessibilityRole="button"
          accessibilityLabel={`Tour ${t.tour}, ${t.division} : ${critPlace(t.rang)}`}
          style={({ pressed }) => [gs.row, s.line, pressed && s.pressed]}
        >
          <View style={gs.fill}>
            <Text style={txt.body} numberOfLines={1}>
              {t.division}
            </Text>
            <Text style={txt.sub} numberOfLines={1}>
              Tour {t.tour}, {t.niveau.toLowerCase()}
              {t.groupe ? `, groupe ${t.groupe}` : ''}
            </Text>
          </View>
          <View style={s.end}>
            <Text style={[txt.h3, txt.num]}>{critPlace(t.rang)}</Text>
            {t.points != null && <Text style={[txt.sub, txt.num]}>{t.points} pts</Text>}
          </View>
          <Ionicons name="chevron-forward" size={16} color={C.textMuted} />
        </Pressable>
      ))}
    </List>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingTop: sp.xs, paddingBottom: sp.xxl, gap: sp.lg },
  line: { gap: sp.md, minHeight: 48, paddingHorizontal: sp.lg, paddingVertical: sp.sm },
  pressed: { backgroundColor: C.bgElevated },
  fiche: { color: C.primary, fontSize: 14, fontWeight: '600' },
  end: { alignItems: 'flex-end' },
});
