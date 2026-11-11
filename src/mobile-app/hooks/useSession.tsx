import { createContext, ReactNode, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { AppState } from 'react-native';
import { api, errMsg, errStatus, setOnDeny, setOnExpire, setToken } from '@/hooks/useApi';
import type { ClubInfo, Lien, Moi, Role, Session } from '@/types';
import { clearJeton, dropOld, loadJeton, saveJeton } from '@/utils/jeton';
import { pushForget, pushOut } from '@/utils/push';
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
  setMoi: (moi: Moi) => void;
  clearNew: () => void;
};

const SessionCtx = createContext<Ctx | null>(null);

const EXPIRED = 'Ta session a expiré. Reconnecte-toi.';

export function SessionProvider({ children }: { children: ReactNode }) {
  const [moi, setMoi] = useState<Moi | null>(null);
  const [isReady, setReady] = useState(false);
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
    return end();
  }, [end]);

  const logoutWith = useCallback(
    (notice: string) => {
      pushForget();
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
  const put = useCallback((next: Moi) => setMoi(m => (m?.id === next.id ? next : m)), []);

  useEffect(() => {
    setOnExpire(() => {
      end(EXPIRED);
    });
    setOnDeny(() => {
      refresh();
    });
    dropOld();
    loadJeton().then(jeton => {
      if (!jeton) return setReady(true);
      setToken(jeton);
      return refresh();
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

  const open = useCallback(async ({ jeton, utilisateur }: Session, fresh: boolean) => {
    gen.current += 1;
    setToken(jeton);
    await saveJeton(jeton);
    setNotice(null);
    setNew(fresh);
    setMoi(utilisateur);
  }, []);

  const login = useCallback(
    async (email: string, mdp: string) =>
      open(await api.post<Session>('/auth/connexion', { email: email.trim(), mdp }), false),
    [open],
  );

  const register = useCallback(
    async (data: Inscription) =>
      open(await api.post<Session>('/auth/inscription', { ...data, email: data.email.trim() }), true),
    [open],
  );

  const setJeton = useCallback(async (jeton: string) => {
    gen.current += 1;
    setToken(jeton);
    await saveJeton(jeton);
  }, []);

  const clearNew = useCallback(() => setNew(false), []);

  const value = useMemo<Ctx>(() => {
    const role = moi?.role ?? null;
    return {
      moi,
      isReady,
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
  }, [moi, isReady, isAuth, isNew, err, notice, login, register, logout, logoutWith, refresh, setJeton, put, clearNew]);

  return <SessionCtx.Provider value={value}>{children}</SessionCtx.Provider>;
}

export function useSession() {
  const ctx = useContext(SessionCtx);
  if (!ctx) throw new Error('useSession doit être utilisé dans SessionProvider.');
  return ctx;
}
