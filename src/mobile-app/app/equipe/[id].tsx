import { useLocalSearchParams, useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { BilanEquipe, egaliteTxt } from '@/components/equipes/Bilan';
import { divLabel } from '@/components/equipes/EquipeCard';
import { Ouvertes } from '@/components/equipes/Ouvertes';
import { PouleTable } from '@/components/equipes/PouleTable';
import { RangSheet } from '@/components/equipes/RangSheet';
import { RencontreRow } from '@/components/equipes/RencontreRow';
import { RencontreSheet } from '@/components/equipes/RencontreSheet';
import { JoueursSheet } from '@/components/groupes/JoueursSheet';
import { PersonRow } from '@/components/ui/PersonRow';
import { Badge } from '@/components/ui/Badge';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Empty, Loader } from '@/components/ui/Empty';
import { Group, List, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Screen } from '@/components/ui/Screen';
import { gs, sp, txt } from '@/constants/theme';
import { champApi, phaseLabel, useEquipe } from '@/hooks/useEquipes';
import { usePlayers } from '@/hooks/usePlayers';
import { useSession } from '@/hooks/useSession';
import type { MembreEquipe } from '@/types';
import { bruleOf } from '@/utils/brulage';
import { catLabel, plural, ptsLabel, sourceFFTT } from '@/utils/fmt';

const membreSub = (m: MembreEquipe) =>
  [
    ptsLabel(m.points, true),
    catLabel(m.categorie),
    m.titulaire ? null : 'remplaçant',
    m.rencontres ? plural(m.rencontres, 'rencontre') : null,
    m.brule_en ? `${bruleOf(m)} en ${m.brule_en}` : null,
  ]
    .filter(Boolean)
    .join(', ');

