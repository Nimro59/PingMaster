import { useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { KeyboardAvoidingView, ScrollView, StyleSheet } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Header } from '@/components/ui/Header';
import { MdpInput } from '@/components/ui/MdpInput';
import { Notice } from '@/components/ui/Notice';
import { Screen } from '@/components/ui/Screen';
import { gs, sp } from '@/constants/theme';
import { MIN_MDP, useMdp } from '@/hooks/useMdp';
import { useSession } from '@/hooks/useSession';
import { tell } from '@/utils/ask';

export default function MdpScreen() {
  const router = useRouter();
  const { moi, logout } = useSession();
  const { isLoad, err, save } = useMdp();
  const [isForced] = useState(() => !!moi?.doit_changer_mdp);
  const [ancien, setAncien] = useState('');
  const [nouveau, setNouveau] = useState('');
  const [confirm, setConfirm] = useState('');

  const isMdp = !!moi?.doit_changer_mdp;
  const canSub = !!ancien && nouveau.length >= MIN_MDP && !!confirm;

  useEffect(() => {
    if (isForced && !isMdp) router.replace('/');
  }, [isForced, isMdp, router]);

  const onSub = async () => {
    if (!(await save(ancien, nouveau, confirm)) || isForced) return;
    tell('Mot de passe modifié','Tes autres appareils ont été déconnectés.');
    router.back();
  };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header
        back={!isForced}
        caption="Sécurité"
        title={isForced ? 'Nouveau mot de passe' : 'Mot de passe'}
      />
      <KeyboardAvoidingView style={gs.fill} behavior="padding">
        <ScrollView contentContainerStyle={s.body} keyboardShouldPersistTaps="handled">
          {isForced && (
            <Notice
              tone="primary"
              icon="key-outline"
              text="Tu t’es connecté avec un mot de passe temporaire. Choisis ton propre mot de passe pour continuer."
            />
          )}
          <MdpInput
            label={isForced ? 'Mot de passe temporaire' : 'Mot de passe actuel'}
            value={ancien}
            onChangeText={setAncien}
            autoComplete="current-password"
            textContentType="password"
          />
          <MdpInput
            label="Nouveau mot de passe"
            value={nouveau}
            onChangeText={setNouveau}
            autoComplete="new-password"
            textContentType="newPassword"
            hint={`${MIN_MDP} caractères minimum`}
          />
          <MdpInput
            label="Confirmation"
            value={confirm}
            onChangeText={setConfirm}
            autoComplete="new-password"
            textContentType="newPassword"
            returnKeyType="go"
            onSubmitEditing={canSub ? onSub : undefined}
          />
          {!!err && <Notice text={err} />}
          <Btn label="Enregistrer" icon="checkmark" size="lg" isLoad={isLoad} disabled={!canSub} onPress={onSub} />
          {isForced && <Btn label="Se déconnecter" icon="log-out-outline" variant="ghost" onPress={logout} />}
        </ScrollView>
      </KeyboardAvoidingView>
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { padding: sp.lg, paddingTop: sp.xs, gap: sp.lg },
});
