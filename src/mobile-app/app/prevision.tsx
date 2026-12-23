import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { ParJoueur, ParJournee, Types } from '@/components/equipes/PrevisionViews';
import { Btn } from '@/components/ui/Btn';
import { Check } from '@/components/ui/Check';
import { Empty } from '@/components/ui/Empty';
import { Fold } from '@/components/ui/Fold';
import { List } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { Segmented } from '@/components/ui/Segmented';
import { sp, txt } from '@/constants/theme';
import { phaseLabel, usePrevision } from '@/hooks/useEquipes';
import { useRefresh } from '@/hooks/useStats';
import type { ModePrevision } from '@/types';

type Vue = 'journee' | 'joueur';

const MODE: Record<ModePrevision, string> = {
  equilibre: 'Chacun dans son équipe habituelle, avec un temps de jeu partagé. On ne fait monter ou descendre quelqu’un que s’il manque du monde.',
  niveau: 'Les plus forts dans la première équipe, puis dans la deuxième, et ainsi de suite.',
};

// Captains and bureau: a line-up for every match to come, all teams together. Nothing is sent before a captain publishes.
export default function PrevisionScreen() {
  const router = useRouter();
  const [mode, setMode] = useState<ModePrevision>('equilibre');
  const [garder, setGarder] = useState(true);
  const [vue, setVue] = useState<Vue>('journee');
  const { p, isLoad, isReady, err, reload, isSave, keep } = usePrevision(mode, garder);
  const { isRefresh, refresh } = useRefresh(() => reload(true));
  const hasDraft = !garder || !!p?.journees.some(k => k.rencontres.some(r => r.gardee === 'brouillon'));

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Équipes proposées" sub={p ? `${phaseLabel(p.types_pour?.phase ?? p.phase)}, saison ${p.types_pour?.saison ?? p.saison}` : undefined}>
        {!!p?.journees.length && (
          <Segmented
            opts={[
              { key: 'journee', label: 'Par journée' },
              { key: 'joueur', label: 'Par joueur' },
            ]}
            value={vue}
            onChange={setVue}
          />
        )}
      </Header>
      {!p ? (
        <LoadState isReady={isReady} err={err} isLoad={isLoad} onRetry={() => reload()} empty={null} />
      ) : (
        <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false} refreshControl={pull(isRefresh, refresh)}>
          {!p.equipes.length ? (
            <Empty icon="people-circle-outline" title="Pas encore d’équipe" sub="La proposition arrive avec les équipes de la phase." />
          ) : (
            <>
              <View style={s.mode}>
                <Segmented
                  opts={[
                    { key: 'equilibre', label: 'Équipes habituelles' },
                    { key: 'niveau', label: 'Les plus forts' },
                  ]}
                  value={mode}
                  onChange={setMode}
                />
                <Text style={[txt.sub, txt.para]}>{MODE[mode]}</Text>
                {hasDraft && <Check label="Garder les brouillons enregistrés" isOn={garder} onPress={() => setGarder(v => !v)} />}
              </View>
              {!p.journees.length ? (
                <Types p={p} />
              ) : vue === 'journee' ? (
                <ParJournee p={p} isSave={isSave} keep={keep} />
              ) : (
                <ParJoueur p={p} />
              )}
              <List isFull>
                <Fold title="Comment les équipes sont choisies ?">
                  <Text style={[txt.sub, txt.para]}>
                    Toutes les équipes d’une journée sont composées ensemble, puis on passe à la suivante en comptant le brûlage. Un
                    joueur indisponible, pris à cette heure-là ou brûlé n’est jamais proposé.
                  </Text>
                  <Text style={[txt.sub, txt.para]}>
                    Comptent d’abord l’équipe habituelle et la disponibilité donnée, puis les points FFTT et le temps de jeu. Sans
                    réponse, on part de ceux qui jouent le plus souvent. « En réserve » ne sert que s’il manque quelqu’un. Un match
                    qui ferait perdre un joueur à son équipe est évité.
                  </Text>
                  <Text style={[txt.sub, txt.para]}>
                    C’est une proposition : elle change avec les réponses, et le capitaine garde le dernier mot.
                  </Text>
                </Fold>
              </List>
              <View style={s.liens}>
                <Btn label="Qui est disponible ?" variant="secondary" onPress={() => router.push('/disponibles')} />
                <Btn label="Tableau du brûlage" variant="secondary" onPress={() => router.push('/brulage')} />
              </View>
            </>
          )}
        </ScrollView>
      )}
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, gap: sp.xl, paddingBottom: sp.xxl },
  mode: { gap: sp.sm },
  liens: { gap: sp.sm },
});
