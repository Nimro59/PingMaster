import { StyleSheet, Text, View } from 'react-native';
import { List } from '@/components/ui/Group';
import { gs, sp, tone, txt } from '@/constants/theme';
import type { Accord, ChoixDoubles, DoubleLigne } from '@/types';
import { ecartOf, ensembleLabel } from '@/utils/doubles';
import { accordOf } from '@/utils/jeu';

export type NomDe = (joueurId: number) => string;

export const duo = (paire: number[], nom: NomDe) => paire.map(nom).join(' et ');

// « , mieux que prévu », in the colour of what it says; to end a sentence.
export function Ecart({ x }: { x: DoubleLigne }) {
  const e = ecartOf(x);
  return (
    e && (
      <>
        , <Text style={{ color: tone[e.tone].fg }}>{e.label}</Text>
      </>
    )
  );
}

const PLUS = 'Bien assortis';
const MOINS = 'Moins facile';

const accordTexte = (accords: Accord[]) => {
  const { plus, moins } = accordOf(accords);
  return [plus && `${PLUS} : ${plus}`, moins && `${MOINS} : ${moins}`].filter(Boolean).join('. ');
};

// What the hands and styles of two partners are worth together; nothing as long as they have not said them.
function Accords({ accords }: { accords: Accord[] }) {
  const { plus, moins } = accordOf(accords);
  return (
    <>
      {!!plus && (
        <Text style={txt.sub}>
          <Text style={{ color: tone.success.fg }}>{PLUS}</Text>&nbsp;: {plus}
        </Text>
      )}
      {!!moins && (
        <Text style={txt.sub}>
          <Text style={{ color: tone.danger.fg }}>{MOINS}</Text>&nbsp;: {moins}
        </Text>
      )}
    </>
  );
}

// The pairs of one way to play the doubles, strongest first: chance of each, what its two players did together, and how their
// games match.
export function Paires({ choix, nom }: { choix: ChoixDoubles; nom: NomDe }) {
  return (
    <List isFull>
      {choix.paires.map(p => (
        <View
          key={p.joueurs.join()}
          style={[gs.row, s.paire]}
          accessible
          accessibilityLabel={`${duo(p.joueurs, nom)}, ${p.chance} % de chances. ${[ensembleLabel(p), ecartOf(p)?.label].filter(Boolean).join(', ')}. ${accordTexte(p.accords)}`}
        >
          <View style={gs.fill}>
            <Text style={txt.body}>{duo(p.joueurs, nom)}</Text>
            <Text style={[txt.sub, txt.num]}>
              {ensembleLabel(p)}
              <Ecart x={p} />
            </Text>
            <Accords accords={p.accords} />
          </View>
          <Text style={txt.fig}>{p.chance}&nbsp;%</Text>
        </View>
      ))}
    </List>
  );
}

const s = StyleSheet.create({
  paire: { gap: sp.md, minHeight: 58, paddingHorizontal: sp.lg, paddingVertical: 10 },
});
