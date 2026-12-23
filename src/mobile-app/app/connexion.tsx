import { useRouter } from 'expo-router';
import { useRef } from 'react';
import { KeyboardAvoidingView, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Fold } from '@/components/ui/Fold';
import { List } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Input } from '@/components/ui/Input';
import { MdpInput } from '@/components/ui/MdpInput';
import { Notice } from '@/components/ui/Notice';
import { Screen } from '@/components/ui/Screen';
import { gs, sp, txt } from '@/constants/theme';
import { useAcces } from '@/hooks/useAcces';
import { useSession } from '@/hooks/useSession';

export default function Connexion() {
  const router = useRouter();
  const { notice } = useSession();
  const { f, set, send, isLoad, err, errOf } = useAcces(false);
  const mdp = useRef<TextInput>(null);
  const msg = err ?? notice;

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Me connecter" />
      <KeyboardAvoidingView style={gs.fill} behavior="padding">
        <ScrollView contentContainerStyle={s.body} keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false}>
          <Input
            label="E-mail"
            icon="mail-outline"
            placeholder="prenom.nom@exemple.fr"
            value={f.email}
            onChangeText={v => set('email', v)}
            err={errOf('email')}
            keyboardType="email-address"
            autoCapitalize="none"
            autoCorrect={false}
            autoComplete="email"
            textContentType="username"
            returnKeyType="next"
            submitBehavior="submit"
            onSubmitEditing={() => mdp.current?.focus()}
          />
          <MdpInput
            ref={mdp}
            label="Mot de passe"
            value={f.mdp}
            onChangeText={v => set('mdp', v)}
            err={errOf('mdp')}
            autoComplete="current-password"
            textContentType="password"
            returnKeyType="go"
            onSubmitEditing={send}
          />
          {!!msg && <Notice text={msg} tone={err ? 'danger' : 'live'} />}
          <Btn label="Me connecter" size="lg" isLoad={isLoad} onPress={send} />
          <List isFull>
            <Fold title="Mot de passe oublié ?">
              <Text style={[txt.sub, txt.para]}>
                Préviens le bureau : un administrateur du club te donne un mot de passe temporaire, valable 72 heures. À ta
                connexion, l’application t’en fait choisir un nouveau.
              </Text>
            </Fold>
          </List>
          <View style={s.other}>
            <Text style={txt.sub}>Pas encore de compte ?</Text>
            <Btn label="Créer mon compte" size="sm" variant="ghost" onPress={() => router.replace('/inscription')} />
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { padding: sp.lg, paddingTop: sp.xs, gap: sp.lg },
  other: { alignItems: 'center', gap: sp.xs },
});
