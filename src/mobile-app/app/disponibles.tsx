import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { resume } from '@/components/equipes/DispoSheets';
import { DispoTiles } from '@/components/equipes/DispoTiles';
import { Ouvertes } from '@/components/equipes/Ouvertes';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Chip, ChipBar } from '@/components/ui/Chip';
import { Empty } from '@/components/ui/Empty';
import { List, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { Sheet } from '@/components/ui/Sheet';
import { C, gs, rad, sp, tone, txt } from '@/constants/theme';
import { DISPO, DISPOS, phaseLabel, useTableauDispos } from '@/hooks/useEquipes';
import { useRefresh } from '@/hooks/useStats';
import type { Dispo, DispoLigne, TableauDispos } from '@/types';
import { dayLong, parseDay, plural, ptsLabel } from '@/utils/fmt';

type Journee = TableauDispos['journees'][number];

const jourOf = (k: Journee) => {
  const d = parseDay(k.date);
  return d ? dayLong(d) : k.date;
};

// Captains and bureau: who is free for a journée, before choosing the teams.
export default function DisponiblesScreen() {
  const { t, isLoad, isReady, err, reload, set, relancer } = useTableauDispos();
  const { isRefresh, refresh } = useRefresh(() => reload(true));
  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Qui est disponible ?" sub={t ? `${phaseLabel(t.phase)}, saison ${t.saison}` : undefined} />
      {t ? (
        <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false} refreshControl={pull(isRefresh, refresh)}>
          <Body t={t} set={set} relancer={relancer} />
        </ScrollView>
      ) : (
        <LoadState isReady={isReady} err={err} isLoad={isLoad} onRetry={() => reload()} empty={null} />
      )}
    </Screen>
  );
}

type BodyProps = { t: TableauDispos } & Pick<ReturnType<typeof useTableauDispos>, 'set' | 'relancer'>;

