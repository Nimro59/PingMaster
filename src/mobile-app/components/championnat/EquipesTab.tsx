import { useRouter } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { CalendrierSheet } from '@/components/championnat/CalendrierSheet';
import { EquipeSheet } from '@/components/championnat/EquipeSheet';
import { SyncSheet } from '@/components/championnat/SyncSheet';
import { divLabel } from '@/components/equipes/EquipeCard';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Empty, Loader } from '@/components/ui/Empty';
import { Segmented } from '@/components/ui/Segmented';
import { gs, sp, txt } from '@/constants/theme';
import { champApi, phaseLabel, useChampionnat, useComptes } from '@/hooks/useEquipes';
import type { EquipeVue, PhaseRef } from '@/types';
import { ask } from '@/utils/ask';
import { plural } from '@/utils/fmt';

type Edit = { e: EquipeVue | null } | null;

export function EquipesTab() {
  const router = useRouter();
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
        opts={[1, 2].map(p => ({ key: String(p), label: `${phaseLabel(p)} · ${vue.saison}` }))}
        value={String(vue.phase)}
        onChange={k => setSel({ saison: vue.saison, phase: Number(k) })}
      />
      {vue.equipes.map(e => (
        <Card key={e.id} style={s.card}>
          <View style={[gs.row, s.top]}>
            <View style={gs.fill}>
              <Text style={txt.h2}>{e.nom}</Text>
              <Text style={txt.sub}>
                {divLabel(e)} · {e.nb_joueurs} joueurs{e.championnat === 'feminin' ? ' · féminin' : ''}
              </Text>
              <Text style={txt.sub}>Capitaine : {e.capitaine?.nom ?? 'aucun'}</Text>
            </View>
          </View>
          <View style={[gs.row, s.acts]}>
            <Btn label="Modifier" size="sm" variant="secondary" onPress={() => setEdit({ e })} style={gs.fill} />
            <Btn
              label="Effectif et calendrier"
              size="sm"
              variant="secondary"
              onPress={() => router.push({ pathname: '/equipe/[id]', params: { id: String(e.id) } })}
              style={gs.fill}
            />
          </View>
        </Card>
      ))}
      {!vue.equipes.length && (
        <Empty
          icon="people-circle-outline"
          title="Aucune équipe pour cette phase"
          sub="Crée-les une à une, ou recopie celles de la phase précédente."
          action={<Btn label="Recopier la phase précédente" icon="copy-outline" variant="secondary" onPress={onCopy} />}
        />
      )}
      <Btn label="Mettre à jour depuis la FFTT" icon="sync-outline" onPress={() => setSync(true)} />
      <Btn label="Nouvelle équipe" icon="add" variant="secondary" onPress={() => setEdit({ e: null })} />
      {!!vue.equipes.length && (
        <Btn label="Importer le calendrier" icon="cloud-upload-outline" variant="secondary" onPress={() => setCal(true)} />
      )}
      <Text style={txt.sub}>
        {plural(vue.journees.length, 'journée')} au calendrier. Les numéros suivent la hiérarchie du club (1 = la plus haute
        division) : le brûlage en dépend. Équipes et calendrier se mettent aussi à jour chaque soir depuis la FFTT.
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
  wrap: { gap: sp.lg },
  card: { gap: sp.md },
  top: { gap: sp.md },
  acts: { gap: sp.sm },
});
