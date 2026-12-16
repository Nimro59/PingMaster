import { useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { api, errMsg, errStatus, useFocused } from '@/hooks/useApi';
import { useRefresh } from '@/hooks/useStats';
import type { Fiche, FicheFFTT, JoueursFFTT } from '@/types';

// A card reloaded on focus. A 404 (unknown, or no longer visible to this account) makes it gone, not an error;
// no path (malformed id) is gone at once.
function useCarte<T>(path: string | null) {
  const [fiche, setFiche] = useState<T | null>(null);
  const [isLoad, setLoad] = useState(false);
  const [isReady, setReady] = useState(false);
  const [isGone, setGone] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const run = useCallback(
    async (silent = false) => {
      if (!path) {
        setGone(true);
        setReady(true);
        return;
      }
      if (!silent) setLoad(true);
      try {
        setFiche(await api.get<T>(path));
        setGone(false);
        setErr(null);
      } catch (e) {
        const isMissing = errStatus(e) === 404;
        setGone(isMissing);
        if (isMissing) setFiche(null);
        setErr(errMsg(e));
      } finally {
        setReady(true);
        if (!silent) setLoad(false);
      }
    },
    [path],
  );

  const { isRefresh, refresh } = useRefresh(() => run(true));

  useFocusEffect(
    useCallback(() => {
      run(true);
    }, [run]),
  );

  return { fiche, isLoad, isReady, isGone, err, retry: () => run(), isRefresh, refresh };
}

export const useFiche = (id?: string) => useCarte<Fiche>(id && /^\d+$/.test(id) ? `/joueurs/${id}` : null);

// Public FFTT card: id is the FFTT id, never the licence number.
export const useFicheFFTT = (id?: string) =>
  useCarte<FicheFFTT>(id && /^\d{1,12}$/.test(id) ? `/public/joueurs/${id}` : null);

export function useJoueursFFTT() {
  const { data, isLoad, isReady, err, run } = useFocused<JoueursFFTT | null>('/public/joueurs', null);
  const { isRefresh, refresh } = useRefresh(() => run(true));
  return { liste: data, isLoad, isReady, err, retry: () => run(), isRefresh, refresh };
}
