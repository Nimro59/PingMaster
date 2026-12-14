import AsyncStorage from '@react-native-async-storage/async-storage';
import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';

const KEY = 'pm_jeton';
const DEVICE = 'pm_appareil';
const isWeb = Platform.OS === 'web';

async function safe<T>(fn: () => T | Promise<T>): Promise<T | null> {
  try {
    return await fn();
  } catch {
    return null;
  }
}

const load = (key: string) => safe(() => (isWeb ? window.localStorage.getItem(key) : SecureStore.getItemAsync(key)));

const save = (key: string, v: string) =>
  safe(() => (isWeb ? window.localStorage.setItem(key, v) : SecureStore.setItemAsync(key, v)));

const clear = (key: string) =>
  safe(() => (isWeb ? window.localStorage.removeItem(key) : SecureStore.deleteItemAsync(key)));

export const loadJeton = () => load(KEY);
export const saveJeton = (jeton: string) => save(KEY, jeton);
export const clearJeton = () => clear(KEY);

// Device token (OWASP "device cookie"): it outlives logout, so that someone else's failed logins on the same e-mail
// never lock this device out.
export const loadAppareil = () => load(DEVICE);
export const saveAppareil = (jeton: string) => save(DEVICE, jeton);
export const clearAppareil = () => clear(DEVICE);

// Club, role and linked-player keys left by version 1.1: the server is now the only source for them.
const OLD = ['mesClubs', 'activeClubId', 'monJoueurId', 'isAdmin'];

export const dropOld = () => safe(() => AsyncStorage.multiRemove(OLD));
