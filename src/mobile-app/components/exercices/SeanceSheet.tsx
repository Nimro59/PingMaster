import { ScrollView, StyleSheet, Text } from 'react-native';
import { Loader } from '@/components/ui/Empty';
import { List, Row } from '@/components/ui/Group';
import { Sheet } from '@/components/ui/Sheet';
import type { Exercice } from '@/constants/exercices';
import { txt } from '@/constants/theme';
import { toLigne } from '@/hooks/useExercices';
import { horaire, seanceApi, seanceDay, seanceNom, useSeances } from '@/hooks/useSeances';
import type { Seance } from '@/types';
import { tell } from '@/utils/ask';
import { dayLong } from '@/utils/fmt';

type Props = { visible: boolean; e: Exercice; onClose: () => void };

// Coach, from a drill: which of the coming sessions it goes into, after what is already there.
export function SeanceSheet({ visible, e, onClose }: Props) {
  return (
    <Sheet visible={visible} onClose={onClose} title="Dans quelle séance ?" sub={e.nom}>
      {visible && <Choix e={e} onClose={onClose} />}
    </Sheet>
  );
}

function Choix({ e, onClose }: Omit<Props, 'visible'>) {
  const { seances, isReady } = useSeances(0, 13);
  const list = seances.filter(s => s.statut !== 'annulee').slice(0, 8);

  const add = async (s: Seance) => {
    if (!(await seanceApi.addExercice(s.id, toLigne(e)))) return;
    onClose();
    tell('Programme', `${e.nom} : ajouté à la séance de ${dayLong(seanceDay(s)).toLowerCase()}.`);
  };

  if (!isReady) return <Loader />;
  if (!list.length) return <Text style={[txt.sub, txt.para]}>Aucune séance dans les deux semaines qui viennent.</Text>;
  return (
    <ScrollView style={st.list}>
      <List isFull>
        {list.map(s => (
          <Row
            key={s.id}
            label={`${dayLong(seanceDay(s))}, ${seanceNom(s)}`}
            sub={[horaire(s), s.programme?.length ? `déjà : ${s.programme.join(', ')}` : null].filter(Boolean).join(', ')}
            right={false}
            onPress={() => add(s)}
          />
        ))}
      </List>
    </ScrollView>
  );
}

const st = StyleSheet.create({ list: { maxHeight: 420 } });
