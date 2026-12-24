import { useFocusEffect } from 'expo-router';
import { useCallback, useEffect, useRef, useState } from 'react';
import { api, errMsg, errStatus, useApi, useFocused } from '@/hooks/useApi';
import { useRefresh } from '@/hooks/useStats';
import type {
  AdversaireFFTT,
  BilanDoubles,
  BilanFFTT,
  ClubFFTT,
  CriteriumFFTT,
  Duel,
  EquipesFFTT,
  FaceAFace,
  FeuilleFFTT,
  Fiche,
  FicheFFTT,
  GeneralCritFFTT,
  JoueursFFTT,
  LectureFFTT,
  PouleFFTT,
  TourCritFFTT,
} from '@/types';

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

// Comparison of two club players (FFTT ids), or of one with the points typed for an opponent.
export function useDuel(a: string | null, b: string | null, points: number | null) {
  const path = a && (b ? a !== b : points) ? `/public/duel?a=${a}&${b ? `b=${b}` : `points=${points}`}` : null;
  const { data, isLoad, isReady, err, run } = useApi<Duel | null>(path, null);
  useEffect(() => {
    run();
  }, [run]);
  // The previous answer stays out of sight while the next one is on its way.
  const isMine = !!data && data.a.id === a && (b ? data.b?.id === b : data.points === points);
  return { duel: path && isMine ? data : null, isLoad, isReady, err: path ? err : null, retry: () => run() };
}

// Their matches in the club's tournaments: members only.
export const useFaceAFace = (a?: string | null, b?: string | null) =>
  useFocused<FaceAFace | null>(a && b ? `/face-a-face?a=${a}&b=${b}` : null, null).data?.parties ?? [];

function usePublic<T>(path: string) {
  const { data, isLoad, isReady, err, run } = useFocused<T | null>(path, null);
  const { isRefresh, refresh } = useRefresh(() => run(true));
  return { liste: data, isLoad, isReady, err, run, retry: () => run(), isRefresh, refresh };
}

export const useJoueursFFTT = () => usePublic<JoueursFFTT>('/public/joueurs');
export const useClubFFTT = () => usePublic<ClubFFTT>('/public/club');
export const useEquipesFFTT = () => usePublic<EquipesFFTT>('/public/equipes');
export const useCriteriumFFTT = () => usePublic<CriteriumFFTT>('/public/criterium');

// The server reads the match sheets a few seconds at a time: asked again while some are missing and more come in.
function useLecture<T extends Pick<LectureFFTT, 'incomplet' | 'lues'>>(path: string) {
  const res = usePublic<T>(path);
  const { liste, run } = res;
  const vues = useRef(-1);

  useEffect(() => {
    if (!liste?.incomplet || liste.lues <= vues.current) return;
    vues.current = liste.lues;
    run(true);
  }, [liste, run]);

  const refresh = () => {
    vues.current = -1;
    return res.refresh();
  };

  return { ...res, refresh };
}

export const useBilanFFTT = () => useLecture<BilanFFTT>('/public/equipes/bilan');
export const useDoublesFFTT = () => useLecture<BilanDoubles>('/public/equipes/doubles');

// cle: "<FFTT team id>-<poule id>"; renc: FFTT id of a played match of the club.
const isCle = (cle?: string) => !!cle && /^\d{1,9}-\d{1,9}$/.test(cle);

export const usePouleFFTT = (cle?: string) => useCarte<PouleFFTT>(isCle(cle) ? `/public/equipes/${cle}` : null);

export const useFeuilleFFTT = (cle?: string, renc?: string) =>
  useCarte<FeuilleFFTT>(isCle(cle) && renc && /^\d{1,12}$/.test(renc) ? `/public/equipes/${cle}/rencontres/${renc}` : null);

export const useAdversaireFFTT = (cle?: string, journee?: string) =>
  useCarte<AdversaireFFTT>(
    isCle(cle) && journee && /^\d{1,2}$/.test(journee) ? `/public/equipes/${cle}/adversaire/${journee}` : null,
  );

// tableau: FFTT id of a group of a tour played by the club's players.
export const useTourCritFFTT = (tableau?: string) =>
  useCarte<TourCritFFTT>(tableau && /^\d{1,9}$/.test(tableau) ? `/public/criterium/${tableau}` : null);

export const useGeneralCritFFTT = (division?: string) =>
  useCarte<GeneralCritFFTT>(division && /^\d{1,9}$/.test(division) ? `/public/criterium/divisions/${division}` : null);
