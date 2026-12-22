import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Linking, Platform, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Fold } from '@/components/ui/Fold';
import { List } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Notice } from '@/components/ui/Notice';
import { Screen } from '@/components/ui/Screen';
import { Segmented, type SegOpt } from '@/components/ui/Segmented';
import { APK_SHA256, APK_URL, INSTALL_URL } from '@/constants/config';
import { C, gs, sp, txt } from '@/constants/theme';
import { useHome } from '@/hooks/useSession';
import { shareLink } from '@/utils/ask';
import { isAndroidWeb, isIos, isStandalone, isWeb } from '@/utils/web';

type Os = 'android' | 'iphone' | 'ordi';
type Step = { title: string; text: string };

const OPTS: SegOpt<Os>[] = [
  { key: 'android', label: 'Android' },
  { key: 'iphone', label: 'iPhone' },
  { key: 'ordi', label: 'Ordinateur' },
];

const COMPTE =
  'inscris-toi avec le code club que te donne le bureau. Choisis ensuite ta fiche licencié : le bureau valide le rattachement.';

const STEPS: Record<Os, Step[]> = {
  android: [
    {
      title: 'Télécharge l’application',
      text: 'Le bouton ci-dessous ouvre PingMaster.apk sur Google Drive : touche « Télécharger », puis « Télécharger quand même » si Drive prévient qu’il ne peut pas analyser le fichier.',
    },
    {
      title: 'Autorise l’installation',
      text: 'Ouvre le fichier téléchargé. Android demande d’autoriser cette source (Chrome ou Fichiers) : dans Paramètres, coche « Autoriser cette source », puis reviens en arrière.',
    },
    {
      title: 'Installe',
      text: 'Touche « Installer ». Si Play Protect affiche « Application non reconnue », choisis « Plus de détails » puis « Installer quand même » : l’application du club n’est pas sur le Play Store.',
    },
    { title: 'Crée ton compte', text: `Ouvre PingMaster, puis ${COMPTE}` },
  ],
  iphone: [
    {
      title: 'Ouvre cette page dans Safari',
      text: 'C’est Safari qui ajoute l’app à l’écran d’accueil avec les notifications.',
    },
    {
      title: 'Ajoute-la à l’écran d’accueil',
      text: 'Bouton Partager (le carré avec une flèche), « Sur l’écran d’accueil », puis « Ajouter ». L’icône PingMaster rejoint tes autres apps.',
    },
    {
      title: 'Ouvre l’icône et crée ton compte',
      text: `Depuis l’icône, pas depuis Safari (l’app garde sa propre connexion), ${COMPTE}`,
    },
    {
      title: 'Active les notifications',
      text: 'Dans l’app : Menu, Réglages, Notifications, puis « Activer ». Il faut iOS 16.4 ou plus récent (la version se lit dans les réglages de l’iPhone, Général, Informations).',
    },
  ],
  ordi: [
    {
      title: 'Utilise PingMaster dans le navigateur',
      text: 'Chrome, Edge, Firefox ou Safari : tout y fonctionne, l’import des licenciés compris pour le bureau.',
    },
    {
      title: 'Connecte-toi',
      text: 'Avec le compte créé sur ton téléphone, ou crée-le ici avec le code club que te donne le bureau.',
    },
    {
      title: 'Notifications, si tu veux',
      text: 'Pour les recevoir aussi sur l’ordinateur : Menu, Réglages, Notifications, puis « Activer ».',
    },
  ],
};

const first: Os = isIos ? 'iphone' : isAndroidWeb || Platform.OS === 'android' ? 'android' : 'ordi';

export default function InstallerScreen() {
  const router = useRouter();
  const home = useHome();
  const [os, setOs] = useState<Os>(first);
  const isHere = (os === 'iphone' && isIos) || (os === 'android' && (isAndroidWeb || Platform.OS === 'android'));

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Installer PingMaster" />
      <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false}>
        <Text style={[txt.sub, txt.para]}>
          Ouverte à tous les membres du club, avec le même compte sur tous tes appareils.
        </Text>
        <Segmented opts={OPTS} value={os} onChange={setOs} />

        {!isHere && os !== 'ordi' && (
          <Notice tone="primary" icon="phone-portrait-outline" text={`Sur le téléphone, ouvre ${INSTALL_URL}`} />
        )}

        <List isFull>
          {STEPS[os].map((st, i) => (
            <View key={st.title} style={[gs.row, s.step]}>
              <Text style={[txt.fig, s.num]}>{i + 1}</Text>
              <View style={[gs.fill, s.stepTxt]}>
                <Text style={txt.h3}>{st.title}</Text>
                <Text style={[txt.sub, txt.para]}>{st.text}</Text>
              </View>
            </View>
          ))}
        </List>

        {os === 'android' &&
          (Platform.OS === 'android' ? (
            <Notice tone="success" icon="checkmark-circle-outline" text="PingMaster est déjà installé sur ce téléphone." />
          ) : APK_URL ? (
            <Btn label="Télécharger l’application" icon="download-outline" onPress={() => Linking.openURL(APK_URL)} />
          ) : (
            <Notice tone="live" icon="time-outline" text="Lien de téléchargement bientôt disponible : demande-le au bureau." />
          ))}
        {isWeb && !isStandalone && os !== 'android' && (
          <Btn label="Ouvrir PingMaster" onPress={() => router.replace(home)} />
        )}
        <Btn
          label="Partager ce lien"
          icon="share-social-outline"
          variant="secondary"
          onPress={() => shareLink('Installer PingMaster', INSTALL_URL)}
        />
        {os === 'android' && isWeb && !!APK_URL && (
          <List isFull>
            <Fold title="Vérifier le fichier téléchargé">
              <Text style={[txt.sub, txt.para]}>
                Facultatif : si l’empreinte SHA-256 du fichier est la même que celle-ci, c’est bien celui du club.
              </Text>
              <Text style={[txt.sub, txt.num]} selectable>
                {APK_SHA256}
              </Text>
            </Fold>
          </List>
        )}
        <Text style={[txt.sub, s.foot]}>Rien à payer, aucune publicité.</Text>
      </ScrollView>
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl, gap: sp.lg },
  step: { gap: sp.lg, alignItems: 'flex-start', padding: sp.lg },
  stepTxt: { gap: sp.xs },
  num: { width: 18, color: C.primary },
  foot: { textAlign: 'center' },
});
