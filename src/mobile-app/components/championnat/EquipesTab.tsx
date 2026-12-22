import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { CalendrierSheet } from '@/components/championnat/CalendrierSheet';
import { EquipeSheet } from '@/components/championnat/EquipeSheet';
import { SyncSheet } from '@/components/championnat/SyncSheet';
import { divLabel } from '@/components/equipes/EquipeCard';
import { Btn } from '@/components/ui/Btn';
import { Empty, Loader } from '@/components/ui/Empty';
import { Group, Row } from '@/components/ui/Group';
import { Segmented } from '@/components/ui/Segmented';
import { sp, txt } from '@/constants/theme';
import { champApi, phaseLabel, useChampionnat, useComptes } from '@/hooks/useEquipes';
import type { EquipeVue, PhaseRef } from '@/types';
import { ask } from '@/utils/ask';
import { plural } from '@/utils/fmt';

type Edit = { e: EquipeVue | null } | null;

export function EquipesTab() {
  const [sel, setSel] = useState<PhaseRef | null>(null);
  const { vue, isReady, err, reload } = useChampionnat(sel?.saison, sel?.phase);
  const { comptes } = useComptes(true);
  const [edit, setEdit] = useState<Edit>(null);
  const [isCal, setCal] = useState(false);
  const [isSync, setSync] = useState(false);

  if (!vue) return !isReady ? <Loader /> : <Empty icon="cloud-offline-outline" title="Chargement impossible" sub={err ?? undefined} />;

  const phase: PhaseRef = { saison: vue.saison, phase: vue.phase };
  const next = Math.max(0, ...vue.equipes.filter(e => e.championnat === 'masculin').map(e => e.numero)) + 1;

  const onCopy = async () => {
    const from = vue.phase === 2 ? 'de la phase 1' : 'de la phase 2 de la saison précédente';
    if (!(await ask('Recopier les équipes ?', `Numéros, divisions, capitaines et effectifs ${from}.`, 'Recopier'))) return;
    if (await champApi.copy(vue.saison, vue.phase)) reload(true);
  };

  const onDelete = async (e: EquipeVue) => {
    if (!(await ask(`Supprimer ${e.nom} ?`, 'Ses rencontres prévues partent avec elle.', 'Supprimer', true))) return;
    if (await champApi.delTeam(e.id)) {
      setEdit(null);
      reload(true);
    }
  };

  return (
    <View style={s.wrap}>
      <Segmented
        opts={[1, 2].map(p => ({ key: String(p), label: phaseLabel(p) }))}
        value={String(vue.phase)}
        onChange={k => setSel({ saison: vue.saison, phase: Number(k) })}
      />
      {vue.equipes.length > 0 && (
        <Group title={`Équipes de la saison ${vue.saison}`} sub="Touche une équipe pour la modifier" isFull>
          {vue.equipes.map(e => (
            <Row
              key={e.id}
              label={e.nom}
              sub={[
                divLabel(e),
                `${e.nb_joueurs} joueurs`,
                e.championnat === 'feminin' && 'féminin',
                e.capitaine ? `capitaine ${e.capitaine.nom}` : 'sans capitaine',
              ]
                .filter(Boolean)
                .join(', ')}
              onPress={() => setEdit({ e })}
            />
          ))}
        </Group>
      )}
      {!vue.equipes.length && (
        <Empty
          icon="people-circle-outline"
          title="Aucune équipe pour cette phase"
          sub="Crée-les une à une, ou recopie celles de la phase précédente."
          action={<Btn label="Recopier la phase précédente" variant="secondary" onPress={onCopy} />}
        />
      )}
      <Group title="Mettre à jour" sub="Fait aussi chaque soir, depuis la FFTT">
        <Row icon="sync-outline" label="Relire les équipes et le calendrier" sub="Depuis la FFTT, avec un aperçu" onPress={() => setSync(true)} />
        <Row icon="add" label="Ajouter une équipe à la main" onPress={() => setEdit({ e: null })} />
        {vue.equipes.length > 0 && (
          <Row icon="document-outline" label="Importer un calendrier" sub="Fichier du comité ou de SPID" onPress={() => setCal(true)} />
        )}
      </Group>
      <Text style={[txt.sub, txt.para]}>
        {plural(vue.journees.length, 'journée')} au calendrier. L’équipe 1 est celle de la plus haute division, et ainsi de
        suite : le brûlage dépend de ces numéros.
      </Text>

      <EquipeSheet
        visible={!!edit}
        e={edit?.e ?? null}
        phase={phase}
        numero={next}
        comptes={comptes}
        onSave={async f => {
          const ok = edit?.e ? await champApi.editTeam(edit.e.id, f) : await champApi.addTeam(f);
          if (ok) reload(true);
          return ok;
        }}
        onDelete={edit?.e ? () => edit.e && onDelete(edit.e) : undefined}
        onClose={() => setEdit(null)}
      />
      <SyncSheet visible={isSync} onDone={() => reload(true)} onClose={() => setSync(false)} />
      <CalendrierSheet visible={isCal} phase={phase} onDone={() => reload(true)} onClose={() => setCal(false)} />
    </View>
  );
}

const s = StyleSheet.create({
  wrap: { gap: sp.xl },
});
