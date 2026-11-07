import { useState } from 'react';
import { api, errMsg } from '@/hooks/useApi';
import type { Lien } from '@/types';
import { tell } from '@/utils/ask';
import { today } from '@/utils/fmt';
import { hap } from '@/utils/hap';

const key = (id: number, date = today()) => `${date}:${id}`;

export function useCheckIn(liens: Lien[]) {
  const [done, setDone] = useState<Partial<Record<string, boolean>>>({});
  const [isPick, setPick] = useState(false);

  const isDone = (id: number) => !!done[key(id)];

  const send = async (id: number) => {
    const date = today();
    const k = key(id, date);
    setDone(d => ({ ...d, [k]: true }));
    hap.ok();
    try {
      await api.post('/presences', { joueur_id: id, date, statut: 'present' });
    } catch (e) {
      setDone(d => ({ ...d, [k]: false }));
      hap.err();
      tell('Erreur',errMsg(e, 'Impossible de valider la présence.'));
    }
  };

  const checkIn = () => {
    if (liens.length === 1) send(liens[0].joueur_id);
    else if (liens.length > 1) setPick(true);
  };

  return {
    isDone,
    nbDone: liens.filter(l => isDone(l.joueur_id)).length,
    isPick,
    checkIn,
    send,
    closePick: () => setPick(false),
  };
}
