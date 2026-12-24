import { Ionicons } from '@expo/vector-icons';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { duo, Paires } from '@/components/equipes/Doubles';
import { JeuChoix } from '@/components/equipes/JeuChoix';
import { quand } from '@/components/equipes/MatchHero';
import { ChoixJoueur } from '@/components/fftt/ChoixJoueur';
import { Btn } from '@/components/ui/Btn';
import { Chip, ChipBar } from '@/components/ui/Chip';
import { Empty, Loader } from '@/components/ui/Empty';
import { Fold } from '@/components/ui/Fold';
import { Group, List, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { Notice } from '@/components/ui/Notice';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { Sheet } from '@/components/ui/Sheet';
import { C, sp, txt } from '@/constants/theme';
import { phaseLabel, useConseil, useDoubles } from '@/hooks/useEquipes';
import { useSession } from '@/hooks/useSession';
import { useRefresh } from '@/hooks/useStats';
import type { ConseilDoubles, DoublesClub, EquipeDoubles, JoueurDouble } from '@/types';
import { gagnesLabel, raisonLabel } from '@/utils/doubles';
import { cap, courts, nomEquipe, plural, ptsLabel } from '@/utils/fmt';
import { jeuLabel } from '@/utils/jeu';

const idsOf = (s?: string) => (s ?? '').split(',').map(Number).filter(Boolean);

const doublesOf = (j: JoueurDouble) => {
  const n = j.victoires + j.defaites;
  return n ? `${plural(j.victoires, 'double gagné', 'doubles gagnés')} sur ${n}` : 'Aucun double cette saison';
};

// Captains and bureau: how to pair the players of each team for its next match. Nothing is saved but hands and styles.
// Opened from a line-up, equipe and joueurs are its team and its players.
export default function DoublesScreen() {
  const params = useLocalSearchParams<{ equipe?: string; joueurs?: string }>();
  const { moi } = useSession();
  const [sel, setSel] = useState<number | null>(Number(params.equipe) || null);
  const club = useDoubles();
  const { d, isLoad, isReady, err, isPart, reload } = club;
  const { isRefresh, refresh } = useRefresh(() => reload(true));
  const equipes = d?.equipes ?? [];
  const e = equipes.find(x => x.id === sel) ?? equipes.find(x => x.capitaine?.id === moi?.id) ?? equipes[0];

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Doubles conseillés" sub={d ? `${phaseLabel(d.phase)}, saison ${d.saison}` : undefined} />
      {!d ? (
        <LoadState isReady={isReady} err={err} isLoad={isLoad} onRetry={() => reload()} empty={null} />
      ) : (
        <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false} refreshControl={pull(isRefresh, refresh)}>
          {!e ? (
            <Empty icon="people-circle-outline" title="Pas encore d’équipe" sub="Les conseils arrivent avec les équipes de la phase." />
          ) : (
            <>
              {equipes.length > 1 && (
                <ChipBar>
                  {equipes.map(x => (
                    <Chip key={x.id} label={nomEquipe(x.nom)} isDot={false} isOn={x.id === e.id} onPress={() => setSel(x.id)} />
                  ))}
                </ChipBar>
              )}
              {isPart && (
                <Notice
                  tone="live"
                  icon="hourglass-outline"
                  text={`Lecture des feuilles de match : ${d.feuilles.lues} sur ${d.feuilles.jouees}. Les conseils se précisent.`}
                />
              )}
              <Equipe key={e.id} e={e} d={d} club={club} init={e.id === Number(params.equipe) ? idsOf(params.joueurs) : []} />
              <Methode />
            </>
          )}
        </ScrollView>
      )}
    </Screen>
  );
}

function origineLabel({ origine, rencontre: r }: EquipeDoubles, phase: number) {
  if (origine === 'depart') return `Équipe de départ proposée, en attendant le calendrier de la phase ${phase}`;
  if (!r) return undefined;
  const etat = { publiee: 'composition publiée', brouillon: 'brouillon enregistré', proposee: 'équipe proposée', depart: '' };
  return `Journée ${r.journee}, ${quand(r).toLowerCase()}, contre ${r.adversaire}${origine ? ` : ${etat[origine]}` : ''}`;
}

