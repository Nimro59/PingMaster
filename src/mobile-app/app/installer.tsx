import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Linking, Platform, ScrollView, StyleSheet, Text } from 'react-native';
import { EtapeInstall } from '@/components/club/EtapeInstall';
import { Btn } from '@/components/ui/Btn';
import { Fold } from '@/components/ui/Fold';
import { Group, List, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Notice } from '@/components/ui/Notice';
import { Screen } from '@/components/ui/Screen';
import { Segmented, type SegOpt } from '@/components/ui/Segmented';
import { APK_PAGE, APK_SHA256, APK_URL, INSTALL_URL } from '@/constants/config';
import { AIDE, AIDE_COMPTE, COMPTE, ETAPES, type Os } from '@/constants/installation';
import { sp, txt } from '@/constants/theme';
import { useHome } from '@/hooks/useSession';
import { copyLink, shareLink } from '@/utils/ask';
import { typo } from '@/utils/fmt';
import { isAndroidWeb, isAutreAppli, isIos, isStandalone, isWeb, useInstallWeb } from '@/utils/web';

const OPTS: SegOpt<Os>[] = [
  { key: 'android', label: 'Android' },
  { key: 'iphone', label: 'iPhone' },
  { key: 'ordi', label: 'Ordinateur' },
];

const isAndroidApp = Platform.OS === 'android';
const first: Os = isIos ? 'iphone' : isAndroidWeb || isAndroidApp ? 'android' : 'ordi';
const adresse = INSTALL_URL.replace('https://', '');

export default function InstallerScreen() {
  const router = useRouter();
  const home = useHome();
  const [os, setOs] = useState<Os>(first);
  const [isSent, setSent] = useState(false);
  const { isOffre, installer } = useInstallWeb();
  const isHere = os === first;
  const etapes = ETAPES[os];

  const download = () => {
    setSent(true);
    Linking.openURL(APK_URL);
  };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Installer PingMaster" />
      <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false}>
        <Text style={[txt.sub, txt.para]}>
          {os === 'ordi'
            ? 'Rien à installer sur un ordinateur : PingMaster s’ouvre dans ton navigateur, avec le même compte que sur ton téléphone.'
            : 'Compte cinq minutes. Suis les étapes dans l’ordre : la balle jaune montre où toucher.'}
        </Text>
        <Segmented opts={OPTS} value={os} onChange={setOs} />

        {isAndroidApp && os === 'android' && (
          <Notice tone="success" icon="checkmark-circle-outline" text="PingMaster est déjà installé sur ce téléphone. Ces étapes sont pour aider les autres." />
        )}
        {isHere && isAutreAppli && (
          <>
            <Notice
              tone="live"
              icon="warning-outline"
              text={
                isIos
                  ? 'Cette page n’est pas ouverte dans Safari : l’installation n’y marche pas. Copie l’adresse, puis colle-la dans Safari.'
                  : 'Cette page est ouverte dans une autre application : l’installation risque d’y être bloquée. Copie l’adresse, puis colle-la dans Chrome.'
              }
            />
            <Btn label="Copier l’adresse" onPress={() => copyLink(INSTALL_URL)} />
          </>
        )}
        {!isHere && os !== 'ordi' && (
          <Notice tone="primary" icon="phone-portrait-outline" text={`Sur ${os === 'iphone' ? 'l’iPhone' : 'le téléphone'}, ouvre ${adresse}`} />
        )}

        <List isFull>
          {etapes.map((e, i) => (
            <EtapeInstall key={e.titre} n={i + 1} e={e}>
              {os === 'android' && i === 0 && !isAndroidApp && (
                <Btn
                  label={isSent ? 'Télécharger à nouveau' : 'Télécharger l’application'}
                  variant={isSent ? 'secondary' : 'primary'}
                  onPress={download}
                />
              )}
              {os === 'android' && i === 0 && isSent && (
                <Notice tone="success" icon="arrow-down-circle-outline" text="Le téléchargement démarre : passe à l’étape 2 dès qu’il est fini." />
              )}
            </EtapeInstall>
          ))}
        </List>
        {isWeb && !isStandalone && os === 'ordi' && <Btn label="Ouvrir PingMaster" onPress={() => router.replace(home)} />}

        <Section title="Ensuite, dans PingMaster">
          <List isFull>
            {COMPTE.map((e, i) => (
              <EtapeInstall key={e.titre} n={etapes.length + i + 1} e={e} />
            ))}
          </List>
        </Section>

        <Group title="Ça ne marche pas ?" isFull>
          {[...AIDE[os], ...AIDE_COMPTE].map(a => (
            <Fold key={a.cle} title={typo(a.titre)}>
              <Text style={[txt.sub, txt.para]}>{typo(a.texte)}</Text>
              {a.cle === 'rien' && isWeb && (
                <Btn label="Passer par Google Drive" size="sm" variant="secondary" onPress={() => Linking.openURL(APK_PAGE)} />
              )}
              {a.cle === 'web' && isOffre && <Btn label="Installer sans fichier" size="sm" onPress={installer} />}
            </Fold>
          ))}
          {os === 'android' && isWeb && (
            <Fold title="Vérifier le fichier téléchargé">
              <Text style={[txt.sub, txt.para]}>
                Facultatif : si l’empreinte SHA-256 du fichier est la même que celle-ci, c’est bien celui du club.
              </Text>
              <Text style={[txt.sub, txt.num]} selectable>
                {APK_SHA256}
              </Text>
            </Fold>
          )}
        </Group>

        <Btn label="Partager ce lien" variant="secondary" onPress={() => shareLink('Installer PingMaster', INSTALL_URL)} />
        <Text style={[txt.sub, s.foot]}>Rien à payer, aucune publicité.</Text>
      </ScrollView>
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl, gap: sp.lg },
  foot: { textAlign: 'center' },
});
