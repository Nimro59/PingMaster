import AsyncStorage from '@react-native-async-storage/async-storage';
import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';

const KEY = 'pm_jeton';
const isWeb = Platform.OS === 'web';

async function safe<T>(fn: () => T | Promise<T>): Promise<T | null> {
  try {
    return await fn();
  } catch {
    return null;
  }
}

export const loadJeton = () =>
  safe(() => (isWeb ? window.localStorage.getItem(KEY) : SecureStore.getItemAsync(KEY)));

export const saveJeton = (jeton: string) =>
  safe(() => (isWeb ? window.localStorage.setItem(KEY, jeton) : SecureStore.setItemAsync(KEY, jeton)));

export const clearJeton = () =>
  safe(() => (isWeb ? window.localStorage.removeItem(KEY) : SecureStore.deleteItemAsync(KEY)));

// Club, role and linked-player keys left by version 1.1: the server is now the only source for them.
const OLD = ['mesClubs', 'activeClubId', 'monJoueurId', 'isAdmin'];

export const dropOld = () => safe(() => AsyncStorage.multiRemove(OLD));
