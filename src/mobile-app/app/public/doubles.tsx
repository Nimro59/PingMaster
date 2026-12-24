import { useRouter } from 'expo-router';
import { useMemo, useState } from 'react';
import { ScrollView, StyleSheet, Text } from 'react-native';
import { StatGrid, type Stat } from '@/components/club/StatTile';
import { Ecart } from '@/components/equipes/Doubles';
import { Filtres, nomBilan, useFiltres } from '@/components/fftt/Filtres';
import { PartageBtn } from '@/components/fftt/Liens';
import { ScoreVD } from '@/components/fftt/ScoreVD';
import { Source } from '@/components/fftt/Source';
import { Btn } from '@/components/ui/Btn';
import { Empty } from '@/components/ui/Empty';
import { Fold } from '@/components/ui/Fold';
import { Group, List, Row } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { Notice } from '@/components/ui/Notice';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { Segmented } from '@/components/ui/Segmented';
import { sp, txt } from '@/constants/theme';
import { useDoublesFFTT } from '@/hooks/useFiche';
import type { BilanDoubles, DoubleLigne, EquipeDoublesFFTT } from '@/types';
import { joues, serreLabel, somme } from '@/utils/doubles';
import { courts, deuxNoms, nomEquipe, pct, plural } from '@/utils/fmt';

type Vue = 'paires' | 'joueurs' | 'equipes';
type Joueur = BilanDoubles['paires'][number]['joueurs'][number];
type Paire = DoubleLigne & { joueurs: Joueur[] };
type Duos = DoubleLigne & { joueur: Joueur; avec: (DoubleLigne & { nom: string })[] };

const TITRE = 'Bilan des doubles';
const MAX_AVEC = 3;

const parBilan = (a: DoubleLigne, b: DoubleLigne) => b.victoires - a.victoires || a.defaites - b.defaites;

function toPaires(b: BilanDoubles, cles: Set<string>): Paire[] {
  return b.paires
    .map(p => ({ joueurs: p.joueurs, ...somme(p.equipes.filter(e => cles.has(e.cle))) }))
    .filter(p => joues(p) > 0)
    .sort(parBilan);
}

// One line per player: all his doubles, and the partners he had, the most frequent first.
function toJoueurs(paires: Paire[]): Duos[] {
  const par = new Map<string, Duos>();
  for (const { joueurs, ...x } of paires) {
    joueurs.forEach((j, i) => {
      const d = par.get(j.nom);
      const avec = [...(d?.avec ?? []), { ...x, nom: joueurs[1 - i].nom }];
      par.set(j.nom, { joueur: j, ...somme(avec), avec });
    });
  }
  return [...par.values()]
    .map(d => ({ ...d, avec: d.avec.sort((a, b) => joues(b) - joues(a) || parBilan(a, b)) }))
    .sort((a, b) => parBilan(a, b) || a.joueur.nom.localeCompare(b.joueur.nom));
}

function toStats(equipes: EquipeDoublesFFTT[], paires: Paire[]): Stat[] {
  const t = (k: 'doubles_v' | 'doubles_d' | 'simples_v' | 'simples_d') => equipes.reduce((n, e) => n + e[k], 0);
  const doubles = t('doubles_v') + t('doubles_d');
  const simples = t('simples_v') + t('simples_d');
  const serrees = equipes.reduce((n, e) => n + e.serrees.length, 0);
  const fideles = paires.filter(p => joues(p) > 1).length;
  return [
    { label: 'Doubles gagnés', value: pct(t('doubles_v'), doubles), sub: `${t('doubles_v')} sur ${doubles}` },
    { label: 'Simples gagnés', value: simples ? pct(t('simples_v'), simples) : '–', sub: `${t('simples_v')} sur ${simples}` },
    { label: 'À un double près', value: String(serrees), sub: serrees > 1 ? 'rencontres' : 'rencontre' },
    { label: 'Paires essayées', value: String(paires.length), sub: `dont ${fideles} plus d’une fois` },
  ];
}

export default function DoublesFFTTScreen() {
  const { liste, isLoad, isReady, err, retry, isRefresh, refresh } = useDoublesFFTT();

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back sub={liste?.club} title={TITRE} right={<PartageBtn path="/public/doubles" title={TITRE} />} />
      {liste ? (
        <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false} refreshControl={pull(isRefresh, refresh)}>
          <Body b={liste} />
          <Source maj={liste.maj} />
        </ScrollView>
      ) : (
        <LoadState isReady={isReady} err={err} isLoad={isLoad} onRetry={retry} empty={null} />
      )}
    </Screen>
  );
}

