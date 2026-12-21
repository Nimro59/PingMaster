import { useEffect, useRef, useState } from 'react';
import type { Tone } from '@/constants/theme';
import { api, useApi, useFocused } from '@/hooks/useApi';
import { act } from '@/hooks/useSubmit';
import type {
  Alerte,
  Brulage,
  Candidats,
  ChampVue,
  CompteMini,
  Convoc,
  Dispo,
  Dispos,
  EquipeDetail,
  IconName,
  ImportCal,
  Officiel,
  Regle,
  Rencontre,
  RencontreDetail,
  Resultat,
  StatutJoueur,
  Statuts,
  Suggestion,
  SyncFFTT,
} from '@/types';
import { ask } from '@/utils/ask';
import { type Fichier, toForm } from '@/utils/fichier';
import { parseDay } from '@/utils/fmt';

export const DISPO: Record<Dispo, { label: string; tone: Tone; icon: IconName }> = {
  dispo: { label: 'Dispo', tone: 'success', icon: 'checkmark-circle' },
  incertain: { label: 'Incertain', tone: 'live', icon: 'help-circle' },
  indispo: { label: 'Indispo', tone: 'danger', icon: 'close-circle' },
};

export const DISPOS = Object.keys(DISPO) as Dispo[];

export const CONVOC: Record<Convoc, { label: string; tone: Tone; icon: IconName }> = {
  convoque: { label: 'Convoqué', tone: 'primary', icon: 'mail-unread-outline' },
  confirme: { label: 'Confirmé', tone: 'success', icon: 'checkmark-circle' },
  decline: { label: 'Décliné', tone: 'danger', icon: 'close-circle' },
};

export const RESULTAT: Record<Resultat, { label: string; tone: Tone }> = {
  victoire: { label: 'Victoire', tone: 'success' },
  nul: { label: 'Nul', tone: 'live' },
  defaite: { label: 'Défaite', tone: 'danger' },
  forfait_pour: { label: 'Victoire par forfait', tone: 'success' },
  forfait_contre: { label: 'Forfait', tone: 'danger' },
  penalite: { label: 'Défaite par pénalité', tone: 'danger' },
};

export const scoreOf = (r: Pick<Rencontre, 'score_pour' | 'score_contre'>) =>
  r.score_pour == null || r.score_contre == null ? null : `${r.score_pour}-${r.score_contre}`;

export const lieuLabel = (r: Pick<Rencontre, 'domicile' | 'issue'>) =>
  r.issue === 'exempt' ? 'Exempt' : r.domicile ? 'Domicile' : 'Extérieur';

export const rencontreDay = (r: Pick<Rencontre, 'date' | 'heure'>) => parseDay(r.date, r.heure) ?? new Date();

// Maps app on Android, browser tab on web: no native module needed.
export const routeUrl = (adresse: string) =>
  `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(adresse)}`;

export const gpsUrl = (lat: number, lon: number) => `https://www.google.com/maps/dir/?api=1&destination=${lat},${lon}`;

export const phaseLabel = (p: number) => `Phase ${p}`;

const qs = (saison?: string | null, phase?: number | null) =>
  saison && phase ? `?saison=${saison}&phase=${phase}` : '';

export function useChampionnat(saison?: string | null, phase?: number | null, isOn = true) {
  const { data, isReady, err, run } = useFocused<ChampVue | null>(isOn ? `/championnat${qs(saison, phase)}` : null, null);
  const [isRefresh, setRefresh] = useState(false);
  const refresh = async () => {
    setRefresh(true);
    await run(true);
    setRefresh(false);
  };
  return { vue: data, isReady, err, isRefresh, refresh, reload: run };
}

export const useEquipe = (id: number) => {
  const { data, isReady, err, run } = useFocused<EquipeDetail | null>(id ? `/equipes/${id}` : null, null);
  return { e: data, isReady, err, reload: run };
};

export const useBrulage = (saison?: string | null, phase?: number | null) => {
  const { data, isLoad, isReady, err, run } = useFocused<Brulage | null>(`/championnat/brulage${qs(saison, phase)}`, null);
  return { b: data, isLoad, isReady, err, reload: run };
};

export const useRencontre = (id: number) => {
  const { data, setData, isReady, err, run } = useFocused<RencontreDetail | null>(id ? `/rencontres/${id}` : null, null);
  return { r: data, setR: setData, isReady, err, reload: run };
};

