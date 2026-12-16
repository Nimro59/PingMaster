import { useRouter } from 'expo-router';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { divLabel } from '@/components/equipes/EquipeCard';
import { Card } from '@/components/ui/Card';
import { Empty } from '@/components/ui/Empty';
import { Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { C, gs, sp, txt } from '@/constants/theme';
import { useEquipesFFTT } from '@/hooks/useFiche';
import type { EquipeFFTT } from '@/types';
import { placeLabel, sourceFFTT } from '@/utils/fmt';

export default function EquipesPubliques() {
  const router = useRouter();
  const { liste, isLoad, isReady, err, retry, isRefresh, refresh } = useEquipesFFTT();
  const champ = liste?.equipes.filter(e => e.championnat) ?? [];
  const autres = liste?.equipes.filter(e => !e.championnat) ?? [];

  const open = (e: EquipeFFTT) =>
    router.push({ pathname: '/public/equipe/[id]', params: { id: e.cle, nom: e.libelle } });

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back={router.canGoBack()} caption={liste?.club ?? 'Club'} title="Équipes du club" />
      {liste ? (
        <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false} refreshControl={pull(isRefresh, refresh)}>
          <Text style={[txt.sub, txt.para]}>
            Équipes engagées cette saison. Touche une équipe pour sa poule : classement, rencontres et feuilles de match.
          </Text>
          {!!champ.length && (
            <Section title="Championnat par équipes">
              {champ.map(e => (
                <EquipeRow key={e.cle} e={e} onPress={() => open(e)} />
              ))}
            </Section>
          )}
          {!!autres.length && (
            <Section title="Autres épreuves">
              {autres.map(e => (
                <EquipeRow key={e.cle} e={e} onPress={() => open(e)} />
              ))}
            </Section>
          )}
          {!liste.equipes.length && (
            <Empty icon="people-circle-outline" title="Aucune équipe" sub="Aucune équipe engagée à la FFTT pour le moment." />
          )}
          <Text style={[txt.sub, txt.num, s.foot]}>{sourceFFTT(liste.maj)}</Text>
        </ScrollView>
      ) : (
        <LoadState isReady={isReady} err={err} isLoad={isLoad} onRetry={retry} empty={null} />
      )}
    </Screen>
  );
}

function EquipeRow({ e, onPress }: { e: EquipeFFTT; onPress: () => void }) {
  const sub = [divLabel(e), e.phase ? `phase ${e.phase}` : null, e.championnat ? null : e.epreuve].filter(Boolean);
  return (
    <Card pad={sp.md} onPress={onPress} style={[gs.row, s.row]}>
      <View style={gs.fill}>
        <Text style={txt.body} numberOfLines={1}>
          {e.libelle}
        </Text>
        <Text style={txt.sub} numberOfLines={2}>
          {sub.join(' · ')}
        </Text>
      </View>
      {e.rang != null && (
        <View style={s.end}>
          <Text style={[txt.body, txt.num, s.rang]}>{placeLabel(e.rang)}</Text>
          {e.pts != null && <Text style={[txt.sub, txt.num]}>{e.pts} pts</Text>}
        </View>
      )}
    </Card>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingTop: sp.xs, paddingBottom: sp.xxl, gap: sp.lg },
  row: { gap: sp.md },
  end: { alignItems: 'flex-end' },
  rang: { fontWeight: '700', color: C.primary },
  foot: { textAlign: 'center' },
});
