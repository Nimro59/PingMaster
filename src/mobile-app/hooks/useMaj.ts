import Constants from 'expo-constants';
import * as Updates from 'expo-updates';
import { useState } from 'react';
import { ask, tell } from '@/utils/ask';
import { stamp } from '@/utils/fmt';
import { isWeb } from '@/utils/web';

export const VERSION = Constants.expoConfig?.version ?? '';

// Only an update downloaded with `eas update` is dated: the bundle shipped in the APK has an id too.
// The web version is rebuilt at each push: Render gives the commit (EXPO_PUBLIC_WEB_BUILD in render.yaml).
export const MAJ = isWeb
  ? `version web${process.env.EXPO_PUBLIC_WEB_BUILD ? ` ${process.env.EXPO_PUBLIC_WEB_BUILD.slice(0, 8)}` : ''}`
  : !Updates.isEmbeddedLaunch && Updates.updateId && Updates.createdAt
    ? `${stamp(Updates.createdAt)} (${Updates.updateId.slice(0, 8)})`
    : 'version intégrée';

// On the phone an update waits for the next two launches: this gets it at once. On the web, reloading is enough
// (the app opened from the iPhone's home screen has no reload button).
export function useMaj() {
  const [isLoad, setLoad] = useState(false);

  const check = async () => {
    if (isWeb) return window.location.reload();
    if (!Updates.isEnabled) return tell('Mise à jour', 'Indisponible dans cette version de développement.');
    setLoad(true);
    try {
      const { isAvailable } = await Updates.checkForUpdateAsync();
      if (!isAvailable) return tell('PingMaster est à jour', 'Tu as déjà la dernière version.');
      await Updates.fetchUpdateAsync();
      const msg = 'PingMaster doit redémarrer pour l’installer. Cela prend quelques secondes.';
      if (await ask('Mise à jour téléchargée', msg, 'Redémarrer')) await Updates.reloadAsync();
    } catch {
      tell('Vérification impossible', 'Vérifie ta connexion à Internet, puis réessaie.');
    } finally {
      setLoad(false);
    }
  };

  return { isLoad, check };
}
