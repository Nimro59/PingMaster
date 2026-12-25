import { useMemo, useState } from 'react';
import { FlatList, ScrollView, StyleSheet, Text, View } from 'react-native';
import { StatGrid } from '@/components/club/StatTile';
import { CampagneSheet } from '@/components/reprise/CampagneSheet';
import { ReponseForm } from '@/components/reprise/ReponseForm';
import { Btn } from '@/components/ui/Btn';
import { Chip, ChipBar } from '@/components/ui/Chip';
import { Empty } from '@/components/ui/Empty';
import { edge } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { PersonRow } from '@/components/ui/PersonRow';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { SearchInput } from '@/components/ui/SearchInput';
import { Sheet } from '@/components/ui/Sheet';
import { gs, sp, txt } from '@/constants/theme';
import { ditReprise, useRepriseBureau } from '@/hooks/useReprise';
import { useRefresh } from '@/hooks/useStats';
import type { RepriseLigne, RepriseResume } from '@/types';
import { catLabel, dayLong, parseDay, plural, ptsLabel, search, sourceFFTT } from '@/utils/fmt';

type Vue = 'tous' | 'sans' | 'equipes' | 'loisir' | 'hesite' | 'non';

const VUES: { key: Vue; label: string; is: (j: RepriseLigne) => boolean }[] = [
  { key: 'tous', label: 'Tous', is: () => true },
  { key: 'sans', label: 'Sans réponse', is: j => !j.reponse },
  {
    key: 'equipes',
    label: 'Pour les équipes',
    is: j => j.reponse?.choix === 'oui' && (j.reponse.equipe === 'toujours' || j.reponse.equipe === 'parfois'),
  },
  { key: 'loisir', label: 'Loisir', is: j => j.reponse?.choix === 'oui' && j.reponse.licence === 'loisir' },
  { key: 'hesite', label: 'Hésitent', is: j => j.reponse?.choix === 'hesite' },
  { key: 'non', label: 'Arrêtent', is: j => j.reponse?.choix === 'non' },
];

const tuiles = (r: RepriseResume) => [
  { label: 'Reprennent', value: String(r.oui), sub: `${r.competition} en compétition, ${r.loisir} en loisir` },
  { label: 'Pour les équipes', value: String(r.toujours + r.parfois), sub: `${r.toujours} à chaque journée, ${r.parfois} pour dépanner` },
  { label: 'Hésitent', value: String(r.hesite) },
  { label: 'Arrêtent', value: String(r.non) },
];

