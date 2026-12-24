import { StyleSheet, Text, View } from 'react-native';
import { Chip, Chips } from '@/components/ui/Chip';
import { List } from '@/components/ui/Group';
import { sp, txt } from '@/constants/theme';
import type { Jeu, Main, Style } from '@/types';
import { MAIN, STYLE, STYLES_AIDE } from '@/utils/jeu';

const MAINS = Object.keys(MAIN) as Main[];
const STYLES = Object.keys(STYLE) as Style[];

type Fiche = Jeu & { joueur_id: number; prenom: string; nom: string };
type Props<T extends Fiche> = { joueurs: T[]; onSet: (j: T, x: Partial<Jeu>) => void };

// Hand and playing style of each player. A touch answers, a second one on the same answer erases it.
export function JeuChoix<T extends Fiche>({ joueurs, onSet }: Props<T>) {
  return (
    <>
      <List isFull>
        {joueurs.map(j => (
          <View key={j.joueur_id} style={s.line}>
            <Text style={txt.body}>
              {j.prenom} {j.nom}
            </Text>
            <Chips>
              {MAINS.map(m => (
                <Chip key={m} label={MAIN[m]} isDot={false} isFill isOn={j.main === m} onPress={() => onSet(j, { main: j.main === m ? null : m })} />
              ))}
            </Chips>
            <Chips>
              {STYLES.map(x => (
                <Chip key={x} label={STYLE[x]} isDot={false} isFill isOn={j.style === x} onPress={() => onSet(j, { style: j.style === x ? null : x })} />
              ))}
            </Chips>
          </View>
        ))}
      </List>
      <Text style={[txt.sub, txt.para]}>{STYLES_AIDE}</Text>
    </>
  );
}

const s = StyleSheet.create({ line: { gap: sp.sm, padding: sp.lg } });
