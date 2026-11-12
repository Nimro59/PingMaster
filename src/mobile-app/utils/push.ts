import AsyncStorage from '@react-native-async-storage/async-storage';
import Constants, { ExecutionEnvironment } from 'expo-constants';
import * as Device from 'expo-device';
import * as Notifications from 'expo-notifications';
import { Platform } from 'react-native';
import { api } from '@/hooks/useApi';

// Remote push only works in the Android APK on a real phone (web throws, Expo Go dropped it in SDK 53).
export const isPushOk =
  Platform.OS === 'android' && Device.isDevice && Constants.executionEnvironment !== ExecutionEnvironment.StoreClient;

export type Perm = 'ok' | 'ask' | 'blocked' | 'off';

type Cache = { token: string; uid: number; day: string };

const CACHE = 'pm_push';
const PENDING = 'pm_push_retrait';
const LATER = 'pm_push_plus_tard';
const LATER_DAYS = 14;

const { HIGH, DEFAULT } = Notifications.AndroidImportance;

// Importance is frozen once a channel exists on the phone; the server never targets a channel missing here.
const CHANNELS: [string, string, Notifications.AndroidImportance][] = [
  ['annonces', 'Annonces importantes', HIGH],
  ['entrainements', 'Entraînements', HIGH],
  ['championnat', 'Championnat', HIGH],
  ['tournois', 'Tournois internes', HIGH],
  ['agenda', 'Mes inscriptions à l’agenda', HIGH],
  ['sondages', 'Sondages', DEFAULT],
  ['evenements', 'Événements', HIGH],
  ['mentions', 'Mentions', HIGH],
  ['messages', 'Messages des canaux suivis', DEFAULT],
  ['general', 'Général', HIGH],
];

const LINK = /^\/(\?tab=(feed&post|agenda&evt)=\d+)?$|^\/(chat|notifications|seances|dispos|equipes|compte|sondages|signalements)$|^\/(seance|rencontre|tournoi|canal)\/\d+$/;

export const isSafeLink = (lien: unknown): lien is string => typeof lien === 'string' && LINK.test(lien);

let screen = '';
export const setScreen = (path: string) => {
  screen = path;
};

if (isPushOk) {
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

export async function setupChannels() {
  if (!isPushOk) return;
  try {
    await Promise.all(CHANNELS.map(([id, name, importance]) => Notifications.setNotificationChannelAsync(id, { name, importance })));
  } catch {}
}

export async function readPerm(): Promise<Perm> {
  if (!isPushOk) return 'off';
  try {
    const p = await Notifications.getPermissionsAsync();
    return p.granted ? 'ok' : p.canAskAgain ? 'ask' : 'blocked';
  } catch {
    return 'off';
  }
}

export async function askPerm(): Promise<Perm> {
  if (!isPushOk) return 'off';
  try {
    await setupChannels();
    const p = await Notifications.requestPermissionsAsync();
    return p.granted ? 'ok' : p.canAskAgain ? 'ask' : 'blocked';
  } catch {
    return 'off';
  }
}

async function fetchToken(): Promise<string | null> {
  try {
    const projectId = Constants.easConfig?.projectId;
    return (await Notifications.getExpoPushTokenAsync(projectId ? { projectId } : undefined)).data;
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

// Without permission, never ask Expo for a token: that call sends phone identifiers to the United States.
export const registerPush = (uid: number, force: boolean, isCurrent: () => boolean) =>
  enqueue(async () => {
    const cache = await read<Cache>(CACHE);
    if ((await readPerm()) !== 'ok') {
      if (cache) await retire(cache.token);
      return;
    }
    if (!force && cache?.uid === uid && cache.day === today()) return;
    const token = await fetchToken();
    if (!token || !isCurrent()) return;
    try {
      await api.post('/moi/appareils', { token, plateforme: 'android' });
      await write(CACHE, { token, uid, day: today() });
      if ((await read<string>(PENDING)) === token) await write(PENDING, null);
    } catch {}
  });

const dismiss = async () => {
  try {
    await Notifications.dismissAllNotificationsAsync();
  } catch {}
};

// Voluntary logout: the phone stops receiving this account's notifications, even offline (retried at next launch).
export const pushOut = () =>
  enqueue(async () => {
    if (!isPushOk) return;
    const cache = await read<Cache>(CACHE);
    if (cache) await retire(cache.token);
    await dismiss();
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

export async function isLater() {
  const until = await read<number>(LATER);
  return !!until && until > Date.now();
}

export const setLater = () => write(LATER, Date.now() + LATER_DAYS * 86400000);
