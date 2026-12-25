import { useState } from 'react';
import { isToday, phaseOf, useNow, usePointage, useSeances } from '@/hooks/useSeances';

// Home card: the session in progress or the next one with one of the account's players (2 weeks ahead).
export function useCheckIn() {
  const { seances, inscrit, isReady, reload } = useSeances(0, 13);
  const now = useNow();
  const { busy, mark, come } = usePointage(() => reload(true));
  const [isPick, setPick] = useState(false);

  const cible =
    seances.find(s => {
      if (!s.mes.length) return false;
      const p = phaseOf(s, now);
      return p === 'avant' || p === 'ouvert' || (p === 'annulee' && isToday(s));
    }) ?? null;
  const phase = cible ? phaseOf(cible, now) : null;
  const todo = cible && phase === 'ouvert' ? cible.mes.filter(m => m.statut !== 'present' && !m.par_encadrement) : [];

  const send = (joueurId: number) => (cible ? mark(cible.id, joueurId, { statut: 'present' }) : Promise.resolve(false));

  const checkIn = () => {
    if (todo.length === 1) send(todo[0].joueur_id);
    else if (todo.length > 1) setPick(true);
  };

  return {
    cible,
    phase,
    inscrit,
    isReady,
    isDone: phase === 'ouvert' && !!cible?.mes.every(m => m.statut === 'present'),
    busy,
    isPick,
    checkIn,
    send,
    come: () => (cible ? come(cible.id, cible.mes[0].joueur_id, true) : Promise.resolve(false)),
    reload,
    closePick: () => setPick(false),
  };
}
