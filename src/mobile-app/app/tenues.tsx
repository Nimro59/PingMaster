import { useRouter } from 'expo-router';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { TenueSvg } from '@/components/tenue/TenueSvg';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { C, gs, sp, txt } from '@/constants/theme';
import { useCreations } from '@/hooks/useCreations';
import { useSession } from '@/hooks/useSession';
import { useRefresh } from '@/hooks/useStats';
import { useTenues } from '@/hooks/useVie';
import type { TenueModele } from '@/types';

type Porte = { key: string; nom: string; sub: string | null; isNow?: boolean; modele: TenueModele; onPress: () => void };

function Portant({ list }: { list: Porte[] }) {
  return (
    <View style={s.wrap}>
      {list.map(t => (
        <View key={t.key} style={s.cell}>
          <Card onPress={t.onPress} label={`${t.nom}${t.isNow ? ', tenue actuelle' : ''}`} style={s.card}>
            <View style={gs.center}>
              <TenueSvg m={t.modele} width={118} />
            </View>
            <View>
              <Text style={txt.h3} numberOfLines={1}>
                {t.nom}
              </Text>
              {(t.isNow || !!t.sub) && (
                <Text style={[txt.sub, t.isNow && s.now]} numberOfLines={1}>
                  {t.isNow ? 'Tenue actuelle' : t.sub}
                </Text>
              )}
            </View>
          </Card>
        </View>
      ))}
    </View>
  );
}

export default function TenuesScreen() {
  const router = useRouter();
  const { can } = useSession();
  const { tenues, isReady, err, reload } = useTenues();
  const { creations } = useCreations();
  const { isRefresh, refresh } = useRefresh(() => reload(true));
  const open = (params: { id?: string; perso?: string } = {}) => router.push({ pathname: '/studio', params });

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Tenues" />
      <ScrollView contentContainerStyle={s.list} refreshControl={pull(isRefresh, refresh)}>
        <Section title="Les tenues du club" sub="Touche une tenue pour la voir de dos, avec ton nom et ton numéro">
          {tenues.length ? (
            <Portant
              list={tenues.map(t => ({
                key: String(t.id),
                nom: t.nom,
                sub: t.periode,
                isNow: t.actuelle,
                modele: t.modele,
                onPress: () => open({ id: String(t.id) }),
              }))}
            />
          ) : (
            <LoadState
              isReady={isReady}
              err={err}
              onRetry={() => reload()}
              empty={
                <Text style={txt.sub}>
                  {can('bureau') ? 'Dessine la tenue actuelle, puis ajoute-la à la galerie du club.' : 'Le bureau n’a pas encore dessiné les tenues du club.'}
                </Text>
              }
            />
          )}
        </Section>
        <Section title="Mes créations" sub={creations.length ? 'Gardées sur cet appareil seulement' : 'Invente la prochaine tenue : couleurs, motif, col, texte'}>
          {!!creations.length && (
            <Portant
              list={creations.map(c => ({ key: c.id, nom: c.nom, sub: null, modele: c.modele, onPress: () => open({ perso: c.id }) }))}
            />
          )}
          <Btn label="Dessiner une tenue" variant={creations.length ? 'secondary' : 'primary'} onPress={() => open()} />
        </Section>
      </ScrollView>
    </Screen>
  );
}

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl, gap: sp.xl },
  wrap: { flexDirection: 'row', flexWrap: 'wrap', gap: sp.md },
  cell: { width: '48%', maxWidth: 260 },
  card: { gap: sp.md },
  now: { color: C.live },
});
