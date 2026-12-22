import { useRouter } from 'expo-router';
import type { ReactNode } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { egaliteTxt } from '@/components/equipes/Bilan';
import { ConvocReponses, DispoChips } from '@/components/equipes/Reponses';
import { Card } from '@/components/ui/Card';
import { Section } from '@/components/ui/Group';
import { MatchTable, type Camp } from '@/components/ui/MatchTable';
import { sp, txt } from '@/constants/theme';
import { rencontreDay, useAnswer } from '@/hooks/useEquipes';
import type { Accueil, Convocation, Dispo, EquipeAccueil, Place, Rencontre } from '@/types';
import { dayLong, placeLabel, placeSub } from '@/utils/fmt';

// « Ouroux 4 »: the number never goes alone to the next line.
export const campOf = (nom: string, p?: Pick<Place, 'rang' | 'pts' | 'ga'> | null, isClub = false): Camp => ({
  nom: nom.replace(/ (\S{1,2})$/, '\u00a0$1'),
  isClub,
  big: p?.rang ? placeLabel(p.rang) : null,
  sub: p?.rang ? placeSub(p) : [],
});

export const quand = (r: Pick<Rencontre, 'date' | 'heure'>) =>
  `${dayLong(rencontreDay(r))}${r.heure ? ` à ${r.heure}` : ''}`;

// No player in a team: the club's next match, the first team when several play that day.
const duClub = (equipes: EquipeAccueil[]) =>
  equipes
    .flatMap(e => (e.prochaine && e.prochaine.issue !== 'exempt' ? [{ ...e.prochaine, equipe: e.nom }] : []))
    .sort((a, b) => a.date.localeCompare(b.date))[0] ?? null;

type Props = {
  acc: Accueil;
  busy: number | null;
  onDispo: (joueurId: number, statut: Dispo) => void;
  reload: () => void;
};

// Home: my next match on the table, with what I have to answer. The ball lies on my side until I do.
export function MatchHero({ acc, busy, onDispo, reload }: Props) {
  const { busy: ans, answer } = useAnswer(reload);
  const c = acc.convocation;
  const r = acc.rencontre;
  const club = c || r ? null : duClub(acc.equipes);
  const suite = c && r && r.id !== c.id ? r : null;
  if (c) {
    return (
      <Section title={c.mes.some(m => m.statut === 'convoque') ? 'Convocation' : 'Prochaine rencontre'}>
        <ConvocMatch c={c} equipes={acc.equipes} busy={ans} onAnswer={answer} />
        {!!suite && (
          <Card style={s.suite}>
            <Text style={txt.body}>
              Ensuite : {suite.domicile ? 'contre' : 'à'} {suite.adversaire}
            </Text>
            <Text style={[txt.sub, txt.num]}>
              {quand(suite)}, {suite.equipe}
            </Text>
            <DispoChips mes={suite.mes} busy={busy} onDispo={onDispo} />
          </Card>
        )}
      </Section>
    );
  }
  if (r) {
    return (
      <Section title="Prochaine rencontre">
        <MatchCard r={r} equipes={acc.equipes} mes={r.mes} isTodo={r.mes.some(m => !m.dispo)}>
          <DispoChips mes={r.mes} busy={busy} onDispo={onDispo} />
        </MatchCard>
      </Section>
    );
  }
  return club ? (
    <Section title="Prochaine rencontre du club">
      <MatchCard r={club} equipes={acc.equipes} mes={[]} isTodo={false} />
    </Section>
  ) : null;
}

type EquipeInfo = Pick<EquipeAccueil, 'id'> & {
  fftt?: Place | null;
  prochaine: (Rencontre & Partial<Pick<NonNullable<EquipeAccueil['prochaine']>, 'adverse'>>) | null;
};

type MatchProps = {
  r: Rencontre & { equipe: string };
  equipes: EquipeInfo[];
  mes: { joueur_id: number }[];
  isTodo: boolean;
  children?: ReactNode;
};

// A match to come on its table, then when and where, and the answers expected from me.
export function MatchCard({ r, equipes, mes, isTodo, children }: MatchProps) {
  const router = useRouter();
  const e = equipes.find(x => x.id === r.equipe_id);
  const nous = campOf(r.equipe, e?.fftt, true);
  const eux = campOf(r.adversaire, e?.prochaine?.id === r.id ? e.prochaine.adverse : null);
  const [a, b] = r.domicile ? [nous, eux] : [eux, nous];
  const [moi, autre] = r.domicile ? (['a', 'b'] as const) : (['b', 'a'] as const);
  const lieu = r.domicile ? 'à domicile' : 'à l’extérieur';
  const dit = (x: Camp) => [x.nom, x.big, ...(x.sub ?? [])].filter(Boolean).join(', ');
  const egalite = egaliteTxt(e?.fftt);
  return (
    <Card style={s.card}>
      <MatchTable
        a={a}
        b={b}
        ball={mes.length ? (isTodo ? moi : autre) : null}
        label={`${dit(a)} contre ${dit(b)}. ${quand(r)}, ${lieu}.${isTodo ? ' Ta réponse est attendue.' : ''} Ouvrir la rencontre`}
        onPress={() => router.push({ pathname: '/rencontre/[id]', params: { id: String(r.id) } })}
      />
      <View>
        <Text style={txt.h3}>{quand(r)}</Text>
        <Text style={[txt.sub, txt.num]}>
          Journée {r.journee}, {lieu}
          {r.statut === 'reportee' ? ', reportée' : ''}
        </Text>
      </View>
      {!!egalite && <Text style={[txt.sub, txt.num]}>{egalite}</Text>}
      {!!mes.length && children}
    </Card>
  );
}

type ConvocProps = {
  c: Convocation;
  equipes: EquipeInfo[];
  busy: number | null;
  onAnswer: (id: number, joueurId: number, statut: 'confirme' | 'decline') => void;
};

export function ConvocMatch({ c, equipes, busy, onAnswer }: ConvocProps) {
  return (
    <MatchCard r={c} equipes={equipes} mes={c.mes} isTodo={c.mes.some(m => m.statut === 'convoque')}>
      <ConvocReponses mes={c.mes} busy={busy} onAnswer={(jid, st) => onAnswer(c.id, jid, st)} />
    </MatchCard>
  );
}

const s = StyleSheet.create({
  card: { gap: sp.md, padding: sp.md },
  suite: { gap: sp.sm },
});
