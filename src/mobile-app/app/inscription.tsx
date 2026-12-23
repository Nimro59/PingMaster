import { useRouter } from 'expo-router';
import { useRef } from 'react';
import { KeyboardAvoidingView, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Check } from '@/components/ui/Check';
import { Header } from '@/components/ui/Header';
import { Input } from '@/components/ui/Input';
import { MdpInput } from '@/components/ui/MdpInput';
import { Notice } from '@/components/ui/Notice';
import { Screen } from '@/components/ui/Screen';
import { C, gs, sp, txt } from '@/constants/theme';
import { useAcces } from '@/hooks/useAcces';
import { MIN_MDP } from '@/hooks/useMdp';

const mdpHint = (n: number) =>
  !n ? `${MIN_MDP} caractères au moins, sans ton nom` : n < MIN_MDP ? `Encore ${MIN_MDP - n} caractère${MIN_MDP - n > 1 ? 's' : ''}` : undefined;

export default function Inscription() {
  const router = useRouter();
  const { f, set, send, isLoad, err, errOf, isSame } = useAcces(true);
  const nom = useRef<TextInput>(null);
  const email = useRef<TextInput>(null);
  const mdp = useRef<TextInput>(null);
  const confirm = useRef<TextInput>(null);
  const code = useRef<TextInput>(null);
  const next = (r: typeof nom) => ({ returnKeyType: 'next' as const, submitBehavior: 'submit' as const, onSubmitEditing: () => r.current?.focus() });

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Créer mon compte" />
      <KeyboardAvoidingView style={gs.fill} behavior="padding">
        <ScrollView contentContainerStyle={s.body} keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false}>
          <View style={[gs.row, s.pair]}>
            <Input
              label="Prénom"
              value={f.prenom}
              onChangeText={v => set('prenom', v)}
              err={errOf('prenom')}
              autoCapitalize="words"
              autoComplete="given-name"
              textContentType="givenName"
              maxLength={60}
              wrapStyle={gs.fill}
              {...next(nom)}
            />
            <Input
              ref={nom}
              label="Nom"
              value={f.nom}
              onChangeText={v => set('nom', v)}
              err={errOf('nom')}
              autoCapitalize="words"
              autoComplete="family-name"
              textContentType="familyName"
              maxLength={60}
              wrapStyle={gs.fill}
              {...next(email)}
            />
          </View>
          <Input
            ref={email}
            label="E-mail"
            icon="mail-outline"
            placeholder="prenom.nom@exemple.fr"
            value={f.email}
            onChangeText={v => set('email', v)}
            err={errOf('email')}
            hint="Il te sert à te connecter ; les autres membres ne le voient pas."
            keyboardType="email-address"
            autoCapitalize="none"
            autoCorrect={false}
            autoComplete="email"
            textContentType="emailAddress"
            {...next(mdp)}
          />
          <MdpInput
            ref={mdp}
            label="Mot de passe"
            value={f.mdp}
            onChangeText={v => set('mdp', v)}
            err={errOf('mdp')}
            hint={mdpHint(f.mdp.length)}
            autoComplete="new-password"
            textContentType="newPassword"
            {...next(confirm)}
          />
          <MdpInput
            ref={confirm}
            label="Confirme le mot de passe"
            value={f.confirm}
            onChangeText={v => set('confirm', v)}
            err={errOf('confirm')}
            hint={isSame ? 'Les deux mots de passe sont identiques.' : 'Le même, une deuxième fois'}
            isOk={isSame}
            autoComplete="new-password"
            textContentType="newPassword"
            {...next(code)}
          />
          <Input
            ref={code}
            label="Code du club"
            icon="key-outline"
            value={f.code}
            onChangeText={v => set('code', v)}
            err={errOf('code')}
            hint="Dans le message d’invitation du club, ou auprès du bureau. Il réserve l’application à nos membres."
            autoCapitalize="none"
            autoCorrect={false}
            returnKeyType="done"
          />
          <View style={s.consent}>
            <Check label="J’ai lu la politique de confidentialité" isOn={f.isOk} onPress={() => set('isOk', !f.isOk)} />
            {!!errOf('isOk') && <Text style={[txt.sub, s.err]}>{errOf('isOk')}</Text>}
            <Btn label="Lire la politique" size="sm" variant="ghost" onPress={() => router.push('/confidentialite')} />
          </View>
          {!!err && <Notice text={err} />}
          <Btn label="Créer mon compte" size="lg" isLoad={isLoad} onPress={send} />
          <Text style={[txt.sub, txt.para, s.center]}>Ensuite, tu choisis ton nom dans la liste des licenciés : le bureau valide, et c’est prêt.</Text>
          <View style={s.other}>
            <Text style={txt.sub}>Tu as déjà un compte ?</Text>
            <Btn label="Me connecter" size="sm" variant="ghost" onPress={() => router.replace('/connexion')} />
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { padding: sp.lg, paddingTop: sp.xs, gap: sp.lg },
  pair: { gap: sp.md, alignItems: 'flex-start' },
  consent: { gap: sp.xs, alignItems: 'stretch' },
  err: { color: C.danger, fontWeight: '500', marginLeft: sp.xs },
  center: { textAlign: 'center' },
  other: { alignItems: 'center', gap: sp.xs },
});
