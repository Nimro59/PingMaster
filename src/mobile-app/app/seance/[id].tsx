import { Ionicons } from '@expo/vector-icons';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useMemo, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { PlayerPicker } from '@/components/club/PlayerPicker';
import { AnnulSheet } from '@/components/seance/AnnulSheet';
import { PersonRow } from '@/components/ui/PersonRow';
import { PointageSheet } from '@/components/seance/PointageSheet';
import { Programme } from '@/components/seance/Programme';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Empty, Loader } from '@/components/ui/Empty';
import { List, Group, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Input } from '@/components/ui/Input';
import { Notice } from '@/components/ui/Notice';
import { Screen } from '@/components/ui/Screen';
import { C, gs, sp, txt } from '@/constants/theme';
import { ageLabel } from '@/hooks/useEssais';
import { usePlayers } from '@/hooks/usePlayers';
import {
  horaire,
  isBeforeStart,
  motifText,
  nomsText,
  phaseOf,
  seanceApi,
  seanceDay,
  seanceNom,
  STATUT,
  STATUTS,
  useNow,
  usePointage,
  useSeance,
  viennentText,
} from '@/hooks/useSeances';
import { useSession } from '@/hooks/useSession';
import type { Effectif, MonPointage, StatutP } from '@/types';
import { ask } from '@/utils/ask';
import { colle, dayLong, hhmm, plural } from '@/utils/fmt';

type Target = { who: MonPointage; isCoach: boolean } | null;

// Those who said they come stay apart until they check in; then the ones who said nothing.
type Etat = StatutP | 'vient' | null;
const ORDRE: Etat[] = ['present', 'vient', ...STATUTS.filter(k => k !== 'present'), null];
const etatOf = (e: Effectif): Etat => e.statut ?? (e.vient ? 'vient' : null);

