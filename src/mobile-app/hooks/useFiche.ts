import { useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { api, errMsg, errStatus, useFocused } from '@/hooks/useApi';
import { useRefresh } from '@/hooks/useStats';
import type { CriteriumFFTT, EquipesFFTT, FeuilleFFTT, Fiche, FicheFFTT, JoueursFFTT, PouleFFTT, TourCritFFTT } from '@/types';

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

export function useEquipesFFTT() {
  const { data, isLoad, isReady, err, run } = useFocused<EquipesFFTT | null>('/public/equipes', null);
  const { isRefresh, refresh } = useRefresh(() => run(true));
  return { liste: data, isLoad, isReady, err, retry: () => run(), isRefresh, refresh };
}

// cle: "<FFTT team id>-<poule id>"; renc: FFTT id of a played match of the club.
const isCle = (cle?: string) => !!cle && /^\d{1,9}-\d{1,9}$/.test(cle);

export const usePouleFFTT = (cle?: string) => useCarte<PouleFFTT>(isCle(cle) ? `/public/equipes/${cle}` : null);

export const useFeuilleFFTT = (cle?: string, renc?: string) =>
  useCarte<FeuilleFFTT>(isCle(cle) && renc && /^\d{1,12}$/.test(renc) ? `/public/equipes/${cle}/rencontres/${renc}` : null);

export function useCriteriumFFTT() {
  const { data, isLoad, isReady, err, run } = useFocused<CriteriumFFTT | null>('/public/criterium', null);
  const { isRefresh, refresh } = useRefresh(() => run(true));
  return { liste: data, isLoad, isReady, err, retry: () => run(), isRefresh, refresh };
}

// tableau: FFTT id of a group of a tour played by the club's players.
export const useTourCritFFTT = (tableau?: string) =>
  useCarte<TourCritFFTT>(tableau && /^\d{1,9}$/.test(tableau) ? `/public/criterium/${tableau}` : null);