type EquipeProps = { e: EquipeDoubles; d: DoublesClub; club: ReturnType<typeof useDoubles>; init: number[] };

// js: players tried here instead of the line-up; empty as long as nobody was changed.
function Equipe({ e, d, club, init }: EquipeProps) {
  const [js, setJs] = useState(init);
  const [rang, setRang] = useState<number | null>(null);
  const [isJeu, setJeu] = useState(false);
  const { conseil, isOld } = useConseil(e.id, js, club.rev);
  const alignes = js.length ? js : e.joueurs;
  const c = js.length ? conseil : e;

  const byId = new Map(d.joueurs.map(j => [j.joueur_id, j]));
  const list = alignes.flatMap(id => byId.get(id) ?? []);
  const court = courts(list);
  const nom = (id: number) => {
    const j = byId.get(id);
    return j ? court(j) : 'Joueur';
  };
  const change = rang === null ? undefined : list[rang];
  const sans = list.filter(j => !j.main || !j.style).length;

  const pick = (j: JoueurDouble) => setJs(rang !== null && rang < list.length ? alignes.map((x, i) => (i === rang ? j.joueur_id : x)) : [...alignes, j.joueur_id]);

  return (
    <>
      <Group
        title={`${nomEquipe(e.nom)}${e.division ? `, ${e.division}` : ''}`}
        sub={js.length ? 'Équipe essayée ici, rien n’est enregistré' : origineLabel(e, d.phase)}
        isFull
      >
        {list.map((j, i) => (
          <Row
            key={j.joueur_id}
            label={`${j.prenom} ${j.nom}`}
            sub={[`${ptsLabel(j.points, true)}, ${doublesOf(j).toLowerCase()}`, cap(jeuLabel(j))].filter(Boolean).join('\n')}
            right={<Ionicons name="swap-horizontal" size={20} color={C.primary} accessibilityLabel="Essayer un autre joueur" />}
            onPress={() => setRang(i)}
          />
        ))}
        {list.length < e.nb_joueurs && <Row label="Ajouter un joueur" right={<Ionicons name="add" size={22} color={C.primary} />} onPress={() => setRang(list.length)} />}
        {list.length > 0 && (
          <Row
            label="Main et style de jeu"
            sub={sans ? `À compléter pour ${plural(sans, 'joueur')}` : 'Connus pour toute l’équipe'}
            onPress={() => setJeu(true)}
          />
        )}
      </Group>
      {js.length > 0 && <Btn label="Revenir à l’équipe prévue" variant="ghost" size="sm" onPress={() => setJs([])} />}

      {list.length < 2 ? (
        <Text style={[txt.sub, txt.para]}>Il faut au moins deux joueurs pour former un double.</Text>
      ) : c?.choix.length ? (
        <View style={[s.conseil, (isOld || club.isLoad) && s.old]}>
          <Conseil c={c} nom={nom} />
        </View>
      ) : (
        <Loader label="Calcul des paires…" />
      )}

      <ChoixJoueur
        visible={rang !== null}
        title={change ? `À la place de ${change.prenom} ${change.nom}` : 'Ajouter un joueur'}
        joueurs={d.joueurs.filter(j => !alignes.includes(j.joueur_id))}
        idOf={j => j.joueur_id}
        subOf={doublesOf}
        onPick={pick}
        onClose={() => setRang(null)}
      >
        {!!change && list.length > 2 && (
          <Btn
            label="Jouer sans lui"
            variant="secondary"
            style={s.sans}
            onPress={() => {
              setJs(alignes.filter(x => x !== change.joueur_id));
              setRang(null);
            }}
          />
        )}
      </ChoixJoueur>

      <Sheet
        visible={isJeu}
        onClose={() => {
          setJeu(false);
          club.redo();
        }}
        title="Main et style de jeu"
        sub="Chacun peut aussi les donner dans Mon compte"
      >
        <ScrollView contentContainerStyle={s.jeu} showsVerticalScrollIndicator={false}>
          <JeuChoix joueurs={list} onSet={club.setJeu} />
        </ScrollView>
      </Sheet>
    </>
  );
}

