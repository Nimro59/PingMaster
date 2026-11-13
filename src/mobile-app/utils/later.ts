import AsyncStorage from '@react-native-async-storage/async-storage';

const DAYS = 14;

// « Plus tard » on a suggestion card: hidden for two weeks on this device.
export async function isLater(key: string) {
  try {
    const until = Number(await AsyncStorage.getItem(key));
    return until > Date.now();
  } catch {
    return false;
  }
}

export async function setLater(key: string) {
  try {
    await AsyncStorage.setItem(key, String(Date.now() + DAYS * 86400000));
  } catch {}
}
