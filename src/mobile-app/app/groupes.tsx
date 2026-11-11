import { Ionicons } from '@expo/vector-icons';
import { useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { CreneauSheet } from '@/components/groupes/CreneauSheet';
import { FermetureSheet } from '@/components/groupes/FermetureSheet';
import { JoueursSheet } from '@/components/groupes/JoueursSheet';
import { NomSheet } from '@/components/groupes/NomSheet';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Empty, Loader } from '@/components/ui/Empty';
import { Fab } from '@/components/ui/Fab';
import { Header } from '@/components/ui/Header';
import { Screen } from '@/components/ui/Screen';
import { Segmented } from '@/components/ui/Segmented';
import { C, gs, rad, sp, txt } from '@/constants/theme';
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
        <Header back caption="Réglages" title="Groupes et créneaux" />
        <Empty icon="lock-closed-outline" title="Réservé au bureau" />
      </Screen>
    );
  }

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back caption="Entraînements" title="Groupes et créneaux">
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
              <Card key={g.id} style={st.card}>
                <View style={[gs.row, st.top]}>
                  <View style={gs.fill}>
                    <Text style={txt.h2}>{g.nom}</Text>
                    <Text style={[txt.sub, txt.num]}>{plural(g.nb_joueurs, 'joueur')}</Text>
                  </View>
                  <IconBtn icon="create-outline" label="Renommer" onPress={() => setNomFor(g)} />
                </View>
                {g.creneaux.map(c => (
                  <Pressable
                    key={c.id}
                    onPress={() => setCren({ g, c })}
                    style={({ pressed }) => [gs.row, st.cren, pressed && st.pressed]}
                  >
                    <Ionicons name="time-outline" size={18} color={C.accent} />
                    <View style={gs.fill}>
                      <Text style={[txt.body, txt.num]}>
                        {JOURS[c.jour_semaine]} · {horaire(c)}
                      </Text>
                      {!!(c.lieu || c.entraineur) && (
                        <Text style={txt.sub}>{[c.lieu, c.entraineur].filter(Boolean).join(' · ')}</Text>
                      )}
                    </View>
                    <Ionicons name="chevron-forward" size={18} color={C.textMuted} />
                  </Pressable>
                ))}
                <View style={[gs.row, st.btns]}>
                  <Btn label="Joueurs" icon="people-outline" size="sm" variant="secondary" onPress={() => setJoueursFor(g)} />
                  <Btn label="Créneau" icon="add" size="sm" variant="secondary" onPress={() => setCren({ g, c: null })} />
                </View>
              </Card>
            ))
          )
        ) : !fermetures.length ? (
          <Empty
            icon="sunny-outline"
            title="Aucune fermeture"
            sub="Vacances, salle indisponible : ajoute une période pour annuler d’un coup les séances concernées."
          />
        ) : (
          fermetures.map(f => (
            <Card key={f.id} style={[gs.row, st.ferm]}>
              <View style={gs.fill}>
                <Text style={txt.body}>{f.motif}</Text>
                <Text style={[txt.sub, txt.num]}>
                  {f.du === f.au ? `Le ${dmy(f.du)}` : `Du ${dmy(f.du)} au ${dmy(f.au)}`} · {f.groupe ?? 'Tous les groupes'}
                </Text>
              </View>
              <IconBtn icon="trash-outline" label="Supprimer" onPress={() => delFermeture(f.id)} />
            </Card>
          ))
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
  body: { padding: sp.lg, gap: sp.md, paddingBottom: sp.xxl * 3 },
  card: { gap: sp.md },
  top: { gap: sp.md },
  cren: { gap: sp.md, paddingVertical: sp.sm, paddingHorizontal: sp.sm, borderRadius: rad.sm, backgroundColor: C.bgElevated },
  pressed: { borderColor: C.borderFocus, opacity: 0.85 },
  btns: { gap: sp.sm },
  ferm: { gap: sp.md },
});
