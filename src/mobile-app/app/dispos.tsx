import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { DetailSheet, PhaseSheet, resume } from '@/components/equipes/DispoSheets';
import { DispoTiles } from '@/components/equipes/DispoTiles';
import { Btn } from '@/components/ui/Btn';
import { Empty, Loader } from '@/components/ui/Empty';
import { List, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Screen } from '@/components/ui/Screen';
import { gs, sp, tone, txt } from '@/constants/theme';
import { DISPO, phaseLabel, useDispos } from '@/hooks/useEquipes';
import type { DispoJoueur, JourneeDispo } from '@/types';
import { bruleOf } from '@/utils/brulage';
import { cap, dayLong, ouList, parseDay, plural } from '@/utils/fmt';

const curOf = (j: DispoJoueur, k: JourneeDispo) => j.dispos.find(x => x.journee === k.journee);

export const dayOf = (k: Pick<JourneeDispo, 'date'>) => {
  const day = parseDay(k.date);
  return day ? dayLong(day) : k.date;
};

const brulage = (j: DispoJoueur) =>
  !j.peut?.length
    ? null
    : `${j.brule_en ? `${cap(bruleOf(j))} en équipe ${j.brule_en} : peut encore` : `Pas encore ${bruleOf(j)} : peut`} jouer en équipe ${ouList(j.peut)}.`;

export default function DisposScreen() {
  const router = useRouter();
  const { d, isReady, err, busy, set, setPhase } = useDispos();
  const [detail, setDetail] = useState<{ jid: number; journee: number } | null>(null);
  const [tout, setTout] = useState<number | null>(null);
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
  const joueur = d.joueurs.find(j => j.joueur_id === detail?.jid);
  const journee = d.journees.find(k => k.journee === detail?.journee);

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
          <Empty
            icon="calendar-clear-outline"
            title="Calendrier à venir"
            sub="Tu pourras répondre dès que la FFTT aura publié les rencontres de la phase."
          />
        ) : (
          <>
            {next.length > 0 && (
              <Text style={[txt.sub, txt.para]}>
                Réponds même si tu n’es pas sûr de jouer. « Réserve » : tu viens s’il manque quelqu’un, dans ton équipe ou
                dans une autre.
              </Text>
            )}
            {d.joueurs.map(j => (
              <Section
                key={j.joueur_id}
                title={`${j.prenom} ${j.nom}`}
                sub={j.equipe ?? undefined}
                more={next.length > 1 ? { label: 'Toute la phase', onPress: () => setTout(j.joueur_id) } : undefined}
              >
                {!!brulage(j) && <Text style={[txt.sub, txt.para]}>{brulage(j)}</Text>}
                {next.length ? (
                  <List isFull>
                    {next.map(k => {
                      const cur = curOf(j, k);
                      const dit = cur ? resume(cur, k) : '';
                      return (
                        <View key={k.journee} style={s.line}>
                          <View style={[gs.row, s.top]}>
                            <Text style={[txt.h3, gs.fill]}>{dayOf(k)}</Text>
                            <Text style={[txt.sub, txt.num]}>Journée {k.journee}</Text>
                          </View>
                          <DispoTiles
                            value={cur?.statut ?? null}
                            label={`${j.prenom}, journée ${k.journee}`}
                            isBusy={busy === `${j.joueur_id}-${k.journee}`}
                            onPick={st => set(j.joueur_id, k.journee, cur?.statut === st ? null : st)}
                          />
                          {!!cur && (
                            <View style={[gs.row, s.more]}>
                              <Text style={[txt.sub, gs.fill]}>{dit || `${DISPO[cur.statut].aide}.`}</Text>
                              <Btn
                                label={dit ? 'Modifier' : 'Préciser'}
                                size="sm"
                                variant="ghost"
                                onPress={() => setDetail({ jid: j.joueur_id, journee: k.journee })}
                              />
                            </View>
                          )}
                        </View>
                      );
                    })}
                  </List>
                ) : (
                  <Text style={[txt.sub, txt.para]}>
                    Toutes les journées de la phase sont jouées. Tu répondras pour la suivante dès que la FFTT aura publié son
                    calendrier.
                  </Text>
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
            ))}
          </>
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
          Seuls les capitaines et le bureau voient tes réponses. Sans réponse, tu reçois un rappel 7 jours puis 3 jours avant.
        </Text>
        {d.encadre && (
          <List>
            <Row
              icon="people-outline"
              label="Qui est disponible ?"
              sub="Les réponses de tout le club, journée par journée"
              onPress={() => router.push('/disponibles')}
            />
          </List>
        )}
      </ScrollView>

      {!!joueur && !!journee && (
        <DetailSheet
          key={`${joueur.joueur_id}-${journee.journee}`}
          journee={journee}
          cur={curOf(joueur, journee)}
          onSave={(st, plus) => set(joueur.joueur_id, journee.journee, st, plus)}
          onClose={() => setDetail(null)}
        />
      )}
      {tout !== null && (
        <PhaseSheet
          nom={d.joueurs.find(j => j.joueur_id === tout)?.prenom ?? ''}
          nb={next.length}
          onSave={(st, toutes) => setPhase(tout, st, toutes)}
          onClose={() => setTout(null)}
        />
      )}
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, gap: sp.xl, paddingBottom: sp.xxl },
  line: { gap: sp.sm, padding: sp.lg, paddingBottom: sp.md },
  past: { gap: sp.md, paddingHorizontal: sp.lg, paddingVertical: sp.md },
  top: { gap: sp.sm, minHeight: 26 },
  more: { gap: sp.sm },
});