export const useCandidats = (id: number) => {
  const { data, isReady, err, run } = useApi<Candidats | null>(id ? `/rencontres/${id}/candidats` : null, null);
  useEffect(() => {
    run();
  }, [run]);
  return { c: data, isReady, err, reload: run };
};

export function useDispos(saison?: string | null, phase?: number | null) {
  const { data, setData, isReady, err, run } = useFocused<Dispos | null>(`/dispos${qs(saison, phase)}`, null);
  const [busy, setBusy] = useState<string | null>(null);

  const set = async (jid: number, journee: number, statut: Dispo | null, commentaire: string | null = null) => {
    if (!data) return false;
    setBusy(`${jid}-${journee}`);
    const ok = await done(
      () => api.put('/dispos', { saison: data.saison, phase: data.phase, joueur_id: jid, journee, statut, commentaire }),
      'Réponse impossible',
    );
    setBusy(null);
    if (ok) {
      setData({
        ...data,
        joueurs: data.joueurs.map(j =>
          j.joueur_id !== jid
            ? j
            : {
                ...j,
                dispos: [
                  ...j.dispos.filter(d => d.journee !== journee),
                  ...(statut ? [{ journee, statut, commentaire: commentaire?.trim() || null }] : []),
                ],
              },
        ),
      });
    }
    return ok;
  };

  return { d: data, isReady, err, busy, set, reload: run };
}

// Warnings for a line-up being edited, debounced; null until the first answer.
export function useControle(id: number, joueurs: number[] | null) {
  const [alertes, setAlertes] = useState<Alerte[] | null>(null);
  const seq = useRef(0);
  const key = joueurs?.join(',') ?? null;

  useEffect(() => {
    if (key === null || !id) return;
    const n = ++seq.current;
    const t = setTimeout(async () => {
      try {
        const r = await api.post<{ alertes: Alerte[] }>(`/rencontres/${id}/controle`, {
          joueurs: key ? key.split(',').map(Number) : [],
        });
        if (n === seq.current) setAlertes(r.alertes);
      } catch {
        if (n === seq.current) setAlertes(null);
      }
    }, 350);
    return () => clearTimeout(t);
  }, [id, key]);

  return alertes;
}

export const useRegles = () => {
  const { data, isReady, err, run } = useFocused<Regle[]>('/championnat/regles', []);
  return { regles: data, isReady, err, reload: run };
};

export const useOfficiels = (isOn = true) => {
  const { data, isReady, err, run } = useFocused<Officiel[]>(isOn ? '/officiels' : null, []);
  return { officiels: data, isReady, err, reload: run };
};

export const useStatuts = (isOn: boolean) => {
  const { data, isReady, err, run } = useFocused<StatutJoueur[]>(isOn ? '/championnat/joueurs' : null, []);
  return { statuts: data, isReady, err, reload: run };
};

export const useComptes = (isOn: boolean) => {
  const { data, run } = useFocused<CompteMini[]>(isOn ? '/championnat/comptes' : null, []);
  return { comptes: data, reload: run };
};

const done = async (job: () => Promise<unknown>, title: string) => (await act(job, title)) !== null;

// Declining warns the captain by a notification: asked once before sending.
export function useAnswer(onDone: () => unknown) {
  const [busy, setBusy] = useState<number | null>(null);
  const answer = async (rid: number, jid: number, statut: 'confirme' | 'decline') => {
    if (statut === 'decline' && !(await ask('Tu ne peux pas venir ?', 'Le capitaine est prévenu tout de suite.', 'Prévenir'))) {
      return;
    }
    setBusy(jid);
    const ok = await champApi.answer(rid, jid, statut);
    setBusy(null);
    if (ok) await onDone();
  };
  return { busy, answer };
}

export type EquipeForm = {
  saison: string;
  phase: number;
  championnat: 'masculin' | 'feminin';
  numero: number;
  nom: string | null;
  division: string | null;
  poule: string | null;
  nb_joueurs: number;
  capitaine_id: number | null;
};

export type RencontreForm = {
  journee: number;
  date: string;
  heure: string | null;
  domicile: boolean;
  adversaire: string;
  lieu: string | null;
  adresse: string | null;
};

export type ResultatForm = {
  issue: 'forfait_pour' | 'forfait_contre' | 'penalite' | null;
  score_pour: number | null;
  score_contre: number | null;
  compte_rendu: string | null;
};

