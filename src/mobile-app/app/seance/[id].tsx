import { Ionicons } from '@expo/vector-icons';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useMemo, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { PlayerPicker } from '@/components/club/PlayerPicker';
import { AnnulSheet } from '@/components/seance/AnnulSheet';
import { PersonRow } from '@/components/seance/PersonRow';
import { PointageSheet } from '@/components/seance/PointageSheet';
import { Badge } from '@/components/ui/Badge';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Empty, Loader } from '@/components/ui/Empty';
import { Group, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Input } from '@/components/ui/Input';
import { Notice } from '@/components/ui/Notice';
import { Screen } from '@/components/ui/Screen';
import { C, gs, sp, txt } from '@/constants/theme';
import { usePlayers } from '@/hooks/usePlayers';
import {
  horaire,
  isBeforeStart,
  motifText,
  phaseOf,
  seanceApi,
  seanceDay,
  seanceNom,
  STATUT,
  STATUTS,
  useNow,
  usePointage,
  useSeance,
} from '@/hooks/useSeances';
import { useSession } from '@/hooks/useSession';
import type { Effectif, IconName, MonPointage, StatutP } from '@/types';
import { ask } from '@/utils/ask';
import { dayLabel, hhmm } from '@/utils/fmt';

type Target = { who: MonPointage; isCoach: boolean } | null;

const ORDRE: (StatutP | null)[] = [...STATUTS, null];

export default function SeanceScreen() {
  const router = useRouter();
  const { id } = useLocalSearchParams<{ id: string }>();
  const sid = Number(id) || 0;
  const { can } = useSession();
  const isCoach = can('entraineur');
  const { s, isReady, err, reload } = useSeance(sid);
  const now = useNow();
  const { busy, mark, clear } = usePointage(() => reload(true));
  const [pick, setPick] = useState<Target>(null);
  const [isAnnul, setAnnul] = useState(false);
  const [notes, setNotes] = useState<string | null>(null);

  const groups = useMemo(() => {
    const eff = s?.effectif ?? [];
    return ORDRE.map(k => ({ k, list: eff.filter(e => e.statut === k) })).filter(g => g.list.length);
  }, [s]);

  if (!s) {
    return (
      <Screen edges={['top', 'bottom']}>
        <Header back caption="Séance" title="Séance" />
        {!isReady ? (
          <Loader />
        ) : (
          <Empty icon="calendar-clear-outline" title="Séance introuvable" sub={err ?? undefined} />
        )}
      </Screen>
    );
  }

  const phase = phaseOf(s, now);
  const isOff = phase === 'annulee';
  const window =
    !s.ouvre || !s.ferme
      ? null
      : phase === 'avant'
        ? `« Je suis là » de ${hhmm(new Date(s.ouvre))} à ${hhmm(new Date(s.ferme))}`
        : phase === 'ouvert'
          ? `Pointage ouvert jusqu’à ${hhmm(new Date(s.ferme))}`
          : 'Pointage fermé';
  const notesVal = notes ?? s.notes ?? '';

  const onRestore = async () => {
    if (!(await ask('Rétablir la séance ?', 'Le groupe est prévenu par une notification.', 'Rétablir'))) return;
    if (await seanceApi.restore(sid, true)) reload(true);
  };

  const onRemove = async () => {
    if (!(await ask('Supprimer la séance ?', 'Ses pointages sont effacés.', 'Supprimer', true))) return;
    if (await seanceApi.remove(sid)) router.back();
  };

  const onNotes = async () => {
    if (await seanceApi.notes(sid, notesVal)) {
      setNotes(null);
      reload(true);
    }
  };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back caption={dayLabel(seanceDay(s))} title={seanceNom(s)} />
      <ScrollView contentContainerStyle={st.body} keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false}>
        <Card style={st.head}>
          <Info icon="time-outline" text={horaire(s)} />
          {!!s.lieu && <Info icon="location-outline" text={s.lieu} />}
          <Info icon="people-outline" text={s.groupe ?? 'Tout le club'} />
          {isOff ? (
            <Notice text={s.motif_annulation ? `Séance annulée · ${s.motif_annulation}` : 'Séance annulée'} />
          ) : (
            !!window && <Notice text={window} tone={phase === 'ouvert' ? 'success' : 'muted'} icon="finger-print" />
          )}
        </Card>

        {!!s.mes.length && (
          <Group title={s.mes.length > 1 ? 'Pour ta famille' : 'Pour toi'}>
            {s.mes.map(m => {
              const canPresent = phase === 'ouvert' && m.statut !== 'present' && !m.par_encadrement;
              const canAbsent =
                isBeforeStart(s, now) && !m.par_encadrement && m.statut !== 'absent_prevenu' && m.statut !== 'blesse';
              const canClear = !m.par_encadrement && !!m.statut && (phase === 'avant' || phase === 'ouvert');
              const sub = m.statut
                ? [STATUT[m.statut].label, motifText(m), m.par_encadrement ? 'noté par l’encadrement' : null]
                    .filter(Boolean)
                    .join(' · ')
                : 'Pas encore de réponse';
              return (
                <PersonRow
                  key={m.joueur_id}
                  name={`${m.prenom} ${m.nom}`}
                  sub={sub}
                  right={
                    <View style={[gs.row, st.acts]}>
                      {canPresent && (
                        <Btn
                          label="Je suis là"
                          size="sm"
                          isLoad={busy === m.joueur_id}
                          onPress={() => mark(sid, m.joueur_id, { statut: 'present' })}
                        />
                      )}
                      {canAbsent && !canPresent && (
                        <Btn label="Absent" size="sm" variant="secondary" onPress={() => setPick({ who: m, isCoach: false })} />
                      )}
                      {canClear && (
                        <IconBtn icon="close" size={36} label="Annuler ma réponse" onPress={() => clear(sid, m.joueur_id)} />
                      )}
                    </View>
                  }
                />
              );
            })}
          </Group>
        )}

        {!!s.presents && (
          <Section title={`Présents · ${s.presents.length}`}>
            <Card>
              <Text style={[txt.body, txt.para]}>
                {s.presents.length ? s.presents.join(', ') : 'Personne n’a encore pointé.'}
              </Text>
            </Card>
          </Section>
        )}

        {isCoach && !!s.effectif && (
          <>
            <View style={[gs.row, st.badges]}>
              {ORDRE.map(k => {
                const n = s.effectif?.filter(e => e.statut === k).length ?? 0;
                return k ? (
                  <Badge key={k} label={`${STATUT[k].label} · ${n}`} tone={STATUT[k].tone} />
                ) : (
                  <Badge key="none" label={`Sans réponse · ${n}`} tone="muted" />
                );
              })}
            </View>
            {groups.map(g => (
              <Group key={g.k ?? 'none'} title={`${g.k ? STATUT[g.k].label : 'Sans réponse'} · ${g.list.length}`}>
                {g.list.map(e => (
                  <PersonRow
                    key={e.joueur_id}
                    name={`${e.prenom} ${e.nom}`}
                    sub={coachSub(e)}
                    onPress={isOff ? undefined : () => setPick({ who: e, isCoach: true })}
                    right={!isOff && <Ionicons name="create-outline" size={18} color={C.textMuted} />}
                  />
                ))}
              </Group>
            ))}
            {!isOff && (
              <AddPlayer
                exclude={s.effectif.map(e => e.joueur_id)}
                onPick={(jid, prenom, nom) =>
                  setPick({
                    who: { joueur_id: jid, prenom, nom, statut: null, motif: null, motif_texte: null, par_encadrement: false },
                    isCoach: true,
                  })
                }
              />
            )}
            <Section title="Notes de séance">
              <Input
                placeholder="Contenu travaillé, remarques…"
                value={notesVal}
                onChangeText={setNotes}
                multiline
                maxLength={4000}
              />
              {notes !== null && notes !== (s.notes ?? '') && (
                <Btn label="Enregistrer les notes" icon="save-outline" variant="secondary" onPress={onNotes} />
              )}
            </Section>
            <View style={st.danger}>
              {isOff ? (
                <Btn label="Rétablir la séance" icon="refresh" variant="secondary" onPress={onRestore} />
              ) : (
                <Btn label="Annuler la séance" icon="close-circle-outline" variant="danger" onPress={() => setAnnul(true)} />
              )}
              {s.creneau_id === null && (
                <Btn label="Supprimer la séance" icon="trash-outline" variant="ghost" onPress={onRemove} />
              )}
            </View>
          </>
        )}
      </ScrollView>

      <PointageSheet
        visible={!!pick}
        who={pick?.who ?? null}
        isCoach={!!pick?.isCoach}
        onSave={m => (pick ? mark(sid, pick.who.joueur_id, m) : Promise.resolve(false))}
        onClear={pick?.isCoach ? () => clear(sid, pick.who.joueur_id) : undefined}
        onClose={() => setPick(null)}
      />
      <AnnulSheet
        visible={isAnnul}
        onClose={() => setAnnul(false)}
        onConfirm={async (motif, prevenir) => {
          const ok = await seanceApi.cancel(sid, motif, prevenir);
          if (ok) reload(true);
          return ok;
        }}
      />
    </Screen>
  );
}

