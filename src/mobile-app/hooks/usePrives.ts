import { useFocusEffect } from 'expo-router';
import { useCallback } from 'react';
import { POLL } from '@/constants/config';
import { api, useApi, useFocused } from '@/hooks/useApi';
import { useSession } from '@/hooks/useSession';
import { act } from '@/hooks/useSubmit';
import type { ContactPrive, Membre, Moi, Prives } from '@/types';
import { ask } from '@/utils/ask';

const NONE: Prives = { disponible: false, actif: false, conversations: [] };

export function usePrives() {
  const { data, isReady, err, run } = useApi<Prives>('/prives', NONE);

  useFocusEffect(
    useCallback(() => {
      run(true);
      const id = setInterval(() => run(true), POLL.canaux);
      return () => clearInterval(id);
    }, [run]),
  );

  return { prives: data, isReady, err, reload: run };
}

// Members I may write to: read once the sheet (or the directory) opens.
export const useContacts = (isOn: boolean) => useFocused<ContactPrive[]>(isOn ? '/prives/contacts' : null, []);

export const openPrive = async (compteId: number) =>
  (await act(() => api.post<{ id: number }>(`/prives/${compteId}`), 'Message privé impossible'))?.id ?? null;

export async function setBlocage(m: Membre, bloque: boolean) {
  const msg = 'Vous ne pourrez plus vous écrire en privé. Les canaux du club ne changent pas, et rien ne lui est signalé.';
  if (bloque && !(await ask(`Bloquer ${m.prenom} ${m.nom} ?`, msg, 'Bloquer', true))) return false;
  return (await act(() => api.put(`/prives/${m.id}/blocage`, { bloque }), 'Réglage impossible')) !== null;
}

// Settings: whether private messages are open for this account, and the members it blocked.
export function useReglagesPrives() {
  const { moi, setMoi } = useSession();
  const { data, run: reload } = useFocused<Prives>('/prives', NONE);
  const { data: bloques, run } = useFocused<Membre[]>('/prives/blocages', []);

  const setActif = async (prive: boolean) => {
    const next = await act(() => api.patch<Moi>('/moi', { prive }), 'Réglage impossible');
    if (next) setMoi(next);
    reload(true);
  };

  const unblock = async (m: Membre) => {
    if (await setBlocage(m, false)) run(true);
  };

  return { isOpen: data.disponible, isActif: !!moi?.prive, setActif, bloques, unblock };
}
