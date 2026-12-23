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

const PATIENCE = 25000;

// First opening after an installation: the APK shows the version of its build day, and the last one would only appear at
// the next launch. A newcomer waits a few seconds for it instead of signing up on an old version. Past PATIENCE (or
// offline), the app opens as it is, and nothing reloads under the fingers of someone who types.
export async function getLatest() {
  if (isWeb || __DEV__ || !Updates.isEnabled || !Updates.isEmbeddedLaunch) return;
  let isLate = false;
  const job = async () => {
    const { isAvailable } = await Updates.checkForUpdateAsync();
    if (!isAvailable || isLate) return;
    await Updates.fetchUpdateAsync();
    if (isLate) return;
    await Updates.reloadAsync();
    await new Promise(() => {});
  };
  await Promise.race([
    job().catch(() => {}),
    new Promise<void>(ok =>
      setTimeout(() => {
        isLate = true;
        ok();
      }, PATIENCE),
    ),
  ]);
}

// An update downloaded while the app was open: it only shows after a restart.
export function useMajPrete() {
  const { isUpdatePending } = Updates.useUpdates();
  return { isPrete: !isWeb && isUpdatePending, restart: () => Updates.reloadAsync().catch(() => {}) };
}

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
