import { useState } from 'react';
import { api, useFocused } from '@/hooks/useApi';
import { act } from '@/hooks/useSubmit';
import type { Dossiers, DossierEtat, Suivi, SuiviLicencie } from '@/types';
import { ask } from '@/utils/ask';

export type Piece = Exclude<keyof DossierEtat, 'complet' | 'manque' | 'licence_fftt'>;

export const PIECES: { key: Piece; label: string; short: string }[] = [
  { key: 'licence', label: 'Licence', short: 'Lic.' },
  { key: 'cotisation', label: 'Cotisation', short: 'Cot.' },
  { key: 'sante', label: 'Attestation santé', short: 'Santé' },
  { key: 'autorisation', label: 'Autorisation parentale', short: 'Aut.' },
];

// Image rights and enrolment file of my players (me, my children).
export function useSuivi() {
  const { data, setData, isReady, run } = useFocused<Suivi | null>('/moi/suivi', null);
  const [busy, setBusy] = useState<number | null>(null);

  const setImage = async (joueurId: number, autorise: boolean) => {
    setBusy(joueurId);
    const l = await act(() => api.put<SuiviLicencie>(`/moi/droit-image/${joueurId}`, { autorise }), 'Réponse impossible');
    setBusy(null);
    if (l && data) setData({ ...data, licencies: data.licencies.map(x => (x.joueur_id === joueurId ? l : x)) });
  };

  return { suivi: data, isReady, reload: run, busy, setImage };
}

// Bureau: enrolment files of the season and image rights given on paper.
export function useDossiers(saison: string | null) {
  const { data, setData, isReady, err, run } = useFocused<Dossiers | null>(
    `/admin/dossiers${saison ? `?saison=${saison}` : ''}`,
    null,
  );
  const [busy, setBusy] = useState<string | null>(null);

  const patchLine = async (cle: string, job: () => Promise<Dossiers['joueurs'][number]>) => {
    setBusy(cle);
    const l = await act(job, 'Enregistrement impossible');
    setBusy(null);
    if (l && data) setData({ ...data, joueurs: data.joueurs.map(x => (x.joueur_id === l.joueur_id ? l : x)) });
    return !!l;
  };

  const setPiece = (joueurId: number, piece: Piece, value: boolean) =>
    patchLine(`${joueurId}-${piece}`, () =>
      api.put(`/admin/dossiers/${joueurId}`, { saison: data?.saison, [piece]: value }),
    );

  const setImage = (joueurId: number, autorise: boolean | null) =>
    patchLine(`${joueurId}-image`, () => api.put(`/admin/droit-image/${joueurId}`, { autorise }));

  const relancer = async (ids: number[]) => {
    const msg = 'Une notification rappelle ce qui manque aux comptes rattachés (une fois par jour au plus).';
    if (!ids.length || !(await ask(`Relancer ${ids.length} dossier${ids.length > 1 ? 's' : ''} ?`, msg, 'Relancer'))) {
      return null;
    }
    setBusy('relance');
    const r = await act(
      () => api.post<{ relances: number; sans_compte: number }>('/admin/dossiers/relance', { joueur_ids: ids }),
      'Relance impossible',
    );
    setBusy(null);
    return r;
  };

  return { dos: data, isReady, err, reload: run, busy, setPiece, setImage, relancer };
}
