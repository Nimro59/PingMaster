import { useRouter } from 'expo-router';
import { Linking, ScrollView, StyleSheet, Text } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Header } from '@/components/ui/Header';
import { Notice } from '@/components/ui/Notice';
import { Screen } from '@/components/ui/Screen';
import { WEB_URL } from '@/constants/config';
import { sp, txt } from '@/constants/theme';
import { Guide } from './Guide';

// In the Android app: the analysis needs the browser (it reads the video frame by frame), so it opens there.
export function Traceur() {
  const router = useRouter();
  return (
    <Screen edges={['top', 'bottom']}>
      <Header back={router.canGoBack()} caption="Outil du club" title="Analyse vidéo" />
      <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false}>
        <Text style={[txt.sub, txt.para]}>
          La vitesse de chaque coup, l’effet estimé et les rebonds sur la table, à partir d’une vidéo filmée au ralenti.
        </Text>
        <Notice
          tone="primary"
          icon="globe-outline"
          text="L’analyse s’ouvre dans le navigateur du téléphone : c’est lui qui calcule. La vidéo reste sur ton téléphone, sans compte à connecter."
        />
        <Btn label="Ouvrir l’analyse" icon="open-outline" onPress={() => Linking.openURL(`${WEB_URL}/analyse`)} />
        <Guide />
      </ScrollView>
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl, gap: sp.lg },
});
