import { useMemo } from 'react';
import { useCanaux } from '@/hooks/useCanaux';
import { usePrives } from '@/hooks/usePrives';
import type { Canal, Prive, Salon } from '@/types';

export type Conv = Canal & Partial<Pick<Prive, 'ouvert'> & Pick<Salon, 'membres' | 'gere'>>;

// Every conversation of the account, the latest message first; those nobody has written in yet come last, club channels first.
export function useConversations() {
  const { canaux, isReady, err, reload } = useCanaux();
  const { prives, reload: reloadPrives } = usePrives();
  const list = useMemo<Conv[]>(
    () => [...canaux, ...(prives.salons ?? []), ...prives.conversations].sort((a, b) => (b.dernier?.id ?? 0) - (a.dernier?.id ?? 0)),
    [canaux, prives],
  );
  return { list, prives, isReady, err, reload: () => Promise.all([reload(true), reloadPrives(true)]) };
}
