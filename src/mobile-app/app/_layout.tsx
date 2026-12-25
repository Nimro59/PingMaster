import { DarkTheme, ThemeProvider } from '@react-navigation/native';
import { useFonts } from 'expo-font';
import * as NavigationBar from 'expo-navigation-bar';
import { Stack, usePathname, useRouter } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { useEffect } from 'react';
import { Platform, StyleSheet, View, useWindowDimensions } from 'react-native';
import 'react-native-reanimated';
import { Btn } from '@/components/ui/Btn';
import { Empty, Loader } from '@/components/ui/Empty';
import { C, FONTS } from '@/constants/theme';
import { usePush } from '@/hooks/usePush';
import { SessionProvider, useSession } from '@/hooks/useSession';
import { isWeb } from '@/utils/web';

export const unstable_settings = {
  anchor: '(tabs)',
};

// Pages open to everyone show at once, without waiting for the server to wake up (/public: FFTT pages, no account).
const PUBLIC = ['/installer', '/analyse', '/confidentialite', '/essayer', '/public'];
const isPublic = (path: string) => PUBLIC.some(p => path === p || path.startsWith(`${p}/`));

const navTheme = {
  ...DarkTheme,
  colors: {
    ...DarkTheme.colors,
    primary: C.primary,
    background: C.bgMain,
    card: C.bgMain,
    text: C.textMain,
    border: C.divider,
    notification: C.danger,
  },
};

export default function RootLayout() {
  useEffect(() => {
    if (Platform.OS !== 'android') return;
    NavigationBar.setVisibilityAsync('hidden');
    NavigationBar.setBehaviorAsync('overlay-swipe');
    NavigationBar.setBackgroundColorAsync('#ffffff00');
  }, []);

  // On a computer, the phone layout stays a centred column instead of stretching across the screen.
  const { width } = useWindowDimensions();
  const isWide = isWeb && width > 720;

  // Shipped with the app: a few milliseconds. Without them, the system font takes over.
  const [isFont, fontErr] = useFonts(FONTS);
  if (!isFont && !fontErr && !isWeb) return <View style={s.shell} />;

  return (
    <SessionProvider>
      <ThemeProvider value={navTheme}>
        <View style={s.shell}>
          <View style={[s.shell, isWide && s.wide]}>
            <RootStack />
          </View>
        </View>
        <StatusBar style="light" />
      </ThemeProvider>
    </SessionProvider>
  );
}

function RootStack() {
  const router = useRouter();
  const path = usePathname();
  const { moi, isReady, isFirst, isAuth, isNew, err, refresh, clearNew } = useSession();
  const isMdp = !!moi?.doit_changer_mdp;
  usePush();

  // The new account only becomes reachable once the guards re-render, so the redirect lives here.
  useEffect(() => {
    if (!isAuth || !isNew) return;
    clearNew();
    router.push('/qui');
  }, [isAuth, isNew, clearNew, router]);

  if (!isReady && !isPublic(path)) {
    return (
      <View style={s.boot}>
        {err ? (
          <Empty
            icon="cloud-offline-outline"
            title="Serveur injoignable"
            sub={err}
            action={<Btn label="Réessayer" variant="secondary" onPress={refresh} />}
          />
        ) : (
          <Loader label={isFirst ? 'Préparation de PingMaster, quelques secondes…' : 'Connexion au club…'} />
        )}
      </View>
    );
  }

  return (
    <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: C.bgMain } }}>
      <Stack.Protected guard={isAuth && !isMdp}>
        <Stack.Screen name="(tabs)" />
        <Stack.Screen name="modal" options={{ presentation: 'modal' }} />
        <Stack.Screen name="actus" />
        <Stack.Screen name="agenda" />
        <Stack.Screen name="chat" />
        <Stack.Screen name="canal/[id]" />
        <Stack.Screen name="canal/infos/[id]" />
        <Stack.Screen name="annuaire" />
        <Stack.Screen name="documents" />
        <Stack.Screen name="dossiers" />
        <Stack.Screen name="joueur/[id]" />
        <Stack.Screen name="tenues" />
        <Stack.Screen name="studio" />
        <Stack.Screen name="sondages" />
        <Stack.Screen name="signalements" />
        <Stack.Screen name="nouveautes" />
        <Stack.Screen name="scoreboard" />
        <Stack.Screen name="qui" />
        <Stack.Screen name="compte" />
        <Stack.Screen name="reglages" />
        <Stack.Screen name="admin" />
        <Stack.Screen name="securite" />
        <Stack.Screen name="notifications" />
        <Stack.Screen name="seance/[id]" />
        <Stack.Screen name="groupes" />
        <Stack.Screen name="assiduite" />
        <Stack.Screen name="tournoi" />
        <Stack.Screen name="tournoi/[id]" />
        <Stack.Screen name="equipe/[id]" />
        <Stack.Screen name="rencontre/[id]" />
        <Stack.Screen name="compo/[id]" />
        <Stack.Screen name="dispos" />
        <Stack.Screen name="championnat" />
        <Stack.Screen name="brulage" />
        <Stack.Screen name="disponibles" />
        <Stack.Screen name="prevision" />
        <Stack.Screen name="doubles" />
        <Stack.Screen name="entraide" />
        <Stack.Screen name="reprise" />
        <Stack.Screen name="saison" />
        <Stack.Screen name="essais" />
        <Stack.Screen name="bilan" />
        <Stack.Screen name="seance/programme/[id]" />
        <Stack.Screen name="exercices/index" />
        <Stack.Screen name="exercices/[cle]" />
        <Stack.Screen name="carnet/index" />
        <Stack.Screen name="carnet/[id]" />
      </Stack.Protected>
      <Stack.Protected guard={isAuth}>
        <Stack.Screen name="mdp" />
      </Stack.Protected>
      <Stack.Protected guard={!isAuth}>
        <Stack.Screen name="bienvenue" />
        <Stack.Screen name="connexion" />
        <Stack.Screen name="inscription" />
      </Stack.Protected>
      <Stack.Screen name="confidentialite" />
      <Stack.Screen name="installer" />
      <Stack.Screen name="analyse" />
      <Stack.Screen name="essayer" />
      <Stack.Screen name="public/club" />
      <Stack.Screen name="public/joueurs" />
      <Stack.Screen name="public/joueur/[id]" />
      <Stack.Screen name="public/equipes" />
      <Stack.Screen name="public/equipe/[id]" />
      <Stack.Screen name="public/adversaire/[id]" />
      <Stack.Screen name="public/bilan" />
      <Stack.Screen name="public/doubles" />
      <Stack.Screen name="public/duel" />
      <Stack.Screen name="public/rencontre/[id]" />
      <Stack.Screen name="public/criterium" />
      <Stack.Screen name="public/criterium/[id]" />
      <Stack.Screen name="public/criterium/division/[id]" />
    </Stack>
  );
}

const s = StyleSheet.create({
  boot: { flex: 1, justifyContent: 'center', backgroundColor: C.bgMain },
  shell: { flex: 1, backgroundColor: C.bgMain },
  wide: { width: '100%', maxWidth: 520, alignSelf: 'center', borderLeftWidth: 1, borderRightWidth: 1, borderColor: C.divider },
});
