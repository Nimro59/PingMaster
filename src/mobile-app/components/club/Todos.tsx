import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Ball } from '@/components/ui/Badge';
import { List, Section } from '@/components/ui/Group';
import { C, gs, sp, txt } from '@/constants/theme';
import type { Accueil } from '@/types';
import { dayNear, plural } from '@/utils/fmt';

type Todo = { key: string; label: string; sub: string; onPress: () => void };

const MAX = 3;

// Home: what waits for an answer from me, nothing else. Empty, the section disappears.
export function Todos({ acc }: { acc: Accueil }) {
  const router = useRouter();
  const [isAll, setAll] = useState(false);
  const a = acc.a_faire;
  const c = acc.convocation;
  const e = acc.entraide;
  const items: (Todo | false)[] = [
    a.convocations > 0 &&
      !!c && {
        key: 'convoc',
        label: `${plural(a.convocations, 'convocation')} à confirmer`,
        sub: 'Le capitaine attend ta réponse',
        onPress: () => router.push({ pathname: '/rencontre/[id]', params: { id: String(c.id) } }),
      },
    !!a.essais && {
      key: 'essais',
      label: `${plural(a.essais, 'visiteur')} à accueillir`,
      sub: a.essais > 1 ? 'Ils viennent essayer aux prochaines séances' : 'Il vient essayer à une prochaine séance',
      onPress: () => router.push('/essais'),
    },
    a.dispos > 0 && {
      key: 'dispos',
      label: `${plural(a.dispos, 'disponibilité')} à donner`,
      sub: 'Pour les journées de championnat',
      onPress: () => router.push('/dispos'),
    },
    !!e && {
      key: 'entraide',
      label: `${e.titre ?? `${dayNear(e.jour)} à domicile`} : ${plural(e.manque, 'coup de main', 'coups de main')} à trouver`,
      sub: e.titre ? 'Qui apporte quoi, qui aide ?' : 'Ouvrir, installer, ranger : qui fait quoi ?',
      onPress: () =>
        router.push({ pathname: '/entraide', params: e.evenement_id ? { evt: String(e.evenement_id) } : { jour: e.jour } }),
    },
    a.agenda > 0 && {
      key: 'agenda',
      label: `${plural(a.agenda, 'réponse attendue', 'réponses attendues')} à l’agenda`,
      sub: 'Dis si tu viens (assemblée, repas, stage…)',
      onPress: () => router.push('/agenda'),
    },
    a.sondages > 0 && {
      key: 'sondages',
      label: a.sondages > 1 ? `${a.sondages} sondages attendent ton avis` : 'Un sondage attend ton avis',
      sub: 'Réponds en un geste',
      onPress: () => router.push('/sondages'),
    },
    a.image > 0 && {
      key: 'image',
      label: 'Droit à l’image à renseigner',
      sub: 'Sans réponse, le club ne publie pas de photo',
      onPress: () => router.push('/compte'),
    },
    a.dossier > 0 && {
      key: 'dossier',
      label: a.dossier > 1 ? `${a.dossier} dossiers d’inscription incomplets` : 'Dossier d’inscription incomplet',
      sub: 'Ce qu’il manque est indiqué dans Mon compte',
      onPress: () => router.push('/compte'),
    },
    a.signalements > 0 && {
      key: 'signalements',
      label: `${plural(a.signalements, 'signalement')} de matériel`,
      sub: 'Table, filet, balles… à prendre en charge',
      onPress: () => router.push('/signalements'),
    },
    !!a.reprise && {
      key: 'reprise',
      label: a.reprise > 1 ? `Saison prochaine : ${a.reprise} réponses à donner` : 'Tu reprends la saison prochaine ?',
      sub: 'Le bureau prépare les équipes et les groupes',
      onPress: () => router.push('/reprise'),
    },
    a.jeu > 0 && {
      key: 'jeu',
      label: a.jeu > 1 ? 'Droitiers ou gauchers ?' : 'Droitier ou gaucher ?',
      sub: 'Pour bien former les doubles',
      onPress: () => router.push('/compte'),
    },
  ];
  const todos = items.filter((x): x is Todo => !!x);
  if (!todos.length) return null;
  const reste = todos.length > MAX + 1 && !isAll ? todos.length - MAX : 0;
  return (
    <Section title="À toi de jouer" more={reste ? { label: `${reste} de plus`, onPress: () => setAll(true) } : undefined}>
      <List isFull>
        {todos.slice(0, reste ? MAX : undefined).map(t => (
          <Pressable
            key={t.key}
            onPress={t.onPress}
            accessibilityRole="button"
            style={({ pressed }) => [gs.row, s.row, pressed && s.pressed]}
          >
            <Ball />
            <View style={gs.fill}>
              <Text style={[txt.body, txt.num]}>{t.label}</Text>
              <Text style={txt.sub}>{t.sub}</Text>
            </View>
            <Ionicons name="chevron-forward" size={18} color={C.textMuted} />
          </Pressable>
        ))}
      </List>
    </Section>
  );
}

const s = StyleSheet.create({
  row: { gap: 14, minHeight: 58, paddingHorizontal: sp.lg, paddingVertical: 10 },
  pressed: { backgroundColor: C.bgElevated },
});
