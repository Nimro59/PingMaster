import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Chip } from '@/components/ui/Chip';
import { Empty, Loader } from '@/components/ui/Empty';
import { List, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Input } from '@/components/ui/Input';
import { Screen } from '@/components/ui/Screen';
import { Sheet } from '@/components/ui/Sheet';
import { gs, sp, tone, txt } from '@/constants/theme';
import { DISPO, DISPOS, phaseLabel, useDispos } from '@/hooks/useEquipes';
import type { Dispo, Dispos } from '@/types';
import { dayLong, parseDay, plural } from '@/utils/fmt';

type Journee = Dispos['journees'][number];
type Joueur = Dispos['joueurs'][number];
type Mot = { jid: number; journee: number; statut: Dispo; texte: string } | null;

const curOf = (j: Joueur, k: Journee) => j.dispos.find(x => x.journee === k.journee);

const dayOf = (k: Journee) => {
  const day = parseDay(k.date);
  return day ? dayLong(day) : k.date;
};

export default function DisposScreen() {
  const router = useRouter();
  const { d, isReady, err, busy, set } = useDispos();
  const [mot, setMot] = useState<Mot>(null);
  const [isLoad, setLoad] = useState(false);
  const [isPast, setPast] = useState(false);

  if (!d) {
    return (
      <Screen edges={['top', 'bottom']}>
        <Header back title="Mes disponibilités" />
        {!isReady ? <Loader /> : <Empty icon="calendar-outline" title="Chargement impossible" sub={err ?? undefined} />}
      </Screen>
    );
  }

  const next = d.journees.filter(k => !k.passee);
  const past = d.journees.filter(k => k.passee);

  const saveMot = async () => {
    if (!mot) return;
    setLoad(true);
    const ok = await set(mot.jid, mot.journee, mot.statut, mot.texte);
    setLoad(false);
    if (ok) setMot(null);
  };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Mes disponibilités" sub={`${phaseLabel(d.phase)}, saison ${d.saison}`} />
      <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false}>
        {!d.joueurs.length ? (
          <Empty
            icon="link-outline"
            title="Aucun licencié rattaché"
            sub="Rattache ta licence, et celles de tes enfants, pour répondre ici."
            action={<Btn label="Rattacher une licence" onPress={() => router.push('/qui')} />}
          />
        ) : !d.journees.length ? (
          <Empty icon="calendar-clear-outline" title="Calendrier à venir" sub="Le bureau saisit les rencontres de la phase." />
        ) : (
          d.joueurs.map(j => (
            <Section key={j.joueur_id} title={`${j.prenom} ${j.nom}`} sub={j.equipe ?? undefined}>
              {next.length ? (
                <List isFull>
                  {next.map(k => {
                    const cur = curOf(j, k);
                    const isBusy = busy === `${j.joueur_id}-${k.journee}`;
                    return (
                      <View key={k.journee} style={s.line}>
                        <View style={[gs.row, s.top]}>
                          <Text style={[txt.h3, gs.fill]}>{dayOf(k)}</Text>
                          <Text style={[txt.sub, txt.num]}>Journée {k.journee}</Text>
                          {!!cur && (
                            <IconBtn
                              icon={cur.commentaire ? 'chatbubble-ellipses' : 'chatbubble-ellipses-outline'}
                              size={34}
                              label="Ajouter un mot pour le capitaine"
                              onPress={() =>
                                setMot({ jid: j.joueur_id, journee: k.journee, statut: cur.statut, texte: cur.commentaire ?? '' })
                              }
                            />
                          )}
                        </View>
                        <View style={[gs.row, s.chips, isBusy && s.busy]}>
                          {DISPOS.map(st => (
                            <Chip
                              key={st}
                              label={DISPO[st].label}
                              tint={tone[DISPO[st].tone]}
                              isOn={cur?.statut === st}
                              isFill
                              onPress={() => !isBusy && set(j.joueur_id, k.journee, cur?.statut === st ? null : st, cur?.commentaire)}
                            />
                          ))}
                        </View>
                        {!!cur?.commentaire && <Text style={txt.sub}>« {cur.commentaire} »</Text>}
                      </View>
                    );
                  })}
                </List>
              ) : (
                <Text style={txt.sub}>Toutes les journées de la phase sont jouées.</Text>
              )}
              {isPast && (
                <List isFull>
                  {past.map(k => {
                    const cur = curOf(j, k);
                    return (
                      <View key={k.journee} style={[gs.row, s.past]}>
                        <Text style={[txt.sub, txt.num, gs.fill]}>{dayOf(k)}</Text>
                        <Text style={[txt.sub, !!cur && { color: tone[DISPO[cur.statut].tone].fg }]}>
                          {cur ? DISPO[cur.statut].label : 'Sans réponse'}
                        </Text>
                      </View>
                    );
                  })}
                </List>
              )}
            </Section>
          ))
        )}
        {past.length > 0 && !!d.joueurs.length && (
          <Btn
            label={isPast ? 'Masquer les journées passées' : `Voir ${plural(past.length, 'journée passée', 'journées passées')}`}
            variant="ghost"
            size="sm"
            onPress={() => setPast(v => !v)}
          />
        )}
        <Text style={[txt.sub, txt.para]}>
          Les capitaines voient tes réponses et ton mot. Sans réponse, tu reçois un rappel 7 jours puis 3 jours avant.
        </Text>
      </ScrollView>

      <Sheet visible={!!mot} onClose={() => setMot(null)} title="Un mot pour le capitaine" sub={mot ? `Journée ${mot.journee}` : undefined}>
        <View style={s.sheet}>
          <Input
            placeholder="Dispo seulement le samedi…"
            value={mot?.texte ?? ''}
            onChangeText={t => setMot(m => (m ? { ...m, texte: t } : m))}
            maxLength={200}
          />
          <Btn label="Enregistrer" size="lg" isLoad={isLoad} onPress={saveMot} />
        </View>
      </Sheet>
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, gap: sp.xl, paddingBottom: sp.xxl },
  line: { gap: sp.sm, padding: sp.lg },
  past: { gap: sp.md, paddingHorizontal: sp.lg, paddingVertical: sp.md },
  top: { gap: sp.sm, minHeight: 34 },
  chips: { gap: sp.sm },
  busy: { opacity: 0.5 },
  sheet: { gap: sp.lg },
});
