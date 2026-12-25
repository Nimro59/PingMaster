import { useState } from 'react';
import { api, useFocused } from '@/hooks/useApi';
import { act } from '@/hooks/useSubmit';
import type { Reprise, RepriseBilan, RepriseChoix, RepriseEquipe, RepriseForm, RepriseJoueur, RepriseLicence } from '@/types';
import { ask, tell } from '@/utils/ask';
import { colle, plural } from '@/utils/fmt';
import type { Tone } from '@/constants/theme';

export const CHOIX: { key: RepriseChoix; label: string; t: Tone }[] = [
  { key: 'oui', label: 'Oui', t: 'success' },
  { key: 'hesite', label: 'Je ne sais pas', t: 'live' },
  { key: 'non', label: 'Non', t: 'danger' },
];

export const LICENCE: { key: RepriseLicence; label: string }[] = [
  { key: 'competition', label: 'Compétition' },
  { key: 'loisir', label: 'Loisir' },
];

export const EQUIPE: { key: RepriseEquipe; label: string }[] = [
  { key: 'toujours', label: 'À chaque journée' },
  { key: 'parfois', label: 'Pour dépanner' },
  { key: 'non', label: 'Non' },
];

// « Reprend, en compétition, à chaque journée : « un vendredi sur deux » »
export const ditReprise = (r: RepriseForm | null) => (r?.mot ? colle(`${dit(r)} : « ${r.mot} »`) : dit(r));

function dit(r: RepriseForm | null) {
  if (!r) return 'Pas encore de réponse';
  if (r.choix === 'non') return 'Arrête';
  const tete = r.choix === 'oui' ? 'Reprend' : 'Hésite';
  if (r.licence !== 'competition') return r.licence ? `${tete}, en loisir` : tete;
  const equipe = r.equipe === 'toujours' ? ', à chaque journée' : r.equipe === 'parfois' ? ', pour dépanner' : '';
  return `${tete}, en compétition${equipe}`;
}

export function useReprise() {
  const res = useFocused<Reprise>('/reprise', { campagne: null, joueurs: [] });
  const [busy, setBusy] = useState<number | null>(null);

  const answer = async (id: number, f: RepriseForm) => {
    setBusy(id);
    const j = await act(() => api.put<RepriseJoueur>(`/reprise/${id}`, f), 'Réponse impossible');
    setBusy(null);
    if (j) res.setData(d => ({ ...d, joueurs: d.joueurs.map(x => (x.joueur_id === id ? j : x)) }));
    return !!j;
  };

  return { ...res, busy, answer };
}

// Bureau: opening, answers of the whole club, reminders.
export function useRepriseBureau() {
  const res = useFocused<RepriseBilan | null>('/admin/reprise', null);
  const { setData } = res;
  const [busy, setBusy] = useState<string | null>(null);

  const run = async (cle: string, job: () => Promise<RepriseBilan>, title = 'Enregistrement impossible') => {
    setBusy(cle);
    const b = await act(job, title);
    setBusy(null);
    if (b) setData(b);
    return !!b;
  };

  const close = async () => {
    const msg = 'La question disparaît de l’accueil de chacun. Les réponses restent : tu peux rouvrir plus tard.';
    if (await ask('Clore les réponses ?', msg, 'Clore')) await run('clore', () => api.post('/admin/reprise/cloture'));
  };

  const remind = async () => {
    setBusy('relance');
    const r = await act(() => api.post<{ relances: number; sans_compte: number }>('/admin/reprise/relance'), 'Relance impossible');
    setBusy(null);
    if (!r) return;
    const reste = r.sans_compte ? ` ${plural(r.sans_compte, 'licencié')} sans compte dans l’app : à appeler.` : '';
    tell('Relance', r.relances ? `${plural(r.relances, 'personne relancée', 'personnes relancées')}.${reste}` : `Déjà relancés aujourd’hui.${reste}`);
  };

  return {
    ...res,
    busy,
    open: (fin: string, mot: string, prevenir: boolean) => run('ouvrir', () => api.post('/admin/reprise', { fin, mot, prevenir })),
    note: (id: number, f: RepriseForm) => run(String(id), () => api.put(`/admin/reprise/${id}`, f)),
    close,
    remind,
  };
}
