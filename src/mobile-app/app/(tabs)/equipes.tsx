import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet } from 'react-native';
import { EquipeCard } from '@/components/equipes/EquipeCard';
import { ConvocMatch } from '@/components/equipes/MatchHero';
import { Ball } from '@/components/ui/Badge';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Empty } from '@/components/ui/Empty';
import { Group, List, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { Segmented } from '@/components/ui/Segmented';
import { sp } from '@/constants/theme';
import { phaseLabel, useAnswer, useChampionnat } from '@/hooks/useEquipes';
import { useSession } from '@/hooks/useSession';
import type { ChampVue, PhaseRef } from '@/types';
import { plural, today } from '@/utils/fmt';

const suffix = (vue: ChampVue) => (vue.courante.en_cours ? ', en cours' : ', à venir');

export default function EquipesScreen() {
  const router = useRouter();
  const { can } = useSession();
  const [sel, setSel] = useState<PhaseRef | null>(null);
  const { vue, isReady, err, isRefresh, refresh, reload } = useChampionnat(sel?.saison, sel?.phase);
  const isBureau = can('bureau');

  return (
    <Screen>
      <Header
        title="Équipes"
        sub={vue ? `Saison ${vue.saison}` : undefined}
        right={
          isBureau && <IconBtn icon="settings-outline" label="Gérer le championnat" onPress={() => router.push('/championnat')} />
        }
      >
        {!!vue && (
          <Segmented
            opts={[1, 2].map(p => ({ key: String(p), label: phaseLabel(p) + (vue.courante.phase === p ? suffix(vue) : '') }))}
            value={String(vue.phase)}
            onChange={k => setSel({ saison: vue.saison, phase: Number(k) })}
          />
        )}
      </Header>
      <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false} refreshControl={pull(isRefresh, refresh)}>
        {vue ? (
          <Body vue={vue} reload={() => reload(true)} />
        ) : (
          <LoadState isReady={isReady} err={err} onRetry={() => reload()} empty={null} />
        )}
      </ScrollView>
    </Screen>
  );
}

function Body({ vue, reload }: { vue: ChampVue; reload: () => void }) {
  const router = useRouter();
  const { liens, can } = useSession();
  const { busy, answer } = useAnswer(reload);
  const isBureau = can('bureau');
  const isCur = vue.saison === vue.courante.saison && vue.phase === vue.courante.phase;
  const isOver = !vue.journees.some(j => j.date >= today());

  return (
    <>
      {!!vue.convocations.length && (
        <Section title={vue.convocations.length > 1 ? 'Convocations' : 'Convocation'}>
          {vue.convocations.map(c => (
            <ConvocMatch key={c.id} c={c} equipes={vue.equipes} busy={busy} onAnswer={answer} />
          ))}
        </Section>
      )}

      {!!liens.length && isCur && (
        <List>
          <Row
            icon="calendar-outline"
            label={vue.dispos_a_donner ? `${plural(vue.dispos_a_donner, 'disponibilité')} à donner` : 'Mes disponibilités'}
            sub={
              vue.dispos_a_donner
                ? 'Pour les prochaines journées'
                : isOver
                  ? 'Rien à donner avant le prochain calendrier'
                  : 'À jour pour toute la phase'
            }
            right={vue.dispos_a_donner ? <Ball /> : undefined}
            onPress={() => router.push('/dispos')}
          />
        </List>
      )}

      {(isBureau || vue.capitaine) && (
        <Group title="Préparer les équipes" sub="Capitaines et bureau">
          <Row
            icon="git-network-outline"
            label="Équipes proposées"
            sub="Une équipe pour chaque rencontre à venir"
            onPress={() => router.push('/prevision')}
          />
          <Row
            icon="people-outline"
            label="Doubles conseillés"
            sub="Les paires qui ont le plus de chances"
            onPress={() => router.push('/doubles')}
          />
          <Row
            icon="hand-left-outline"
            label="Qui est disponible ?"
            sub="Les réponses de tous, et la relance"
            onPress={() => router.push('/disponibles')}
          />
          <Row
            icon="flame-outline"
            label="Brûlage"
            sub="Les équipes où chacun peut encore jouer"
            onPress={() => router.push('/brulage')}
          />
        </Group>
      )}

      {vue.equipes.length ? (
        <Section title="Nos équipes" sub="Places, points et goal-average, source : FFTT">
          {vue.equipes.map(e => (
            <EquipeCard key={e.id} e={e} onPress={() => router.push({ pathname: '/equipe/[id]', params: { id: String(e.id) } })} />
          ))}
        </Section>
      ) : (
        <Empty
          icon="people-circle-outline"
          title="Aucune équipe pour cette phase"
          sub={isBureau ? 'Crée les équipes et leur calendrier dans « Championnat ».' : 'Le bureau du club les ajoute avant la reprise.'}
          action={
            isBureau ? (
              <Btn label="Gérer le championnat" variant="secondary" onPress={() => router.push('/championnat')} />
            ) : undefined
          }
        />
      )}

      <Group title="Suivre la phase">
        <Row
          icon="calendar-outline"
          label="Toutes les rencontres"
          sub="À venir et résultats, équipe par équipe"
          onPress={() => router.push('/public/equipes')}
        />
        <Row
          icon="podium-outline"
          label="Bilan individuel"
          sub="Victoires, défaites et performances de chacun"
          onPress={() => router.push('/public/bilan')}
        />
        <Row
          icon="people-outline"
          label="Bilan des doubles"
          sub="Les paires qui gagnent, joueur par joueur"
          onPress={() => router.push('/public/doubles')}
        />
      </Group>

      <Group title="Autres compétitions">
        <Row
          icon="medal-outline"
          label="Critérium fédéral"
          sub="Le parcours de chaque joueur, tour par tour"
          onPress={() => router.push('/public/criterium')}
        />
        <Row
          icon="trophy-outline"
          label="Tournois du club"
          sub="Poules, tableaux et palmarès"
          onPress={() => router.push('/tournoi')}
        />
      </Group>
    </>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingTop: sp.xs, paddingBottom: sp.xxl * 2, gap: sp.xl },
});
