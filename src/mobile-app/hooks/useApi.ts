import { useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { API_URL } from '@/constants/config';

type Method = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
type Opt = { method?: Method; body?: unknown; isText?: boolean };

let token: string | null = null;
let onExpire: (() => void) | null = null;
let onDeny: (() => void) | null = null;

export const setToken = (t: string | null) => {
  token = t;
};

export const setOnExpire = (cb: (() => void) | null) => {
  onExpire = cb;
};

export const setOnDeny = (cb: (() => void) | null) => {
  onDeny = cb;
};

export const fail = (msg: string, status: number) => Object.assign(new Error(msg), { isApi: true, status });

const detailOf = (data: unknown, status: number) => {
  const detail = data && typeof data === 'object' && 'detail' in data ? data.detail : null;
  if (typeof detail === 'string') return detail;
  return status === 422 ? 'Données invalides.' : `Erreur ${status}`;
};

// fetch only says "Network request failed" on Android; a bare XHR keeps the native cause in responseText.
const probe = () =>
  new Promise<string>(done => {
    const x = new XMLHttpRequest();
    x.onload = () => done(`test : HTTP ${x.status}`);
    x.onerror = () => done(`test : ${x.responseText || 'échec sans détail'}`);
    x.ontimeout = () => done('test : délai dépassé');
    x.timeout = 20000;
    x.open('GET', `${API_URL}/`);
    x.send();
  });

export async function req<T>(path: string, { method = 'GET', body, isText }: Opt = {}): Promise<T> {
  const sent = token;
  const isForm = body instanceof FormData;
  const headers: Record<string, string> = {};
  // A FormData gets its Content-Type (with the multipart boundary) from the platform.
  if (body !== undefined && !isForm) headers['Content-Type'] = 'application/json';
  if (sent) headers.Authorization = `Bearer ${sent}`;
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
    });
  } catch (e) {
    throw fail(`Problème de connexion (${e instanceof Error ? e.message : String(e)} ; ${await probe()}).`, 0);
  }
  const data: unknown = isText && res.ok ? await res.text() : await res.json().catch(() => null);
  if (!res.ok) {
    // A 401 on a request signed with a token that is still current means the session is over.
    const isCur = !!sent && sent === token;
    if (res.status === 401 && isCur && !path.startsWith('/auth/')) onExpire?.();
    // A 403 means the role, the links or the forced password change are out of date on this side.
    if (res.status === 403 && isCur && path !== '/moi') onDeny?.();
    throw fail(detailOf(data, res.status), res.status);
  }
  return data as T;
}

export const api = {
  get: <T>(path: string) => req<T>(path),
  text: (path: string) => req<string>(path, { isText: true }),
  post: <T = unknown>(path: string, body?: unknown) => req<T>(path, { method: 'POST', body }),
  put: <T = unknown>(path: string, body?: unknown) => req<T>(path, { method: 'PUT', body }),
  patch: <T = unknown>(path: string, body?: unknown) => req<T>(path, { method: 'PATCH', body }),
  del: <T = unknown>(path: string, body?: unknown) => req<T>(path, { method: 'DELETE', body }),
  send: <T = unknown>(path: string, form: FormData) => req<T>(path, { method: 'POST', body: form }),
};

export const errMsg = (e: unknown, fallback = 'Problème de connexion.') => {
  if (!(e instanceof Error)) return fallback;
  return 'isApi' in e ? e.message : `${fallback} (${e.message})`;
};

export const errStatus = (e: unknown) =>
  e instanceof Error && 'status' in e && typeof e.status === 'number' ? e.status : null;

export function useApi<T>(path: string | null, init: T) {
  const [data, setData] = useState<T>(init);
  const [isLoad, setLoad] = useState(false);
  const [isReady, setReady] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const run = useCallback(
    async (silent = false) => {
      if (!path) return;
      if (!silent) setLoad(true);
      try {
        setData(await api.get<T>(path));
        setErr(null);
      } catch (e) {
        setErr(errMsg(e));
      } finally {
        setReady(true);
        if (!silent) setLoad(false);
      }
    },
    [path],
  );

  return { data, setData, isLoad, isReady, err, run };
}

// Reloaded silently each time the screen comes back into focus.
export function useFocused<T>(path: string | null, init: T) {
  const res = useApi<T>(path, init);
  const { run } = res;
  useFocusEffect(
    useCallback(() => {
      run(true);
    }, [run]),
  );
  return res;
}
