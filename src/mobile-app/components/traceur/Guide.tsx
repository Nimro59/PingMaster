import { StyleSheet, Text, View } from 'react-native';
import Svg, { Line, Rect } from 'react-native-svg';
import { List, Section } from '@/components/ui/Group';
import { C, sp, txt } from '@/constants/theme';

const CONSEILS = [
  {
    titre: 'Filme au ralenti',
    texte: 'Mode Ralenti de l’appareil photo, 120 ou 240 images par seconde : plus il y en a, plus la mesure est précise.',
  },
  {
    titre: 'De côté, un peu plus haut que la table',
    texte:
      'Face au filet, toute la table dans l’image, avec de la place au-dessus. Depuis un bout de la table, rien ne se mesure. Évite d’avoir d’autres tables dans le champ.',
  },
  {
    titre: 'Téléphone posé, à l’horizontale',
    texte: 'Sur un pied, une chaise ou une pile de boîtes : il ne doit pas bouger pendant l’échange.',
  },
  {
    titre: 'Une balle bien visible',
    texte: 'Bonne lumière, et pas de mur blanc ni de fenêtre juste derrière la table : la balle doit ressortir.',
  },
  {
    titre: 'Une vidéo courte',
    texte: '5 à 15 secondes autour de l’échange : coupe-la dans la galerie si besoin.',
  },
  {
    titre: 'Droit à l’image',
    texte:
      'Ne filme que des joueurs d’accord, et pour un mineur avec l’accord de ses parents. La vidéo reste sur ton appareil : rien n’est envoyé ni enregistré.',
  },
];

// Where to put the phone, seen from above.
function Pose() {
  return (
    <View style={s.pose} accessible accessibilityLabel="Vu de dessus : le téléphone à 2 à 4 mètres du côté de la table, face au filet.">
      <Svg width={220} height={196}>
        <Rect x={30} y={8} width={160} height={89} fill={C.table} stroke={C.white} strokeWidth={2.5} />
        <Line x1={30} y1={52.5} x2={190} y2={52.5} stroke={C.tableSub} strokeWidth={1} opacity={0.7} />
        <Line x1={110} y1={2} x2={110} y2={103} stroke={C.white} strokeWidth={3} />
        <Line x1={106} y1={176} x2={16} y2={100} stroke={C.live} strokeWidth={1.5} strokeDasharray="4 5" />
        <Line x1={114} y1={176} x2={204} y2={100} stroke={C.live} strokeWidth={1.5} strokeDasharray="4 5" />
        <Rect x={92} y={178} width={36} height={12} rx={4} fill={C.live} />
      </Svg>
      <Text style={[txt.sub, s.dist]}>2 à 4 m</Text>
    </View>
  );
}

export function Guide() {
  return (
    <Section title="Bien filmer">
      <Pose />
      <List isFull>
        {CONSEILS.map(c => (
          <View key={c.titre} style={s.item}>
            <Text style={txt.body}>{c.titre}</Text>
            <Text style={[txt.sub, txt.para]}>{c.texte}</Text>
          </View>
        ))}
      </List>
    </Section>
  );
}

const s = StyleSheet.create({
  pose: { alignSelf: 'center', marginVertical: sp.sm },
  dist: { position: 'absolute', top: 132, width: 220, textAlign: 'center' },
  item: { gap: sp.xxs, paddingHorizontal: sp.lg, paddingVertical: sp.md },
});
