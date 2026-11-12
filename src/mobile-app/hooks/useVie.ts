import { useState } from 'react';
import type { Tone } from '@/constants/theme';
import { api, useFocused } from '@/hooks/useApi';
import { act } from '@/hooks/useSubmit';
import type { IconName, MotifMaillot, MotifShort, ColForme, Signalement, SignalCategorie, SignalStatut, Sondage, Tenue, TenueModele } from '@/types';
import { ask } from '@/utils/ask';

// ---------------------------------------------------------------------------
// Tenues du club
// ---------------------------------------------------------------------------
export const MOTIFS: { key: MotifMaillot; label: string }[] = [
  { key: 'uni', label: 'Uni' },
  { key: 'bande', label: 'Bande' },
  { key: 'diagonale', label: 'Diagonale' },
  { key: 'rayures', label: 'Rayures' },
  { key: 'cotes', label: 'Côtés' },
  { key: 'epaules', label: 'Épaules' },
  { key: 'degrade', label: 'Dégradé' },
];

export const MOTIFS_SHORT: { key: MotifShort; label: string }[] = [
  { key: 'uni', label: 'Uni' },
  { key: 'bande', label: 'Liseré' },
  { key: 'cotes', label: 'Côtés' },
];

export const COLS: { key: ColForme; label: string }[] = [
  { key: 'rond', label: 'Rond' },
  { key: 'v', label: 'En V' },
  { key: 'polo', label: 'Polo' },
];

export const NUANCES = [
  '#FFFFFF', '#E5E7EB', '#6B7280', '#111827', '#000000', '#DC2626', '#991B1B', '#EA580C',
  '#F59E0B', '#FACC15', '#16A34A', '#065F46', '#06B6D4', '#3B82F6', '#1D4ED8', '#1E3A8A',
  '#7C3AED', '#DB2777',
];

export const VIERGE: TenueModele = {
  maillot: {
    fond: '#1D4ED8',
    manches: '#1D4ED8',
    col: '#FFFFFF',
    col_forme: 'rond',
    motif: 'uni',
    motif_couleur: '#FFFFFF',
    texte: '',
    texte_couleur: '#FFFFFF',
  },
  short: { fond: '#111827', motif: 'uni', motif_couleur: '#1D4ED8' },
};

export type TenueForm = { nom: string; periode: string; actuelle: boolean; modele: TenueModele };

export function useTenues() {
  const { data, isReady, err, run } = useFocused<Tenue[]>('/tenues', []);

  const save = async (f: TenueForm, id?: number) => {
    const corps = { nom: f.nom.trim(), periode: f.periode.trim(), actuelle: f.actuelle, modele: f.modele };
    const t = await act(() => (id ? api.patch<Tenue>(`/tenues/${id}`, corps) : api.post<Tenue>('/tenues', corps)), 'Enregistrement impossible');
    if (t) run(true);
    return t;
  };

  const remove = async (t: Tenue) => {
    if (!(await ask('Supprimer cette tenue ?', `« ${t.nom} » disparaît de la galerie du club.`, 'Supprimer', true))) return false;
    const ok = (await act(() => api.del(`/tenues/${t.id}`), 'Suppression impossible')) !== null;
    if (ok) run(true);
    return ok;
  };

  return { tenues: data, isReady, err, reload: run, save, remove };
}

// ---------------------------------------------------------------------------
// Sondages
// ---------------------------------------------------------------------------
export type SondageForm = { question: string; options: string[]; multiple: boolean; anonyme: boolean; cloture: string | null; prevenir: boolean };

export function useSondages() {
  const { data, setData, isReady, err, run } = useFocused<Sondage[]>('/sondages', []);
  const [busy, setBusy] = useState<number | null>(null);

  const put = (s: Sondage) => setData(list => list.map(x => (x.id === s.id ? s : x)));

  const vote = async (s: Sondage, options: number[]) => {
    setBusy(s.id);
    const r = await act(() => api.put<Sondage>(`/sondages/${s.id}/vote`, { options }), 'Vote impossible');
    setBusy(null);
    if (r) put(r);
  };

  const create = async (f: SondageForm) => {
    const r = await act(
      () => api.post<Sondage>('/sondages', { ...f, question: f.question.trim(), options: f.options.map(o => o.trim()).filter(Boolean) }),
      'Sondage non créé',
    );
    if (r) run(true);
    return !!r;
  };

  const close = async (s: Sondage) => {
    if (!(await ask('Clore le sondage ?', 'Plus personne ne pourra voter ; les résultats restent visibles.', 'Clore'))) return;
    const r = await act(() => api.post<Sondage>(`/sondages/${s.id}/cloture`), 'Clôture impossible');
    if (r) run(true);
  };

  const remove = async (s: Sondage) => {
    if (!(await ask('Supprimer le sondage ?', 'Le sondage et ses votes disparaissent.', 'Supprimer', true))) return;
    if ((await act(() => api.del(`/sondages/${s.id}`), 'Suppression impossible')) !== null) run(true);
  };

  return { sondages: data, isReady, err, reload: run, busy, vote, create, close, remove };
}

// ---------------------------------------------------------------------------
// Signalements du matériel et de la salle
// ---------------------------------------------------------------------------
export const SIGNAL: Record<SignalCategorie, { label: string; icon: IconName }> = {
  table: { label: 'Table', icon: 'tablet-landscape-outline' },
  filet: { label: 'Filet', icon: 'git-network-outline' },
  separations: { label: 'Séparations', icon: 'reorder-four-outline' },
  balles: { label: 'Balles', icon: 'ellipse-outline' },
  eclairage: { label: 'Éclairage', icon: 'bulb-outline' },
  sol: { label: 'Sol', icon: 'grid-outline' },
  vestiaires: { label: 'Vestiaires', icon: 'shirt-outline' },
  autre: { label: 'Autre', icon: 'construct-outline' },
};

export const STATUT_SIGNAL: Record<SignalStatut, { label: string; tone: Tone }> = {
  ouvert: { label: 'Signalé', tone: 'danger' },
  en_cours: { label: 'Pris en charge', tone: 'live' },
  resolu: { label: 'Résolu', tone: 'success' },
};

export type SignalForm = { categorie: SignalCategorie; objet: string; detail: string };

export function useSignalements() {
  const { data, isReady, err, run } = useFocused<Signalement[]>('/signalements', []);

  const send = async (f: SignalForm) => {
    const r = await act(
      () => api.post<Signalement>('/signalements', { categorie: f.categorie, objet: f.objet.trim() || null, detail: f.detail.trim() }),
      'Signalement impossible',
    );
    if (r) run(true);
    return !!r;
  };

  const follow = async (s: Signalement, statut: SignalStatut, reponse: string) => {
    const r = await act(() => api.patch<Signalement>(`/signalements/${s.id}`, { statut, reponse: reponse.trim() }), 'Mise à jour impossible');
    if (r) run(true);
    return !!r;
  };

  const remove = async (s: Signalement) => {
    if (!(await ask('Retirer le signalement ?', 'Il disparaît de la liste.', 'Retirer', true))) return false;
    const ok = (await act(() => api.del(`/signalements/${s.id}`), 'Retrait impossible')) !== null;
    if (ok) run(true);
    return ok;
  };

  return { signalements: data, isReady, err, reload: run, send, follow, remove };
}
