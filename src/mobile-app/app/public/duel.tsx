import { useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { CarnetExtrait } from '@/components/carnet/CarnetExtrait';
import { ChoixJoueur } from '@/components/fftt/ChoixJoueur';
import { NIVEAU } from '@/components/fftt/Forme';
import { Source } from '@/components/fftt/Source';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Loader } from '@/components/ui/Empty';
import { Group, List, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Input } from '@/components/ui/Input';
import { LoadState } from '@/components/ui/LoadState';
import { MatchTable, type Camp } from '@/components/ui/MatchTable';
import { Notice } from '@/components/ui/Notice';
import { Screen } from '@/components/ui/Screen';
import { Segmented } from '@/components/ui/Segmented';
import { C, gs, sp, tone, txt } from '@/constants/theme';
import { useDuel, useFaceAFace, useJoueursFFTT } from '@/hooks/useFiche';
import { useSession } from '@/hooks/useSession';
import type { Duel, DuelJoueur, JoueurFFTT } from '@/types';
import { cltLabel, deltaLabel, dmy, ptsLabel, vdShort } from '@/utils/fmt';

type Contre = 'club' | 'points';

const MIN = 500;
const MAX = 4500;

const nomOf = (j: Pick<JoueurFFTT, 'prenom' | 'nom'>) => `${j.prenom} ${j.nom}`;
const isId = (x?: string) => (x && /^\d{1,12}$/.test(x) ? x : null);

export default function DuelScreen() {
  const p = useLocalSearchParams<{ a?: string; b?: string }>();
  const { liste, isLoad, isReady, err, retry } = useJoueursFFTT();
  const [a, setA] = useState(isId(p.a));
  const [b, setB] = useState(isId(p.b));
  const [contre, setContre] = useState<Contre>('club');
  const [saisie, setSaisie] = useState('');
  const [choix, setChoix] = useState<'a' | 'b' | null>(null);

  const n = Number(saisie);
  const points = /^\d{3,4}$/.test(saisie) && n >= MIN && n <= MAX ? n : null;
  const isClub = contre === 'club';
  const res = useDuel(a, isClub ? b : null, isClub ? null : points);
  const joueurs = liste?.joueurs ?? [];
  const de = (id: string | null) => joueurs.find(j => j.id === id);
  const ja = de(a);
  const jb = de(b);

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Prévoir un match" sub="Deux joueurs du club, ou un joueur et son adversaire" />
      {liste ? (
        <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false} keyboardShouldPersistTaps="handled">
          <List>
            <Row
              icon="person-outline"
              label={ja ? nomOf(ja) : 'Choisir le joueur'}
              sub={ja ? ptsLabel(ja.points, true) : 'Un licencié du club'}
              onPress={() => setChoix('a')}
            />
          </List>
          <Section title="Contre">
            <Segmented
              opts={[
                { key: 'club', label: 'Un joueur du club' },
                { key: 'points', label: 'Quelqu’un d’autre' },
              ]}
              value={contre}
              onChange={setContre}
            />
            {isClub ? (
              <List>
                <Row
                  icon="person-outline"
                  label={jb ? nomOf(jb) : 'Choisir l’adversaire'}
                  sub={jb ? ptsLabel(jb.points, true) : 'Un licencié du club'}
                  onPress={() => setChoix('b')}
                />
              </List>
            ) : (
              <Input
                label="Points de l’adversaire"
                placeholder="Par exemple 1250"
                keyboardType="number-pad"
                maxLength={4}
                value={saisie}
                onChangeText={t => setSaisie(t.replace(/\D/g, ''))}
                hint={saisie.length > 2 && points == null ? `Entre ${MIN} et ${MAX} points.` : 'Ni gardés, ni envoyés à la FFTT.'}
              />
            )}
          </Section>
          {isClub && !!a && a === b ? (
            <Notice tone="live" icon="people-outline" text="Choisis deux joueurs différents." />
          ) : res.duel ? (
            <Resultat d={res.duel} />
          ) : res.err ? (
            <Card style={s.card}>
              <Text style={txt.body}>{res.err}</Text>
              <Btn label="Réessayer" size="sm" variant="secondary" isLoad={res.isLoad} onPress={res.retry} />
            </Card>
          ) : (
            res.isLoad && <Loader label="Lecture des deux fiches…" />
          )}
          {!res.duel && <Source maj={liste.maj} />}
        </ScrollView>
      ) : (
        <LoadState isReady={isReady} err={err} isLoad={isLoad} onRetry={retry} empty={null} />
      )}
      <ChoixJoueur
        visible={choix != null}
        title={choix === 'a' ? 'Joueur' : 'Adversaire'}
        joueurs={joueurs.filter(j => j.id !== (choix === 'a' ? b : a))}
        idOf={j => j.id}
        onPick={j => (choix === 'a' ? setA(j.id) : setB(j.id))}
        onClose={() => setChoix(null)}
      />
    </Screen>
  );
}

const avis = (d: Duel, b: string) => {
  const c = d.chances;
  if (c == null) return 'Pas d’estimation sans points officiels';
  if (c > 45 && c < 55) return 'Match équilibré';
  return `${c >= 55 ? d.a.prenom : b} ${Math.max(c, 100 - c) >= 80 ? 'largement favori' : 'favori'}`;
};

