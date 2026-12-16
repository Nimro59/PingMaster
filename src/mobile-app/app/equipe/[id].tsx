import { useLocalSearchParams, useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { divLabel } from '@/components/equipes/EquipeCard';
import { PouleTable } from '@/components/equipes/PouleTable';
import { RangSheet } from '@/components/equipes/RangSheet';
import { RencontreRow } from '@/components/equipes/RencontreRow';
import { RencontreSheet } from '@/components/equipes/RencontreSheet';
import { JoueursSheet } from '@/components/groupes/JoueursSheet';
import { PersonRow } from '@/components/seance/PersonRow';
import { Badge } from '@/components/ui/Badge';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Empty, Loader } from '@/components/ui/Empty';
import { Group, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Screen } from '@/components/ui/Screen';
import { C, gs, sp, txt } from '@/constants/theme';
import { champApi, phaseLabel, useEquipe } from '@/hooks/useEquipes';
import { usePlayers } from '@/hooks/usePlayers';
import { useSession } from '@/hooks/useSession';
import type { MembreEquipe } from '@/types';
import { catLabel, placeLabel, plural, ptsLabel, sourceFFTT } from '@/utils/fmt';

const membreSub = (m: MembreEquipe) =>
  [
    ptsLabel(m.points, true),
    catLabel(m.categorie),
    m.titulaire ? null : 'remplaçant',
    m.rencontres ? plural(m.rencontres, 'rencontre') : null,
  ]
    .filter(Boolean)
    .join(' · ');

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
        <Header back caption="Équipe" title="Équipe" />
        {!isReady ? <Loader /> : <Empty icon="people-circle-outline" title="Équipe introuvable" sub={err ?? undefined} />}
      </Screen>
    );
  }

  const b = e.bilan;
  const off = e.fftt;
  const rang = off?.rang ?? e.rang;
  const next = Math.max(0, ...e.rencontres.map(r => r.journee)) + 1;

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back caption={`${phaseLabel(e.phase)} · ${e.saison}`} title={e.nom} />
      <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false}>
        <Card style={s.head}>
          <View style={[gs.row, s.top]}>
            <View style={gs.fill}>
              <Text style={txt.body}>{divLabel(e)}</Text>
              <Text style={txt.sub}>
                {e.championnat === 'feminin' ? 'Championnat féminin' : 'Championnat'} · équipes de {e.nb_joueurs}
              </Text>
              <Text style={txt.sub}>Capitaine : {e.capitaine?.nom ?? 'à désigner'}</Text>
            </View>
            <View style={s.pts}>
              <Text style={[s.big, txt.num]}>{b.points}</Text>
              <Text style={txt.sub}>points</Text>
            </View>
          </View>
          <View style={[gs.row, s.chips]}>
            <Badge label={rang ? `${placeLabel(rang)} de la poule` : 'Classement non renseigné'} tone={rang ? 'accent' : 'muted'} />
            <Text style={[txt.sub, txt.num]}>
              {plural(b.joues, 'joué')} · {b.victoires} V · {b.nuls} N · {b.defaites} D
            </Text>
          </View>
          {e.gere && !off?.classement && (
            <Btn label="Classement de la poule" icon="podium-outline" variant="secondary" size="sm" onPress={() => setRang(true)} />
          )}
        </Card>

        {!!off && (
          <Section title="Poule">
            {!!off.classement?.length && <PouleTable rows={off.classement} />}
            <Btn
              label="Rencontres et feuilles de match"
              icon="document-text-outline"
              variant="secondary"
              onPress={() => router.push({ pathname: '/public/equipe/[id]', params: { id: off.cle, nom: e.nom } })}
            />
            {!!off.classement && <Text style={[txt.sub, s.src]}>{sourceFFTT()}</Text>}
          </Section>
        )}

        <Section title="Calendrier">
          {e.rencontres.length ? (
            e.rencontres.map(r => (
              <RencontreRow
                key={r.id}
                r={r}
                onPress={() => router.push({ pathname: '/rencontre/[id]', params: { id: String(r.id) } })}
              />
            ))
          ) : (
            <Text style={txt.sub}>Aucune rencontre saisie pour cette phase.</Text>
          )}
          {isBureau && <Btn label="Ajouter une rencontre" icon="add" variant="secondary" onPress={() => setNew(true)} />}
        </Section>

        {e.joueurs.length ? (
          <Group title={`Effectif · ${e.joueurs.length}`}>
            {e.joueurs.map(m => (
              <PersonRow
                key={m.joueur_id}
                name={`${m.prenom} ${m.nom}`}
                sub={membreSub(m)}
                onPress={() => router.push({ pathname: '/joueur/[id]', params: { id: String(m.joueur_id), nom: `${m.prenom} ${m.nom}` } })}
                right={
                  (m.etranger || m.mute) && (
                    <View style={[gs.row, s.flags]}>
                      {m.etranger && <Badge label="Étranger" tone="live" />}
                      {m.mute && <Badge label="Muté" tone="accent" />}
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
        {isBureau && <Btn label="Choisir l’effectif" icon="people-outline" variant="secondary" onPress={() => setEff(true)} />}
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
  body: { padding: sp.lg, gap: sp.xl, paddingBottom: sp.xxl * 2 },
  head: { gap: sp.md },
  top: { gap: sp.md, alignItems: 'flex-start' },
  pts: { alignItems: 'flex-end' },
  big: { color: C.textMain, fontSize: 30, fontWeight: '800' },
  chips: { gap: sp.sm, flexWrap: 'wrap' },
  flags: { gap: sp.xs },
  src: { textAlign: 'center' },
});
