import { useEffect, useMemo, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { PersonRow } from '@/components/seance/PersonRow';
import { Badge } from '@/components/ui/Badge';
import { Btn } from '@/components/ui/Btn';
import { Empty, Loader } from '@/components/ui/Empty';
import { Group, Row } from '@/components/ui/Group';
import { Input } from '@/components/ui/Input';
import { Notice } from '@/components/ui/Notice';
import { SearchInput } from '@/components/ui/SearchInput';
import { Sheet } from '@/components/ui/Sheet';
import { Toggle } from '@/components/ui/Toggle';
import { gs, sp, txt } from '@/constants/theme';
import { champApi, useStatuts } from '@/hooks/useEquipes';
import type { StatutJoueur } from '@/types';
import { search } from '@/utils/fmt';

// RGPD: no nationality is stored, only whether the player counts as foreign in team events (RG II.609).
export function StatutsTab() {
  const { statuts, isReady, err, reload } = useStatuts(true);
  const [q, setQ] = useState('');
  const [edit, setEdit] = useState<StatutJoueur | null>(null);
  const marques = useMemo(() => statuts.filter(j => j.etranger || j.mute), [statuts]);
  const hits = useMemo(() => (q.trim() ? search(statuts, q, j => `${j.nom} ${j.prenom}`).slice(0, 20) : marques), [statuts, q, marques]);

  if (!isReady) return <Loader />;
  if (err) return <Empty icon="cloud-offline-outline" title="Chargement impossible" sub={err} />;

  return (
    <View style={s.wrap}>
      <Text style={[txt.sub, txt.para]}>
        Étranger au sens du championnat : ni UE, ni EEE, ni Suisse, ni Royaume-Uni, sauf moins de 18 ans nés en France. Muté :
        pour la saison en cours. Aucune nationalité n’est enregistrée.
      </Text>
      <SearchInput value={q} onChangeText={setQ} placeholder="Rechercher un licencié" />
      {hits.length ? (
        <Group title={q.trim() ? 'Résultats' : `Joueurs marqués · ${marques.length}`}>
          {hits.map(j => (
            <PersonRow
              key={j.joueur_id}
              name={`${j.prenom} ${j.nom}`}
              sub={j.club_quitte ? `Club quitté : ${j.club_quitte}` : undefined}
              onPress={() => setEdit(j)}
              right={
                <View style={[gs.row, s.flags]}>
                  {j.etranger && <Badge label="Étranger" tone="live" />}
                  {j.mute && <Badge label={j.mutation_exceptionnelle ? 'Muté (exc.)' : 'Muté'} tone="accent" />}
                </View>
              }
            />
          ))}
        </Group>
      ) : (
        <Text style={txt.sub}>{q.trim() ? 'Aucun licencié trouvé.' : 'Aucun joueur marqué étranger ou muté.'}</Text>
      )}
      <StatutSheet
        j={edit}
        onSave={async v => {
          const ok = edit ? await champApi.status(edit.joueur_id, v) : false;
          if (ok) reload(true);
          return ok;
        }}
        onClose={() => setEdit(null)}
      />
    </View>
  );
}

type Vals = { etranger: boolean; mute: boolean; mutation_exceptionnelle: boolean; club_quitte: string | null };

// With the FFTT's internal uses, étranger and muté are read from SPID: only the exceptional transfer stays here.
type Envoi = Partial<Vals>;

function StatutSheet({ j, onSave, onClose }: { j: StatutJoueur | null; onSave: (v: Envoi) => Promise<boolean>; onClose: () => void }) {
  const [v, setV] = useState<Vals>({ etranger: false, mute: false, mutation_exceptionnelle: false, club_quitte: null });
  const [isLoad, setLoad] = useState(false);

  useEffect(() => {
    if (j) setV({ etranger: j.etranger, mute: j.mute, mutation_exceptionnelle: j.mutation_exceptionnelle, club_quitte: j.club_quitte });
  }, [j]);

  if (!j) return null;
  const save = async () => {
    setLoad(true);
    const exc = { mutation_exceptionnelle: v.mute && v.mutation_exceptionnelle, club_quitte: v.club_quitte?.trim() || null };
    const ok = await onSave(j.fftt ? exc : { ...v, ...exc });
    setLoad(false);
    if (ok) onClose();
  };

  return (
    <Sheet visible={!!j} onClose={onClose} title={`${j.prenom} ${j.nom}`} sub="Statuts pour le championnat">
      <View style={s.sheet}>
        <Row
          icon="globe-outline"
          t="live"
          label="Compte comme étranger"
          sub="RG II.609"
          right={<Toggle value={v.etranger} onChange={x => setV({ ...v, etranger: x })} label="Étranger" disabled={j.fftt} />}
        />
        <Row
          icon="swap-horizontal-outline"
          t="accent"
          label="Muté cette saison"
          sub="RG II.610 : sans limite par rencontre"
          right={<Toggle value={v.mute} onChange={x => setV({ ...v, mute: x })} label="Muté" disabled={j.fftt} />}
        />
        {j.fftt && <Notice tone="muted" icon="sync-outline" text="Étranger et muté viennent de la FFTT : ils se corrigent dans SPID." />}
        {v.mute && (
          <Row
            icon="alert-circle-outline"
            t="danger"
            label="Mutation exceptionnelle"
            sub="RG II.608.1 : pas dans une poule où joue le club quitté"
            right={
              <Toggle
                value={v.mutation_exceptionnelle}
                onChange={x => setV({ ...v, mutation_exceptionnelle: x })}
                label="Mutation exceptionnelle"
              />
            }
          />
        )}
        {v.mute && (
          <Input
            label="Club quitté"
            placeholder="Nom tel qu’il apparaît au calendrier"
            value={v.club_quitte ?? ''}
            onChangeText={t => setV({ ...v, club_quitte: t })}
            maxLength={60}
          />
        )}
        <Btn label="Enregistrer" icon="checkmark" size="lg" isLoad={isLoad} onPress={save} />
      </View>
    </Sheet>
  );
}

const s = StyleSheet.create({
  wrap: { gap: sp.lg },
  flags: { gap: sp.xs },
  sheet: { gap: sp.lg },
});
