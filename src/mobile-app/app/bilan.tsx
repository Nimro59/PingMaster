import { useState } from 'react';
import { ScrollView, StyleSheet, Text } from 'react-native';
import { MonthBars } from '@/components/club/MonthBars';
import { StatGrid } from '@/components/club/StatTile';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Group, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { Segmented } from '@/components/ui/Segmented';
import { sp, txt } from '@/constants/theme';
import { copyBilan, useBilan } from '@/hooks/useBilan';
import { phaseLabel } from '@/hooks/useEquipes';
import { useRefresh } from '@/hooks/useStats';
import type { BilanEquipeSaison, BilanSaison } from '@/types';
import { dmy, placeLabel, plural, sourceFFTT } from '@/utils/fmt';

const resultats = (e: BilanEquipeSaison) =>
  [e.victoires && plural(e.victoires, 'victoire'), e.nuls && plural(e.nuls, 'nul'), e.defaites && plural(e.defaites, 'défaite')]
    .filter(Boolean)
    .join(', ') || 'pas encore de résultat';

// Bureau: what the club did this season, on one page, for the general assembly.
export default function BilanScreen() {
  const [saison, setSaison] = useState<string | null>(null);
  const { data: b, isReady, err, isLoad, run } = useBilan(saison);
  const { isRefresh, refresh } = useRefresh(() => run(true));
  const [isCopied, setCopied] = useState(false);

  if (!b) {
    return (
      <Screen edges={['top', 'bottom']}>
        <Header back title="Bilan de saison" />
        <LoadState isReady={isReady} err={err ?? 'Chargement impossible.'} isLoad={isLoad} onRetry={() => run()} empty={null} />
      </Screen>
    );
  }

  const copy = async () => {
    await copyBilan(b);
    setCopied(true);
  };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Bilan de saison" sub={`Au ${dmy(b.au)}, pour l’assemblée du club`}>
        {b.saisons.length > 1 && (
          <Segmented
            opts={[...b.saisons].reverse().map(s => ({ key: s, label: s }))}
            value={b.saison}
            onChange={s => {
              setCopied(false);
              setSaison(s);
            }}
          />
        )}
      </Header>
      <ScrollView contentContainerStyle={st.body} showsVerticalScrollIndicator={false} refreshControl={pull(isRefresh, refresh)}>
        <Seances b={b} />
        <Vie v={b.vie} />
        <Btn label={isCopied ? 'Copié, à coller dans le rapport' : 'Copier ces chiffres en texte'} variant="secondary" onPress={copy} />
        <Officiel b={b} />
      </ScrollView>
    </Screen>
  );
}

function Seances({ b: { entrainements: e } }: { b: BilanSaison }) {
  if (!e.seances) {
    return (
      <Section title="Entraînements">
        <Text style={[txt.sub, txt.para]}>Aucune séance pointée sur cette saison.</Text>
      </Section>
    );
  }
  return (
    <>
      <Section title="Entraînements" sub="D’après les séances pointées">
        <StatGrid
          stats={[
            { label: 'Séances', value: String(e.seances) },
            { label: 'Joueurs par séance', value: e.moyenne === null ? '–' : String(e.moyenne), sub: 'En moyenne' },
            { label: 'Présences', value: String(e.presences), sub: plural(e.joueurs, 'joueur différent', 'joueurs différents') },
            { label: 'Assiduité', value: e.pourcentage === null ? '–' : `${e.pourcentage} %`, sub: 'Des joueurs attendus' },
          ]}
        />
      </Section>
      {e.mois.length > 1 && (
        <Section title="Mois par mois" sub="En % des joueurs attendus">
          <Card>
            <MonthBars mois={e.mois} />
          </Card>
        </Section>
      )}
      {e.groupes.length > 1 && (
        <Group title="Par groupe" isFull>
          {e.groupes.map(g => (
            <Row
              key={g.nom}
              label={g.nom}
              sub={plural(g.seances, 'séance')}
              right={<Text style={[txt.body, txt.num]}>{g.moyenne === null ? '–' : `${plural(g.moyenne, 'joueur')} en moyenne`}</Text>}
            />
          ))}
        </Group>
      )}
    </>
  );
}

function Vie({ v }: { v: BilanSaison['vie'] }) {
  const stats = [
    { n: v.tournois, label: 'Tournois internes', sub: plural(v.participants, 'participation') },
    { n: v.evenements, label: 'Rendez-vous', sub: v.venus ? plural(v.venus, 'participation') : 'À l’agenda du club' },
    { n: v.coups_de_main, label: 'Coups de main', sub: 'Rencontres et événements' },
    { n: v.trajets, label: 'Covoiturages', sub: plural(v.passagers, 'passager') },
    { n: v.visiteurs, label: 'Visiteurs', sub: 'Venus essayer' },
  ].filter(x => x.n > 0);
  return (
    <Section title="Vie du club">
      {stats.length ? (
        <StatGrid stats={stats.map(({ n, ...x }) => ({ ...x, value: String(n) }))} />
      ) : (
        <Text style={[txt.sub, txt.para]}>Tournois, rendez-vous, coups de main et covoiturages s’ajouteront ici.</Text>
      )}
    </Section>
  );
}

// Licences and championship: shown with their source, never in the copied text.
function Officiel({ b: { licencies: l, championnat, maj } }: { b: BilanSaison }) {
  if (!l && !championnat.length) return null;
  return (
    <>
      {!!l && (
        <Section title="Licenciés">
          <StatGrid
            stats={[
              { label: 'Licenciés', value: String(l.total), sub: `${l.competition} en compétition, ${l.loisir} en loisir` },
              { label: 'Jeunes', value: String(l.jeunes), sub: 'De poussin à junior' },
              { label: 'Femmes', value: String(l.femmes), sub: `Et ${plural(l.hommes, 'homme')}` },
            ]}
          />
        </Section>
      )}
      {championnat.map(p => (
        <Group key={p.phase} title={`Championnat, ${phaseLabel(p.phase).toLowerCase()}`} isFull>
          {p.equipes.map(e => (
            <Row
              key={e.id}
              label={e.nom}
              sub={`${e.division ? `${e.division} : ` : ''}${resultats(e)}`}
              right={e.fftt?.rang ? <Text style={[txt.body, txt.num]}>{`${placeLabel(e.fftt.rang)} sur ${e.fftt.equipes}`}</Text> : false}
            />
          ))}
        </Group>
      ))}
      <Text style={[txt.sub, txt.num, txt.para]}>
        {sourceFFTT(maj)}. Licenciés et résultats ne sont pas dans le texte copié : l’accord avec la FFTT ne permet pas de les rediffuser.
      </Text>
    </>
  );
}

const st = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl * 2, gap: sp.xl },
});
