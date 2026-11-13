import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Linking, Platform, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { TILE } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Notice } from '@/components/ui/Notice';
import { Screen } from '@/components/ui/Screen';
import { Segmented, type SegOpt } from '@/components/ui/Segmented';
import { APK_URL, INSTALL_URL } from '@/constants/config';
import { C, gs, rad, sp, tone, txt } from '@/constants/theme';
import type { IconName } from '@/types';
import { shareLink } from '@/utils/ask';
import { isAndroidWeb, isIos, isStandalone, isWeb } from '@/utils/web';

type Os = 'android' | 'iphone' | 'ordi';
type Step = { icon: IconName; title: string; text: string };

const OPTS: SegOpt<Os>[] = [
  { key: 'android', label: 'Android' },
  { key: 'iphone', label: 'iPhone' },
  { key: 'ordi', label: 'Ordinateur' },
];

const COMPTE = 'Créer un compte, avec le code club que te donne le bureau. Choisis ensuite ta fiche licencié : le bureau valide le rattachement.';

const STEPS: Record<Os, Step[]> = {
  android: [
    {
      icon: 'download-outline',
      title: 'Télécharge l’application',
      text: 'Le bouton ci-dessous ouvre PingMaster.apk sur Google Drive : touche « Télécharger », puis « Télécharger quand même » si Drive prévient qu’il ne peut pas analyser le fichier.',
    },
    {
      icon: 'shield-checkmark-outline',
      title: 'Autorise l’installation',
      text: 'Ouvre le fichier téléchargé. Android demande d’autoriser cette source (Chrome ou Fichiers) : Paramètres → « Autoriser cette source », puis reviens en arrière.',
    },
    {
      icon: 'construct-outline',
      title: 'Installe',
      text: 'Touche « Installer ». Si Play Protect affiche « Application non reconnue », choisis « Plus de détails » puis « Installer quand même » : l’application du club n’est pas sur le Play Store.',
    },
    { icon: 'key-outline', title: 'Crée ton compte', text: `Ouvre PingMaster → ${COMPTE}` },
  ],
  iphone: [
    {
      icon: 'compass-outline',
      title: 'Ouvre cette page dans Safari',
      text: 'C’est Safari qui ajoute l’app à l’écran d’accueil avec les notifications.',
    },
    {
      icon: 'share-outline',
      title: 'Ajoute-la à l’écran d’accueil',
      text: 'Bouton Partager (le carré avec une flèche), puis « Sur l’écran d’accueil » → Ajouter. L’icône PingMaster rejoint tes autres apps.',
    },
    {
      icon: 'key-outline',
      title: 'Ouvre l’icône et crée ton compte',
      text: `Depuis l’icône, pas depuis Safari (l’app garde sa propre connexion) : ${COMPTE}`,
    },
    {
      icon: 'notifications-outline',
      title: 'Active les notifications',
      text: 'Réglages → Notifications → Activer. Il faut iOS 16.4 ou plus récent (Réglages de l’iPhone → Général → Informations).',
    },
  ],
  ordi: [
    {
      icon: 'globe-outline',
      title: 'Utilise PingMaster dans le navigateur',
      text: 'Chrome, Edge, Firefox ou Safari : tout y fonctionne, l’import des licenciés compris pour le bureau.',
    },
    {
      icon: 'key-outline',
      title: 'Connecte-toi',
      text: 'Avec le compte créé sur ton téléphone, ou crée-le ici avec le code club que te donne le bureau.',
    },
    {
      icon: 'notifications-outline',
      title: 'Notifications, si tu veux',
      text: 'Pour les recevoir aussi sur l’ordinateur : Réglages → Notifications → Activer.',
    },
  ],
};

const first: Os = isIos ? 'iphone' : isAndroidWeb || Platform.OS === 'android' ? 'android' : 'ordi';

export default function InstallerScreen() {
  const router = useRouter();
  const [os, setOs] = useState<Os>(first);
  const isHere = (os === 'iphone' && isIos) || (os === 'android' && (isAndroidWeb || Platform.OS === 'android'));

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back={router.canGoBack()} caption="Pour tous les membres du club" title="Installer PingMaster" />
      <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false}>
        <Text style={[txt.sub, txt.para]}>
          L’application du club, hors des stores : l’APK pour Android, l’app web pour l’iPhone et l’ordinateur. Même
          compte partout.
        </Text>
        <Segmented opts={OPTS} value={os} onChange={setOs} />

        {!isHere && os !== 'ordi' && (
          <Notice tone="primary" icon="phone-portrait-outline" text={`Sur le téléphone, ouvre ${INSTALL_URL}`} />
        )}

        <View style={s.steps}>
          {STEPS[os].map((st, i) => (
            <Card key={st.title} style={[gs.row, s.step]}>
              <View style={[gs.center, s.tile]}>
                <Ionicons name={st.icon} size={20} color={tone.primary.fg} />
              </View>
              <View style={[gs.fill, s.stepTxt]}>
                <Text style={txt.body}>
                  <Text style={txt.num}>{i + 1}. </Text>
                  {st.title}
                </Text>
                <Text style={[txt.sub, txt.para]}>{st.text}</Text>
              </View>
            </Card>
          ))}
        </View>

        {os === 'android' &&
          (Platform.OS === 'android' ? (
            <Notice tone="success" icon="checkmark-circle-outline" text="PingMaster est déjà installé sur ce téléphone." />
          ) : APK_URL ? (
            <Btn label="Télécharger l’application" icon="download-outline" onPress={() => Linking.openURL(APK_URL)} />
          ) : (
            <Notice tone="live" icon="time-outline" text="Lien de téléchargement bientôt disponible : demande-le au bureau." />
          ))}
        {isWeb && !isStandalone && os !== 'android' && (
          <Btn label="Ouvrir PingMaster" icon="open-outline" onPress={() => router.replace('/')} />
        )}
        <Btn
          label="Partager ce lien"
          icon="share-social-outline"
          variant="secondary"
          onPress={() => shareLink('Installer PingMaster', INSTALL_URL)}
        />
        <Text style={s.foot}>
          Rien à payer, aucune publicité. Le Play Store et l’App Store attendront l’ouverture de PingMaster aux autres clubs.
        </Text>
      </ScrollView>
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl, gap: sp.lg },
  steps: { gap: sp.sm },
  step: { gap: sp.md, alignItems: 'flex-start', borderRadius: rad.md },
  stepTxt: { gap: sp.xs },
  tile: { width: TILE, height: TILE, borderRadius: rad.sm, backgroundColor: tone.primary.bg },
  foot: { color: C.textMuted, fontSize: 12, lineHeight: 18, textAlign: 'center' },
});
