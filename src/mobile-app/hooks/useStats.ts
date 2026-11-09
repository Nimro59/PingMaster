import { useFocusEffect } from 'expo-router';
import { useCallback, useMemo, useState } from 'react';
import type { Tone } from '@/constants/theme';
import { useApi } from '@/hooks/useApi';
import { byPts } from '@/hooks/usePlayers';
import type { Classement, ClassementJoueur } from '@/types';
import { catGroup, search, sinceLabel, type CatGroup } from '@/utils/fmt';

export type Tri = 'pts' | 'prog' | 'assid';
export type Sexe = 'tous' | 'F' | 'M';
export type Cat = 'toutes' | CatGroup;
export type Filtre = { tri: Tri; sexe: Sexe; cat: Cat; q: string };

export type Ranked = ClassementJoueur & { rank: number; since: string | null };

type Val = (p: ClassementJoueur) => number | null;

// Points and progression rank only the classés (licence compétition with points): Loisir licences and
// non-licenciés only show in the attendance ranking (decision 7 of the lot 2 plan).
// A hidden attendance (minor seen by another member) is an absent key, so it never ranks.
const VAL: Record<Tri, Val> = {
  pts: p => (p.classe ? p.points : null),
  prog: p => (p.classe ? p.progression : null),
  assid: p => p.assiduite?.pourcentage ?? null,
};

const TIE: Record<Tri, (a: ClassementJoueur, b: ClassementJoueur) => number> = {
  pts: () => 0,
  prog: byPts,
  assid: (a, b) => (b.assiduite?.present ?? 0) - (a.assiduite?.present ?? 0) || byPts(a, b),
};

export const assidTone = (pct: number): Tone => (pct > 80 ? 'success' : pct > 50 ? 'live' : 'danger');

export const progTone = (d?: number | null): Tone =>
  !d || Math.round(d) === 0 ? 'muted' : d > 0 ? 'success' : 'danger';

export function useRefresh(job: () => Promise<unknown>) {
  const [isRefresh, setRefresh] = useState(false);

  const refresh = async () => {
    setRefresh(true);
    try {
      await job();
    } finally {
      setRefresh(false);
    }
  };

  return { isRefresh, refresh };
}

// Competition ranking: equal values share a rank (1, 1, 3).
function rank(list: ClassementJoueur[], tri: Tri, since: (p: ClassementJoueur) => string | null): Ranked[] {
  const val = VAL[tri];
  const rows = list.flatMap(p => {
    const v = val(p);
    return v === null ? [] : [{ p, v }];
  });
  rows.sort((a, b) => b.v - a.v || TIE[tri](a.p, b.p));
  let cur = 0;
  return rows.map(({ p, v }, i) => {
    if (i === 0 || v !== rows[i - 1].v) cur = i + 1;
    return { ...p, rank: cur, since: since(p) };
  });
}

export function useStats({ tri, sexe, cat, q }: Filtre) {
  const { data, isReady, err, run } = useApi<Classement | null>('/classement', null);
  const { isRefresh, refresh } = useRefresh(() => run(true));

  useFocusEffect(
    useCallback(() => {
      run(true);
    }, [run]),
  );

  const phase = data?.phase ?? null;
  const joueurs = useMemo(() => data?.joueurs ?? [], [data]);

  const base = useMemo(
    () =>
      joueurs.filter(p => (sexe === 'tous' || p.sexe === sexe) && (cat === 'toutes' || catGroup(p.categorie) === cat)),
    [joueurs, sexe, cat],
  );

  const ranked = useMemo(
    () => rank(base, tri, p => (phase ? sinceLabel(p.depuis, phase) : null)),
    [base, tri, phase],
  );

  const list = useMemo(() => search(ranked, q, p => `${p.nom} ${p.prenom}`), [ranked, q]);

  const assids = base.flatMap(p => (p.assiduite ? [p.assiduite.pourcentage] : []));
  const avg = assids.length ? Math.round(assids.reduce((t, v) => t + v, 0) / assids.length) : null;

  return {
    phase,
    maj: data?.maj ?? null,
    joueurs,
    list,
    top: ranked.slice(0, 3),
    total: base.length,
    avg,
    isReady,
    err,
    isRefresh,
    refresh,
  };
}