export default function SeanceScreen() {
  const router = useRouter();
  const { id } = useLocalSearchParams<{ id: string }>();
  const sid = Number(id) || 0;
  const { can } = useSession();
  const isCoach = can('entraineur');
  const { s, isReady, err, reload } = useSeance(sid);
  const now = useNow();
  const { busy, mark, clear, come } = usePointage(() => reload(true));
  const [pick, setPick] = useState<Target>(null);
  const [isAnnul, setAnnul] = useState(false);
  const [notes, setNotes] = useState<string | null>(null);

  const groups = useMemo(() => {
    const eff = s?.effectif ?? [];
    return ORDRE.map(k => ({ k, list: eff.filter(e => etatOf(e) === k) })).filter(g => g.list.length);
  }, [s]);

  if (!s) {
    return (
      <Screen edges={['top', 'bottom']}>
        <Header back title="Séance" />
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
      <Header back title={seanceNom(s)} sub={`${dayLong(seanceDay(s))}, ${horaire(s)}`} />
      <ScrollView contentContainerStyle={st.body} keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false}>
        <View style={st.head}>
          {isOff ? (
            <Notice text={s.motif_annulation ? `Séance annulée : ${s.motif_annulation}` : 'Séance annulée'} />
          ) : (
            !!window && <Notice text={window} tone={phase === 'ouvert' ? 'success' : 'muted'} icon="finger-print" />
          )}
          <List>
            <Row icon="people-outline" label={s.groupe ?? 'Tout le club'} sub={s.groupe ? 'Groupe concerné' : 'Séance ouverte à tous'} />
            {!!s.lieu && <Row icon="location-outline" label={s.lieu} />}
          </List>
        </View>

        {!!s.mes.length && (
          <Group title={s.mes.length > 1 ? 'Pour ta famille' : 'Pour toi'}>
            {s.mes.map(m => {
              const canPresent = phase === 'ouvert' && m.statut !== 'present' && !m.par_encadrement;
              const canAbsent =
                isBeforeStart(s, now) && !m.par_encadrement && m.statut !== 'absent_prevenu' && m.statut !== 'blesse';
              const canCome = phase === 'avant' && !m.par_encadrement && !m.vient;
              const canClear = !m.par_encadrement && (!!m.statut || !!m.vient) && (phase === 'avant' || phase === 'ouvert');
              const sub = m.statut
                ? [STATUT[m.statut].label, motifText(m)?.toLowerCase(), m.par_encadrement ? 'noté par l’encadrement' : null]
                    .filter(Boolean)
                    .join(', ')
                : m.vient
                  ? 'Vient à cette séance'
                  : 'Pas encore de réponse';
              const isTodo = canPresent || canCome || (canAbsent && !m.vient);
              return (
                <View key={m.joueur_id}>
                  <PersonRow
                    name={`${m.prenom} ${m.nom}`}
                    sub={sub}
                    right={
                      canClear ? (
                        <IconBtn
                          icon="close"
                          size={36}
                          label="Annuler ma réponse"
                          onPress={() => (m.statut ? clear(sid, m.joueur_id) : come(sid, m.joueur_id, false))}
                        />
                      ) : undefined
                    }
                  />
                  {isTodo && (
                    <View style={[gs.row, st.acts]}>
                      {canPresent && (
                        <Btn
                          label="Je suis là"
                          size="sm"
                          isLoad={busy === m.joueur_id}
                          onPress={() => mark(sid, m.joueur_id, { statut: 'present' })}
                          style={gs.fill}
                        />
                      )}
                      {canCome && (
                        <Btn
                          label={m.statut ? 'Finalement, je viens' : 'Je viens'}
                          size="sm"
                          isLoad={busy === m.joueur_id}
                          onPress={() => come(sid, m.joueur_id, true)}
                          style={gs.fill}
                        />
                      )}
                      {canAbsent && !canPresent && !m.vient && (
                        <Btn
                          label="Je ne viens pas"
                          size="sm"
                          variant="secondary"
                          onPress={() => setPick({ who: m, isCoach: false })}
                          style={gs.fill}
                        />
                      )}
                    </View>
                  )}
                </View>
              );
            })}
          </Group>
        )}

        {!!s.viennent?.length && !isCoach && (
          <Section title={viennentText(s.viennent.length)}>
            <Text style={[txt.body, txt.para]}>{nomsText(s.viennent, 40)}</Text>
          </Section>
        )}

        {!!s.presents && phase !== 'avant' && (
          <Section title={s.presents.length ? plural(s.presents.length, 'présent') : 'Présents'}>
            <Text style={[txt.body, txt.para]}>{s.presents.length ? s.presents.join(', ') : 'Personne n’a encore pointé.'}</Text>
          </Section>
        )}

        {!isOff && <Programme id={sid} lignes={s.programme ?? []} isCoach={isCoach} />}

        {isCoach && !!s.effectif && (
          <>
            {!!s.visiteurs?.length && (
              <Group title={plural(s.visiteurs.length, 'visiteur')} more={{ label: 'Voir', onPress: () => router.push('/essais') }}>
                {s.visiteurs.map(v => (
                  <PersonRow
                    key={v.id}
                    name={v.prenom}
                    sub={[`${ageLabel(v.age)}, vient essayer`, v.mot && colle(`« ${v.mot} »`)].filter(Boolean).join(' : ')}
                  />
                ))}
              </Group>
            )}
            {groups.map(g => (
              <Group key={g.k ?? 'none'} title={groupLabel(g.k, g.list.length)}>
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
            <Section title="Notes de séance" sub="Lues par l’encadrement seulement">
              <Input
                placeholder="Contenu travaillé, remarques…"
                value={notesVal}
                onChangeText={setNotes}
                multiline
                maxLength={4000}
              />
              {notes !== null && notes !== (s.notes ?? '') && (
                <Btn label="Enregistrer les notes" variant="secondary" onPress={onNotes} />
              )}
            </Section>
            <View style={st.danger}>
              {isOff ? (
                <Btn label="Rétablir la séance" variant="secondary" onPress={onRestore} />
              ) : (
                <Btn label="Annuler la séance" variant="danger" onPress={() => setAnnul(true)} />
              )}
              {s.creneau_id === null && (
                <Btn label="Supprimer la séance" variant="ghost" onPress={onRemove} />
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
    .join(', ') || null;

const PLURIEL: Record<StatutP, [string, string]> = {
  present: ['présent', 'présents'],
  absent_prevenu: ['absent prévenu', 'absents prévenus'],
  blesse: ['blessé', 'blessés'],
  absent: ['absent', 'absents'],
};

const groupLabel = (k: Etat, n: number) =>
  k === 'vient' ? viennentText(n) : k ? plural(n, ...PLURIEL[k]) : `${n} sans réponse`;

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
  body: { paddingHorizontal: sp.lg, gap: sp.xl, paddingBottom: sp.xxl * 2 },
  head: { gap: sp.md },
  acts: { gap: sp.sm, paddingHorizontal: sp.lg, paddingBottom: sp.md },
  danger: { gap: sp.sm },
});