const coachSub = (e: Effectif) =>
  [motifText(e), e.attendu ? null : 'hors groupe', e.par_encadrement || !e.statut ? null : 'pointé par la famille']
    .filter(Boolean)
    .join(' · ') || null;

function Info({ icon, text }: { icon: IconName; text: string }) {
  return (
    <View style={[gs.row, st.info]}>
      <Ionicons name={icon} size={18} color={C.textSub} />
      <Text style={[txt.body, txt.num, gs.fill]}>{text}</Text>
    </View>
  );
}

type AddProps = { exclude: number[]; onPick: (id: number, prenom: string, nom: string) => void };

function AddPlayer({ exclude, onPick }: AddProps) {
  const { list } = usePlayers();
  const data = useMemo(() => list.filter(j => !exclude.includes(j.id)), [list, exclude]);
  const [key, setKey] = useState(0);
  return (
    <Section title="Ajouter un joueur venu en plus">
      <PlayerPicker
        data={data}
        placeholder="Rechercher un licencié"
        icon="person-add-outline"
        resetKey={key}
        onSelect={j => {
          if (!j) return;
          onPick(j.id, j.prenom, j.nom);
          setKey(k => k + 1);
        }}
      />
    </Section>
  );
}

const st = StyleSheet.create({
  body: { padding: sp.lg, gap: sp.xl, paddingBottom: sp.xxl * 2 },
  head: { gap: sp.md },
  info: { gap: sp.sm },
  acts: { gap: sp.xs },
  badges: { gap: sp.xs, flexWrap: 'wrap' },
  danger: { gap: sp.sm, paddingTop: sp.md, borderTopWidth: 1, borderTopColor: C.divider },
});
