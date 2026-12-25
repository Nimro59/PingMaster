import AsyncStorage from '@react-native-async-storage/async-storage';
import Constants, { ExecutionEnvironment } from 'expo-constants';
import * as Device from 'expo-device';
import * as Notifications from 'expo-notifications';
import { Platform } from 'react-native';
import { api } from '@/hooks/useApi';
import { isIos, isWeb } from '@/utils/web';
import { webDrop, webForget, webSubscribe, type Abonnement } from '@/utils/webpush';

// Remote push: the Android APK on a real phone (Expo Go dropped it in SDK 53), or a browser with Web Push.
// An iPhone only gets Web Push once PingMaster is added to its home screen (iOS 16.4 or later).
export const isAndroidPush =
  Platform.OS === 'android' && Device.isDevice && Constants.executionEnvironment !== ExecutionEnvironment.StoreClient;
const isWebPush =
  isWeb && typeof window !== 'undefined' && 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;
export const isPushOk = isAndroidPush || isWebPush;

// home: iPhone in a Safari tab, where notifications only exist after « Sur l'écran d'accueil ».
export type Perm = 'ok' | 'ask' | 'blocked' | 'home' | 'off';

type Cache = { token: string; uid: number; day: string; bandeau?: boolean };

const CACHE = 'pm_push';
const PENDING = 'pm_push_retrait';

const { HIGH, DEFAULT } = Notifications.AndroidImportance;

// Importance is frozen once a channel exists on the phone; the server never targets a channel missing here: `bandeau`, sent
// with the device, tells it that messages have their new channel, shown at the top of the screen.
const CHANNELS: [string, string, Notifications.AndroidImportance][] = [
  ['annonces', 'Annonces importantes', HIGH],
  ['entrainements', 'Entraînements', HIGH],
  ['championnat', 'Championnat', HIGH],
  ['tournois', 'Tournois internes', HIGH],
  ['agenda', 'Mes inscriptions à l’agenda', HIGH],
  ['sondages', 'Sondages', DEFAULT],
  ['evenements', 'Événements', HIGH],
  ['mentions', 'Mentions', HIGH],
  ['conversations', 'Messages', HIGH],
  ['general', 'Général', HIGH],
];
const OLD_CHANNEL = 'messages';
// Security alerts only reach admins: other members never see this channel in the phone settings.
const ADMIN_CHANNEL: [string, string, Notifications.AndroidImportance] = ['securite', 'Alertes de sécurité', HIGH];

const LINK = /^\/(\?tab=(feed&post|agenda&evt)=\d+)?$|^\/(chat|notifications|seances|dispos|equipes|compte|sondages|signalements|securite|admin|entraide|reprise|essais|public\/criterium)$|^\/(seance|rencontre|tournoi|canal|joueur)\/\d+$/;

export const isSafeLink = (lien: unknown): lien is string => typeof lien === 'string' && LINK.test(lien);

const WEB_PERM: Record<NotificationPermission, Perm> = { granted: 'ok', default: 'ask', denied: 'blocked' };

let screen = '';
export const setScreen = (path: string) => {
  screen = path;
};

if (isAndroidPush) {
  try {
    Notifications.setNotificationHandler({
      handleNotification: async n => {
        // A message of the conversation already on screen stays silent.
        const lien = n.request.content.data?.lien;
        const show = !(lien === screen && (lien === '/chat' || (typeof lien === 'string' && lien.startsWith('/canal/'))));
        return { shouldShowBanner: show, shouldShowList: show, shouldPlaySound: show, shouldSetBadge: false };
      },
    });
  } catch {}
}

const today = () => new Date().toISOString().slice(0, 10);

async function read<T>(key: string): Promise<T | null> {
  try {
    const v = await AsyncStorage.getItem(key);
    return v ? (JSON.parse(v) as T) : null;
  } catch {
    return null;
  }
}

async function write(key: string, v: unknown) {
  try {
    await (v === null ? AsyncStorage.removeItem(key) : AsyncStorage.setItem(key, JSON.stringify(v)));
  } catch {}
}

export async function setupChannels(isAdmin = false) {
  if (!isAndroidPush) return;
  try {
    await Promise.all(
      (isAdmin ? [...CHANNELS, ADMIN_CHANNEL] : CHANNELS).map(([id, name, importance]) =>
        Notifications.setNotificationChannelAsync(id, { name, importance }),
      ),
    );
  } catch {}
}

