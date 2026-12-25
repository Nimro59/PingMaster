import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { NewTacheSheet, TacheSheet } from '@/components/entraide/TacheSheet';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { List } from '@/components/ui/Group';
import { C, gs, sp, txt } from '@/constants/theme';
import { manqueOf, mienne, useTaches, type Liste } from '@/hooks/useEntraide';
import type { Tache } from '@/types';
import { plural } from '@/utils/fmt';

const nomOf = (i: Tache['inscrits'][number]) => `${i.moi ? 'toi' : i.nom}${i.mot ? ` (${i.mot})` : ''}`;

const quiOf = (t: Tache) => {
  const n = manqueOf(t);
  const noms = t.inscrits.map(nomOf).join(', ');
  if (!noms) return n > 1 ? `Personne pour l’instant, il en faut ${n}` : 'Personne pour l’instant';
  const dit = noms.charAt(0).toUpperCase() + noms.slice(1);
  return n ? `${dit}. Il manque ${plural(n, 'personne')}` : dit;
};

type Props = { liste: Liste; onChange: (l: Liste) => void };

// Who does what: one tap to take a task; « Modifier » on mine (a word, my name off), « … » for whoever runs the list.
export function Taches({ liste, onChange }: Props) {
  const act = useTaches(liste, onChange);
  const [cle, setCle] = useState<string | null>(null);
  const [isNew, setNew] = useState(false);
  const open = liste.taches.find(t => t.cle === cle) ?? null;

  return (
    <View style={s.box}>
      {liste.taches.length > 0 && (
        <List isFull>
          {liste.taches.map(t => {
            const isMine = !!mienne(t);
            return (
              <View key={t.cle} style={[gs.row, s.row]}>
                <View style={gs.fill}>
                  <Text style={txt.body}>{t.libelle}</Text>
                  <Text style={[txt.sub, txt.num, isMine && s.mine]}>{quiOf(t)}</Text>
                </View>
                {isMine ? (
                  <Btn label="Modifier" size="sm" variant="secondary" onPress={() => setCle(t.cle)} />
                ) : (
                  <>
                    {manqueOf(t) > 0 && (
                      <Btn label="Je m’en charge" size="sm" variant="secondary" isLoad={act.busy === t.cle} onPress={() => act.take(t)} />
                    )}
                    {liste.gerer && (
                      <IconBtn icon="ellipsis-horizontal" size={38} label={`Gérer : ${t.libelle}`} onPress={() => setCle(t.cle)} style={s.more} />
                    )}
                  </>
                )}
              </View>
            );
          })}
        </List>
      )}
      {liste.gerer && (
        <Btn label={liste.taches.length ? 'Ajouter une tâche' : 'Faire une liste'} variant="secondary" onPress={() => setNew(true)} />
      )}
      <TacheSheet t={open} liste={liste} act={act} onClose={() => setCle(null)} />
      <NewTacheSheet visible={isNew} liste={liste} isLoad={act.busy === '+'} onAdd={act.add} onClose={() => setNew(false)} />
    </View>
  );
}

const s = StyleSheet.create({
  box: { gap: sp.md },
  row: { gap: sp.sm, minHeight: 62, paddingHorizontal: sp.lg, paddingVertical: 10 },
  more: { marginRight: -sp.sm },
  mine: { color: C.success },
});
