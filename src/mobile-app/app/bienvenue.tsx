import { useRouter } from 'expo-router';
import { useEffect } from 'react';
import { Image, ScrollView, StyleSheet, Text, View } from 'react-native';
import { InstallCard } from '@/components/club/InstallCard';
import { LiensFFTT } from '@/components/fftt/Liens';
import { Btn } from '@/components/ui/Btn';
import { Screen } from '@/components/ui/Screen';
import { CLUB } from '@/constants/config';
import { rad, sp, txt } from '@/constants/theme';
import { useMajPrete } from '@/hooks/useMaj';
import { useEssaiPage } from '@/hooks/useEssais';
import { useSession } from '@/hooks/useSession';

const LOGO = require('@/assets/icon.png');

// First page without a session: two doors, nothing to guess.
export default function Bienvenue() {
  const router = useRouter();
  const { notice } = useSession();
  const { isPrete, restart } = useMajPrete();
  const { data: essai, run } = useEssaiPage();

  // Shown once the server has answered, and only if the club has opened the page.
  useEffect(() => {
    run(true);
  }, [run]);

  // Nothing is typed here: the new version can take over at once.
  useEffect(() => {
    if (isPrete) restart();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isPrete]);

  // The session of a known member has just ended: straight to the login page, which says why.
  useEffect(() => {
    if (notice) router.push('/connexion');
  }, [notice, router]);

  return (
    <Screen edges={['top', 'bottom']}>
      <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false}>
        <InstallCard />

        <View style={s.brand}>
          <Image source={LOGO} style={s.logo} accessible={false} />
          <Text style={txt.title} accessibilityRole="header">
            PingMaster
          </Text>
          <Text style={[txt.body, s.center]}>L’application du club {CLUB}</Text>
          <Text style={[txt.sub, txt.para, s.center]}>
            Matchs, disponibilités, entraînements, résultats et messages du club, au même endroit.
          </Text>
        </View>

        <View style={s.doors}>
          <Btn label="Créer mon compte" size="lg" onPress={() => router.push('/inscription')} />
          <Text style={[txt.sub, txt.para, s.center]}>
            Première fois ici : il te faut le code du club, donné par le bureau.
          </Text>
          <Btn label="J’ai déjà un compte" size="lg" variant="secondary" onPress={() => router.push('/connexion')} style={s.second} />
        </View>

        {!!essai?.ouvert && (
          <View style={s.doors}>
            <Btn label="Viens essayer" size="lg" variant="secondary" onPress={() => router.push('/essayer')} />
            <Text style={[txt.sub, txt.para, s.center]}>Pas encore au club ? Choisis une séance, sans compte.</Text>
          </View>
        )}

        <View style={s.fftt}>
          <Text style={[txt.sub, s.center]}>Sans compte, tu peux voir le club à la FFTT :</Text>
          <LiensFFTT isCenter />
        </View>
      </ScrollView>
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { flexGrow: 1, justifyContent: 'center', padding: sp.lg, gap: sp.xxl },
  brand: { alignItems: 'center', gap: sp.xs },
  logo: { width: 112, height: 112, borderRadius: rad.lg + sp.sm, marginBottom: sp.md },
  center: { textAlign: 'center' },
  doors: { gap: sp.sm },
  second: { marginTop: sp.md },
  fftt: { gap: sp.md, alignItems: 'center' },
});