function Resultat({ d }: { d: Duel }) {
  const { isAuth } = useSession();
  const internes = useFaceAFace(isAuth ? d.a.id : null, isAuth ? d.b?.id : null);
  const b = d.b ? d.b.prenom : 'Adversaire';
  const pct = (c: number | null) => (c == null ? null : `${c} %`);
  const camp = (j: DuelJoueur, c: number | null, isClub: boolean): Camp => ({
    nom: nomOf(j),
    isClub,
    big: pct(c),
    sub: [ptsLabel(j.points, true), `Class. ${cltLabel(j.clt)}`],
  });
  const ca = camp(d.a, d.chances, true);
  const cb = d.b
    ? camp(d.b, d.chances == null ? null : 100 - d.chances, false)
    : { nom: 'Adversaire', big: pct(d.chances == null ? null : 100 - d.chances), sub: [ptsLabel(d.points, true)] };
  const directs = [
    ...d.directs.map(x => ({ key: `${x.date}-${x.epreuve}`, titre: x.epreuve || 'Partie officielle', date: x.date, score: null, victoire: x.victoire })),
    ...internes.map((x, i) => ({ key: `i${i}`, titre: x.tournoi, date: x.date, score: x.score.join('-'), victoire: x.victoire })),
  ];

  return (
    <>
      <Card style={s.hero}>
        <MatchTable a={ca} b={cb} label={`${ca.nom} ${ca.big ?? ''}, ${cb.nom} ${cb.big ?? ''}. ${avis(d, b)}`} />
        <View>
          <Text style={txt.h2}>{avis(d, b)}</Text>
          <Text style={[txt.sub, txt.para]}>
            Estimation de PingMaster, calculée à l’écran et jamais enregistrée : ce n’est pas une donnée de la FFTT.
          </Text>
        </View>
      </Card>

      {!!d.b && <CarnetExtrait nom={nomOf(d.b)} />}

      {d.incomplet && (
        <Notice tone="live" icon="cloud-offline-outline" text="Une partie des données FFTT est momentanément indisponible : l’estimation peut changer." />
      )}

      {d.facteurs.points != null && (
        <Group title="Ce qui compte" sub={`En points, vu de ${d.a.prenom}`} isFull>
          <Facteur label="Écart de points" v={d.facteurs.points} />
          <Facteur label="Forme du moment" v={d.facteurs.forme} />
          {!!d.b && <Facteur label="Parties entre eux cette saison" v={d.facteurs.directs} />}
        </Group>
      )}

      {!!d.b && (
        <Group title="Déjà joué entre eux" isFull>
          {directs.length ? (
            directs.map(x => (
              <Row
                key={x.key}
                label={x.titre}
                sub={x.date ? dmy(x.date) : undefined}
                right={
                  <Text style={[txt.body, txt.num]}>
                    {x.victoire ? d.a.prenom : b}
                    {x.score ? ` ${x.victoire ? x.score : x.score.split('-').reverse().join('-')}` : ''}
                  </Text>
                }
              />
            ))
          ) : (
            <Row label="Aucune partie trouvée cette saison" />
          )}
        </Group>
      )}

      <Comparatif a={d.a} b={d.b} />

      {!!d.communs.length && d.b && (
        <Section title="Adversaires communs">
          <Card pad={0} style={s.box}>
            <Tete a={d.a.prenom} b={d.b.prenom} />
            {d.communs.map(c => (
              <Ligne key={c.nom} label={`${c.nom}${c.clt ? ` (${c.clt})` : ''}`} a={vdShort(c.a)} b={vdShort(c.b)} />
            ))}
          </Card>
        </Section>
      )}
      <Source maj={d.maj} />
    </>
  );
}

const Facteur = ({ label, v }: { label: string; v: number }) => (
  <Row label={label} right={<Text style={[txt.h3, txt.num, !!v && { color: tone[v > 0 ? 'success' : 'danger'].fg }]}>{deltaLabel(v)}</Text>} />
);

function Comparatif({ a, b }: { a: DuelJoueur; b: DuelJoueur | null }) {
  const mieux = (j: DuelJoueur) => {
    const x = j.niveaux.find(k => k.niveau === 'mieux');
    return x ? vdShort(x) : '–';
  };
  const lignes: [string, (j: DuelJoueur) => string][] = [
    ['Cette saison', j => vdShort(j.bilan)],
    ['Forme', j => (j.forme ? NIVEAU[j.forme.niveau].label : 'Trop peu de parties')],
    ['Dernières parties', j => (j.forme ? vdShort(j.forme) : '–')],
    ['Contre mieux classé', mieux],
    ['Performances', j => String(j.perfs)],
  ];
  return (
    <Section title={b ? 'Côte à côte' : `La saison de ${a.prenom}`}>
      <Card pad={0} style={s.box}>
        {!!b && <Tete a={a.prenom} b={b.prenom} />}
        {lignes.map(([label, val]) => (
          <Ligne key={label} label={label} a={val(a)} b={b ? val(b) : undefined} />
        ))}
      </Card>
    </Section>
  );
}

const Tete = ({ a, b }: { a: string; b: string }) => (
  <View style={[gs.row, s.line]}>
    <View style={s.lab} />
    <Text style={[txt.h3, s.val]} numberOfLines={1}>
      {a}
    </Text>
    <Text style={[txt.h3, s.val]} numberOfLines={1}>
      {b}
    </Text>
  </View>
);

const Ligne = ({ label, a, b }: { label: string; a: string; b?: string }) => (
  <View style={[gs.row, s.line, s.sep]}>
    <Text style={[txt.sub, s.lab]}>{label}</Text>
    <Text style={[txt.body, txt.num, s.val]}>{a}</Text>
    {b !== undefined && <Text style={[txt.body, txt.num, s.val]}>{b}</Text>}
  </View>
);

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingTop: sp.xs, paddingBottom: sp.xxl, gap: sp.xl },
  hero: { gap: sp.md, padding: sp.md },
  card: { gap: sp.md },
  box: { overflow: 'hidden' },
  line: { gap: sp.sm, paddingHorizontal: sp.lg, paddingVertical: 10 },
  sep: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: C.border },
  lab: { flex: 1.1 },
  val: { flex: 1, textAlign: 'right' },
});
