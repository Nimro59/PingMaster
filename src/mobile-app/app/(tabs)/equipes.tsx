import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet, View } from 'react-native';
import { ConvocCard } from '@/components/equipes/ConvocCard';
import { EquipeCard } from '@/components/equipes/EquipeCard';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Empty, Loader } from '@/components/ui/Empty';
import { Group, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { Segmented } from '@/components/ui/Segmented';
import { sp } from '@/constants/theme';
import { phaseLabel, useAnswer, useChampionnat } from '@/hooks/useEquipes';
import { useSession } from '@/hooks/useSession';
import type { PhaseRef } from '@/types';
import { plural } from '@/utils/fmt';

export default function EquipesScreen() {
  const router = useRouter();
  const { club, liens, can } = useSession();
  const [sel, setSel] = useState<PhaseRef | null>(null);
  const { vue, isReady, err, isRefresh, refresh, reload } = useChampionnat(sel?.saison, sel?.phase);
  const { busy, answer } = useAnswer(() => reload(true));
  const isBureau = can('bureau');

  const body = () => {
    if (!vue) {
      return !isReady ? (
        <Loader />
      ) : (
        <Empty
          icon="cloud-offline-outline"
          title="Chargement impossible"
          sub={err ?? undefined}
          action={<Btn label="Réessayer" icon="refresh" variant="secondary" onPress={() => reload()} />}
        />
      );
    }
    const isCur = vue.saison === vue.courante.saison && vue.phase === vue.courante.phase;
    return (
      <>
        <Segmented
          opts={[1, 2].map(p => ({ key: String(p), label: phaseLabel(p) + (vue.courante.phase === p ? ' · en cours' : '') }))}
          value={String(vue.phase)}
          onChange={k => setSel({ saison: vue.saison, phase: Number(k) })}
        />
        {vue.convocations.map(c => (
          <ConvocCard
            key={c.id}
            c={c}
            busy={busy}
            onAnswer={(jid, st) => answer(c.id, jid, st)}
            onOpen={() => router.push({ pathname: '/rencontre/[id]', params: { id: String(c.id) } })}
          />
        ))}
        {!!liens.length && isCur && (
          <Group title="Mes disponibilités">
            <Row
              icon="calendar-outline"
              t={vue.dispos_a_donner ? 'live' : 'success'}
              label={vue.dispos_a_donner ? `${plural(vue.dispos_a_donner, 'dispo')} à donner` : 'Dispos à jour'}
              sub="Pour toutes les journées de la phase, en un écran"
              onPress={() => router.push('/dispos')}
            />
          </Group>
        )}
        {vue.equipes.length ? (
          <Section title={`${plural(vue.equipes.length, 'équipe')} · ${vue.saison}`}>
            {vue.equipes.map(e => (
              <EquipeCard
                key={e.id}
                e={e}
                onPress={() => router.push({ pathname: '/equipe/[id]', params: { id: String(e.id) } })}
              />
            ))}
          </Section>
        ) : (
          <Empty
            icon="people-circle-outline"
            title="Aucune équipe pour cette phase"
            sub={isBureau ? 'Crée les équipes et leur calendrier dans « Gérer le championnat ».' : 'Le bureau du club les saisit.'}
            action={
              isBureau ? (
                <Btn label="Gérer le championnat" icon="settings-outline" variant="secondary" onPress={() => router.push('/championnat')} />
              ) : undefined
            }
          />
        )}
        <Group title="Suivi">
          <Row
            icon="podium-outline"
            t="success"
            label="Bilan individuel"
            sub="Victoires, défaites et performances de chacun (FFTT)"
            onPress={() => router.push('/public/bilan')}
          />
          {(isBureau || vue.capitaine) && (
            <Row
              icon="flame-outline"
              t="live"
              label="Brûlage"
              sub="Qui a joué dans quelle équipe ; capitaines et bureau"
              onPress={() => router.push('/brulage')}
            />
          )}
          <Row
            icon="calendar-outline"
            t="primary"
            label="Toutes les rencontres"
            sub="À venir et résultats de toutes les équipes (FFTT)"
            onPress={() => router.push('/public/equipes')}
          />
        </Group>
        <Group title="Compétitions individuelles">
          <Row
            icon="trophy-outline"
            t="live"
            label="Critérium fédéral"
            sub="Parcours des joueurs du club, tour par tour (FFTT)"
            onPress={() => router.push('/public/criterium')}
          />
        </Group>
      </>
    );
  };

  return (
    <Screen>
      <Header
        caption={club?.nom ?? 'Mon club'}
        title="Équipes"
        right={
          <>
            <IconBtn icon="trophy-outline" label="Tournois internes" onPress={() => router.push('/tournoi')} />
            {isBureau && <IconBtn icon="settings-outline" label="Gérer le championnat" onPress={() => router.push('/championnat')} />}
          </>
        }
      />
      <ScrollView
        contentContainerStyle={s.body}
        showsVerticalScrollIndicator={false}
        refreshControl={pull(isRefresh, refresh)}
      >
        <View style={s.stack}>{body()}</View>
      </ScrollView>
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl * 2 },
  stack: { gap: sp.lg },
});
