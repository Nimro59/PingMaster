import { useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { Badge } from '@/components/ui/Badge';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Chip } from '@/components/ui/Chip';
import { Empty, Loader } from '@/components/ui/Empty';
import { Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Input } from '@/components/ui/Input';
import { Screen } from '@/components/ui/Screen';
import { Sheet } from '@/components/ui/Sheet';
import { C, gs, sp, tone, txt } from '@/constants/theme';
import { DISPO, DISPOS, phaseLabel, useDispos } from '@/hooks/useEquipes';
import type { Dispo } from '@/types';
import { dayLabel, parseDay } from '@/utils/fmt';

type Mot = { jid: number; journee: number; statut: Dispo; texte: string } | null;

export default function DisposScreen() {
  const { d, isReady, err, busy, set } = useDispos();
  const [mot, setMot] = useState<Mot>(null);
  const [isLoad, setLoad] = useState(false);

  if (!d) {
    return (
      <Screen edges={['top', 'bottom']}>
        <Header back caption="Championnat" title="Mes disponibilités" />
        {!isReady ? <Loader /> : <Empty icon="calendar-outline" title="Chargement impossible" sub={err ?? undefined} />}
      </Screen>
    );
  }

  const saveMot = async () => {
    if (!mot) return;
    setLoad(true);
    const ok = await set(mot.jid, mot.journee, mot.statut, mot.texte);
    setLoad(false);
    if (ok) setMot(null);
  };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back caption={`${phaseLabel(d.phase)} · ${d.saison}`} title="Mes disponibilités" />
      <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false}>
        {!d.joueurs.length ? (
          <Empty icon="link-outline" title="Aucun licencié rattaché" sub="Rattache ta licence (et celles de tes enfants)." />
        ) : !d.journees.length ? (
          <Empty icon="calendar-clear-outline" title="Calendrier à venir" sub="Le bureau saisit les rencontres de la phase." />
        ) : (
          d.joueurs.map(j => (
            <Section key={j.joueur_id} title={`${j.prenom} ${j.nom}${j.equipe ? ` · ${j.equipe}` : ''}`}>
              <Card pad={0} style={s.box}>
                {d.journees.map((k, i) => {
                  const cur = j.dispos.find(x => x.journee === k.journee);
                  const day = parseDay(k.date);
                  const isBusy = busy === `${j.joueur_id}-${k.journee}`;
                  return (
                    <View key={k.journee} style={[s.line, i > 0 && s.sep, k.passee && s.past]}>
                      <View style={[gs.row, s.top]}>
                        <Text style={[txt.body, txt.num, gs.fill]}>
                          J{k.journee} · {day ? dayLabel(day) : k.date}
                        </Text>
                        {k.passee ? (
                          cur ? (
                            <Badge label={DISPO[cur.statut].label} tone={DISPO[cur.statut].tone} />
                          ) : (
                            <Text style={txt.sub}>Passée</Text>
                          )
                        ) : (
                          !!cur && (
                            <IconBtn
                              icon={cur.commentaire ? 'chatbubble-ellipses' : 'chatbubble-ellipses-outline'}
                              size={32}
                              label="Ajouter un mot"
                              onPress={() =>
                                setMot({ jid: j.joueur_id, journee: k.journee, statut: cur.statut, texte: cur.commentaire ?? '' })
                              }
                            />
                          )
                        )}
                      </View>
                      {!k.passee && (
                        <View style={[gs.row, s.chips, isBusy && s.busy]}>
                          {DISPOS.map(st => (
                            <Chip
                              key={st}
                              label={DISPO[st].label}
                              tint={tone[DISPO[st].tone]}
                              isOn={cur?.statut === st}
                              onPress={() => !isBusy && set(j.joueur_id, k.journee, cur?.statut === st ? null : st, cur?.commentaire)}
                            />
                          ))}
                        </View>
                      )}
                      {!!cur?.commentaire && <Text style={txt.sub}>« {cur.commentaire} »</Text>}
                    </View>
                  );
                })}
              </Card>
            </Section>
          ))
        )}
        <Text style={txt.sub}>Les capitaines voient tes réponses et ton mot ; un rappel part à J-7 et J-3 sans réponse.</Text>
      </ScrollView>

      <Sheet visible={!!mot} onClose={() => setMot(null)} title="Un mot pour le capitaine" sub={mot ? `J${mot.journee}` : undefined}>
        <View style={s.sheet}>
          <Input
            placeholder="Dispo seulement le samedi…"
            value={mot?.texte ?? ''}
            onChangeText={t => setMot(m => (m ? { ...m, texte: t } : m))}
            maxLength={200}
          />
          <Btn label="Enregistrer" icon="checkmark" size="lg" isLoad={isLoad} onPress={saveMot} />
        </View>
      </Sheet>
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { padding: sp.lg, gap: sp.xl, paddingBottom: sp.xxl * 2 },
  box: { overflow: 'hidden' },
  line: { gap: sp.sm, paddingHorizontal: sp.lg, paddingVertical: sp.md },
  sep: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: C.border },
  past: { opacity: 0.6 },
  top: { gap: sp.sm, minHeight: 32 },
  chips: { gap: sp.sm, flexWrap: 'wrap' },
  busy: { opacity: 0.5 },
  sheet: { gap: sp.lg },
});
