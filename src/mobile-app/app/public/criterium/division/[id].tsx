import { useLocalSearchParams, useRouter } from 'expo-router';
import { ScrollView, StyleSheet, Text } from 'react-native';
import { CritTable } from '@/components/criterium/CritTable';
import { Empty } from '@/components/ui/Empty';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { sp, txt } from '@/constants/theme';
import { useGeneralCritFFTT } from '@/hooks/useFiche';
import type { LigneCrit } from '@/types';
import { sourceFFTT } from '@/utils/fmt';

export default function GeneralCritScreen() {
  const router = useRouter();
  const { id } = useLocalSearchParams<{ id: string }>();
  const { fiche, isLoad, isReady, isGone, err, retry, isRefresh, refresh } = useGeneralCritFFTT(id);
  const open = (x: LigneCrit) => x.id && router.push({ pathname: '/public/joueur/[id]', params: { id: x.id, nom: x.nom } });

  return (
    <Screen edges={['top', 'bottom']}>
      <Header
        back={router.canGoBack()}
        caption={fiche ? `Classement général · ${fiche.niveau}` : 'Critérium fédéral'}
        title={fiche?.division ?? 'Classement général'}
      />
      {fiche ? (
        <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false} refreshControl={pull(isRefresh, refresh)}>
          <CritTable rows={fiche.classement} onOpen={open} />
          <Text style={[txt.sub, txt.num, s.foot]}>{sourceFFTT(fiche.maj)}</Text>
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
  body: { paddingHorizontal: sp.lg, paddingTop: sp.xs, paddingBottom: sp.xxl, gap: sp.lg },
  foot: { textAlign: 'center' },
});