// Bureau: who comes back next season, and with whom the teams can be made.
export default function SaisonScreen() {
  const { data: b, isReady, err, isLoad, run, busy, open, note, close, remind } = useRepriseBureau();
  const { isRefresh, refresh } = useRefresh(() => run(true));
  const [vue, setVue] = useState<Vue>('tous');
  const [q, setQ] = useState('');
  const [isEdit, setEdit] = useState(false);
  const [cur, setCur] = useState<number | null>(null);

  const joueurs = useMemo(() => b?.joueurs ?? [], [b]);
  const rows = useMemo(() => {
    const l = joueurs.filter(VUES.find(v => v.key === vue)?.is ?? (() => true));
    const sorted = vue === 'equipes' ? [...l].sort((x, y) => (y.points ?? -1) - (x.points ?? -1)) : l;
    return search(sorted, q, j => `${j.nom} ${j.prenom}`);
  }, [joueurs, vue, q]);
  const sel = joueurs.find(j => j.joueur_id === cur) ?? null;
  const c = b?.campagne;
  const fin = c && parseDay(c.fin);

  if (!b || !c || !b.resume) {
    return (
      <Screen edges={['top', 'bottom']}>
        <Header back title="Saison prochaine" sub={b ? b.saison : undefined} />
        <LoadState
          isReady={isReady}
          err={err}
          isLoad={isLoad}
          onRetry={() => run()}
          empty={
            <Empty
              icon="calendar-outline"
              title={`Qui reprend en ${b?.saison ?? ''} ?`}
              sub="Chacun répond en un geste : il continue ou non, en loisir ou en compétition, en équipe ou pour dépanner. Tu connais tes effectifs avant l’été."
              action={<Btn label="Demander au club" onPress={() => setEdit(true)} />}
            />
          }
        />
        {!!b && <CampagneSheet visible={isEdit} bilan={b} isLoad={busy === 'ouvrir'} onOpen={open} onClose={() => setEdit(false)} />}
      </Screen>
    );
  }

  const sans = b.resume.sans;
  return (
    <Screen edges={['top', 'bottom']}>
      <Header
        back
        title={`Saison ${b.saison}`}
        sub={fin ? `${c.ouverte ? 'Réponses jusqu’au' : 'Réponses closes depuis le'} ${dayLong(fin, false).toLowerCase()}` : undefined}
      />
      <FlatList
        data={rows}
        keyExtractor={j => String(j.joueur_id)}
        removeClippedSubviews={false}
        keyboardShouldPersistTaps="handled"
        contentContainerStyle={s.list}
        refreshControl={pull(isRefresh, refresh)}
        ListHeaderComponent={
          <View style={s.head}>
            <StatGrid stats={tuiles(b.resume)} />
            {sans > 0 && c.ouverte && (
              <Btn label={`Relancer ${plural(sans, 'licencié')} sans réponse`} isLoad={busy === 'relance'} onPress={remind} />
            )}
            <View style={[gs.row, s.acts]}>
              <Btn label="Date et message" variant="secondary" onPress={() => setEdit(true)} style={gs.fill} />
              <Btn label="Clore" variant="secondary" isLoad={busy === 'clore'} onPress={close} style={gs.fill} />
            </View>
            <ChipBar>
              {VUES.map(v => {
                const n = joueurs.filter(v.is).length;
                return n || v.key === 'tous' ? (
                  <Chip key={v.key} label={`${v.label} ${n}`} isDot={false} isOn={vue === v.key} onPress={() => setVue(v.key)} />
                ) : null;
              })}
            </ChipBar>
            <SearchInput value={q} onChangeText={setQ} placeholder="Chercher un licencié" />
            {vue === 'equipes' && <Text style={[txt.sub, txt.para]}>Du mieux classé au moins bien : de quoi former les équipes. {sourceFFTT(b.maj)}.</Text>}
          </View>
        }
        renderItem={({ item: j, index }) => (
          <View style={edge(index, rows.length)}>
            <PersonRow
              name={`${j.prenom} ${j.nom}`}
              sub={`${ditReprise(j.reponse)}${j.reponse || j.comptes ? '' : ', aucun compte rattaché'}`}
              right={<Text style={[txt.sub, txt.num]}>{vue === 'equipes' ? ptsLabel(j.points) : catLabel(j.categorie)}</Text>}
              onPress={() => setCur(j.joueur_id)}
            />
          </View>
        )}
        ListEmptyComponent={<Text style={txt.sub}>Personne ici.</Text>}
      />
      <CampagneSheet visible={isEdit} bilan={b} isLoad={busy === 'ouvrir'} onOpen={open} onClose={() => setEdit(false)} />
      <Sheet
        visible={!!sel}
        onClose={() => setCur(null)}
        title={sel ? `${sel.prenom} ${sel.nom}` : ''}
        sub={sel?.reponse ? 'Réponse donnée : tu peux la corriger' : 'Il te l’a dit de vive voix ? Note sa réponse'}
      >
        {!!sel && (
          <ScrollView keyboardShouldPersistTaps="handled">
            <ReponseForm
              value={sel.reponse}
              type={sel.type_licence}
              isBureau
              isLoad={busy === String(sel.joueur_id)}
              onSave={async f => (await note(sel.joueur_id, f)) && setCur(null)}
            />
          </ScrollView>
        )}
      </Sheet>
    </Screen>
  );
}

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl * 2 },
  head: { gap: sp.md, marginBottom: sp.lg },
  acts: { gap: sp.sm },
});
