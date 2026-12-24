import { useRouter } from 'expo-router';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';
import { List, Section } from '@/components/ui/Group';
import { C, gs, sp, txt } from '@/constants/theme';
import { useRecherche } from '@/hooks/useCanaux';
import { useSession } from '@/hooks/useSession';
import { nomEquipe, quandCourt } from '@/utils/fmt';

type Props = { q: string; canal?: number };

// Messages found by their words; each opens its conversation there.
export function Resultats({ q, canal }: Props) {
  const router = useRouter();
  const { moi } = useSession();
  const { isOn, trouves, isLoad } = useRecherche(q, canal);
  if (!isOn) return null;
  return (
    <Section title="Messages">
      {trouves.length ? (
        <List isFull>
          {trouves.map(m => (
            <Pressable
              key={m.id}
              onPress={() => router.push({ pathname: '/canal/[id]', params: { id: String(m.canal.id), m: String(m.id) } })}
              accessibilityRole="button"
              style={({ pressed }) => [s.row, pressed && s.pressed]}
            >
              <View style={[gs.row, s.top]}>
                <Text style={[txt.caption, gs.fill]} numberOfLines={1}>
                  {[m.auteur_id === moi?.id ? 'Toi' : m.auteur, canal ? null : nomEquipe(m.canal.nom)].filter(Boolean).join(', ')}
                </Text>
                <Text style={[txt.sub, txt.num]}>{quandCourt(m.date)}</Text>
              </View>
              <Text style={txt.body} numberOfLines={3}>
                {m.contenu}
              </Text>
            </Pressable>
          ))}
        </List>
      ) : isLoad ? (
        <ActivityIndicator color={C.primary} />
      ) : (
        <Text style={txt.sub}>Aucun message avec ces mots.</Text>
      )}
    </Section>
  );
}

const s = StyleSheet.create({
  row: { gap: sp.xs, paddingHorizontal: sp.lg, paddingVertical: sp.md },
  top: { gap: sp.sm },
  pressed: { backgroundColor: C.bgElevated },
});
