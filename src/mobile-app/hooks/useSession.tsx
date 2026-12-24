import { createContext, ReactNode, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { AppState } from 'react-native';
import { api, errMsg, errStatus, retrying, setOnDeny, setOnExpire, setToken } from '@/hooks/useApi';
import { getLatest } from '@/hooks/useMaj';
import type { ClubInfo, Lien, Moi, Role, Session } from '@/types';
import { clearGardes } from '@/utils/envois';
import { clearAppareil, clearJeton, dropOld, loadAppareil, loadJeton, saveAppareil, saveJeton } from '@/utils/jeton';
import { pushForget, pushOut, pushStale, registerPush } from '@/utils/push';
import { atLeast } from '@/utils/roles';

export type Inscription = {
  email: string;
  mdp: string;
  prenom: string;
  nom: string;
  code_club: string;
  consentement: boolean;
};

type Ctx = {
  moi: Moi | null;
  isReady: boolean;
  isFirst: boolean;
  isAuth: boolean;
  isNew: boolean;
  err: string | null;
  notice: string | null;
  role: Role | null;
  club: ClubInfo | null;
  liens: Lien[];
  can: (min: Role) => boolean;
  login: (email: string, mdp: string) => Promise<void>;
  register: (data: Inscription) => Promise<void>;
  logout: () => Promise<void>;
  logoutWith: (notice: string) => Promise<void>;
  refresh: () => Promise<void>;
  setJeton: (jeton: string) => Promise<void>;
  setMoi: (next: Moi | ((moi: Moi) => Moi)) => void;
  clearNew: () => void;
};

const SessionCtx = createContext<Ctx | null>(null);

const EXPIRED = 'Ta session a expiré. Reconnecte-toi.';
// Password checks run a few at a time on the server: a busy answer is retried for a minute at most (a whole team
// signing up in the gym).
const BUSY = 60;

export function SessionProvider({ children }: { children: ReactNode }) {
  const [moi, setMoi] = useState<Moi | null>(null);
  const [isReady, setReady] = useState(false);
  // No session on this device: nothing to load from the server, only the last version of the app to wait for.
  const [isFirst, setFirst] = useState(false);
  const [isNew, setNew] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  // Bumped on every token change: a /moi reply that belongs to an earlier session is dropped.
  const gen = useRef(0);

  const end = useCallback(async (msg: string | null = null) => {
    gen.current += 1;
    setToken(null);
    setMoi(null);
    setNew(false);
    setNotice(msg);
    await clearJeton();
  }, []);

  // Session expiry keeps the phone registered (club news still arrive); a voluntary logout removes it.
  const logout = useCallback(() => {
    pushOut();
    clearGardes();
    return end();
  }, [end]);

  const logoutWith = useCallback(
    (notice: string) => {
      pushForget();
      clearGardes();
      clearAppareil();
      return end(notice);
    },
    [end],
  );

  const refresh = useCallback(async () => {
    const at = gen.current;
    setErr(null);
    try {
      const next = await api.get<Moi>('/moi');
      if (at === gen.current) setMoi(next);
    } catch (e) {
      // A 401 on the current token has already ended the session through onExpire.
      if (errStatus(e) !== 401 && at === gen.current) return setErr(errMsg(e));
    }
    setReady(true);
  }, []);

  // Account edits answer with the profile; a reply that lands after logout or a switch of account is ignored.
  const put = useCallback(
    (next: Moi | ((moi: Moi) => Moi)) => setMoi(m => (typeof next === 'function' ? m && next(m) : m?.id === next.id ? next : m)),
    [],
  );

  useEffect(() => {
    setOnExpire(() => {
      pushStale();
      end(EXPIRED);
    });
    setOnDeny(() => {
      refresh();
    });
    dropOld();
    loadJeton().then(async jeton => {
      if (jeton) {
        setToken(jeton);
        return refresh();
      }
      setFirst(true);
      await getLatest();
      setReady(true);
    });
    return () => {
      setOnExpire(null);
      setOnDeny(null);
    };
  }, [end, refresh]);

  const isAuth = !!moi;

  // Roles and links change on the bureau side: reload them whenever the app comes back to the foreground.
  useEffect(() => {
    if (!isAuth) return;
    const sub = AppState.addEventListener('change', st => {
      if (st === 'active') refresh();
    });
    return () => sub.remove();
  }, [isAuth, refresh]);

  const open = useCallback(async ({ jeton, appareil, utilisateur }: Session, fresh: boolean) => {
    gen.current += 1;
    setToken(jeton);
    await saveJeton(jeton);
    if (appareil) await saveAppareil(appareil);
    setNotice(null);
    setNew(fresh);
    setMoi(utilisateur);
  }, []);

  const login = useCallback(
    async (email: string, mdp: string) => {
      const body = { email: email.trim(), mdp, appareil: await loadAppareil() };
      return open(await retrying(() => api.post<Session>('/auth/connexion', body), BUSY), false);
    },
    [open],
  );

  const register = useCallback(
    async (data: Inscription) => {
      const body = { ...data, email: data.email.trim() };
      return open(await retrying(() => api.post<Session>('/auth/inscription', body), BUSY), true);
    },
    [open],
  );

  // A new token carries a new session version: this device registers again for notifications with it.
  const uid = moi?.id ?? null;
  const setJeton = useCallback(
    async (jeton: string) => {
      const at = ++gen.current;
      setToken(jeton);
      await saveJeton(jeton);
      if (uid) registerPush(uid, true, () => gen.current === at);
    },
    [uid],
  );

  const clearNew = useCallback(() => setNew(false), []);

  const value = useMemo<Ctx>(() => {
    const role = moi?.role ?? null;
    return {
      moi,
      isReady,
      isFirst,
      isAuth,
      isNew,
      err,
      notice,
      role,
      club: moi?.club ?? null,
      liens: moi?.joueurs.filter(l => l.statut === 'valide') ?? [],
      can: (min: Role) => atLeast(role, min),
      login,
      register,
      logout,
      logoutWith,
      refresh,
      setJeton,
      setMoi: put,
      clearNew,
    };
  }, [moi, isReady, isFirst, isAuth, isNew, err, notice, login, register, logout, logoutWith, refresh, setJeton, put, clearNew]);

  return <SessionCtx.Provider value={value}>{children}</SessionCtx.Provider>;
}

export function useSession() {
  const ctx = useContext(SessionCtx);
  if (!ctx) throw new Error('useSession doit être utilisé dans SessionProvider.');
  return ctx;
}

// Without an account the tabs are closed, and going to « / » would silently do nothing.
export const useHome = () => (useSession().isAuth ? '/' : '/bienvenue');