export type CovoitForm = { places: number; depart_lieu: string | null; depart_heure: string | null; commentaire: string | null };

export const champApi = {
  compose: (id: number, joueurs: number[], publier: boolean) =>
    act(() => api.put<RencontreDetail>(`/rencontres/${id}/composition`, { joueurs, publier }), 'Composition impossible'),
  answer: (id: number, joueurId: number, statut: 'confirme' | 'decline') =>
    done(() => api.post(`/rencontres/${id}/reponse`, { joueur_id: joueurId, statut }), 'Réponse impossible'),
  result: (id: number, f: ResultatForm) =>
    done(() => api.put(`/rencontres/${id}/resultat`, f), 'Résultat non enregistré'),
  clearResult: (id: number) => done(() => api.del(`/rencontres/${id}/resultat`), 'Effacement impossible'),
  rang: (equipeId: number, rang: number | null) =>
    done(() => api.put(`/equipes/${equipeId}/rang`, { rang }), 'Classement non enregistré'),
  editMatch: (id: number, f: Partial<RencontreForm> & { statut?: 'prevue' | 'reportee'; juge_arbitre_id?: number | null; prevenir?: boolean }) =>
    done(() => api.patch(`/rencontres/${id}`, f), 'Modification impossible'),
  addMatch: (equipeId: number, f: RencontreForm) =>
    done(() => api.post('/rencontres', { ...f, equipe_id: equipeId }), 'Rencontre non créée'),
  delMatch: (id: number) => done(() => api.del(`/rencontres/${id}`), 'Suppression impossible'),
  addTeam: (f: EquipeForm) => done(() => api.post('/equipes', f), 'Équipe non créée'),
  editTeam: (id: number, f: Partial<EquipeForm>) => done(() => api.patch(`/equipes/${id}`, f), 'Modification impossible'),
  delTeam: (id: number) => done(() => api.del(`/equipes/${id}`), 'Suppression impossible'),
  setPlayers: (id: number, ids: number[]) =>
    done(() => api.put(`/equipes/${id}/joueurs`, { joueurs: ids.map(j => ({ joueur_id: j, titulaire: true })) }), 'Effectif non enregistré'),
  copy: (saison: string, phase: number) =>
    done(() => api.post('/championnat/copie', { saison, phase }), 'Copie impossible'),
  rule: (code: string, valeur: number | null, division?: string) =>
    done(() => api.put('/championnat/regles', { code, valeur, division: division ?? null }), 'Règle non enregistrée'),
  dropRule: (code: string, division = '') =>
    done(
      () => api.del(`/championnat/regles?code=${encodeURIComponent(code)}&division=${encodeURIComponent(division)}`),
      'Suppression impossible',
    ),
  status: (joueurId: number, s: Partial<Omit<Statuts, 'mute'>> & { mute?: boolean }) =>
    done(() => api.patch(`/championnat/joueurs/${joueurId}`, s), 'Statut non enregistré'),
  addOfficiel: (joueurId: number, grade: string) =>
    done(() => api.post('/officiels', { joueur_id: joueurId, grade }), 'Officiel non ajouté'),
  delOfficiel: (id: number) => done(() => api.del(`/officiels/${id}`), 'Retrait impossible'),
  offerCar: (id: number, f: CovoitForm) =>
    done(() => api.post(`/rencontres/${id}/covoiturages`, f), 'Proposition impossible'),
  dropCar: (carId: number) => done(() => api.del(`/covoiturages/${carId}`), 'Retrait impossible'),
  board: (carId: number, joueurId: number) =>
    done(() => api.post(`/covoiturages/${carId}/passagers`, { joueur_id: joueurId }), 'Inscription impossible'),
  leave: (carId: number, joueurId: number) =>
    done(() => api.del(`/covoiturages/${carId}/passagers/${joueurId}`), 'Retrait impossible'),
  importCal: (a: Fichier, saison: string, phase: number, simulation: boolean) =>
    act(
      () => api.send<ImportCal>(`/championnat/import?saison=${saison}&phase=${phase}&simulation=${simulation}`, toForm(a)),
      'Import impossible',
    ),
  suggest: (id: number) => act(() => api.get<Suggestion>(`/rencontres/${id}/suggestion`), 'Proposition impossible'),
  syncFFTT: (simulation: boolean) =>
    act(() => api.post<SyncFFTT>(`/championnat/fftt?simulation=${simulation}`), 'Mise à jour impossible'),
};
