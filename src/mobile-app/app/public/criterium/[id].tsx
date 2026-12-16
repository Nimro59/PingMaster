import { useLocalSearchParams, useRouter } from 'expo-router';
import { ScrollView, StyleSheet, Text } from 'react-native';
import { CritTable } from '@/components/criterium/CritTable';
import { Badge } from '@/components/ui/Badge';
import { Empty } from '@/components/ui/Empty';
import { Group, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { sp, txt } from '@/constants/theme';
import { useTourCritFFTT } from '@/hooks/useFiche';
import type { LigneCrit, TourCritFFTT } from '@/types';
import { dayLabel, parseDay, sourceFFTT } from '@/utils/fmt';

export default function TourCritScreen() {
  const router = useRouter();
  const { id } = useLocalSearchParams<{ id: string }>();
  const { fiche, isLoad, isReady, isGone, err, retry, isRefresh, refresh } = useTourCritFFTT(id);

  const open = (x: LigneCrit) =>
    x.id && router.push({ pathname: '/public/joueur/[id]', params: { id: x.id, nom: `${x.prenom} ${x.nom}` } });

  return (
    <Screen edges={['top', 'bottom']}>
      <Header
        back={router.canGoBack()}
        caption={fiche ? `Critérium fédéral · ${fiche.niveau}` : 'Critérium fédéral'}
        title={fiche ? `Tour ${fiche.tour} · ${fiche.division}` : 'Tour'}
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
      <Text style={[txt.sub, txt.num]}>
        {[d ? dayLabel(d) : null, t.groupe ? `groupe ${t.groupe}` : null].filter(Boolean).join(' · ')}
      </Text>
      <Section title="Classement du groupe">
        {t.classement.length ? (
          <CritTable rows={t.classement} onOpen={onOpen} />
        ) : (
          <Text style={txt.sub}>Classement pas encore publié.</Text>
        )}
      </Section>
      {!!t.parties.length && (
        <Group title="Parties des joueurs du club">
          {t.parties.map((p, i) => {
            const won = p.club === 'vainqueur';
            return (
              <Row
                key={`${p.vainqueur}-${p.perdant}-${i}`}
                icon={won ? 'checkmark-circle-outline' : 'close-circle-outline'}
                t={won ? 'success' : 'danger'}
                label={`${p.vainqueur} bat ${p.perdant}`}
                sub={p.phase}
                right={p.forfait ? <Badge label="Forfait" tone="muted" /> : undefined}
              />
            );
          })}
        </Group>
      )}
      <Text style={[txt.sub, txt.num, s.foot]}>{sourceFFTT(t.maj)}</Text>
    </>
  );
}

const GONE = (
  <Empty icon="trophy-outline" title="Tour introuvable" sub="Ce tour n’a pas encore été joué par les joueurs du club." />
);

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingTop: sp.xs, paddingBottom: sp.xxl, gap: sp.lg },
  foot: { textAlign: 'center' },
});
