import { StyleSheet, Text, View } from 'react-native';
import { List } from '@/components/ui/Group';
import { gs, sp, tone, txt } from '@/constants/theme';
import type { ChoixDoubles, DoubleLigne } from '@/types';
import { ecartOf, ensembleLabel } from '@/utils/doubles';
import { accordLabel } from '@/utils/jeu';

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

const ASSORTIS = 'Bien assortis';

// The pairs of one way to play the doubles, strongest first: chance of each, what its two players did together, and what goes
// well in their games: a landmark only, its weight in the ranking is shown nowhere.
export function Paires({ choix, nom }: { choix: ChoixDoubles; nom: NomDe }) {
  return (
    <List isFull>
      {choix.paires.map(p => {
        const accord = accordLabel(p.accords);
        const dit = [`${duo(p.joueurs, nom)}, ${p.chance} % de chances`, [ensembleLabel(p), ecartOf(p)?.label].filter(Boolean).join(', ')];
        return (
          <View
            key={p.joueurs.join()}
            style={[gs.row, s.paire]}
            accessible
            accessibilityLabel={[...dit, accord && `${ASSORTIS} : ${accord}`].filter(Boolean).join('. ')}
          >
            <View style={gs.fill}>
              <Text style={txt.body}>{duo(p.joueurs, nom)}</Text>
              <Text style={[txt.sub, txt.num]}>
                {ensembleLabel(p)}
                <Ecart x={p} />
              </Text>
              {!!accord && (
                <Text style={txt.sub}>
                  <Text style={{ color: tone.success.fg }}>{ASSORTIS}</Text>&nbsp;: {accord}
                </Text>
              )}
            </View>
            <Text style={txt.fig}>{p.chance}&nbsp;%</Text>
          </View>
        );
      })}
    </List>
  );
}

const s = StyleSheet.create({
  paire: { gap: sp.md, minHeight: 58, paddingHorizontal: sp.lg, paddingVertical: 10 },
});
