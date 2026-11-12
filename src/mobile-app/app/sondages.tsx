import { Ionicons } from '@expo/vector-icons';
import { useEffect, useState } from 'react';
import { FlatList, KeyboardAvoidingView, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Badge } from '@/components/ui/Badge';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Empty, Loader } from '@/components/ui/Empty';
import { Fab } from '@/components/ui/Fab';
import { Group, Row } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Input } from '@/components/ui/Input';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { Sheet } from '@/components/ui/Sheet';
import { Toggle } from '@/components/ui/Toggle';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import { useSession } from '@/hooks/useSession';
import { useRefresh } from '@/hooks/useStats';
import { useSondages, type SondageForm } from '@/hooks/useVie';
import type { Sondage, SondageOption } from '@/types';
import { frToIso, isHeure, plural } from '@/utils/fmt';

const Gap = () => <View style={s.gap} />;
const NEW: SondageForm = { question: '', options: ['', ''], multiple: false, anonyme: false, cloture: null, prevenir: false };

export default function SondagesScreen() {
  const { club, can } = useSession();
  const { sondages, isReady, err, reload, busy, vote, create, close, remove } = useSondages();
  const { isRefresh, refresh } = useRefresh(() => reload(true));
  const [isNew, setNew] = useState(false);

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back caption={club?.nom ?? 'Club'} title="Sondages" />
      <FlatList
        data={sondages}
        keyExtractor={x => String(x.id)}
        renderItem={({ item }) => (
          <SondageCard s={item} isBusy={busy === item.id} onVote={o => vote(item, o)} onClose={() => close(item)} onDelete={() => remove(item)} />
        )}
        ItemSeparatorComponent={Gap}
        contentContainerStyle={s.list}
        refreshControl={pull(isRefresh, refresh)}
        ListEmptyComponent={
          !isReady ? (
            <Loader />
          ) : (
            <Empty
              icon={err ? 'cloud-offline-outline' : 'stats-chart-outline'}
              title={err ? 'Chargement impossible' : 'Aucun sondage pour l’instant.'}
              sub={err ?? (can('entraineur') ? 'Lance un sondage avec le bouton + (date d’un repas, choix d’un créneau…).' : undefined)}
            />
          )
        }
      />
      {can('entraineur') && <Fab icon="add" a11y="Nouveau sondage" onPress={() => setNew(true)} />}
      <NewSheet visible={isNew} onClose={() => setNew(false)} onCreate={async f => (await create(f)) && setNew(false)} />
    </Screen>
  );
}

type CardProps = { s: Sondage; isBusy: boolean; onVote: (ids: number[]) => void; onClose: () => void; onDelete: () => void };

function SondageCard({ s: p, isBusy, onVote, onClose, onDelete }: CardProps) {
  const mine = p.options.filter(o => o.moi).map(o => o.id);
  const max = Math.max(1, ...p.options.map(o => o.votes));
  const tap = (o: SondageOption) => {
    if (!p.ouvert || isBusy) return;
    if (!p.multiple) return onVote(o.moi ? [] : [o.id]);
    onVote(o.moi ? mine.filter(x => x !== o.id) : [...mine, o.id]);
  };
  const quand = p.cloture ? `clôture le ${p.cloture.slice(8, 10)}/${p.cloture.slice(5, 7)} à ${p.cloture.slice(11)}` : null;

  return (
    <Card style={[s.card, !p.ouvert && s.closed]}>
      <View style={[gs.row, s.top]}>
        <View style={gs.fill}>
          <Text style={txt.h2}>{p.question}</Text>
          <Text style={txt.sub}>
            {p.auteur} · {plural(p.votants, 'votant')}
            {quand && p.ouvert ? ` · ${quand}` : ''}
          </Text>
        </View>
        {!p.ouvert && <Badge label="Clos" tone="muted" />}
      </View>
      <View style={[gs.row, s.tags]}>
        {p.multiple && <Badge label="Plusieurs choix" tone="accent" />}
        {p.anonyme && <Badge label="Anonyme" tone="muted" icon="eye-off-outline" />}
      </View>
      {p.options.map(o => (
        <Pressable
          key={o.id}
          onPress={() => tap(o)}
          disabled={!p.ouvert}
          accessibilityRole={p.multiple ? 'checkbox' : 'radio'}
          accessibilityState={{ checked: o.moi, disabled: !p.ouvert }}
          style={({ pressed }) => [s.opt, o.moi && s.optOn, pressed && s.pressed]}
        >
          <View style={[s.bar, { width: `${(o.votes / max) * 100}%` }, o.moi && s.barOn]} />
          <View style={[gs.row, s.optRow]}>
            <Ionicons
              name={o.moi ? (p.multiple ? 'checkbox' : 'radio-button-on') : p.multiple ? 'square-outline' : 'radio-button-off'}
              size={18}
              color={o.moi ? C.primary : C.textMuted}
            />
            <Text style={[txt.body, gs.fill]}>{o.libelle}</Text>
            <Text style={[txt.body, txt.num]}>{o.votes}</Text>
          </View>
          {!!o.noms?.length && <Text style={[txt.sub, s.noms]}>{o.noms.join(', ')}</Text>}
        </Pressable>
      ))}
      {p.gerer && (
        <View style={[gs.row, s.acts]}>
          {p.ouvert && <Btn label="Clore" icon="lock-closed-outline" variant="secondary" size="sm" onPress={onClose} />}
          <Btn label="Supprimer" icon="trash-outline" variant="ghost" size="sm" onPress={onDelete} />
        </View>
      )}
    </Card>
  );
}

