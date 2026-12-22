import { useLocalSearchParams, useRouter } from 'expo-router';
import { ScrollView, StyleSheet } from 'react-native';
import { CritTable } from '@/components/criterium/CritTable';
import { Source } from '@/components/fftt/Source';
import { Empty } from '@/components/ui/Empty';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { sp } from '@/constants/theme';
import { useGeneralCritFFTT } from '@/hooks/useFiche';
import type { LigneCrit } from '@/types';

export default function GeneralCritScreen() {
  const router = useRouter();
  const { id } = useLocalSearchParams<{ id: string }>();
  const { fiche, isLoad, isReady, isGone, err, retry, isRefresh, refresh } = useGeneralCritFFTT(id);
  const open = (x: LigneCrit) =>
    x.id && router.push({ pathname: '/public/joueur/[id]', params: { id: x.id, nom: `${x.prenom} ${x.nom}` } });

  return (
    <Screen edges={['top', 'bottom']}>
      <Header
        back
        sub={fiche ? `Critérium fédéral, classement général, ${fiche.niveau.toLowerCase()}` : undefined}
        title={fiche?.division ?? 'Classement général'}
      />
      {fiche ? (
        <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false} refreshControl={pull(isRefresh, refresh)}>
          <CritTable rows={fiche.classement} onOpen={open} />
          <Source maj={fiche.maj} />
        </ScrollView>
      ) : (
        <LoadState isReady={isReady} err={isGone ? null : err} isLoad={isLoad} onRetry={retry} empty={GONE} />
      )}
    </Screen>
  );
}

const GONE = (
  <Empty icon="trophy-outline" title="Classement non publié" sub="La FFTT ne publie pas de classement général pour cette division." />
);

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl, gap: sp.xl },
});
