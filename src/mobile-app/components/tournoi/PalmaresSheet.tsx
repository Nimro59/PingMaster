import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Card } from '@/components/ui/Card';
import { Empty, Loader } from '@/components/ui/Empty';
import { List, Section } from '@/components/ui/Group';
import { Sheet } from '@/components/ui/Sheet';
import { C, gs, sp, txt } from '@/constants/theme';
import type { Palmares } from '@/types';
import { dateLabel, placeLabel, whenLabel } from '@/utils/fmt';

type Props = {
  visible: boolean;
  pal: Palmares | null;
  err: string | null;
  onPlayer: (joueurId: number) => void;
  onClose: () => void;
};

export function PalmaresSheet({ visible, pal, err, onPlayer, onClose }: Props) {
  return (
    <Sheet visible={visible} onClose={onClose} title="Palmarès" sub="Tournois internes terminés" full>
      <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false}>
        {!pal ? (
          err ? <Empty icon="cloud-offline-outline" title="Chargement impossible" sub={err} /> : <Loader />
        ) : !pal.tournois.length ? (
          <Empty icon="ribbon-outline" title="Aucun tournoi terminé" sub="Le palmarès se remplit à chaque tournoi." />
        ) : (
          <>
            {!!pal.joueurs.length && (
              <Section title="Joueurs du club">
                <Card pad={0}>
                  <View style={[gs.row, s.row]}>
                    <Text style={[txt.sub, gs.fill]}>Joueur</Text>
                    <Text style={[txt.sub, s.n]}>Titres</Text>
                    <Text style={[txt.sub, s.n]}>Finales</Text>
                    <Text style={[txt.sub, s.n]}>Podiums</Text>
                  </View>
                  {pal.joueurs.map(j => (
                    <Pressable
                      key={j.joueur_id}
                      onPress={() => onPlayer(j.joueur_id)}
                      accessibilityRole="button"
                      style={({ pressed }) => [gs.row, s.row, s.sep, pressed && s.pressed]}
                    >
                      <Text style={[txt.body, gs.fill]} numberOfLines={1}>
                        {j.nom}
                      </Text>
                      <Text style={[txt.h3, txt.num, s.n, j.titres > 0 && s.gold]}>{j.titres}</Text>
                      <Text style={[txt.body, txt.num, s.n]}>{j.finales}</Text>
                      <Text style={[txt.body, txt.num, s.n]}>{j.podiums}</Text>
                    </Pressable>
                  ))}
                </Card>
              </Section>
            )}
            <Section title="Historique">
              <List isFull>
                {pal.tournois.map(t => (
                  <View key={t.id} style={s.tournoi}>
                    <Text style={txt.h3}>{t.nom}</Text>
                    <Text style={[txt.sub, txt.num]}>{whenLabel(t.jour) ?? dateLabel(t.date)}</Text>
                    <Text style={[txt.body, txt.num]}>{t.podium.map(p => `${placeLabel(p.place)} ${p.nom}`).join(', ')}</Text>
                  </View>
                ))}
              </List>
            </Section>
          </>
        )}
      </ScrollView>
    </Sheet>
  );
}

const s = StyleSheet.create({
  body: { gap: sp.xl, paddingBottom: sp.lg },
  row: { gap: sp.sm, minHeight: 44, paddingHorizontal: sp.lg },
  sep: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: C.border },
  pressed: { backgroundColor: C.bgElevated },
  n: { width: 56, textAlign: 'center' },
  gold: { color: C.live },
  tournoi: { gap: sp.xxs, paddingHorizontal: sp.lg, paddingVertical: sp.md },
});
