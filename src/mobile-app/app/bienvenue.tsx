import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Image, KeyboardAvoidingView, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Input } from '@/components/ui/Input';
import { MdpInput } from '@/components/ui/MdpInput';
import { Notice } from '@/components/ui/Notice';
import { Screen } from '@/components/ui/Screen';
import { TableSwitch } from '@/components/ui/TableSwitch';
import { Toggle } from '@/components/ui/Toggle';
import { InstallCard } from '@/components/club/InstallCard';
import { LiensFFTT } from '@/components/fftt/Liens';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import { MIN_MDP } from '@/hooks/useMdp';
import { useSession } from '@/hooks/useSession';
import { useSubmit } from '@/hooks/useSubmit';

type Mode = 'login' | 'signup';

const MODES = [
  { key: 'login', label: 'J’ai un compte', sub: 'Me connecter' },
  { key: 'signup', label: 'Je m’inscris', sub: 'Avec le code du club' },
] satisfies [{ key: Mode; label: string; sub: string }, { key: Mode; label: string; sub: string }];

const LOGO = require('@/assets/icon.png');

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
          <View style={[gs.row, s.brand]}>
            <Image source={LOGO} style={s.logo} accessible={false} />
            <View style={gs.fill}>
              <Text style={txt.title} accessibilityRole="header">
                PingMaster
              </Text>
              <Text style={txt.sub}>Les matchs, les entraînements et la vie du club</Text>
            </View>
          </View>

          <InstallCard />

          <TableSwitch opts={MODES} value={mode} onChange={onMode} />

          <View style={s.form}>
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
          </View>

          {!!msg && <Notice text={msg} tone={err ? 'danger' : 'live'} />}

          <Btn
            label={isLogin ? 'Se connecter' : 'Créer mon compte'}
            size="lg"
            isLoad={isLoad}
            disabled={!canSub}
            onPress={onSub}
          />
          <Text style={[txt.sub, txt.para, s.help]}>
            {isLogin
              ? 'Mot de passe oublié ? Un administrateur du club peut t’en donner un temporaire, valable 72 heures.'
              : 'Ton compte sera rattaché au club. Tu pourras ensuite le relier à ta licence.'}
          </Text>
          <View style={s.fftt}>
            <Text style={[txt.sub, s.help]}>Sans compte, tu peux voir le club à la FFTT :</Text>
            <LiensFFTT isCenter />
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { flexGrow: 1, justifyContent: 'center', padding: sp.lg, gap: sp.lg },
  brand: { gap: sp.md },
  logo: { width: 68, height: 68, borderRadius: rad.lg },
  form: { gap: sp.lg },
  pair: { gap: sp.md, alignItems: 'flex-start' },
  consent: { gap: sp.md },
  link: { color: C.primary, fontWeight: '600' },
  help: { textAlign: 'center' },
  fftt: { gap: sp.md, alignItems: 'center', marginTop: sp.sm },
});
