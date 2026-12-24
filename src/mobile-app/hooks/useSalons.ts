import { useMemo } from 'react';
import { api, useFocused } from '@/hooks/useApi';
import { act } from '@/hooks/useSubmit';
import type { Membre, MembreCanal } from '@/types';
import { ask } from '@/utils/ask';
import { parNom } from '@/utils/fmt';

// Groups made by members (« salon » on the server, whose « groupes » are the training ones).
export const useMembres = (canal: number) => {
  const { data, isReady, run } = useFocused<MembreCanal[]>(canal ? `/canaux/${canal}/membres` : null, []);
  const membres = useMemo(() => [...data].sort(parNom), [data]);
  return { membres, isReady, reload: () => run(true) };
};

const done = async (job: () => Promise<unknown>, title: string) => (await act(job, title)) !== null;

export const salonApi = {
  create: async (nom: string, membres: number[]) =>
    (await act(() => api.post<{ id: number }>('/salons', { nom, membres }), 'Groupe non créé'))?.id ?? null,
  rename: (id: number, nom: string) => done(() => api.patch(`/salons/${id}`, { nom }), 'Nom non enregistré'),
  add: (id: number, membres: number[]) => done(() => api.post(`/salons/${id}/membres`, { membres }), 'Ajout impossible'),
  manage: (id: number, m: Membre, gere: boolean) => done(() => api.put(`/salons/${id}/membres/${m.id}`, { gere }), 'Réglage impossible'),
  remove: async (id: number, m: Membre) =>
    (await ask(`Retirer ${m.prenom} ${m.nom} ?`, 'Il ne verra plus la conversation.', 'Retirer', true)) &&
    done(() => api.del(`/salons/${id}/membres/${m.id}`), 'Retrait impossible'),
  leave: async (id: number, moi: number) =>
    (await ask('Quitter le groupe ?', 'Tu ne verras plus la conversation. Les autres membres voient que tu es parti.', 'Quitter', true)) &&
    done(() => api.del(`/salons/${id}/membres/${moi}`), 'Départ impossible'),
  drop: async (id: number) =>
    (await ask('Supprimer le groupe ?', 'La conversation et ses photos s’effacent pour tous ses membres.', 'Supprimer', true)) &&
    done(() => api.del(`/salons/${id}`), 'Suppression impossible'),
};