export async function readPerm(): Promise<Perm> {
  if (isWebPush) return WEB_PERM[Notification.permission] ?? 'off';
  if (!isAndroidPush) return isWeb && isIos ? 'home' : 'off';
  try {
    const p = await Notifications.getPermissionsAsync();
    return p.granted ? 'ok' : p.canAskAgain ? 'ask' : 'blocked';
  } catch {
    return 'off';
  }
}

export async function askPerm(): Promise<Perm> {
  // A browser only shows its prompt during the tap itself: nothing may be awaited before it.
  if (isWebPush) {
    try {
      return WEB_PERM[await Notification.requestPermission()] ?? 'off';
    } catch {
      return 'off';
    }
  }
  if (!isAndroidPush) return readPerm();
  try {
    await setupChannels();
    const p = await Notifications.requestPermissionsAsync();
    return p.granted ? 'ok' : p.canAskAgain ? 'ask' : 'blocked';
  } catch {
    return 'off';
  }
}

async function fetchToken(): Promise<Abonnement | null> {
  if (isWebPush) return webSubscribe();
  try {
    const projectId = Constants.easConfig?.projectId;
    return { token: (await Notifications.getExpoPushTokenAsync(projectId ? { projectId } : undefined)).data };
  } catch {
    return null;
  }
}

// One queue for registrations and removals: a POST sent just before logout can never land after the removal.
let queue: Promise<void> = Promise.resolve();
const enqueue = (job: () => Promise<void>) => {
  queue = queue.then(job, job);
  return queue;
};

async function retire(token: string) {
  await write(PENDING, token);
  await write(CACHE, null);
  try {
    await api.post('/appareils/retrait', { token });
    await write(PENDING, null);
  } catch {}
}

// Without permission, never ask Expo or the browser for a token: that call sends device identifiers to the United States.
export const registerPush = (uid: number, force: boolean, isCurrent: () => boolean) =>
  enqueue(async () => {
    const cache = await read<Cache>(CACHE);
    if ((await readPerm()) !== 'ok') {
      if (cache) await retire(cache.token);
      return;
    }
    if (!force && cache?.uid === uid && cache.day === today() && cache.bandeau) return;
    const ab = await fetchToken();
    if (!ab || !isCurrent()) return;
    try {
      await api.post('/moi/appareils', { token: ab.token, plateforme: isWeb ? 'web' : 'android', cles: ab.cles, bandeau: true });
      await write(CACHE, { token: ab.token, uid, day: today(), bandeau: true });
      if (isAndroidPush) await Notifications.deleteNotificationChannelAsync(OLD_CHANNEL);
      if ((await read<string>(PENDING)) === ab.token) await write(PENDING, null);
    } catch {}
  });

// A conversation being read takes its notification away.
export async function dropNotifs(lien: string) {
  if (isWebPush) return webDrop(lien);
  if (!isAndroidPush) return;
  try {
    const list = await Notifications.getPresentedNotificationsAsync();
    await Promise.all(
      list.filter(n => n.request.content.data?.lien === lien).map(n => Notifications.dismissNotificationAsync(n.request.identifier)),
    );
  } catch {}
}

const dismiss = async () => {
  if (isWebPush) return webForget();
  try {
    await Notifications.dismissAllNotificationsAsync();
  } catch {}
};

// Voluntary logout: the device stops receiving this account's notifications, even offline (retried at next launch).
export const pushOut = () =>
  enqueue(async () => {
    if (!isPushOk) return;
    const cache = await read<Cache>(CACHE);
    if (cache) await retire(cache.token);
    await dismiss();
  });

// Expired session: the device stays registered, but its session version may be stale, so the next registration
// must reach the server even on the same day.
export const pushStale = () =>
  enqueue(async () => {
    const cache = await read<Cache>(CACHE);
    if (cache) await write(CACHE, { ...cache, day: '' });
  });

// Account deleted: the server already dropped the device.
export const pushForget = () =>
  enqueue(async () => {
    await write(CACHE, null);
    await write(PENDING, null);
    if (isPushOk) await dismiss();
  });

export const flushPending = () =>
  enqueue(async () => {
    const token = await read<string>(PENDING);
    if (!token) return;
    try {
      await api.post('/appareils/retrait', { token });
      await write(PENDING, null);
    } catch {}
  });
