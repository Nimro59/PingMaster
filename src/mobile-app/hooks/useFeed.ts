import { useFocusEffect } from 'expo-router';
import { useCallback, useMemo, useState } from 'react';
import type { Tone } from '@/constants/theme';
import { api, errMsg, useApi } from '@/hooks/useApi';
import type { Evenement, Post, PostType, Rsvp } from '@/types';
import { tell } from '@/utils/ask';
import { fold, parseDay, plural } from '@/utils/fmt';
import { hap } from '@/utils/hap';

// rsvp: the types of club life, where « Réponse demandée » is ticked by default.
export const EVT = [
  { key: 'entrainement', label: 'Entraînement', tone: 'primary', rsvp: false },
  { key: 'match', label: 'Match', tone: 'live', rsvp: false },
  { key: 'reunion', label: 'Réunion', tone: 'accent', rsvp: false },
  { key: 'ag', label: 'AG', tone: 'accent', rsvp: true },
  { key: 'fete', label: 'Repas, fête', tone: 'success', rsvp: true },
  { key: 'stage', label: 'Stage', tone: 'primary', rsvp: true },
  { key: 'portes', label: 'Portes ouvertes', tone: 'success', rsvp: false },
  { key: 'criterium', label: 'Critérium', tone: 'live', rsvp: false },
] as const;

export const POST_TYPES: { key: Exclude<PostType, 'resultats' | 'tournoi'>; label: string; tone: Tone }[] = [
  { key: 'info', label: 'Général', tone: 'primary' },
  { key: 'bureau', label: 'Bureau', tone: 'accent' },
  { key: 'sportif', label: 'Sportif', tone: 'live' },
  { key: 'jeunes', label: 'Jeunes', tone: 'success' },
];

// Automatic results (championship, tournament) belong to Sportif.
export const postCat = (type?: string | null) => (type === 'resultats' || type === 'tournoi' ? 'sportif' : type || 'info');

export const postTypeOf = (type?: string | null) => POST_TYPES.find(t => t.key === postCat(type)) ?? POST_TYPES[0];

export type EvtKey = (typeof EVT)[number]['key'];
export type Agenda = Evenement & { at: Date | null; isPast: boolean };
export type NewEvt = Pick<Evenement, 'titre' | 'date' | 'heure' | 'lieu' | 'description'> & {
  type: EvtKey;
  prevenir: boolean;
  reponse: boolean;
};

export const evtOf = (type?: string | null) =>
  EVT.find(e => e.key === fold(type ?? '')) ?? { label: type || 'Autre', tone: 'muted' as const };

export const rsvpLabel = (e: Evenement) => {
  const n = e.attendus ?? 0;
  const st = e.ma_reponse?.statut;
  return `${n ? plural(n, 'attendu') : 'Aucune réponse'} · ${st === 'oui' ? 'tu viens' : st === 'non' ? 'tu ne viens pas' : 'réponds'}`;
};

const time = (e: Agenda) => e.at?.getTime() ?? 0;

const toAgenda = (list: Evenement[]): Agenda[] => {
  const now = Date.now();
  const rows = list.map(e => {
    const at = parseDay(e.date, e.heure);
    return { ...e, at, isPast: !at || at.getTime() < now };
  });
  return [
    ...rows.filter(e => !e.isPast).sort((a, b) => time(a) - time(b)),
    ...rows.filter(e => e.isPast).sort((a, b) => time(b) - time(a)),
  ];
};

export function useFeed() {
  const feed = useApi<Post[]>('/vestiaire', []);
  const cal = useApi<Evenement[]>('/evenements', []);
  const { run: getFeed } = feed;
  const { run: getCal } = cal;

  const reload = useCallback(
    (silent = false) => Promise.all([getFeed(silent), getCal(silent)]),
    [getFeed, getCal],
  );

  useFocusEffect(
    useCallback(() => {
      reload(true);
    }, [reload]),
  );

  const agenda = useMemo(() => toAgenda(cal.data), [cal.data]);

  // Shown once, the posts are read; their « Nouveau » marks stay until the next reload.
  const markRead = useCallback(() => {
    if (feed.data.some(p => p.nouveau)) api.post('/vestiaire/lu', { id: Math.max(...feed.data.map(p => p.id)) }).catch(() => {});
  }, [feed.data]);

  return {
    posts: feed.data,
    agenda,
    next: agenda.find(e => !e.isPast && e.statut !== 'annule'),
    isRefresh: feed.isLoad || cal.isLoad,
    status: {
      feed: { isReady: feed.isReady, err: feed.err },
      agenda: { isReady: cal.isReady, err: cal.err },
    },
    reload,
    markRead,
  };
}

export function usePublish() {
  const [isLoad, setLoad] = useState(false);

  const send = async (call: () => Promise<unknown>, fail: string) => {
    setLoad(true);
    try {
      await call();
      hap.ok();
      return true;
    } catch (e) {
      hap.err();
      tell('Erreur', errMsg(e, fail));
      return false;
    } finally {
      setLoad(false);
    }
  };

  // The new post id, to attach its photos; null on failure.
  const addPost = async (titre: string, contenu: string, important: boolean, type: PostType = 'info') => {
    let id: number | null = null;
    await send(async () => {
      id = (await api.post<{ id: number }>('/vestiaire', { titre, contenu, type, important })).id;
    }, 'Impossible de publier');
    return id;
  };

  const delPost = (id: number) => send(() => api.del(`/vestiaire/${id}`), 'Suppression impossible');

  const pinPost = (id: number, epingle: boolean) =>
    send(() => api.post(`/vestiaire/${id}/epingle`, { epingle }), 'Épinglage impossible');

  const answer = (id: number, statut: Rsvp, accompagnants = 0) =>
    send(() => api.put(`/evenements/${id}/reponse`, { statut, accompagnants }), 'Réponse impossible');

  const addEvent = (evt: NewEvt) => send(() => api.post('/evenements', evt), "Impossible de créer l'événement");

  const editEvent = (id: number, evt: NewEvt) =>
    send(() => api.patch(`/evenements/${id}`, evt), "Impossible de modifier l'événement");

  const cancelEvent = (id: number, motif: string, prevenir: boolean) =>
    send(() => api.post(`/evenements/${id}/annulation`, { motif: motif || null, prevenir }), "Impossible d'annuler");

  const delEvent = (id: number) => send(() => api.del(`/evenements/${id}`), 'Suppression impossible');

  return { isLoad, addPost, delPost, pinPost, answer, addEvent, editEvent, cancelEvent, delEvent };
}
