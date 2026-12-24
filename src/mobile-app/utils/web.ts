import { useEffect, useState } from 'react';
import { Platform } from 'react-native';

export const isWeb = Platform.OS === 'web';

const ua = isWeb && typeof navigator !== 'undefined' ? navigator.userAgent : '';

// iPadOS presents itself as a Mac: only its touch screen gives it away.
export const isIos = /iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && isWeb && navigator.maxTouchPoints > 1);
export const isAndroidWeb = /Android/.test(ua);
// Fingers rather than a mouse: messages are pulled aside, and Enter goes to the next line.
export const isTactile = !isWeb || (typeof navigator !== 'undefined' && navigator.maxTouchPoints > 0);

// Opened from the home screen icon rather than a browser tab (the iPhone keeps its own flag for it).
export const isStandalone =
  isWeb &&
  typeof window !== 'undefined' &&
  (window.matchMedia?.('(display-mode: standalone)').matches ||
    (navigator as Navigator & { standalone?: boolean }).standalone === true);

// Page opened inside another app (WhatsApp, Messenger, Facebook…) or, on the iPhone, outside Safari: nothing installs from there.
export const isAutreAppli =
  !isStandalone &&
  ((isAndroidWeb && /; wv\)|FBAN|FBAV|Instagram/.test(ua)) || (isIos && (!/Safari\//.test(ua) || /CriOS|FxiOS|EdgiOS|GSA\//.test(ua))));

type Invite = Event & { prompt: () => Promise<{ outcome: 'accepted' | 'dismissed' }> };

// Chrome offers to install the web version once per page load: kept until a button asks for it.
let invite: Invite | null = null;
if (isWeb && typeof window !== 'undefined') {
  window.addEventListener('beforeinstallprompt', e => {
    e.preventDefault();
    invite = e as Invite;
    window.dispatchEvent(new Event('pm-invite'));
  });
}

export function useInstallWeb() {
  const [isOffre, setOffre] = useState(!!invite);
  useEffect(() => {
    if (!isWeb) return;
    const on = () => setOffre(true);
    window.addEventListener('pm-invite', on);
    return () => window.removeEventListener('pm-invite', on);
  }, []);

  const installer = async () => {
    const i = invite;
    invite = null;
    setOffre(false);
    return (await i?.prompt())?.outcome === 'accepted';
  };

  return { isOffre, installer };
}
