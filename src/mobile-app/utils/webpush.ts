import { api } from '@/hooks/useApi';

const SW = '/sw.js';

export type Abonnement = { token: string; cles?: { p256dh: string; auth: string } };

const toBytes = (b64: string) => {
  const s = atob(b64.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - (b64.length % 4)) % 4));
  return Uint8Array.from(s, c => c.charCodeAt(0));
};

const isSame = (a: ArrayBuffer | null, b: Uint8Array) =>
  !!a && a.byteLength === b.length && new Uint8Array(a).every((x, i) => x === b[i]);

// The server key is bound to the subscription: after a key change, the old subscription would never receive anything.
export async function webSubscribe(): Promise<Abonnement | null> {
  try {
    const key = toBytes((await api.get<{ cle: string }>('/moi/notifications/web')).cle);
    await navigator.serviceWorker.register(SW);
    const reg = await navigator.serviceWorker.ready;
    let sub = await reg.pushManager.getSubscription();
    if (sub && !isSame(sub.options.applicationServerKey, key)) {
      await sub.unsubscribe();
      sub = null;
    }
    sub ??= await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key });
    const { endpoint, keys } = sub.toJSON();
    return endpoint && keys?.p256dh && keys.auth ? { token: endpoint, cles: { p256dh: keys.p256dh, auth: keys.auth } } : null;
  } catch {
    return null;
  }
}

export async function webDrop(lien: string) {
  try {
    const reg = await navigator.serviceWorker.getRegistration();
    (await reg?.getNotifications())?.filter(n => n.data?.lien === lien).forEach(n => n.close());
  } catch {}
}

// Logout on a shared computer: this browser stops receiving anything, and its notifications are cleared.
export async function webForget() {
  try {
    const reg = await navigator.serviceWorker.getRegistration();
    if (!reg) return;
    (await reg.getNotifications()).forEach(n => n.close());
    await (await reg.pushManager.getSubscription())?.unsubscribe();
  } catch {}
}

// A notification tapped while the app is open: the service worker hands the link over instead of reloading the page.
export function onWebLink(cb: (lien: unknown) => void) {
  const fn = (e: MessageEvent<{ lien?: unknown } | null>) => cb(e.data?.lien);
  navigator.serviceWorker.addEventListener('message', fn);
  return () => navigator.serviceWorker.removeEventListener('message', fn);
}
