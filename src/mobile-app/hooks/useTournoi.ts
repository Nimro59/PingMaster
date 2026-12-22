import { useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { POLL } from '@/constants/config';
import { api, errMsg, useApi } from '@/hooks/useApi';
import { byName } from '@/hooks/usePlayers';
import { act as submit } from '@/hooks/useSubmit';
import type { InviteFFTT, Joueur, Match, Palmares, Participant, Statut, Tableau, Tournoi, TournoiDetail } from '@/types';
import { ask, tell } from '@/utils/ask';
import { hap } from '@/utils/hap';

export type Tab = 'inscrits' | 'poules' | 'tableau' | 'tables' | 'classement';

export type Reglages = Partial<
  Pick<
    Tournoi,
    | 'nom'
    | 'nb_tables'
    | 'jour'
    | 'heure'
    | 'cloture'
    | 'description'
    | 'double'
    | 'manches'
    | 'places'
    | 'consolante'
    | 'detail'
    | 'handicap_pas'
    | 'handicap_max'
    | 'arbitrage'
  >
>;

export type Entry = {
  joueur_id?: number;
  nom_invite?: string;
  points?: number;
  partenaire_id?: number;
  nom_invite2?: string;
  points2?: number;
};

export type ScoreIn = { score1?: number; score2?: number; manches?: [number, number][]; forfait?: 1 | 2 };

type Act = 'save' | 'add' | 'del' | 'gen' | 'close' | 'score' | 'table';
type Round = { tour: string; matchs: Match[] };
export type Col = { key: string; title: string; matchs: Match[] };
export type Bloc = { key: string; place: number; size: number; cols: Col[] };

export const BYE = 'Exempté';
export const TAB_OF: Record<Statut, Tab> = {
  inscription: 'inscrits',
  poules: 'tables',
  tableau: 'tables',
  termine: 'classement',
};

// A game is won at 11 with a 2-point lead (12-10, 13-11... after 10-10).
export const isSet = (a: number, b: number) => {
  const hi = Math.max(a, b);
  const lo = Math.min(a, b);
  return hi >= 11 && hi - lo >= 2 && (hi === 11 || hi - lo === 2);
};

export const hasBye = (m: Match) => m.j1_id == null || m.j2_id == null;
export const winSide = (m: Match) => (m.termine ? Math.sign(m.s1 - m.s2) : 0);
export const played = (matchs: Match[]) => matchs.filter(m => m.termine).length;
export const isLive = (s: Statut) => s === 'poules' || s === 'tableau';

export function winnerOf(m: Match) {
  const w = winSide(m);
  if (!w) return null;
  return w > 0 ? m.j1 : m.j2;
}

export const tours = (matchs: Match[]) =>
  [...matchs]
    .sort((a, b) => parseInt(a.tour) - parseInt(b.tour))
    .reduce<Round[]>((acc, m) => {
      const last = acc[acc.length - 1];
      if (last?.tour === m.tour) last.matchs.push(m);
      else acc.push({ tour: m.tour, matchs: [m] });
      return acc;
    }, []);

// A sub-tableau (place, size) starts a bracket of its own when it is the root or takes the losers of its parent:
// main bracket first, then places 3-4, 5-8, 7-8... Matches between two byes are hidden.
export function blocs(tb: Tableau): Bloc[] {
  const by = new Map<string, Match[]>();
  for (const m of tb.matchs) {
    if (m.place == null || m.taille == null || (m.j1_id == null && m.j2_id == null)) continue;
    const k = `${m.place}-${m.taille}`;
    by.set(k, [...(by.get(k) ?? []), m]);
  }
  const roots = [...by.keys()]
    .map(k => k.split('-').map(Number))
    .filter(([p, s]) => (p === tb.debut && s === tb.taille) || (p - tb.debut) % (2 * s) !== 0)
    .sort((a, b) => a[0] - b[0]);
  return roots.map(([p, size]) => {
    const cols: Col[] = [];
    for (let s = size; s >= 2; s /= 2) {
      const matchs = (by.get(`${p}-${s}`) ?? []).sort((a, b) => (a.ordre ?? 0) - (b.ordre ?? 0));
      if (matchs.length) cols.push({ key: `${p}-${s}`, title: tourLabel(matchs[0].tour, matchs.length > 1), matchs });
    }
    return { key: `${p}-${size}`, place: p, size, cols };
  });
}

const TOURS: Record<string, string> = { '1/2': 'Demi-finale', '1/4': 'Quart de finale', '1/8': 'Huitième', '1/16': 'Seizième' };

function tourLabel(tour: string, isMany = false) {
  const label = TOURS[tour] ?? tour;
  return isMany && TOURS[tour] ? label.replace(/^(Demi-finale|\p{L}+)/u, '$1s') : label;
}

export const context = (m: Match) =>
  m.poule === 'Tableau'
    ? tourLabel(m.tour)
    : m.poule === 'Consolante'
      ? `Consolante, ${tourLabel(m.tour).toLowerCase()}`
      : `Poule ${m.poule}, tour ${m.tour}`;

export function freePlayers(list: Joueur[], parts: Participant[]) {
  const taken = new Set(parts.flatMap(p => [p.joueur_id, p.joueur2_id]));
  return list.filter(j => !taken.has(j.id)).sort(byName);
}

export const findGuest = (licence: string) =>
  submit(() => api.post<InviteFFTT>('/tournois/invite', { licence }), 'Joueur non trouvé');

export function formatLabel(t: Tournoi) {
  return [
    t.double ? 'Double' : 'Simple',
    `${t.manches} manches gagnantes`,
    t.places ? 'tous classés' : t.consolante ? 'consolante' : null,
    t.handicap_pas ? 'handicap' : null,
  ]
    .filter(Boolean)
    .join(', ');
}

// Score of a broadcast match: the games' detail when it matches the sets won, else the sets only.
export async function saveLive(matchId: number, st1: number, st2: number, sets: [number, number][]) {
  const g1 = sets.filter(([a, b]) => a > b).length;
  const isFull = sets.every(([a, b]) => isSet(a, b)) && g1 === st1 && sets.length - g1 === st2;
  try {
    await api.post(
      '/tournois/match',
      isFull ? { match_id: matchId, manches: sets } : { match_id: matchId, score1: st1, score2: st2 },
    );
    hap.ok();
    return true;
  } catch (e) {
    hap.err();
    tell('Score non enregistré', `${errMsg(e)} Saisis-le depuis le tournoi.`);
    return false;
  }
}

const fail = (msg: string) => {
  hap.err();
  tell('Erreur', msg);
  return false;
};

function useAct() {
  const [busy, setBusy] = useState<Act | null>(null);

  const act = async (kind: Act, fn: () => Promise<void>) => {
    setBusy(kind);
    try {
      await fn();
      hap.ok();
      return true;
    } catch (e) {
      return fail(errMsg(e));
    } finally {
      setBusy(null);
    }
  };

  return { busy, act };
}

export function useTournois() {
  const { data: list, isLoad, isReady, err, run } = useApi<Tournoi[]>('/tournois', []);
  const pal = useApi<Palmares | null>('/tournois/palmares', null);
  const { busy, act } = useAct();

  useFocusEffect(
    useCallback(() => {
      run(true);
    }, [run]),
  );

  const create = async (r: Reglages) => {
    let id: number | null = null;
    const isOk = await act('save', async () => {
      id = (await api.post<{ id: number }>('/tournois', r)).id;
      run(true);
    });
    return isOk ? id : null;
  };

  return { list, isLoad, isReady, err, refresh: run, create, isSaving: busy === 'save', pal };
}

export function useTournoi(id: number) {
  const { data, isLoad, isReady, err, run } = useApi<TournoiDetail | null>(`/tournois/${id}`, null);
  const [isRefresh, setRefresh] = useState(false);
  const { busy, act } = useAct();
  const status = data?.tournoi.status;
  const isRun = !!status && isLive(status);

  useFocusEffect(
    useCallback(() => {
      run(true);
      if (!isRun) return;
      const t = setInterval(() => run(true), POLL.tournoi);
      return () => clearInterval(t);
    }, [run, isRun]),
  );

  const reload = async () => {
    setRefresh(true);
    await run(true);
    setRefresh(false);
  };

  const call = (kind: Act, fn: () => Promise<unknown>) =>
    act(kind, async () => {
      await fn();
      await run(true);
    });

  const save = (r: Reglages) => call('save', () => api.patch(`/tournois/${id}`, r));

  const remove = async () => {
    if (!(await ask('Supprimer le tournoi', 'Inscrits, matchs et résultats seront effacés.', 'Supprimer', true))) {
      return false;
    }
    return act('del', async () => {
      await api.del(`/tournois/${id}`);
    });
  };

  const register = (e: Entry) => call('add', () => api.post('/tournois/inscription', { tournoi_id: id, ...e }));

  const unregister = async (p: Participant) => {
    if (!(await ask('Désinscription', `Retirer ${p.nom} du tournoi ?`, 'Retirer', true))) return false;
    return call('del', () => api.del(`/tournois/${id}/participants/${p.id}`));
  };

  const launch = async () => {
    if (!(await ask('Lancement', 'Clore les inscriptions, former les poules et appeler les premiers matchs ?', 'Lancer'))) {
      return false;
    }
    return call('gen', () => api.post(`/tournois/${id}/generation`));
  };

  const closePools = async () => {
    if (!(await ask('Fin des poules', 'Générer les tableaux à partir du classement des poules ?', 'Générer'))) return false;
    return call('close', () => api.post(`/tournois/${id}/cloture-poules`));
  };

  const score = (match_id: number, s: ScoreIn) => call('score', () => api.post('/tournois/match', { match_id, ...s }));

  const table = (m: Match, num: number | null) =>
    call('table', () => api.post(`/tournois/matchs/${m.id}/table`, { table: num }));

  return {
    d: data,
    isLoad,
    isReady,
    err,
    retry: () => run(),
    isRefresh,
    reload,
    busy,
    save,
    remove,
    register,
    unregister,
    launch,
    closePools,
    score,
    table,
  };
}
