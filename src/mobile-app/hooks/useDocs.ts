import { api, useFocused } from '@/hooks/useApi';
import { act } from '@/hooks/useSubmit';
import type { Contact, Doc, DocCategorie } from '@/types';
import { ask } from '@/utils/ask';

export const DOC_CATS: { key: DocCategorie; label: string }[] = [
  { key: 'club', label: 'Le club' },
  { key: 'inscription', label: 'Inscription' },
  { key: 'autre', label: 'Autres' },
];

export function useDocuments() {
  const { data, isReady, err, run } = useFocused<Doc[]>('/documents', []);
  const save = async (f: Omit<Doc, 'id'>, id?: number) => {
    const ok = (await act(() => (id ? api.patch(`/documents/${id}`, f) : api.post('/documents', f)), 'Enregistrement impossible')) !== null;
    if (ok) run(true);
    return ok;
  };
  const remove = async (d: Doc) => {
    if (!(await ask('Retirer ce document ?', `« ${d.titre} » ne sera plus proposé aux membres.`, 'Retirer', true))) return;
    if ((await act(() => api.del(`/documents/${d.id}`), 'Suppression impossible')) !== null) run(true);
  };
  return { docs: data, isReady, err, reload: run, save, remove };
}

export function useAnnuaire() {
  const { data, isReady, err, run } = useFocused<Contact[]>('/annuaire', []);
  return { contacts: data, isReady, err, reload: run };
}