export default function EquipeScreen() {
  const router = useRouter();
  const { id } = useLocalSearchParams<{ id: string }>();
  const eid = Number(id) || 0;
  const { can } = useSession();
  const isBureau = can('bureau');
  const { e, isReady, err, reload } = useEquipe(eid);
  const { list: joueurs } = usePlayers();
  const [isRang, setRang] = useState(false);
  const [isNew, setNew] = useState(false);
  const [isEff, setEff] = useState(false);

  if (!e) {
    return (
      <Screen edges={['top', 'bottom']}>
        <Header back title="Équipe" />
        {!isReady ? <Loader /> : <Empty icon="people-circle-outline" title="Équipe introuvable" sub={err ?? undefined} />}
      </Screen>
    );
  }

  const off = e.fftt;
  const egalite = egaliteTxt(off);
  const next = Math.max(0, ...e.rencontres.map(r => r.journee)) + 1;
  const toutes = [...new Set([e.numero, ...e.joueurs.flatMap(m => m.peut ?? [])])].sort((a, b) => a - b);
  const isOuv = toutes.length > 1;
  const aide = [
    e.effectif_saisi ? null : 'D’après les feuilles de match, en attendant l’effectif du bureau.',
    isOuv ? 'En vert, les équipes où chacun peut encore jouer.' : null,
  ];

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back sub={`${divLabel(e)}, ${phaseLabel(e.phase).toLowerCase()}`} title={e.nom} />
      <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false}>
        <Card style={s.head}>
          <BilanEquipe bilan={e.bilan} place={off} rang={e.rang} />
          {!!egalite && <Text style={[txt.sub, txt.num]}>{egalite}</Text>}
          <Text style={txt.sub}>
            Équipe de {e.nb_joueurs} joueurs{e.championnat === 'feminin' ? ', championnat féminin' : ''}.{' '}
            {e.capitaine ? `Capitaine : ${e.capitaine.nom}` : 'Capitaine à désigner.'}
          </Text>
          {e.gere && !off?.classement && (
            <Btn label="Indiquer la place dans la poule" variant="secondary" size="sm" onPress={() => setRang(true)} />
          )}
        </Card>

        {!!off && (
          <Section
            title="Classement de la poule"
            sub={off.classement ? sourceFFTT() : undefined}
            more={{
              label: 'Toute la poule',
              onPress: () => router.push({ pathname: '/public/equipe/[id]', params: { id: off.cle, nom: e.nom } }),
            }}
          >
            {off.classement?.length ? (
              <PouleTable rows={off.classement} egalites={off.egalites} />
            ) : (
              <Text style={txt.sub}>Classement pas encore publié par la FFTT.</Text>
            )}
          </Section>
        )}

        <Section title="Calendrier">
          {e.rencontres.length ? (
            <List isFull>
              {e.rencontres.map(r => (
                <RencontreRow
                  key={r.id}
                  r={r}
                  onPress={() => router.push({ pathname: '/rencontre/[id]', params: { id: String(r.id) } })}
                />
              ))}
            </List>
          ) : (
            <Text style={txt.sub}>Aucune rencontre saisie pour cette phase.</Text>
          )}
          {isBureau && <Btn label="Ajouter une rencontre" variant="secondary" onPress={() => setNew(true)} />}
        </Section>

        {e.joueurs.length ? (
          <Group title={plural(e.joueurs.length, 'joueur')} sub={aide.filter(Boolean).join(' ') || undefined}>
            {e.joueurs.map(m => (
              <PersonRow
                key={m.joueur_id}
                name={`${m.prenom} ${m.nom}`}
                sub={membreSub(m)}
                onPress={() => router.push({ pathname: '/joueur/[id]', params: { id: String(m.joueur_id), nom: `${m.prenom} ${m.nom}` } })}
                right={
                  (m.peut || m.etranger || m.mute) && (
                    <View style={s.end}>
                      {isOuv && !!m.peut && <Ouvertes peut={m.peut} toutes={toutes} sienne={e.numero} />}
                      {(m.etranger || m.mute) && (
                        <View style={[gs.row, s.flags]}>
                          {m.etranger && <Badge label="Étranger" tone="live" />}
                          {m.mute && <Badge label="Muté" tone="accent" />}
                        </View>
                      )}
                    </View>
                  )
                }
              />
            ))}
          </Group>
        ) : (
          <Section title="Effectif">
            <Text style={txt.sub}>Aucun joueur dans l’effectif.</Text>
          </Section>
        )}
        {isBureau && <Btn label="Choisir l’effectif" variant="secondary" onPress={() => setEff(true)} />}
      </ScrollView>

      <RangSheet
        visible={isRang}
        rang={e.rang}
        onSave={async rang => {
          const ok = await champApi.rang(e.id, rang);
          if (ok) reload(true);
          return ok;
        }}
        onClose={() => setRang(false)}
      />
      <RencontreSheet
        visible={isNew}
        r={null}
        equipe={e.nom}
        isBureau
        journee={next}
        onSave={async f => {
          const ok = await champApi.addMatch(e.id, {
            journee: f.journee ?? next,
            date: f.date ?? '',
            heure: f.heure ?? null,
            domicile: f.domicile ?? true,
            adversaire: f.adversaire ?? '',
            lieu: f.lieu ?? null,
            adresse: f.adresse ?? null,
          });
          if (ok) reload(true);
          return ok;
        }}
        onClose={() => setNew(false)}
      />
      <JoueursSheet
        visible={isEff}
        nom={e.nom}
        joueurs={joueurs.filter(j => j.type_licence !== 'non_licencie')}
        selected={e.joueurs.map(m => m.joueur_id)}
        onSave={async ids => {
          const ok = await champApi.setPlayers(e.id, ids);
          if (ok) reload(true);
          return ok;
        }}
        onClose={() => setEff(false)}
      />
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { padding: sp.lg, paddingTop: sp.xs, gap: sp.xl, paddingBottom: sp.xxl * 2 },
  head: { gap: sp.md },
  flags: { gap: sp.xs },
  end: { gap: 6, alignItems: 'flex-end' },
});
