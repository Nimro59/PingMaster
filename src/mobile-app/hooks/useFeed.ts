import { useFocusEffect } from 'expo-router';
import { useCallback, useMemo, useState } from 'react';
import { api, errMsg, useApi } from '@/hooks/useApi';
import type { Evenement, Post } from '@/types';
import { tell } from '@/utils/ask';
import { fold, parseDay } from '@/utils/fmt';
import { hap } from '@/utils/hap';

export const EVT = [
  { key: 'entrainement', label: 'Entraînement', tone: 'primary' },
  { key: 'match', label: 'Match', tone: 'live' },
  { key: 'reunion', label: 'Réunion', tone: 'accent' },
] as const;

export type EvtKey = (typeof EVT)[number]['key'];
export type Agenda = Evenement & { at: Date | null; isPast: boolean };
export type NewEvt = Pick<Evenement, 'titre' | 'date' | 'heure' | 'lieu' | 'description'> & {
  type: EvtKey;
  prevenir: boolean;
};

export const evtOf = (type?: string | null) =>
  EVT.find(e => e.key === fold(type ?? '')) ?? { label: type || 'Autre', tone: 'muted' as const };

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

  const addPost = (titre: string, contenu: string, important: boolean) =>
    send(() => api.post('/vestiaire', { titre, contenu, type: 'info', important }), 'Impossible de publier');

  const delPost = (id: number) => send(() => api.del(`/vestiaire/${id}`), 'Suppression impossible');

  const addEvent = (evt: NewEvt) => send(() => api.post('/evenements', evt), "Impossible de créer l'événement");

  const editEvent = (id: number, evt: NewEvt) =>
    send(() => api.patch(`/evenements/${id}`, evt), "Impossible de modifier l'événement");

  const cancelEvent = (id: number, motif: string, prevenir: boolean) =>
    send(() => api.post(`/evenements/${id}/annulation`, { motif: motif || null, prevenir }), "Impossible d'annuler");

  const delEvent = (id: number) => send(() => api.del(`/evenements/${id}`), 'Suppression impossible');

  return { isLoad, addPost, delPost, addEvent, editEvent, cancelEvent, delEvent };
}
