import * as Notifications from 'expo-notifications';
import { usePathname, useRouter, type Href } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { AppState } from 'react-native';
import { useSession } from '@/hooks/useSession';
import {
  flushPending,
  isAndroidPush,
  isPushOk,
  isSafeLink,
  readPerm,
  registerPush,
  setScreen,
  setupChannels,
  type Perm,
} from '@/utils/push';
import { isWeb } from '@/utils/web';
import { onWebLink } from '@/utils/webpush';

// Mounted once, under the session: registers this device and opens the screen of a tapped notification.
export function usePush() {
  const router = useRouter();
  const path = usePathname();
  const { moi, isAuth } = useSession();
  const uid = moi?.id ?? null;
  const isMdp = !!moi?.doit_changer_mdp;
  const isAdmin = moi?.role === 'admin';
  const [lien, setLien] = useState<string | null>(null);
  const seen = useRef<string | null>(null);
  const perm = useRef<Perm | null>(null);

  useEffect(() => setScreen(path), [path]);

  useEffect(() => {
    flushPending();
  }, []);

  useEffect(() => {
    setupChannels(isAdmin);
  }, [isAdmin]);

  // At most once a day per account (the queue skips a fresh cache); a revoked permission removes the phone.
  useEffect(() => {
    if (!uid || isMdp || !isPushOk) return;
    let live = true;
    const isLive = () => live;
    registerPush(uid, false, isLive);
    readPerm().then(p => (perm.current = p));
    const sub = AppState.addEventListener('change', async st => {
      if (st !== 'active') return;
      const p = await readPerm();
      if (p === perm.current) return;
      perm.current = p;
      registerPush(uid, true, isLive);
    });
    return () => {
      live = false;
      sub.remove();
    };
  }, [uid, isMdp]);

  useEffect(() => {
    if (!isWeb || !isPushOk) return;
    return onWebLink(target => {
      if (isSafeLink(target)) setLien(target);
    });
  }, []);

  useEffect(() => {
    if (!isAndroidPush) return;
    const open = (r: Notifications.NotificationResponse | null) => {
      if (!r || r.actionIdentifier !== Notifications.DEFAULT_ACTION_IDENTIFIER) return;
      const id = r.notification.request.identifier;
      if (seen.current === id) return;
      seen.current = id;
      const target = r.notification.request.content.data?.lien;
      if (isSafeLink(target)) setLien(target);
      // Otherwise a JS reload (an update being applied) would reopen the same screen.
      try {
        Notifications.clearLastNotificationResponse();
      } catch {}
    };
    Notifications.getLastNotificationResponseAsync().then(open, () => {});
    const sub = Notifications.addNotificationResponseReceivedListener(open);
    return () => sub.remove();
  }, []);

  // A link from a cold start waits for the session (and for a reconnection if it expired).
  useEffect(() => {
    if (!lien || !isAuth || isMdp) return;
    setLien(null);
    router.navigate(lien as Href);
  }, [lien, isAuth, isMdp, router]);
}
