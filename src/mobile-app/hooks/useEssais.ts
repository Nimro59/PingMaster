import { useState } from 'react';
import { WEB_URL } from '@/constants/config';
import { api, useApi, useFocused } from '@/hooks/useApi';
import { act, useSubmit } from '@/hooks/useSubmit';
import type { Essais, EssaiAge, EssaiForm, EssaiPage, EssaiRecu, EssaiReglage, EssaiStatut } from '@/types';
import { ask } from '@/utils/ask';
import { dayLong, parseDay } from '@/utils/fmt';

export const ESSAI_URL = `${WEB_URL}/essayer`;

export const AGES: { key: EssaiAge; label: string; short: string }[] = [
  { key: 'enfant', label: 'Un enfant', short: 'Enfant' },
  { key: 'ado', label: 'Un ado', short: 'Ado' },
  { key: 'adulte', label: 'Un adulte', short: 'Adulte' },
];

export const ageLabel = (a: EssaiAge) => AGES.find(x => x.key === a)?.short ?? '';

export const quand = (date: string, heure?: string | null) => {
  const d = parseDay(date);
  return `${d ? dayLong(d) : date}${heure ? ` à ${heure}` : ''}`;
};

// « 06 12 34 56 78 » or « nom@exemple.fr »: opened by the phone or the mail app; anything else stays plain text.
export function contactUrl(c: string) {
  const mail = c.match(/[^\s@]+@[^\s@]+\.[^\s@]+/);
  if (mail) return `mailto:${mail[0]}`;
  const tel = c.replace(/[\s.()-]/g, '');
  return /^\+?\d{9,14}$/.test(tel) ? `tel:${tel}` : null;
}

// Public page, without an account.
export function useEssaiPage(isOn = true) {
  const res = useApi<EssaiPage | null>(isOn ? '/public/essai' : null, null);
  const sub = useSubmit();
  const [recu, setRecu] = useState<(EssaiRecu & { prenom: string }) | null>(null);

  const send = (f: EssaiForm) =>
    sub.run(async () => {
      const r = await api.post<EssaiRecu>('/public/essai', f);
      setRecu({ ...r, prenom: f.prenom });
    });

  return { ...res, sub, send, recu, again: () => setRecu(null) };
}

// Coaches and bureau: who is coming, and the page itself.
export function useEssais() {
  const res = useFocused<Essais | null>('/essais', null);
  const [busy, setBusy] = useState<string | null>(null);

  const run = async (cle: string, job: () => Promise<Essais>, title = 'Enregistrement impossible') => {
    setBusy(cle);
    const e = await act(job, title);
    setBusy(null);
    if (e) res.setData(e);
    return !!e;
  };

  return {
    ...res,
    busy,
    setPage: (r: EssaiReglage) => run('page', () => api.put('/admin/essai', r)),
    mark: (id: number, statut: EssaiStatut) => run(`${id}-${statut}`, () => api.patch(`/essais/${id}`, { statut })),
    remove: async (id: number, prenom: string) =>
      (await ask(`Effacer ${prenom} ?`, 'Son prénom, son contact et son mot sont effacés tout de suite.', 'Effacer', true)) &&
      run(`${id}-x`, () => api.del(`/essais/${id}`)),
  };
}
