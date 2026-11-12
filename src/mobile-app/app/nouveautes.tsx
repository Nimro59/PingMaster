import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { Items } from '@/components/club/NewsSheet';
import { Card } from '@/components/ui/Card';
import { Header } from '@/components/ui/Header';
import { Screen } from '@/components/ui/Screen';
import { sp, txt } from '@/constants/theme';
import { NOUVEAUTES } from '@/constants/nouveautes';

export default function NouveautesScreen() {
  return (
    <Screen edges={['top', 'bottom']}>
      <Header back caption="PingMaster" title="Nouveautés" />
      <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false}>
        {NOUVEAUTES.map(n => (
          <Card key={n.cle} style={s.card}>
            <View>
              <Text style={txt.h2}>{n.titre}</Text>
              <Text style={[txt.sub, txt.num]}>{n.date}</Text>
            </View>
            <Items n={n} />
          </Card>
        ))}
      </ScrollView>
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl, gap: sp.lg },
  card: { gap: sp.md },
});
