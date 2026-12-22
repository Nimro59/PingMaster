import { useState } from 'react';
import { ScrollView, StyleSheet, View } from 'react-native';
import { CreneauSheet } from '@/components/groupes/CreneauSheet';
import { FermetureSheet } from '@/components/groupes/FermetureSheet';
import { JoueursSheet } from '@/components/groupes/JoueursSheet';
import { NomSheet } from '@/components/groupes/NomSheet';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Empty, Loader } from '@/components/ui/Empty';
import { Fab } from '@/components/ui/Fab';
import { List, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Screen } from '@/components/ui/Screen';
import { Segmented } from '@/components/ui/Segmented';
import { gs, sp } from '@/constants/theme';
import { groupeApi, useEntraineurs, useFermetures, useGroupes } from '@/hooks/useGroupes';
import { usePlayers } from '@/hooks/usePlayers';
import { horaire, JOURS } from '@/hooks/useSeances';
import { useSession } from '@/hooks/useSession';
import type { Creneau, Groupe } from '@/types';
import { ask, tell } from '@/utils/ask';
import { dmy, plural } from '@/utils/fmt';

type Tab = 'groupes' | 'fermetures';

const NONE: number[] = [];

export default function GroupesScreen() {
  const { can } = useSession();
  const isBureau = can('bureau');
  const { groupes, isReady, err, reload } = useGroupes();
  const { fermetures, reload: reloadF } = useFermetures();
  const entraineurs = useEntraineurs(isBureau);
  const { list: joueurs } = usePlayers();
  const [tab, setTab] = useState<Tab>('groupes');
  const [nomFor, setNomFor] = useState<Groupe | 'new' | null>(null);
  const [joueursFor, setJoueursFor] = useState<Groupe | null>(null);
  const [cren, setCren] = useState<{ g: Groupe; c: Creneau | null } | null>(null);
  const [isFerm, setFerm] = useState(false);

  const ok = async (job: Promise<unknown>) => {
    const r = await job;
    if (r === null) return false;
    reload(true);
    return true;
  };

  const delGroupe = async (g: Groupe) => {
    if (!(await ask(`Supprimer « ${g.nom} » ?`, 'Ses créneaux et ses séances à venir disparaissent.', 'Supprimer', true))) return;
    if (await ok(groupeApi.remove(g.id))) setNomFor(null);
  };

  const delCreneau = async (c: Creneau) => {
    if (!(await ask('Supprimer le créneau ?', 'Ses séances à venir disparaissent ; les passées restent.', 'Supprimer', true))) {
      return;
    }
    if (await ok(groupeApi.removeCreneau(c.id))) setCren(null);
  };

  const delFermeture = async (id: number) => {
    if (!(await ask('Supprimer la fermeture ?', 'Les séances annulées par elle reprennent (sans notification).', 'Supprimer', true))) {
      return;
    }
    if ((await groupeApi.removeFermeture(id)) !== null) reloadF(true);
  };

  if (!isBureau) {
    return (
      <Screen edges={['top', 'bottom']}>
        <Header back title="Groupes et créneaux" />
        <Empty icon="lock-closed-outline" title="Réservé au bureau" />
      </Screen>
    );
  }

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Groupes et créneaux">
        <Segmented
          opts={[
            { key: 'groupes', label: 'Groupes', count: groupes.length },
            { key: 'fermetures', label: 'Fermetures', count: fermetures.length },
          ]}
          value={tab}
          onChange={setTab}
        />
      </Header>
      <ScrollView contentContainerStyle={st.body} showsVerticalScrollIndicator={false}>
        {tab === 'groupes' ? (
          !isReady ? (
            <Loader />
          ) : err ? (
            <Empty icon="cloud-offline-outline" title="Chargement impossible" sub={err} />
          ) : !groupes.length ? (
            <Empty
              icon="people-outline"
              title="Aucun groupe"
              sub="Crée les groupes d’entraînement du club (Jeunes, Adultes…), puis leurs joueurs et leurs créneaux."
            />
          ) : (
            groupes.map(g => (
              <Section
                key={g.id}
                title={g.nom}
                sub={plural(g.nb_joueurs, 'joueur')}
                more={{ label: 'Renommer', onPress: () => setNomFor(g) }}
              >
                {g.creneaux.length > 0 && (
                  <List isFull>
                    {g.creneaux.map(c => (
                      <Row
                        key={c.id}
                        label={`${JOURS[c.jour_semaine]}, ${horaire(c)}`}
                        sub={[c.lieu, c.entraineur].filter(Boolean).join(', ') || undefined}
                        onPress={() => setCren({ g, c })}
                      />
                    ))}
                  </List>
                )}
                <View style={[gs.row, st.btns]}>
                  <Btn label="Choisir les joueurs" size="sm" variant="secondary" onPress={() => setJoueursFor(g)} />
                  <Btn label="Ajouter un créneau" size="sm" variant="secondary" onPress={() => setCren({ g, c: null })} />
                </View>
              </Section>
            ))
          )
        ) : !fermetures.length ? (
          <Empty
            icon="sunny-outline"
            title="Aucune fermeture"
            sub="Vacances, salle indisponible : ajoute une période pour annuler d’un coup les séances concernées."
          />
        ) : (
          <List isFull>
            {fermetures.map(f => (
              <Row
                key={f.id}
                label={f.motif}
                sub={`${f.du === f.au ? `Le ${dmy(f.du)}` : `Du ${dmy(f.du)} au ${dmy(f.au)}`}, ${(f.groupe ?? 'Tous les groupes').replace(/^Tous/, 'tous')}`}
                right={<IconBtn icon="trash-outline" label={`Supprimer la fermeture ${f.motif}`} onPress={() => delFermeture(f.id)} />}
              />
            ))}
          </List>
        )}
      </ScrollView>
      <Fab
        icon="add"
        a11y={tab === 'groupes' ? 'Nouveau groupe' : 'Nouvelle fermeture'}
        onPress={() => (tab === 'groupes' ? setNomFor('new') : setFerm(true))}
      />

      <NomSheet
        visible={nomFor !== null}
        nom={nomFor && nomFor !== 'new' ? nomFor.nom : ''}
        onSave={nom => ok(nomFor && nomFor !== 'new' ? groupeApi.rename(nomFor.id, nom) : groupeApi.create(nom))}
        onDelete={nomFor && nomFor !== 'new' ? () => delGroupe(nomFor) : undefined}
        onClose={() => setNomFor(null)}
      />
      <JoueursSheet
        visible={!!joueursFor}
        nom={joueursFor?.nom ?? ''}
        joueurs={joueurs}
        selected={joueursFor?.joueurs ?? NONE}
        onSave={ids => (joueursFor ? ok(groupeApi.setJoueurs(joueursFor.id, ids)) : Promise.resolve(false))}
        onClose={() => setJoueursFor(null)}
      />
      <CreneauSheet
        visible={!!cren}
        groupe={cren?.g ?? null}
        creneau={cren?.c ?? null}
        entraineurs={entraineurs}
        onSave={c => ok(cren?.c ? groupeApi.editCreneau(cren.c.id, c) : groupeApi.addCreneau(c))}
        onDelete={cren?.c ? () => cren.c && delCreneau(cren.c) : undefined}
        onClose={() => setCren(null)}
      />
      <FermetureSheet
        visible={isFerm}
        groupes={groupes}
        onSave={async f => {
          const r = await groupeApi.addFermeture(f);
          if (r === null) return false;
          reloadF(true);
          tell('Fermeture enregistrée', `${plural(r.seances_annulees, 'séance annulée', 'séances annulées')}.`);
          return true;
        }}
        onClose={() => setFerm(false)}
      />
    </Screen>
  );
}

const st = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, gap: sp.xl, paddingBottom: sp.xxl * 3 },
  btns: { gap: sp.sm, flexWrap: 'wrap' },
});
