import AsyncStorage from '@react-native-async-storage/async-storage';
import * as Haptics from 'expo-haptics';
import { isIos, isWeb } from '@/utils/web';

const KEY = 'vibrations';
let isOn = true;

if (typeof window !== 'undefined')
  AsyncStorage.getItem(KEY).then(
    v => {
      isOn = v !== '0';
    },
    () => {},
  );

const safe = (job: () => Promise<void>) => {
  if (isOn) job().catch(() => {});
};

export const hap = {
  tap: () => safe(() => Haptics.selectionAsync()),
  hit: () => safe(() => Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Medium)),
  ok: () => safe(() => Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success)),
  err: () => safe(() => Haptics.notificationAsync(Haptics.NotificationFeedbackType.Error)),
};

// Setting of this device. The iPhone's browser cannot vibrate at all.
export const vib = {
  has: !(isWeb && isIos),
  get: () => isOn,
  set: (v: boolean) => {
    isOn = v;
    AsyncStorage.setItem(KEY, v ? '1' : '0').catch(() => {});
    hap.hit();
  },
};
