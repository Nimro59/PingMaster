import { useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { api, errMsg, errStatus } from '@/hooks/useApi';
import { useRefresh } from '@/hooks/useStats';
import type { Fiche } from '@/types';

export function useFiche(id?: string) {
  const [fiche, setFiche] = useState<Fiche | null>(null);
  const [isLoad, setLoad] = useState(false);
  const [isReady, setReady] = useState(false);
  const [isGone, setGone] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const run = useCallback(
    async (silent = false) => {
      if (!id || !/^\d+$/.test(id)) {
        setGone(true);
        setReady(true);
        return;
      }
      if (!silent) setLoad(true);
      try {
        setFiche(await api.get<Fiche>(`/joueurs/${id}`));
        setGone(false);
        setErr(null);
      } catch (e) {
        // 404: unknown player, or an inactive one this account may no longer see.
        const isMissing = errStatus(e) === 404;
        setGone(isMissing);
        if (isMissing) setFiche(null);
        setErr(errMsg(e));
      } finally {
        setReady(true);
        if (!silent) setLoad(false);
      }
    },
    [id],
  );

  const { isRefresh, refresh } = useRefresh(() => run(true));

  useFocusEffect(
    useCallback(() => {
      run(true);
    }, [run]),
  );

  return { fiche, isLoad, isReady, isGone, err, retry: () => run(), isRefresh, refresh };
}
