import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { KeyboardAvoidingView, ScrollView, StyleSheet, Text, View } from 'react-native';
import Animated, { FadeIn } from 'react-native-reanimated';
import { Btn } from '@/components/ui/Btn';
import { Input } from '@/components/ui/Input';
import { MdpInput } from '@/components/ui/MdpInput';
import { Notice } from '@/components/ui/Notice';
import { Screen } from '@/components/ui/Screen';
import { Segmented, type SegOpt } from '@/components/ui/Segmented';
import { Toggle } from '@/components/ui/Toggle';
import { InstallCard } from '@/components/club/InstallCard';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import { MIN_MDP } from '@/hooks/useMdp';
import { useSession } from '@/hooks/useSession';
import { useSubmit } from '@/hooks/useSubmit';

type Mode = 'login' | 'signup';

const MODES: SegOpt<Mode>[] = [
  { key: 'login', label: 'Connexion' },
  { key: 'signup', label: 'Inscription' },
];

export default function Bienvenue() {
  const router = useRouter();
  const { login, register, notice } = useSession();
  const { isLoad, err, setErr, run } = useSubmit();
  const [mode, setMode] = useState<Mode>('login');
  const [email, setEmail] = useState('');
  const [mdp, setMdp] = useState('');
  const [prenom, setPrenom] = useState('');
  const [nom, setNom] = useState('');
  const [code, setCode] = useState('');
  const [isOk, setOk] = useState(false);

  const isLogin = mode === 'login';
  const canSub = isLogin
    ? !!email.trim() && !!mdp
    : !!prenom.trim() && !!nom.trim() && !!email.trim() && mdp.length >= MIN_MDP && isOk;

  const onMode = (m: Mode) => {
    setMode(m);
    setErr(null);
  };

  const onSub = () =>
    run(async () => {
      if (isLogin) return login(email, mdp);
      await register({
        email,
        mdp,
        prenom: prenom.trim(),
        nom: nom.trim(),
        code_club: code.trim(),
        consentement: isOk,
      });
    });

  const msg = err ?? (isLogin ? notice : null);

  return (
    <Screen edges={['top', 'bottom']}>
      <KeyboardAvoidingView style={gs.fill} behavior="padding">
        <ScrollView
          contentContainerStyle={s.body}
          keyboardShouldPersistTaps="handled"
          showsVerticalScrollIndicator={false}
        >
          <View style={s.brand}>
            <View style={[gs.center, s.logo]}>
              <Ionicons name="tennisball" size={36} color={C.primary} />
            </View>
            <Text style={txt.title}>PingMaster</Text>
            <Text style={[txt.sub, txt.para, s.tag]}>
              Entraînements, compétitions et vie du club, réunis dans une seule application.
            </Text>
          </View>

          <InstallCard />

          <Segmented opts={MODES} value={mode} onChange={onMode} />

          <Animated.View key={mode} entering={FadeIn.duration(180)} style={s.form}>
            {!isLogin && (
              <View style={[gs.row, s.pair]}>
                <Input
                  label="Prénom"
                  value={prenom}
                  onChangeText={setPrenom}
                  autoCapitalize="words"
                  autoComplete="given-name"
                  textContentType="givenName"
                  maxLength={60}
                  wrapStyle={gs.fill}
                />
                <Input
                  label="Nom"
                  value={nom}
                  onChangeText={setNom}
                  autoCapitalize="words"
                  autoComplete="family-name"
                  textContentType="familyName"
                  maxLength={60}
                  wrapStyle={gs.fill}
                />
              </View>
            )}
            <Input
              label="E-mail"
              icon="mail-outline"
              placeholder="prenom.nom@exemple.fr"
              value={email}
              onChangeText={setEmail}
              keyboardType="email-address"
              autoCapitalize="none"
              autoCorrect={false}
              autoComplete="email"
              textContentType={isLogin ? 'username' : 'emailAddress'}
            />
            <MdpInput
              label="Mot de passe"
              value={mdp}
              onChangeText={setMdp}
              autoComplete={isLogin ? 'current-password' : 'new-password'}
              textContentType={isLogin ? 'password' : 'newPassword'}
              hint={isLogin ? undefined : `${MIN_MDP} caractères minimum`}
              returnKeyType={isLogin ? 'go' : 'next'}
              onSubmitEditing={isLogin && canSub ? onSub : undefined}
            />
            {!isLogin && (
              <>
                <Input
                  label="Code club"
                  icon="key-outline"
                  value={code}
                  onChangeText={setCode}
                  autoCapitalize="none"
                  autoCorrect={false}
                  hint="Demande-le au bureau du club"
                />
                <View style={[gs.row, s.consent]}>
                  <Toggle value={isOk} onChange={setOk} label="J’ai lu la politique de confidentialité" />
                  <Text style={[txt.sub, gs.fill]}>
                    J’ai lu la{' '}
                    <Text style={s.link} accessibilityRole="link" onPress={() => router.push('/confidentialite')}>
                      politique de confidentialité
                    </Text>
                  </Text>
                </View>
              </>
            )}
          </Animated.View>

          {!!msg && <Notice text={msg} tone={err ? 'danger' : 'live'} />}

          <Btn
            label={isLogin ? 'Se connecter' : 'Créer mon compte'}
            icon={isLogin ? 'log-in-outline' : 'person-add-outline'}
            size="lg"
            isLoad={isLoad}
            disabled={!canSub}
            onPress={onSub}
          />
          <Text style={[txt.sub, txt.para, s.help]}>
            {isLogin
              ? 'Mot de passe oublié ? Demande à un administrateur du club un mot de passe temporaire (valable 72 heures).'
              : 'Ton compte sera rattaché au club. Tu pourras ensuite le relier à ta licence.'}
          </Text>
          <Text style={[s.link, s.help]} accessibilityRole="link" onPress={() => router.push('/public/joueurs')}>
            Voir les joueurs du club et leurs points FFTT
          </Text>
          <Text style={[s.link, s.help]} accessibilityRole="link" onPress={() => router.push('/public/equipes')}>
            Voir les équipes du club, leurs poules et leurs résultats
          </Text>
          <Text style={[s.link, s.help]} accessibilityRole="link" onPress={() => router.push('/public/criterium')}>
            Voir le critérium fédéral des joueurs du club
          </Text>
        </ScrollView>
      </KeyboardAvoidingView>
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { flexGrow: 1, justifyContent: 'center', padding: sp.lg, gap: sp.lg },
  brand: { alignItems: 'center', gap: sp.sm, marginBottom: sp.sm },
  logo: {
    width: 72,
    height: 72,
    borderRadius: rad.lg,
    backgroundColor: C.primaryMuted,
    borderWidth: 1,
    borderColor: C.border,
    marginBottom: sp.xs,
  },
  tag: { textAlign: 'center', paddingHorizontal: sp.lg },
  form: { gap: sp.lg },
  pair: { gap: sp.md, alignItems: 'flex-start' },
  consent: { gap: sp.md },
  link: { color: C.primary, fontWeight: '700' },
  help: { textAlign: 'center' },
});