function Body({ b }: { b: BilanDoubles }) {
  const router = useRouter();
  const f = useFiltres(b.equipes);
  const [vue, setVue] = useState<Vue>('paires');
  const paires = useMemo(() => toPaires(b, f.cles), [b, f.cles]);
  const equipes = b.equipes.filter(e => f.cles.has(e.cle));
  const court = useMemo(() => {
    const abrege = courts(b.paires.flatMap(p => p.joueurs.map(j => deuxNoms(j.nom))));
    return (nom: string) => abrege(deuxNoms(nom));
  }, [b]);

  return (
    <>
      <Filtres f={f} />
      {b.incomplet && (
        <Notice
          tone="live"
          icon="hourglass-outline"
          text={`Lecture des feuilles de match : ${b.lues} sur ${b.feuilles}. Le bilan se complète.`}
        />
      )}
      {paires.length ? (
        <>
          <StatGrid stats={toStats(equipes, paires)} />
          <Segmented
            opts={[
              { key: 'paires', label: 'Paires' },
              { key: 'joueurs', label: 'Joueurs' },
              { key: 'equipes', label: 'Équipes' },
            ]}
            value={vue}
            onChange={setVue}
          />
          {vue === 'paires' && <Paires list={paires} court={court} />}
          {vue === 'joueurs' && <Joueurs list={toJoueurs(paires)} court={court} />}
          {vue === 'equipes' && <Equipes list={equipes} />}
          <List isFull>
            <Fold title="Comment lire ce bilan ?">
              <Text style={[txt.sub, txt.para]}>
                Chaque rencontre à quatre joueurs compte deux doubles, d’après les feuilles officielles. Une rencontre gagnée par
                forfait ne compte pas.
              </Text>
              <Text style={[txt.sub, txt.para]}>
                « Mieux que prévu » : la paire gagne nettement plus de manches que ne l’annonçaient les points de ses deux joueurs,
                comparés à ceux des adversaires. Il faut au moins deux doubles pour le dire.
              </Text>
              <Text style={[txt.sub, txt.para]}>
                « À un double près » : un double de plus, ou de moins, aurait changé l’issue de la rencontre.
              </Text>
            </Fold>
          </List>
        </>
      ) : (
        !b.incomplet && <Empty icon="people-outline" title="Aucun double" sub="Aucun double joué pour ce choix, pour le moment." />
      )}
      <Btn label="Bilan individuel" variant="secondary" onPress={() => router.push('/public/bilan')} />
    </>
  );
}

function Joueurs({ list, court }: { list: Duos[]; court: (nom: string) => string }) {
  const router = useRouter();
  const open = ({ id, nom }: Joueur) => (id ? () => router.push({ pathname: '/public/joueur/[id]', params: { id, nom } }) : undefined);
  return (
    <Group title={plural(list.length, 'joueur')} isFull>
      {list.map(d => (
        <Row key={d.joueur.nom} label={d.joueur.nom} sub={avecLabel(d, court)} right={<ScoreVD x={d} />} onPress={open(d.joueur)} />
      ))}
    </Group>
  );
}

function avecLabel({ avec }: Duos, court: (nom: string) => string) {
  const reste = avec.length - MAX_AVEC;
  const noms = avec.slice(0, MAX_AVEC).map(x => `${court(x.nom)}\u00a0${x.victoires}-${x.defaites}`);
  return `Avec ${noms.join(', ')}${reste > 0 ? ` et ${plural(reste, 'autre')}` : ''}`;
}

function Paires({ list, court }: { list: Paire[]; court: (nom: string) => string }) {
  const groupes = [
    { title: 'Ensemble plus d’une fois', list: list.filter(p => joues(p) > 1) },
    { title: 'Associés une seule fois', list: list.filter(p => joues(p) === 1) },
  ];
  return groupes.map(
    g =>
      !!g.list.length && (
        <Group key={g.title} title={g.title} isFull>
          {g.list.map(p => (
            <Row
              key={p.joueurs.map(j => j.nom).join()}
              label={p.joueurs.map(j => court(j.nom)).join(' et ')}
              sub={
                <>
                  Manches {p.manches_g}-{p.manches_p}
                  <Ecart x={p} />
                </>
              }
              right={<ScoreVD x={p} />}
            />
          ))}
        </Group>
      ),
  );
}

function Equipes({ list }: { list: EquipeDoublesFFTT[] }) {
  const jouees = list.filter(e => e.doubles_v + e.doubles_d > 0);
  const serrees = jouees.flatMap(e => e.serrees.map(m => ({ ...m, equipe: e })));
  return (
    <>
      <Group title="Par équipe" isFull>
        {jouees.map(e => (
          <Row
            key={e.cle}
            label={nomEquipe(nomBilan(e))}
            sub={[e.division, `simples ${pct(e.simples_v, e.simples_v + e.simples_d)}`].join(', ')}
            right={<ScoreVD x={{ victoires: e.doubles_v, defaites: e.doubles_d }} />}
          />
        ))}
      </Group>
      {serrees.length > 0 && (
        <Group title="À un double près" sub="Un double de plus ou de moins changeait l’issue" isFull>
          {serrees.map(m => (
            <Row
              key={`${m.equipe.cle}-${m.journee}`}
              label={`${nomEquipe(nomBilan(m.equipe))}, journée ${m.journee}`}
              sub={`Contre ${m.adversaire}. ${serreLabel(m)}.`}
              right={
                <Text style={[txt.body, txt.num]}>
                  {m.score_pour}-{m.score_contre}
                </Text>
              }
            />
          ))}
        </Group>
      )}
    </>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingTop: sp.xs, paddingBottom: sp.xxl, gap: sp.lg },
});
