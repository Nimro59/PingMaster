import { useFocusEffect } from 'expo-router';
import { useCallback, useEffect, useMemo, useState } from 'react';
import type { Tone } from '@/constants/theme';
import { api, useApi } from '@/hooks/useApi';
import { act } from '@/hooks/useSubmit';
import type { IconName, LigneProgramme, Motif, Seance, SeanceBase, SeanceDetail, Seances, StatutP } from '@/types';
import { addDays, isoDay, monthLong, monthShort, parseDay } from '@/utils/fmt';

export const STATUT: Record<StatutP, { label: string; tone: Tone; icon: IconName }> = {
  present: { label: 'Présent', tone: 'success', icon: 'checkmark-circle' },
  absent_prevenu: { label: 'Absent prévenu', tone: 'live', icon: 'mail-outline' },
  blesse: { label: 'Blessé', tone: 'accent', icon: 'bandage-outline' },
  absent: { label: 'Absent', tone: 'danger', icon: 'close-circle-outline' },
};

export const STATUTS = Object.keys(STATUT) as StatutP[];

export const MOTIFS: { key: Motif; label: string }[] = [
  { key: 'malade', label: 'Malade' },
  { key: 'blessure', label: 'Blessure' },
  { key: 'ecole_travail', label: 'École / travail' },
  { key: 'indisponible', label: 'Indisponible' },
  { key: 'autre', label: 'Autre' },
];

export const MOTIF_LABEL = Object.fromEntries(MOTIFS.map(m => [m.key, m.label])) as Record<Motif, string>;

// Server weekdays: 0 = Monday.
export const JOURS = ['Lundi', 'Mardi', 'Mercredi', 'Jeudi', 'Vendredi', 'Samedi', 'Dimanche'];

export const seanceNom = (s: Pick<SeanceBase, 'titre' | 'groupe'>) => s.titre ?? s.groupe ?? 'Entraînement';

export const horaire = (s: { heure_debut: string; heure_fin: string | null }) =>
  s.heure_fin ? `${s.heure_debut} – ${s.heure_fin}` : s.heure_debut;

// « Axel, Brice et Chloé » ; beyond `max` names, « Axel, Brice et 4 autres ».
export const nomsText = (noms: string[], max = 6) => {
  const vus = noms.length > max ? [...noms.slice(0, max - 1), `${noms.length - max + 1} autres`] : noms;
  return vus.length > 1 ? `${vus.slice(0, -1).join(', ')} et ${vus[vus.length - 1]}` : (vus[0] ?? '');
};

export const viennentText = (n: number) => `${n} ${n > 1 ? 'joueurs viennent' : 'joueur vient'}`;

export const motifText = (m: { motif: Motif | null; motif_texte: string | null }) =>
  m.motif === 'autre' && m.motif_texte ? m.motif_texte : m.motif ? MOTIF_LABEL[m.motif] : null;

export type Phase = 'annulee' | 'avant' | 'ouvert' | 'ferme';

// Window sent by the server (Paris time): « Je suis là » from 30 min before to 2 h after the start.
export function phaseOf(s: SeanceBase, now = Date.now()): Phase {
  if (s.statut === 'annulee') return 'annulee';
  if (!s.ouvre || !s.ferme) return 'ferme';
  if (now < Date.parse(s.ouvre)) return 'avant';
  return now <= Date.parse(s.ferme) ? 'ouvert' : 'ferme';
}

// An absence is announced until the start, i.e. 30 min after the window opens.
export const isBeforeStart = (s: SeanceBase, now = Date.now()) =>
  s.statut === 'prevue' && !!s.ouvre && now < Date.parse(s.ouvre) + 30 * 60_000;

export const isToday = (s: SeanceBase) => s.date === isoDay(new Date());

export const seanceDay = (s: SeanceBase) => parseDay(s.date, s.heure_debut) ?? new Date();

const monday = (d: Date) => addDays(d, -((d.getDay() + 6) % 7));

const weekLabel = (start: Date) => {
  const n = Math.round((start.getTime() - monday(new Date()).getTime()) / 604_800_000);
  if (n === 0) return 'Cette semaine';
  if (n === 1) return 'La semaine prochaine';
  if (n === -1) return 'La semaine dernière';
  return `Semaine du ${start.getDate()} ${monthShort(start)}`;
};

