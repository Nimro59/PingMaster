import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { PersonRow } from '@/components/seance/PersonRow';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Chip, Chips } from '@/components/ui/Chip';
import { Empty, Loader } from '@/components/ui/Empty';
import { Group, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Screen } from '@/components/ui/Screen';
import { Segmented } from '@/components/ui/Segmented';
import { C, gs, rad, sp, tone, txt } from '@/constants/theme';
import { useGroupes } from '@/hooks/useGroupes';
import { usePresences, type Periode } from '@/hooks/usePresences';
import { MOTIF_LABEL } from '@/hooks/useSeances';
import { useSession } from '@/hooks/useSession';
import { assidTone } from '@/hooks/useStats';
import type { Motif } from '@/types';
import { dmy, monthShort, plural } from '@/utils/fmt';

const pct = (v: number | null) => (v === null ? '—' : `${v} %`);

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
        <Header back caption="Réglages" title="Présences" />
        <Empty icon="lock-closed-outline" title="Réservé à l’encadrement" />
      </Screen>
    );
  }

  const motifs = Object.entries(b?.motifs ?? {}) as [Motif, number][];
  const maxMotif = Math.max(1, ...motifs.map(([, n]) => n));

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back caption="Entraînements" title="Présences">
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
          <Chips>
            <Chip label="Tous les groupes" isOn={groupe === null} onPress={() => setGroupe(null)} />
            {groupes.map(g => (
              <Chip key={g.id} label={g.nom} isOn={groupe === g.id} onPress={() => setGroupe(g.id)} />
            ))}
          </Chips>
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
            <View style={[gs.row, st.kpis]}>
              <Kpi label="Taux de présence" value={pct(b.pourcentage)} color={b.pourcentage === null ? C.textMain : tone[assidTone(b.pourcentage)].fg} />
              <Kpi label="Séances comptées" value={String(b.seances)} color={C.textMain} />
            </View>
            <Text style={[txt.sub, txt.num]}>
              Du {dmy(b.du)} au {dmy(b.au)} · blessé hors du taux ; sans réponse compté absent.
            </Text>

            {b.mois.length > 1 && (
              <Section title="Évolution mensuelle">
                <Card style={[gs.row, st.bars]}>
                  {b.mois.map(m => (
                    <View key={m.mois} style={st.barCol}>
                      <Text style={[st.barPct, txt.num]}>{m.pourcentage ?? '—'}</Text>
                      <View style={st.barTrack}>
                        <View
                          style={[
                            st.bar,
                            {
                              height: `${m.pourcentage ?? 0}%`,
                              backgroundColor: m.pourcentage === null ? C.border : tone[assidTone(m.pourcentage)].fg,
                            },
                          ]}
                        />
                      </View>
                      <Text style={st.barLbl}>{monthShort(new Date(`${m.mois}-01T12:00:00`))}</Text>
                    </View>
                  ))}
                </Card>
              </Section>
            )}

            {groupe === null && b.groupes.length > 1 && (
              <Group title="Par groupe">
                {b.groupes.map(g => (
                  <PersonRow
                    key={g.groupe_id}
                    name={g.nom}
                    sub={plural(g.seances, 'séance')}
                    right={<Pct v={g.pourcentage} />}
                  />
                ))}
              </Group>
            )}

            {!!motifs.length && (
              <Section title="Motifs d’absence prévenue">
                <Card style={st.motifs}>
                  {motifs.map(([k, n]) => (
                    <View key={k} style={[gs.row, st.motif]}>
                      <Text style={[txt.body, st.motifLbl]}>{MOTIF_LABEL[k]}</Text>
                      <View style={[gs.fill, st.motifTrack]}>
                        <View style={[st.motifBar, { width: `${(n / maxMotif) * 100}%` }]} />
                      </View>
                      <Text style={[txt.body, txt.num, st.motifN]}>{n}</Text>
                    </View>
                  ))}
                </Card>
              </Section>
            )}

            <Group title={`Joueurs · ${b.joueurs.length}`}>
              {b.joueurs.map(j => (
                <PersonRow
                  key={j.joueur_id}
                  name={`${j.prenom} ${j.nom}`}
                  sub={[
                    `${j.present}/${j.seances - j.blesse}`,
                    j.absent_prevenu ? `${j.absent_prevenu} prévenue${j.absent_prevenu > 1 ? 's' : ''}` : null,
                    j.sans_reponse ? `${j.sans_reponse} sans réponse` : null,
                    periode === 'saison' && j.pourcentage_30j !== null ? `30 j : ${j.pourcentage_30j} %` : null,
                  ]
                    .filter(Boolean)
                    .join(' · ')}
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

function Kpi({ label, value, color }: { label: string; value: string; color: string }) {
  return (
    <Card style={[gs.fill, st.kpi]}>
      <Text style={[st.kpiVal, txt.num, { color }]}>{value}</Text>
      <Text style={txt.sub}>{label}</Text>
    </Card>
  );
}

function Pct({ v }: { v: number | null }) {
  return (
    <Text style={[st.pct, txt.num, { color: v === null ? C.textMuted : tone[assidTone(v)].fg }]}>{pct(v)}</Text>
  );
}

const st = StyleSheet.create({
  body: { padding: sp.lg, gap: sp.lg, paddingBottom: sp.xxl * 2 },
  kpis: { gap: sp.md },
  kpi: { gap: sp.xs },
  kpiVal: { fontSize: 28, fontWeight: '800' },
  bars: { gap: sp.sm, alignItems: 'flex-end', height: 170 },
  barCol: { flex: 1, alignItems: 'center', gap: sp.xs, height: '100%' },
  barPct: { color: C.textSub, fontSize: 11, fontWeight: '700' },
  barTrack: { flex: 1, width: '70%', justifyContent: 'flex-end', borderRadius: rad.sm, backgroundColor: C.bgElevated },
  bar: { width: '100%', borderRadius: rad.sm },
  barLbl: { color: C.textMuted, fontSize: 11, fontWeight: '700' },
  motifs: { gap: sp.md },
  motif: { gap: sp.md },
  motifLbl: { width: 120 },
  motifTrack: { height: 8, borderRadius: rad.full, backgroundColor: C.bgElevated, overflow: 'hidden' },
  motifBar: { height: 8, borderRadius: rad.full, backgroundColor: C.live },
  motifN: { minWidth: 24, textAlign: 'right' },
  pct: { fontSize: 16, fontWeight: '800', minWidth: 56, textAlign: 'right' },
});
