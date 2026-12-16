import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { PlayerPicker } from '@/components/club/PlayerPicker';
import { PersonRow } from '@/components/seance/PersonRow';
import { Badge } from '@/components/ui/Badge';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Chip, Chips } from '@/components/ui/Chip';
import { Loader } from '@/components/ui/Empty';
import { Group, Section } from '@/components/ui/Group';
import { sp, txt } from '@/constants/theme';
import { champApi, useOfficiels } from '@/hooks/useEquipes';
import { usePlayers } from '@/hooks/usePlayers';
import type { Joueur, Officiel } from '@/types';
import { ask } from '@/utils/ask';

const GRADES = ['JA1', 'JA2', 'JA3', 'AC', 'AR', 'AN'];

export function OfficielsTab() {
  const { officiels, isReady, reload } = useOfficiels();
  const { list } = usePlayers();
  const [who, setWho] = useState<Joueur | null>(null);
  const [grade, setGrade] = useState('JA1');
  const [key, setKey] = useState(0);
  const [isLoad, setLoad] = useState(false);

  if (!isReady) return <Loader />;

  const add = async () => {
    if (!who) return;
    setLoad(true);
    const ok = await champApi.addOfficiel(who.id, grade);
    setLoad(false);
    if (ok) {
      setWho(null);
      setKey(k => k + 1);
      reload(true);
    }
  };

  const drop = async (o: Officiel) => {
    if (o.id === null || !(await ask('Retirer de la liste ?', `${o.prenom} ${o.nom} · ${o.grade}`, 'Retirer', true))) return;
    if (await champApi.delOfficiel(o.id)) reload(true);
  };
  const parFFTT = officiels.some(o => o.fftt);

  return (
    <View style={s.wrap}>
      {officiels.length ? (
        <Group title={`Officiels du club · ${officiels.length}`}>
          {officiels.map(o => (
            <PersonRow
              key={`${o.joueur_id}-${o.grade}`}
              name={`${o.prenom} ${o.nom}`}
              sub={o.grade.startsWith('JA') ? `Juge-arbitre · ${o.grade}` : `Arbitre · ${o.grade}`}
              right={
                o.id === null ? (
                  <Badge label="FFTT" tone="primary" icon="sync-outline" />
                ) : (
                  <IconBtn icon="trash-outline" size={32} label="Retirer" onPress={() => drop(o)} />
                )
              }
            />
          ))}
        </Group>
      ) : (
        <Text style={txt.sub}>Aucun arbitre ni juge-arbitre enregistré.</Text>
      )}
      <Section title="Ajouter">
        <PlayerPicker data={list} placeholder="Rechercher un licencié" icon="person-add-outline" resetKey={key} onSelect={setWho} />
        <Chips>
          {GRADES.map(g => (
            <Chip key={g} label={g} isDot={false} isOn={grade === g} onPress={() => setGrade(g)} />
          ))}
        </Chips>
        <Btn
          label={who ? `Ajouter ${who.prenom} ${who.nom}` : 'Choisis un licencié'}
          icon="ribbon-outline"
          isLoad={isLoad}
          disabled={!who}
          onPress={add}
        />
      </Section>
      <Text style={txt.sub}>
        Les juges-arbitres (JA) se désignent ensuite sur les rencontres à domicile.
        {parFFTT ? ' Les grades marqués FFTT viennent de SPID et s’y corrigent.' : ''}
      </Text>
    </View>
  );
}

const s = StyleSheet.create({ wrap: { gap: sp.xl } });