// Coming sessions week by week; past ones month by month, latest first.
export function byPeriode(seances: Seance[], isPast: boolean) {
  const out: { titre: string; seances: Seance[] }[] = [];
  for (const s of isPast ? [...seances].reverse() : seances) {
    const d = seanceDay(s);
    const titre = isPast ? monthLong(d) : weekLabel(monday(d));
    const last = out[out.length - 1];
    if (last?.titre === titre) last.seances.push(s);
    else out.push({ titre, seances: [s] });
  }
  return out;
}

export function useNow(every = 30_000) {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), every);
    return () => clearInterval(id);
  }, [every]);
  return now;
}

const range = (from: number, to: number) => {
  const d = new Date();
  return `/seances?du=${isoDay(addDays(d, from))}&au=${isoDay(addDays(d, to))}`;
};

export function useSeances(from = 0, to = 27, isOn = true) {
  const path = useMemo(() => (isOn ? range(from, to) : null), [from, to, isOn]);
  const { data, isReady, err, run } = useApi<Seances | null>(path, null);
  const [isRefresh, setRefresh] = useState(false);

  useFocusEffect(
    useCallback(() => {
      run(true);
    }, [run]),
  );

  const refresh = async () => {
    setRefresh(true);
    await run(true);
    setRefresh(false);
  };

  return { seances: data?.seances ?? [], inscrit: !!data?.inscrit, isReady, err, isRefresh, refresh, reload: run };
}

export function useSeance(id: number) {
  const { data, setData, isReady, err, run } = useApi<SeanceDetail | null>(id ? `/seances/${id}` : null, null);

  useFocusEffect(
    useCallback(() => {
      run(true);
    }, [run]),
  );

  return { s: data, setS: setData, isReady, err, reload: run };
}

const done = async (job: () => Promise<unknown>, title: string) => (await act(job, title)) !== null;

export type Mark = { statut: StatutP; motif?: Motif | null; motif_texte?: string | null };

export function usePointage(onDone: () => unknown) {
  const [busy, setBusy] = useState<number | null>(null);

  const run = async (joueurId: number, job: () => Promise<unknown>) => {
    setBusy(joueurId);
    const ok = await done(job, 'Pointage impossible');
    setBusy(null);
    if (ok) await onDone();
    return ok;
  };

  const mark = (seanceId: number, joueurId: number, m: Mark) =>
    run(joueurId, () =>
      api.post(`/seances/${seanceId}/presences`, {
        joueur_id: joueurId,
        statut: m.statut,
        motif: m.motif ?? null,
        motif_texte: m.motif_texte || null,
      }),
    );

  const clear = (seanceId: number, joueurId: number) =>
    run(joueurId, () => api.del(`/seances/${seanceId}/presences/${joueurId}`));

  const come = (seanceId: number, joueurId: number, vient: boolean) =>
    run(joueurId, () => api.put(`/seances/${seanceId}/venue`, { joueur_id: joueurId, vient }));

  return { busy, mark, clear, come };
}

export type NewSeance = {
  date: string;
  heure_debut: string;
  heure_fin: string | null;
  lieu: string | null;
  titre: string | null;
  groupe_id: number | null;
};

export const seanceApi = {
  create: (s: NewSeance) => done(() => api.post('/seances', s), 'Création impossible'),
  notes: (id: number, notes: string) => done(() => api.patch(`/seances/${id}`, { notes }), 'Enregistrement impossible'),
  cancel: (id: number, motif: string, prevenir: boolean) =>
    done(() => api.post(`/seances/${id}/annulation`, { motif: motif.trim() || null, prevenir }), 'Annulation impossible'),
  restore: (id: number, prevenir: boolean) =>
    done(() => api.post(`/seances/${id}/retablissement`, { prevenir }), 'Rétablissement impossible'),
  remove: (id: number) => done(() => api.del(`/seances/${id}`), 'Suppression impossible'),
  programme: (id: number, exercices: LigneProgramme[]) =>
    done(() => api.put(`/seances/${id}/programme`, { exercices }), 'Enregistrement impossible'),
  addExercice: (id: number, x: LigneProgramme) =>
    done(async () => {
      const s = await api.get<SeanceDetail>(`/seances/${id}`);
      return api.put(`/seances/${id}/programme`, { exercices: [...(s.programme ?? []), x] });
    }, 'Enregistrement impossible'),
};
