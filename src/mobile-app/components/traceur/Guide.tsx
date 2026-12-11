import { Ionicons } from '@expo/vector-icons';
import { StyleSheet, Text, View } from 'react-native';
import { Card } from '@/components/ui/Card';
import { TILE } from '@/components/ui/Group';
import { gs, rad, sp, tone, txt } from '@/constants/theme';
import type { IconName } from '@/types';

const CONSEILS: { icon: IconName; titre: string; texte: string }[] = [
  {
    icon: 'speedometer-outline',
    titre: 'Filme au ralenti',
    texte: 'Mode Ralenti de l’appareil photo, 120 ou 240 images par seconde : plus il y en a, plus la mesure est précise.',
  },
  {
    icon: 'phone-landscape-outline',
    titre: 'Téléphone posé, à l’horizontale',
    texte: 'Sur un pied, une chaise ou une pile de boîtes : il ne doit pas bouger pendant l’échange.',
  },
  {
    icon: 'scan-outline',
    titre: 'De côté, un peu plus haut que la table',
    texte: 'À 2 à 4 m du côté de la table : toute la table dans l’image, avec de la place au-dessus. Évite d’avoir d’autres tables dans le champ.',
  },
  {
    icon: 'sunny-outline',
    titre: 'Une balle bien visible',
    texte: 'Bonne lumière, et pas de mur blanc ni de fenêtre juste derrière la table : la balle doit ressortir.',
  },
  {
    icon: 'cut-outline',
    titre: 'Une vidéo courte',
    texte: '5 à 15 secondes autour de l’échange : coupe-la dans la galerie si besoin.',
  },
  {
    icon: 'shield-checkmark-outline',
    titre: 'Droit à l’image',
    texte: 'Ne filme que des joueurs d’accord, et pour un mineur avec l’accord de ses parents. La vidéo reste sur ton appareil : rien n’est envoyé ni enregistré.',
  },
];

export function Guide() {
  return (
    <View style={s.list}>
      <Text style={[txt.caption, s.cap]}>Bien filmer</Text>
      {CONSEILS.map(c => (
        <Card key={c.titre} style={[gs.row, s.item]}>
          <View style={[gs.center, s.tile]}>
            <Ionicons name={c.icon} size={20} color={tone.accent.fg} />
          </View>
          <View style={[gs.fill, s.txt]}>
            <Text style={txt.body}>{c.titre}</Text>
            <Text style={[txt.sub, txt.para]}>{c.texte}</Text>
          </View>
        </Card>
      ))}
    </View>
  );
}

const s = StyleSheet.create({
  list: { gap: sp.sm },
  cap: { marginLeft: sp.xs },
  item: { gap: sp.md, alignItems: 'flex-start', borderRadius: rad.md },
  txt: { gap: sp.xs },
  tile: { width: TILE, height: TILE, borderRadius: rad.sm, backgroundColor: tone.accent.bg },
});
