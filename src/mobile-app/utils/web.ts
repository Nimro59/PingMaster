import { Platform } from 'react-native';

export const isWeb = Platform.OS === 'web';

const ua = isWeb && typeof navigator !== 'undefined' ? navigator.userAgent : '';

// iPadOS presents itself as a Mac: only its touch screen gives it away.
export const isIos = /iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && isWeb && navigator.maxTouchPoints > 1);
export const isAndroidWeb = /Android/.test(ua);

// Opened from the home screen icon rather than a browser tab (the iPhone keeps its own flag for it).
export const isStandalone =
  isWeb &&
  typeof window !== 'undefined' &&
  (window.matchMedia?.('(display-mode: standalone)').matches ||
    (navigator as Navigator & { standalone?: boolean }).standalone === true);
