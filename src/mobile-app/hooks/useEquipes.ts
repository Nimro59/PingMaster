import { useEffect, useRef, useState } from 'react';
import type { Tone } from '@/constants/theme';
import { api, useApi, useFocused } from '@/hooks/useApi';
import { direJeu } from '@/hooks/useJeu';
import { act } from '@/hooks/useSubmit';
import type {
  Alerte,
  Brulage,
  Candidats,
  ChampVue,
  CompteMini,
  ConseilJoueurs,
  Convoc,
  Dispo,
  Dispos,
  DoublesClub,
  EquipeDetail,
  IconName,
  ImportCal,
  Jeu,
  JoueurDouble,
  MaDispo,
  ModePrevision,
  Officiel,
  Prevision,
  Regle,
  Rencontre,
  RencontreDetail,
  RencontrePrevue,
  ReponseDispo,
  Resultat,
  StatutJoueur,
  Statuts,
  Suggestion,
  SyncFFTT,
  TableauDispos,
} from '@/types';
import { ask, tell } from '@/utils/ask';
import { type Fichier, toForm } from '@/utils/fichier';
import { parseDay, plural } from '@/utils/fmt';

// court: on its tile; label: anywhere else.
export const DISPO: Record<Dispo, { court: string; label: string; aide: string; tone: Tone; icon: IconName }> = {
  dispo: { court: 'Dispo', label: 'Disponible', aide: 'Tu joues si on te choisit', tone: 'success', icon: 'checkmark-circle' },
  reserve: { court: 'Réserve', label: 'En réserve', aide: 'Tu viens s’il manque quelqu’un', tone: 'accent', icon: 'hand-left' },
  incertain: { court: 'Incertain', label: 'Incertain', aide: 'Tu ne sais pas encore', tone: 'live', icon: 'help-circle' },
  indispo: { court: 'Indispo', label: 'Indisponible', aide: 'Tu ne peux pas venir', tone: 'danger', icon: 'close-circle' },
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

const TOURS = 8;

// Official sheets missing from the server's cache are read a few seconds at a time: asked again until all of them count.
function useFeuilles<T extends { feuilles: { jouees: number; lues: number } }>(path: string) {
  const { data, setData, isLoad, isReady, err, run } = useFocused<T | null>(path, null);
  const tours = useRef(0);
  const lues = data?.feuilles.lues ?? 0;
  const isPart = !!data && lues < data.feuilles.jouees;

  useEffect(() => {
    if (!isPart || tours.current >= TOURS) return;
    const t = setTimeout(() => {
      tours.current += 1;
      run(true);
    }, 1200);
    return () => clearTimeout(t);
  }, [isPart, data, run]);

  return { data, setData, isLoad, isReady, err, isPart, reload: run };
}

export const useBrulage = (saison?: string | null, phase?: number | null) => {
  const { data: b, ...rest } = useFeuilles<Brulage>(`/championnat/brulage${qs(saison, phase)}`);
  return { b, ...rest };
};

// setJeu: hand or style of a player; the pairs are worked out again (rev) once they are all given: redo.
export function useDoubles() {
  const { data: d, setData, reload, ...rest } = useFeuilles<DoublesClub>('/championnat/doubles');
  const [rev, setRev] = useState(0);
  const jobs = useRef<Promise<boolean>[]>([]);

  const setJeu = (j: JoueurDouble, x: Partial<Jeu>) => {
    const show = (y: Partial<Jeu>) =>
      setData(v => v && { ...v, joueurs: v.joueurs.map(o => (o.joueur_id === j.joueur_id ? { ...o, ...y } : o)) });
    jobs.current.push(direJeu(j.joueur_id, j, x, show));
  };

  const redo = async () => {
    const done = await Promise.all(jobs.current.splice(0));
    if (!done.includes(true)) return;
    setRev(n => n + 1);
    reload();
  };

  return { d, reload, rev, setJeu, redo, ...rest };
}

// Doubles advised for players being chosen, debounced. The previous answer stays while the next one is on its way (isOld);
// nothing below two players. rev: asked again when it changes.
export function useConseil(equipeId: number | null, joueurs: number[] | null, rev = 0) {
  const [res, setRes] = useState<{ key: string; c: ConseilJoueurs | null } | null>(null);
  const q = equipeId && joueurs && joueurs.length > 1 ? [`equipe=${equipeId}`, ...joueurs.map(j => `joueurs=${j}`)].join('&') : null;
  const key = q && `${rev} ${q}`;

  useEffect(() => {
    if (!key) return;
    let isOff = false;
    const t = setTimeout(async () => {
      const c = await api.get<ConseilJoueurs>(`/championnat/doubles/conseil?${q}`).catch(() => null);
      if (!isOff) setRes({ key, c });
    }, 350);
    return () => {
      isOff = true;
      clearTimeout(t);
    };
  }, [key, q]);

  return { conseil: key ? (res?.c ?? null) : null, isOld: !!key && res?.key !== key };
}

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

type Details = Partial<Omit<ReponseDispo, 'statut'>>;

export function useDispos(saison?: string | null, phase?: number | null) {
  const { data, setData, isReady, err, run } = useFocused<Dispos | null>(`/dispos${qs(saison, phase)}`, null);
  const [busy, setBusy] = useState<string | null>(null);

  const patch = (jid: number, next: (l: MaDispo[]) => MaDispo[]) =>
    setData(d => d && { ...d, joueurs: d.joueurs.map(j => (j.joueur_id === jid ? { ...j, dispos: next(j.dispos) } : j)) });

  // Details left out (moments, car, comment) keep their value on the server.
  const set = async (jid: number, journee: number, statut: Dispo | null, plus: Details = {}) => {
    if (!data) return false;
    setBusy(`${jid}-${journee}`);
    const body = { saison: data.saison, phase: data.phase, joueur_id: jid, journee, statut, ...plus };
    const r = await act(() => api.put<MaDispo | { statut: null }>('/dispos', body), 'Réponse impossible');
    setBusy(null);
    if (!r) return false;
    patch(jid, l => [...l.filter(d => d.journee !== journee), ...(r.statut ? [r] : [])]);
    return true;
  };

  const setPhase = async (jid: number, statut: Dispo, toutes: boolean) => {
    if (!data) return false;
    const body = { saison: data.saison, phase: data.phase, joueur_id: jid, statut, toutes };
    const r = await act(() => api.put<{ dispos: MaDispo[] }>('/dispos/phase', body), 'Réponse impossible');
    if (r) patch(jid, () => r.dispos);
    return !!r;
  };

  return { d: data, isReady, err, busy, set, setPhase, reload: run };
}

// Captains and bureau: who is free, journée by journée; answering for a player who told them by word of mouth.
export function useTableauDispos(saison?: string | null, phase?: number | null) {
  const { data, isLoad, isReady, err, run } = useFocused<TableauDispos | null>(`/championnat/dispos${qs(saison, phase)}`, null);

  const set = async (jid: number, journee: number, statut: Dispo | null) => {
    if (!data) return false;
    const body = { saison: data.saison, phase: data.phase, joueur_id: jid, journee, statut };
    const ok = await done(() => api.put('/dispos', body), 'Réponse impossible');
    if (ok) await run(true);
    return ok;
  };

  const relancer = async (journee: number) => {
    if (!data) return;
    const body = { saison: data.saison, phase: data.phase, journee };
    const r = await act(() => api.post<{ relances: number; sans_compte: number }>('/championnat/dispos/relance', body), 'Relance impossible');
    if (!r) return;
    const reste = r.sans_compte ? ` ${plural(r.sans_compte, 'joueur')} sans compte dans l’app : à appeler.` : '';
    tell('Relance envoyée', `${plural(r.relances, 'joueur prévenu', 'joueurs prévenus')}.${reste}`);
    run(true);
  };

  return { t: data, isLoad, isReady, err, reload: run, set, relancer };
}

export function usePrevision(mode: ModePrevision, garder: boolean) {
  const { data, isLoad, isReady, err, run } = useFocused<Prevision | null>(`/championnat/prevision?mode=${mode}&garder=${garder}`, null);
  const [isSave, setSave] = useState(false);

  const keep = async (rs: RencontrePrevue[]) => {
    setSave(true);
    const compositions = rs.map(r => ({ rencontre_id: r.id, joueurs: r.joueurs.map(j => j.joueur_id) }));
    const r = await act(
      () => api.post<{ enregistrees: number }>('/championnat/prevision/brouillons', { compositions }),
      'Enregistrement impossible',
    );
    setSave(false);
    if (r) await run(true);
    return r?.enregistrees ?? 0;
  };

  return { p: data, isLoad, isReady, err, reload: run, isSave, keep };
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
  sheet: (id: number) => act(() => api.get<{ nom: string; contenu: string }>(`/rencontres/${id}/feuille`), 'Feuille indisponible'),
  suggest: (id: number) => act(() => api.get<Suggestion>(`/rencontres/${id}/suggestion`), 'Proposition impossible'),
  syncFFTT: (simulation: boolean) =>
    act(() => api.post<SyncFFTT>(`/championnat/fftt?simulation=${simulation}`), 'Mise à jour impossible'),
};
