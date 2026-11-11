import { useFocusEffect } from 'expo-router';
import { useCallback } from 'react';
import { api, useApi } from '@/hooks/useApi';
import { act } from '@/hooks/useSubmit';
import type { Entraineur, Fermeture, Groupe } from '@/types';

export type CreneauForm = {
  groupe_id: number;
  jour_semaine: number;
  heure_debut: string;
  heure_fin: string;
  lieu: string | null;
  entraineur_id: number | null;
};

export type FermetureForm = { du: string; au: string; groupe_id: number | null; motif: string; prevenir: boolean };

export function useGroupes() {
  const { data, isReady, err, run } = useApi<Groupe[]>('/groupes', []);

  useFocusEffect(
    useCallback(() => {
      run(true);
    }, [run]),
  );

  return { groupes: data, isReady, err, reload: run };
}

export function useFermetures() {
  const { data, isReady, err, run } = useApi<Fermeture[]>('/fermetures', []);

  useFocusEffect(
    useCallback(() => {
      run(true);
    }, [run]),
  );

  return { fermetures: data, isReady, err, reload: run };
}

export function useEntraineurs(isOn: boolean) {
  const { data, run } = useApi<Entraineur[]>(isOn ? '/entraineurs' : null, []);

  useFocusEffect(
    useCallback(() => {
      run(true);
    }, [run]),
  );

  return data;
}

// Each call returns null on failure (message already shown).
export const groupeApi = {
  create: (nom: string) => act(() => api.post<{ id: number }>('/groupes', { nom }), 'Création impossible'),
  rename: (id: number, nom: string) => act(() => api.patch(`/groupes/${id}`, { nom }), 'Renommage impossible'),
  remove: (id: number) => act(() => api.del(`/groupes/${id}`), 'Suppression impossible'),
  setJoueurs: (id: number, joueur_ids: number[]) =>
    act(() => api.put(`/groupes/${id}/joueurs`, { joueur_ids }), 'Enregistrement impossible'),
  addCreneau: (c: CreneauForm) => act(() => api.post('/creneaux', c), 'Création impossible'),
  editCreneau: (id: number, c: Partial<CreneauForm>) => act(() => api.patch(`/creneaux/${id}`, c), 'Modification impossible'),
  removeCreneau: (id: number) => act(() => api.del(`/creneaux/${id}`), 'Suppression impossible'),
  addFermeture: (f: FermetureForm) =>
    act(() => api.post<{ seances_annulees: number }>('/fermetures', f), 'Fermeture impossible'),
  removeFermeture: (id: number) => act(() => api.del(`/fermetures/${id}`), 'Suppression impossible'),
};