function Conseil({ c, nom }: { c: ConseilDoubles; nom: (id: number) => string }) {
  const [best, ...autres] = c.choix;
  const n = best.paires.length;
  const surN = (x: string) => (n > 1 ? `${x} sur ${n}` : null);
  return (
    <>
      <Section title="Le meilleur choix" sub={surN(`En moyenne, ${gagnesLabel(best)} double gagné`) ?? undefined}>
        <Paires choix={best} nom={nom} />
        {!!raisonLabel(c) && <Text style={[txt.sub, txt.para]}>{raisonLabel(c)}</Text>}
      </Section>
      {autres.length > 0 && (
        <Group title={autres.length > 1 ? 'Les autres choix' : 'L’autre choix'} isFull>
          {autres.map(x => (
            <Row
              key={x.paires.map(p => p.joueurs.join('-')).join()}
              label={x.paires.map(p => duo(p.joueurs, nom)).join('\n')}
              sub={`${x.paires.map(p => `${p.chance}\u00a0%`).join(' et ')} de chances`}
              right={n > 1 ? <Text style={[txt.body, txt.num]}>{surN(gagnesLabel(x))}</Text> : null}
            />
          ))}
        </Group>
      )}
      <Text style={[txt.sub, txt.para]}>
        {c.adversaires
          ? `Chances contre ${plural(c.adversaires.paires, 'paire déjà rencontrée', 'paires déjà rencontrées')} en ${c.adversaires.division} cette saison, à ${c.adversaires.points} points de moyenne.`
          : 'Chances contre une équipe du même niveau : le club n’a pas encore joué dans cette division cette saison.'}{' '}
        Points et feuilles de match : FFTT.
      </Text>
    </>
  );
}

function Methode() {
  const router = useRouter();
  return (
    <>
      <List isFull>
        <Fold title="Comment c’est calculé ?">
          <Text style={[txt.sub, txt.para]}>
            À quatre, l’équipe joue deux doubles et chacun n’en joue qu’un : il n’y a que trois façons de former les paires. Elles
            sont classées d’après le nombre de doubles qu’elles devraient gagner.
          </Text>
          <Text style={[txt.sub, txt.para]}>
            Le niveau compte le plus : la moyenne des points des deux joueurs annonce le vainqueur d’environ trois doubles sur
            quatre. Les manches déjà gagnées ensemble corrigent un peu ce calcul. À chances égales, les paires qui ont l’habitude de
            jouer ensemble passent devant.
          </Text>
          <Text style={[txt.sub, txt.para]}>
            Un gaucher et un droitier se gênent moins autour de la table : l’application leur donne d’avance l’équivalent d’un double
            gagné ensemble. Attaque et bloc, ou deux jeux de défense, vont bien ensemble ; attaque et défense, moins bien : cela compte
            deux fois moins. Ce sont des repères d’entraîneurs, pas une mesure : dès que la paire a joué, ses résultats prennent le
            dessus.
          </Text>
          <Text style={[txt.sub, txt.para]}>
            S’il n’y a qu’un gaucher à quatre, il joue de toute façon avec un droitier : sa main ne change pas l’ordre des choix.
          </Text>
          <Text style={[txt.sub, txt.para]}>Le reste, c’est toi qui le connais : la forme du jour, l’envie, l’entente.</Text>
        </Fold>
      </List>
      <View style={s.liens}>
        <Btn label="Bilan des doubles" variant="secondary" onPress={() => router.push('/public/doubles')} />
        <Btn label="Équipes proposées" variant="secondary" onPress={() => router.push('/prevision')} />
      </View>
    </>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingTop: sp.xs, paddingBottom: sp.xxl, gap: sp.xl },
  conseil: { gap: sp.xl },
  old: { opacity: 0.5 },
  sans: { marginBottom: sp.md },
  jeu: { gap: sp.md },
  liens: { gap: sp.sm },
});
