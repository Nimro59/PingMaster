import { useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { api, useApi } from '@/hooks/useApi';
import { act } from '@/hooks/useSubmit';
import type { Accueil, Dispo } from '@/types';

// Home « Aujourd'hui »: one request for what is left to do, the next call-up or match, and the unread counts.
export function useAccueil() {
  const { data, setData, run } = useApi<Accueil | null>('/accueil', null);
  const [busy, setBusy] = useState<number | null>(null);

  useFocusEffect(
    useCallback(() => {
      run(true);
    }, [run]),
  );

  const setDispo = async (joueurId: number, statut: Dispo) => {
    const r = data?.rencontre;
    if (!r) return;
    setBusy(joueurId);
    const ok = await act(
      () => api.put('/dispos', { saison: r.saison, phase: r.phase, journee: r.journee, joueur_id: joueurId, statut }),
      'Réponse impossible',
    );
    setBusy(null);
    if (ok === null) return;
    setData({ ...data, rencontre: { ...r, mes: r.mes.map(m => (m.joueur_id === joueurId ? { ...m, dispo: statut } : m)) } });
    run(true);
  };

  return { acc: data, reload: run, busy, setDispo };
}
