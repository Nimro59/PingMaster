import { useNavigation, usePreventRemove } from '@react-navigation/native';
import { useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { POLL } from '@/constants/config';
import { api, errMsg } from '@/hooks/useApi';
import type { Live } from '@/types';
import { ask, tell } from '@/utils/ask';
import { hap } from '@/utils/hap';

type Lives = { club: Live[] };
export type Side = 1 | 2;
export type Board = { s1: number; s2: number; st1: number; st2: number; srv: number };
export type SetPts = [number, number];
type Manche = { pts: SetPts; gagnant: Side; first: Side };
type Init = { j1?: string; j2?: string; tm?: string; re?: number; onEnd?: (b: Board, sets: SetPts[]) => Promise<void> | void };

const ZERO: Board = { s1: 0, s2: 0, st1: 0, st2: 0, srv: 1 };

const other = (p: Side): Side => (p === 1 ? 2 : 1);

// ITTF rule: the service changes every two points, then at every point from 10-10. first: who served first in the set.
function srvOf(first: Side, s1: number, s2: number): Side {
  const n = s1 + s2;
  const isFirst = s1 >= 10 && s2 >= 10 ? n % 2 === 0 : Math.floor(n / 2) % 2 === 0;
  return isFirst ? first : other(first);
}

// Set over: 11 points at least, two ahead.
const winnerOf = ({ s1, s2 }: Board): Side | null =>
  Math.max(s1, s2) >= 11 && Math.abs(s1 - s2) >= 2 ? (s1 > s2 ? 1 : 2) : null;

// tm: tournament match broadcast from its table (live id « tournoi-<id> », score saved at the end).
// re: championship match (rencontre) the broadcast belongs to.
export function useLive(init: Init = {}) {
  const nav = useNavigation();
  const [lives, setLives] = useState<Live[]>([]);
  const [isReady, setReady] = useState(false);
  const [isRefresh, setRefresh] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [isArb, setArb] = useState(false);
  const [j1, setJ1] = useState(init.j1 ?? '');
  const [j2, setJ2] = useState(init.j2 ?? '');
  const [matchId, setMatchId] = useState('');
  const [board, setBoard] = useState(ZERO);
  const [first, setFirst] = useState<Side>(1);
  const [hist, setHist] = useState<Manche[]>([]);

  const fetchLives = useCallback(async () => {
    try {
      const data = await api.get<Lives>('/lives');
      setLives(data.club);
      setErr(null);
    } catch (e) {
      setErr(errMsg(e));
    } finally {
      setReady(true);
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      if (isArb) return;
      fetchLives();
      const id = setInterval(fetchLives, POLL.live);
      return () => clearInterval(id);
    }, [isArb, fetchLives]),
  );

  const refresh = async () => {
    setRefresh(true);
    await fetchLives();
    setRefresh(false);
  };

  const push = (id: string, { s1, s2, st1, st2, srv }: Board) => {
    api
      .post('/lives/update', {
        match_id: id,
        joueur1: j1,
        joueur2: j2,
        score1: s1,
        score2: s2,
        set1: st1,
        set2: st2,
        service: srv,
        ...(init.re ? { rencontre_id: init.re } : {}),
      })
      .catch(() => {});
  };

  const apply = (next: Board) => {
    setBoard(next);
    push(matchId, next);
  };

  const canStart = !!j1 && !!j2;

  const start = () => {
    if (!canStart) return false;
    // tm comes from a link and becomes part of an API path: digits only
    const tm = init.tm && /^\d{1,9}$/.test(init.tm) ? init.tm : null;
    const id = tm ? `tournoi-${tm}` : Date.now().toString();
    setMatchId(id);
    setBoard(ZERO);
    setFirst(1);
    setHist([]);
    setArb(true);
    push(id, ZERO);
    hap.ok();
    return true;
  };

  const point = (p: Side, d: number) => {
    const s1 = p === 1 ? Math.max(0, board.s1 + d) : board.s1;
    const s2 = p === 2 ? Math.max(0, board.s2 + d) : board.s2;
    if (d > 0) hap.hit();
    else hap.tap();
    apply({ ...board, s1, s2, srv: srvOf(first, s1, s2) });
  };

  const flip = () => {
    const next = other(first);
    hap.tap();
    setFirst(next);
    apply({ ...board, srv: srvOf(next, board.s1, board.s2) });
  };

  const addSet = (p: Side) => {
    const next = other(first);
    hap.ok();
    setHist(h => [...h, { pts: [board.s1, board.s2], gagnant: p, first }]);
    setFirst(next);
    apply({ s1: 0, s2: 0, st1: board.st1 + (p === 1 ? 1 : 0), st2: board.st2 + (p === 2 ? 1 : 0), srv: next });
  };

  const undoSet = () => {
    const last = hist[hist.length - 1];
    if (!last) return;
    const [s1, s2] = last.pts;
    hap.tap();
    setHist(h => h.slice(0, -1));
    setFirst(last.first);
    apply({
      s1,
      s2,
      st1: board.st1 - (last.gagnant === 1 ? 1 : 0),
      st2: board.st2 - (last.gagnant === 2 ? 1 : 0),
      srv: srvOf(last.first, s1, s2),
    });
  };

  const end = async (then?: () => void) => {
    const last = board;
    const sets = hist.map(m => m.pts);
    try {
      await api.del(`/lives/${encodeURIComponent(matchId)}`);
      hap.ok();
      setArb(false);
      setBoard(ZERO);
      setHist([]);
      await init.onEnd?.(last, sets);
      then?.();
    } catch (e) {
      hap.err();
      tell('Erreur', errMsg(e));
    }
  };

  const askEnd = async (then?: () => void) => {
    if (await ask('Fin du match', 'Arrêter la diffusion ?', 'Arrêter', true)) await end(then);
  };

  const stop = () => askEnd();

  usePreventRemove(isArb, ({ data }) => askEnd(() => nav.dispatch(data.action)));

  return {
    lives,
    isReady,
    err,
    isRefresh,
    refresh,
    isArb,
    j1,
    j2,
    setJ1,
    setJ2,
    canStart,
    start,
    board,
    point,
    addSet,
    flip,
    undoSet,
    manches: hist.map(m => m.pts),
    gagnant: winnerOf(board),
    stop,
  };
}
