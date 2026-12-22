import { useLocalSearchParams, useRouter } from 'expo-router';
import { ScrollView, StyleSheet, Text } from 'react-native';
import { CritTable } from '@/components/criterium/CritTable';
import { Source } from '@/components/fftt/Source';
import { Empty } from '@/components/ui/Empty';
import { Group, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { C, sp, txt } from '@/constants/theme';
import { useTourCritFFTT } from '@/hooks/useFiche';
import type { LigneCrit, TourCritFFTT } from '@/types';
import { dayLong, parseDay } from '@/utils/fmt';

export default function TourCritScreen() {
  const router = useRouter();
  const { id } = useLocalSearchParams<{ id: string }>();
  const { fiche, isLoad, isReady, isGone, err, retry, isRefresh, refresh } = useTourCritFFTT(id);

  const open = (x: LigneCrit) =>
    x.id && router.push({ pathname: '/public/joueur/[id]', params: { id: x.id, nom: `${x.prenom} ${x.nom}` } });

  return (
    <Screen edges={['top', 'bottom']}>
      <Header
        back
        title={fiche ? fiche.division : 'Critérium fédéral'}
        sub={fiche ? `Critérium fédéral, tour ${fiche.tour}, ${fiche.niveau.toLowerCase()}` : undefined}
      />
      {fiche ? (
        <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false} refreshControl={pull(isRefresh, refresh)}>
          <Body t={fiche} onOpen={open} />
        </ScrollView>
      ) : (
        <LoadState isReady={isReady} err={isGone ? null : err} isLoad={isLoad} onRetry={retry} empty={GONE} />
      )}
    </Screen>
  );
}

function Body({ t, onOpen }: { t: TourCritFFTT; onOpen: (x: LigneCrit) => void }) {
  const d = parseDay(t.date);
  return (
    <>
      <Section title={t.groupe ? `Classement du groupe ${t.groupe}` : 'Classement du groupe'} sub={d ? dayLong(d, false) : undefined}>
        {t.classement.length ? (
          <CritTable rows={t.classement} onOpen={onOpen} />
        ) : (
          <Text style={txt.sub}>Classement pas encore publié.</Text>
        )}
      </Section>
      {!!t.parties.length && (
        <Group title="Parties des joueurs du club" isFull>
          {t.parties.map((p, i) => {
            const won = p.club === 'vainqueur';
            return (
              <Row
                key={`${p.vainqueur}-${p.perdant}-${i}`}
                label={`${p.vainqueur} bat ${p.perdant}`}
                sub={p.forfait ? `${p.phase}, par forfait` : p.phase}
                right={<Text style={[txt.body, { color: won ? C.success : C.danger }]}>{won ? 'Victoire' : 'Défaite'}</Text>}
              />
            );
          })}
        </Group>
      )}
      <Source maj={t.maj} />
    </>
  );
}

const GONE = (
  <Empty icon="trophy-outline" title="Tour introuvable" sub="Ce tour n’a pas encore été joué par les joueurs du club." />
);

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl, gap: sp.xl },
});