function Body({ t, set, relancer }: BodyProps) {
  const router = useRouter();
  const next = t.journees.filter(k => !k.passee);
  const [sel, setSel] = useState<number | null>(null);
  const [eq, setEq] = useState<number | null>(null);
  const [pick, setPick] = useState<DispoLigne | null>(null);
  const [isSend, setSend] = useState(false);
  const k = next.find(x => x.journee === sel) ?? next[0];

  if (!k) {
    return <Empty icon="calendar-clear-outline" title="Aucune journée à venir" sub="Les réponses s’affichent dès que le calendrier de la phase est publié." />;
  }
  const cle = String(k.journee);
  const toutes = [...new Set(t.joueurs.flatMap(j => j.peut))].sort((a, b) => a - b);
  const list = t.joueurs.filter(j => eq === null || j.peut.includes(eq));
  const de = (d: Dispo) => list.filter(j => j.dispos[cle]?.statut === d);
  const sans = list.filter(j => j.attendu && !j.dispos[cle]);
  const n = de('dispo').length;
  const joignables = t.joueurs.filter(j => j.attendu && !j.dispos[cle] && j.compte).length;

  const onRelance = async () => {
    setSend(true);
    await relancer(k.journee);
    setSend(false);
  };

  const row = (j: DispoLigne) => {
    const d = j.dispos[cle];
    const dit = d ? resume(d, k) : '';
    return (
      <Pressable
        key={j.joueur_id}
        onPress={() => setPick(j)}
        accessibilityRole="button"
        accessibilityHint="Répondre à sa place"
        style={({ pressed }) => [gs.row, s.line, pressed && s.pressed]}
      >
        <View style={gs.fill}>
          <Text style={txt.body} numberOfLines={1}>
            {j.prenom} {j.nom}
          </Text>
          <Text style={[txt.sub, txt.num]}>
            {[ptsLabel(j.points, true), j.equipe ? `équipe ${j.equipe}` : j.feminin ? 'féminines' : 'sans équipe', d || j.compte ? null : 'à\u00a0appeler']
              .filter(Boolean)
              .join(', ')}
          </Text>
          {!!dit && <Text style={[txt.sub, s.dit]}>{dit}</Text>}
        </View>
        <Ouvertes peut={j.peut} toutes={toutes} sienne={j.equipe} />
      </Pressable>
    );
  };

  return (
    <>
      <ChipBar>
        {next.map(x => (
          <Chip key={x.journee} label={`J${x.journee}, ${x.date.slice(8)}/${x.date.slice(5, 7)}`} isOn={x === k} isDot={false} onPress={() => setSel(x.journee)} />
        ))}
      </ChipBar>

      <Card style={s.head}>
        <View>
          <Text style={txt.h2}>{jourOf(k)}</Text>
          <Text style={[txt.sub, txt.num]}>
            Journée {k.journee}, {plural(k.places, 'place')} à pourvoir
          </Text>
        </View>
        <View style={[gs.row, s.counts]}>
          {DISPOS.map(d => (
            <View key={d} style={[gs.center, gs.fill, s.count, { backgroundColor: tone[DISPO[d].tone].bg }]}>
              <Text style={[txt.fig, { color: tone[DISPO[d].tone].fg }]}>{t.joueurs.filter(j => j.dispos[cle]?.statut === d).length}</Text>
              <Text style={[txt.sub, s.countTxt]}>{DISPO[d].court}</Text>
            </View>
          ))}
        </View>
        <Btn label="Voir les équipes proposées" onPress={() => router.push('/prevision')} />
      </Card>

      {toutes.length > 1 && (
        <ChipBar>
          <Chip label="Tous" isOn={eq === null} isDot={false} onPress={() => setEq(null)} />
          {toutes.map(e => (
            <Chip key={e} label={`Peut jouer en ${e}`} isOn={eq === e} isDot={false} onPress={() => setEq(e)} />
          ))}
        </ChipBar>
      )}

      {(['dispo', 'reserve', 'incertain'] as const).map(d => {
        const l = de(d);
        return (
          !!l.length && (
            <Section key={d} title={`${DISPO[d].label} (${l.length})`}>
              <List isFull>{l.map(row)}</List>
            </Section>
          )
        );
      })}
      {!n && !de('reserve').length && !de('incertain').length && (
        <Text style={txt.sub}>Personne n’a encore répondu présent{eq ? ` pour l’équipe ${eq}` : ''}.</Text>
      )}

      {!!sans.length && (
        <Section title={`Sans réponse (${sans.length})`} sub="Touche un joueur pour noter sa réponse, s’il te l’a donnée de vive voix">
          {joignables > 0 && (
            <Btn
              label={k.relance ? 'Déjà relancés aujourd’hui' : `Relancer dans l’application (${joignables})`}
              variant="secondary"
              disabled={k.relance}
              isLoad={isSend}
              onPress={onRelance}
            />
          )}
          <List isFull>{sans.map(row)}</List>
        </Section>
      )}
      {!!de('indispo').length && (
        <Section title={`Indisponible (${de('indispo').length})`}>
          <List isFull>{de('indispo').map(row)}</List>
        </Section>
      )}
      <View style={[gs.row, s.aide]}>
        <Ionicons name="information-circle-outline" size={18} color={C.textMuted} />
        <Text style={[txt.sub, txt.para, gs.fill]}>
          À droite de chaque nom, en vert : les équipes où il peut jouer. Barré : il ne peut pas, brûlé ou hors des points de la
          division. « À appeler » : pas encore de compte dans l’app.
        </Text>
      </View>

      <Sheet
        visible={!!pick}
        onClose={() => setPick(null)}
        title={pick ? `${pick.prenom} ${pick.nom}` : ''}
        sub={`${jourOf(k)}, journée ${k.journee}`}
      >
        {!!pick && (
          <View style={s.sheet}>
            <DispoTiles
              value={pick.dispos[cle]?.statut ?? null}
              onPick={async d => {
                const cur = pick.dispos[cle];
                if (await set(pick.joueur_id, k.journee, cur?.statut === d ? null : d)) setPick(null);
              }}
            />
            <Text style={[txt.sub, txt.para]}>
              Réponse notée à sa place. Il la voit dans ses disponibilités et peut la changer.
            </Text>
          </View>
        )}
      </Sheet>
    </>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, gap: sp.lg, paddingBottom: sp.xxl },
  head: { gap: sp.lg },
  counts: { gap: 6 },
  count: { paddingVertical: sp.sm, borderRadius: rad.md },
  countTxt: { color: C.textMain },
  line: { gap: sp.md, paddingHorizontal: sp.lg, paddingVertical: sp.md },
  pressed: { backgroundColor: C.bgElevated },
  dit: { color: C.textMain },
  aide: { gap: sp.sm, alignItems: 'flex-start' },
  sheet: { gap: sp.lg },
});
