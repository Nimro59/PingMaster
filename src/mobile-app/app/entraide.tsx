import { useLocalSearchParams, useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet, Text } from 'react-native';
import { ModeleSheet } from '@/components/entraide/ModeleSheet';
import { Taches } from '@/components/entraide/Taches';
import { Empty } from '@/components/ui/Empty';
import { Group, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { sp, txt } from '@/constants/theme';
import { keyOf, titreOf, totalManque, useEntraide, useListe, type Cible, type Liste } from '@/hooks/useEntraide';
import { useRefresh } from '@/hooks/useStats';
import { plural } from '@/utils/fmt';

const PROCHES = 2;

// Who does what: home days and events to come. `jour` or `evt`: only that list (home, agenda).
export default function EntraideScreen() {
  const { jour, evt } = useLocalSearchParams<{ jour?: string; evt?: string }>();
  const cible: Cible | null = jour ? { jour } : Number(evt) ? { evenement_id: Number(evt) } : null;
  return cible ? <Une cible={cible} /> : <Toutes />;
}

function Bloc({ liste, onChange }: { liste: Liste; onChange: (l: Liste) => void }) {
  const { titre, sub } = titreOf(liste);
  return (
    <Section title={titre} sub={sub}>
      <Taches liste={liste} onChange={onChange} />
    </Section>
  );
}

function Une({ cible }: { cible: Cible }) {
  const { liste, put, isReady, err, isLoad, run } = useListe(cible);
  const { isRefresh, refresh } = useRefresh(() => run(true));
  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Qui fait quoi" />
      {liste ? (
        <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false} refreshControl={pull(isRefresh, refresh)}>
          <Bloc liste={liste} onChange={put} />
        </ScrollView>
      ) : (
        <LoadState isReady={isReady} err={err} isLoad={isLoad} onRetry={() => run()} empty={null} />
      )}
    </Screen>
  );
}

function Toutes() {
  const { data, put, saveModele, isReady, err, isLoad, run } = useEntraide();
  const { isRefresh, refresh } = useRefresh(() => run(true));
  const router = useRouter();
  const [isModele, setModele] = useState(false);
  const dateOf = (l: Liste) => ('jour' in l ? l.jour : l.date);
  const listes: Liste[] = [...data.jours, ...data.evenements].sort((a, b) => dateOf(a).localeCompare(dateOf(b)));

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Qui fait quoi" sub="Rencontres à domicile et événements à venir" />
      <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false} refreshControl={pull(isRefresh, refresh)}>
        {listes.length ? (
          listes.slice(0, PROCHES).map(l => <Bloc key={keyOf(l)} liste={l} onChange={put} />)
        ) : (
          <LoadState
            isReady={isReady}
            err={err}
            isLoad={isLoad}
            onRetry={() => run()}
            empty={
              <Empty
                icon="hand-left-outline"
                title="Rien à se partager pour l’instant"
                sub="La liste apparaît toute seule avant chaque rencontre à domicile. Pour un repas ou un tournoi, elle se crée depuis l’événement, dans l’agenda."
              />
            }
          />
        )}
        {listes.length > PROCHES && (
          <Group title="Plus tard" isFull>
            {listes.slice(PROCHES).map(l => {
              const { titre, sub } = titreOf(l);
              const n = totalManque(l);
              return (
                <Row
                  key={keyOf(l)}
                  label={titre}
                  sub={`${sub}. ${n ? `${plural(n, 'coup de main', 'coups de main')} à trouver` : 'Tout est pris'}`}
                  onPress={() => router.push({ pathname: '/entraide', params: 'jour' in l ? { jour: l.jour } : { evt: String(l.id) } })}
                />
              );
            })}
          </Group>
        )}
        {!!data.modele && (
          <Group title="Pour le bureau">
            <Row
              icon="list-outline"
              label="Liste habituelle"
              sub={data.modele.length ? `${plural(data.modele.length, 'tâche')}, à chaque jour de rencontres à domicile` : 'Vide : rien n’est proposé pour les rencontres'}
              onPress={() => setModele(true)}
            />
          </Group>
        )}
        {!!data.modele && <ModeleSheet visible={isModele} modele={data.modele} onSave={saveModele} onClose={() => setModele(false)} />}
        {listes.length > 0 && !data.modele && (
          <Text style={[txt.sub, txt.para]}>Un imprévu ? Touche ta tâche pour retirer ton nom : elle redevient libre pour les autres.</Text>
        )}
      </ScrollView>
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl * 2, gap: sp.xl },
});
