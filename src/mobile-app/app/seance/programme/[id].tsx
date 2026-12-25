import { useLocalSearchParams, useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { AutreSheet } from '@/components/seance/AutreSheet';
import { ChoixExercices } from '@/components/seance/ChoixExercices';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { List, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { Screen } from '@/components/ui/Screen';
import type { Exercice } from '@/constants/exercices';
import { C, gs, sp, txt } from '@/constants/theme';
import { duree, toLigne, total } from '@/hooks/useExercices';
import { horaire, seanceApi, seanceDay, seanceNom, useSeance } from '@/hooks/useSeances';
import { useSortie } from '@/hooks/useSortie';
import type { LigneProgramme, SeanceDetail } from '@/types';
import { colle, dayLong, parseDay } from '@/utils/fmt';

const MAX = 15;
const PAS = 5;

const minutesOf = (h: string) => Number(h.slice(0, 2)) * 60 + Number(h.slice(3, 5));
const prevue = (s: SeanceDetail) => (s.heure_debut && s.heure_fin ? minutesOf(s.heure_fin) - minutesOf(s.heure_debut) : 0);

// Coach: what the session will be made of, in order.
export default function ProgrammeScreen() {
  const router = useRouter();
  const id = Number(useLocalSearchParams<{ id: string }>().id) || 0;
  const { s, isReady, err, reload } = useSeance(id);
  const [draft, setDraft] = useState<LigneProgramme[] | null>(null);
  const [isPick, setPick] = useState(false);
  const [isAutre, setAutre] = useState(false);
  const [isLoad, setLoad] = useState(false);
  const isDirty = !!s && !!draft && JSON.stringify(draft) !== JSON.stringify(s.programme ?? []);
  const open = useSortie(isDirty);

  if (!s) {
    return (
      <Screen edges={['top', 'bottom']}>
        <Header back title="Programme" />
        <LoadState isReady={isReady} err={err ?? 'Séance introuvable.'} isLoad={false} onRetry={() => reload()} empty={null} />
      </Screen>
    );
  }

  const lignes = draft ?? s.programme ?? [];
  const temps = prevue(s);
  const pris = total(lignes);
  const avant = !lignes.length ? s.precedent : null;

  const toggle = (e: Exercice) =>
    setDraft(lignes.some(x => x.cle === e.cle) ? lignes.filter(x => x.cle !== e.cle) : [...lignes, toLigne(e)].slice(0, MAX));
  const set = (i: number, x: Partial<LigneProgramme>) => setDraft(lignes.map((l, k) => (k === i ? { ...l, ...x } : l)));
  const up = (i: number) => setDraft(lignes.map((l, k) => (k === i - 1 ? lignes[i] : k === i ? lignes[i - 1] : l)));

  const save = async () => {
    setLoad(true);
    const isOk = await seanceApi.programme(id, lignes);
    setLoad(false);
    if (!isOk) return;
    open();
    router.back();
  };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Préparer la séance" sub={`${seanceNom(s)}, ${dayLong(seanceDay(s)).toLowerCase()}, ${horaire(s)}`} />
      <ScrollView contentContainerStyle={st.body} showsVerticalScrollIndicator={false}>
        {!!avant && (
          <Card style={st.card}>
            <Text style={txt.body}>{colle(`Reprendre le programme du ${dayLong(parseDay(avant.date) ?? new Date(), false).toLowerCase()} ?`)}</Text>
            <Text style={[txt.sub, txt.para]}>{avant.exercices.map(x => x.nom).join(', ')}</Text>
            <Btn label="Le reprendre" size="sm" variant="secondary" onPress={() => setDraft(avant.exercices)} />
          </Card>
        )}
        {!!lignes.length && (
          <Section title="Dans l’ordre" sub={temps > 0 ? `${duree(pris)} sur ${duree(temps)}` : duree(pris)}>
            <List isFull>
              {lignes.map((x, i) => (
                <View key={`${x.cle ?? x.nom}-${i}`} style={st.ligne}>
                  <Text style={txt.body}>{x.nom}</Text>
                  <View style={[gs.row, st.acts]}>
                    <IconBtn icon="remove" size={38} label="Cinq minutes de moins" disabled={x.minutes <= PAS} onPress={() => set(i, { minutes: x.minutes - PAS })} />
                    <Text style={[txt.body, txt.num, st.min]}>{x.minutes} min</Text>
                    <IconBtn icon="add" size={38} label="Cinq minutes de plus" disabled={x.minutes >= 115} onPress={() => set(i, { minutes: x.minutes + PAS })} />
                    <View style={gs.fill} />
                    {i > 0 && <IconBtn icon="arrow-up" size={38} label={`Avancer : ${x.nom}`} onPress={() => up(i)} />}
                    <IconBtn icon="close" size={38} label={`Retirer : ${x.nom}`} onPress={() => setDraft(lignes.filter((_, k) => k !== i))} />
                  </View>
                </View>
              ))}
            </List>
            {temps > 0 && pris > temps && <Text style={[txt.sub, txt.para]}>Le programme dépasse la durée de la séance.</Text>}
          </Section>
        )}
        <View style={st.add}>
          <Btn label="Choisir des exercices" variant={lignes.length ? 'secondary' : 'primary'} onPress={() => setPick(true)} />
          <Btn label="Ajouter autre chose" variant="secondary" disabled={lignes.length >= MAX} onPress={() => setAutre(true)} />
        </View>
        <Text style={[txt.sub, txt.para]}>Le groupe le voit dès que tu l’enregistres, sans notification.</Text>
      </ScrollView>
      {isDirty && (
        <View style={st.foot}>
          <Btn label="Enregistrer le programme" size="lg" isLoad={isLoad} onPress={save} />
        </View>
      )}
      <ChoixExercices visible={isPick} cles={lignes.map(x => x.cle)} onToggle={toggle} onClose={() => setPick(false)} />
      <AutreSheet visible={isAutre} onAdd={x => setDraft([...lignes, x])} onClose={() => setAutre(false)} />
    </Screen>
  );
}

const st = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl * 2, gap: sp.xl },
  card: { gap: sp.sm },
  ligne: { gap: sp.sm, paddingHorizontal: sp.lg, paddingVertical: sp.md },
  acts: { gap: sp.sm },
  min: { minWidth: 56, textAlign: 'center' },
  add: { gap: sp.sm },
  foot: { paddingHorizontal: sp.lg, paddingVertical: sp.md, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: C.border },
});