type NewProps = { visible: boolean; onClose: () => void; onCreate: (f: SondageForm) => void };

function NewSheet({ visible, onClose, onCreate }: NewProps) {
  const [f, setF] = useState<SondageForm>(NEW);
  const [jour, setJour] = useState('');
  const [heure, setHeure] = useState('20:00');
  const set = (p: Partial<SondageForm>) => setF(x => ({ ...x, ...p }));
  useEffect(() => {
    if (!visible) return;
    setF(NEW);
    setJour('');
  }, [visible]);
  const opts = f.options.map(o => o.trim()).filter(Boolean);
  const iso = jour ? frToIso(jour) : null;
  const isDateOk = !jour || (!!iso && isHeure(heure));
  const isOk = !!f.question.trim() && opts.length >= 2 && isDateOk;

  const submit = () => {
    onCreate({ ...f, cloture: iso ? `${iso}T${heure}` : null });
  };

  return (
    <Sheet visible={visible} onClose={onClose} title="Nouveau sondage" full>
      <KeyboardAvoidingView behavior="padding" style={gs.fill}>
        <ScrollView contentContainerStyle={s.form} keyboardShouldPersistTaps="handled">
          <Input label="Question" placeholder="Date du repas de fin de saison ?" value={f.question} onChangeText={question => set({ question })} maxLength={200} />
          <Text style={txt.caption}>Choix (2 à 10)</Text>
          {f.options.map((o, i) => (
            <View key={i} style={[gs.row, s.pair]}>
              <Input
                placeholder={`Choix ${i + 1}`}
                value={o}
                onChangeText={t => set({ options: f.options.map((x, k) => (k === i ? t : x)) })}
                maxLength={80}
                wrapStyle={gs.fill}
              />
              {f.options.length > 2 && (
                <IconBtn icon="close" size={40} label={`Retirer le choix ${i + 1}`} onPress={() => set({ options: f.options.filter((_, k) => k !== i) })} />
              )}
            </View>
          ))}
          {f.options.length < 10 && (
            <Btn label="Ajouter un choix" icon="add" variant="ghost" size="sm" onPress={() => set({ options: [...f.options, ''] })} />
          )}
          <View style={[gs.row, s.pair]}>
            <Input label="Clôture (facultatif)" icon="calendar-outline" placeholder="JJ-MM-AAAA" value={jour} onChangeText={setJour} keyboardType="numbers-and-punctuation" maxLength={10} wrapStyle={gs.fill} />
            <Input label="Heure" icon="time-outline" placeholder="HH:MM" value={heure} onChangeText={setHeure} keyboardType="numbers-and-punctuation" maxLength={5} wrapStyle={gs.fill} />
          </View>
          <Group title="Options">
            <Row icon="checkbox-outline" t="accent" label="Plusieurs choix possibles" right={<Toggle value={f.multiple} label="Plusieurs choix" onChange={multiple => set({ multiple })} />} />
            <Row
              icon="eye-off-outline"
              t="muted"
              label="Vote anonyme"
              sub="Seulement les totaux, pour tout le monde (toi compris)."
              right={<Toggle value={f.anonyme} label="Vote anonyme" onChange={anonyme => set({ anonyme })} />}
            />
            <Row
              icon="notifications-outline"
              t="primary"
              label="Prévenir les membres"
              sub="Notification « Sondages » à tout le club."
              right={<Toggle value={f.prevenir} label="Prévenir les membres" onChange={prevenir => set({ prevenir })} />}
            />
          </Group>
          <Btn label="Lancer le sondage" icon="paper-plane" size="lg" disabled={!isOk} onPress={submit} />
        </ScrollView>
      </KeyboardAvoidingView>
    </Sheet>
  );
}

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl * 3 },
  gap: { height: sp.md },
  card: { gap: sp.md },
  closed: { opacity: 0.85 },
  top: { gap: sp.md, alignItems: 'flex-start' },
  tags: { gap: sp.xs },
  opt: { borderRadius: rad.md, borderWidth: 1, borderColor: C.border, overflow: 'hidden' },
  optOn: { borderColor: C.primary },
  pressed: { opacity: 0.85 },
  bar: { position: 'absolute', top: 0, bottom: 0, left: 0, backgroundColor: C.bgElevated },
  barOn: { backgroundColor: C.primaryMuted },
  optRow: { gap: sp.sm, paddingHorizontal: sp.md, paddingVertical: sp.md },
  noms: { paddingHorizontal: sp.md, paddingBottom: sp.sm, marginTop: -sp.xs },
  acts: { gap: sp.sm, justifyContent: 'flex-end' },
  form: { gap: sp.md, paddingBottom: sp.xl },
  pair: { gap: sp.sm, alignItems: 'flex-end' },
});
