import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet, Text } from 'react-native';
import { MonthBars } from '@/components/club/MonthBars';
import { StatGrid } from '@/components/club/StatTile';
import { CountBars } from '@/components/fftt/CountBars';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Chip, ChipBar } from '@/components/ui/Chip';
import { Empty, Loader } from '@/components/ui/Empty';
import { Group, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Screen } from '@/components/ui/Screen';
import { Segmented } from '@/components/ui/Segmented';
import { C, sp, tone, txt } from '@/constants/theme';
import { useGroupes } from '@/hooks/useGroupes';
import { usePresences, type Periode } from '@/hooks/usePresences';
import { MOTIF_LABEL } from '@/hooks/useSeances';
import { useSession } from '@/hooks/useSession';
import { assidTone } from '@/hooks/useStats';
import type { Motif } from '@/types';
import { dmy, plural } from '@/utils/fmt';

const pct = (v: number | null) => (v === null ? '–' : `${v} %`);

export default function AssiduiteScreen() {
  const router = useRouter();
  const { can } = useSession();
  const [periode, setPeriode] = useState<Periode>('saison');
  const [groupe, setGroupe] = useState<number | null>(null);
  const { groupes } = useGroupes();
  const { b, isReady, err, exportCsv, isExport } = usePresences(periode, groupe);

  if (!can('entraineur')) {
    return (
      <Screen edges={['top', 'bottom']}>
        <Header back title="Présences" />
        <Empty icon="lock-closed-outline" title="Réservé à l’encadrement" />
      </Screen>
    );
  }

  const motifs = Object.entries(b?.motifs ?? {}) as [Motif, number][];

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Présences">
        <Segmented
          opts={[
            { key: 'saison', label: 'Saison' },
            { key: '30j', label: '30 derniers jours' },
          ]}
          value={periode}
          onChange={setPeriode}
        />
      </Header>
      <ScrollView contentContainerStyle={st.body} showsVerticalScrollIndicator={false}>
        {groupes.length > 1 && (
          <ChipBar>
            <Chip label="Tous les groupes" isDot={false} isOn={groupe === null} onPress={() => setGroupe(null)} />
            {groupes.map(g => (
              <Chip key={g.id} label={g.nom} isDot={false} isOn={groupe === g.id} onPress={() => setGroupe(g.id)} />
            ))}
          </ChipBar>
        )}
        {!b ? (
          !isReady ? (
            <Loader />
          ) : (
            <Empty icon="cloud-offline-outline" title="Chargement impossible" sub={err ?? undefined} />
          )
        ) : !b.seances ? (
          <Empty
            icon="stats-chart-outline"
            title="Pas encore de séance comptée"
            sub="Une séance compte dès que l’appel est fait : au moins un joueur pointé présent ou noté absent."
          />
        ) : (
          <>
            <Section title="En bref" sub={`Du ${dmy(b.du)} au ${dmy(b.au)}`}>
              <StatGrid
                stats={[
                  {
                    label: 'Présence',
                    value: pct(b.pourcentage),
                    sub: 'Des joueurs attendus',
                    t: b.pourcentage === null ? undefined : assidTone(b.pourcentage),
                  },
                  { label: 'Séances', value: String(b.seances), sub: 'Où l’appel a été fait' },
                ]}
              />
              <Text style={txt.sub}>Sans réponse compte comme absent. Un joueur blessé n’entre pas dans le calcul.</Text>
            </Section>

            {b.mois.length > 1 && (
              <Section title="Mois par mois" sub="En % des joueurs attendus">
                <Card>
                  <MonthBars mois={b.mois} />
                </Card>
              </Section>
            )}

            {groupe === null && b.groupes.length > 1 && (
              <Group title="Par groupe" isFull>
                {b.groupes.map(g => (
                  <Row
                    key={g.groupe_id}
                    label={g.nom}
                    sub={plural(g.seances, 'séance')}
                    right={<Pct v={g.pourcentage} />}
                  />
                ))}
              </Group>
            )}

            {!!motifs.length && (
              <Section title="Motifs des absences prévenues">
                <Card>
                  <CountBars title="Motifs" data={motifs.map(([k, n]) => ({ label: MOTIF_LABEL[k], n }))} />
                </Card>
              </Section>
            )}

            <Group title={plural(b.joueurs.length, 'joueur')} isFull>
              {b.joueurs.map(j => (
                <Row
                  key={j.joueur_id}
                  label={`${j.prenom} ${j.nom}`}
                  sub={[
                    `${j.present} sur ${j.seances - j.blesse}`,
                    j.absent_prevenu ? plural(j.absent_prevenu, 'absence prévenue', 'absences prévenues') : null,
                    j.sans_reponse ? `${j.sans_reponse} sans réponse` : null,
                  ]
                    .filter(Boolean)
                    .join(', ')}
                  right={<Pct v={j.pourcentage} />}
                  onPress={() => router.push({ pathname: '/joueur/[id]', params: { id: String(j.joueur_id) } })}
                />
              ))}
            </Group>

            {can('bureau') && (
              <Btn label="Exporter en CSV" icon="download-outline" variant="secondary" isLoad={isExport} onPress={exportCsv} />
            )}
          </>
        )}
      </ScrollView>
    </Screen>
  );
}

function Pct({ v }: { v: number | null }) {
  return <Text style={[txt.h3, txt.num, { color: v === null ? C.textMuted : tone[assidTone(v)].fg }]}>{pct(v)}</Text>;
}

const st = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, gap: sp.xl, paddingBottom: sp.xxl },
});
