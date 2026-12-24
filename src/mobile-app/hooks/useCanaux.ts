import { useCallback, useEffect, useState } from 'react';
import { POLL } from '@/constants/config';
import type { Tone } from '@/constants/theme';
import { api, useApi, useFocused, usePoll } from '@/hooks/useApi';
import { act } from '@/hooks/useSubmit';
import type { Canal, CanalMatch, CanalType, IconName, Lectures, Photo, Reagi, Trouve } from '@/types';
import { dayLong, parseDay } from '@/utils/fmt';

export const CANAL: Record<CanalType, { icon: IconName; tone: Tone; sub: string }> = {
  general: { icon: 'chatbubbles-outline', tone: 'primary', sub: 'Tout le club' },
  equipe: { icon: 'people-circle-outline', tone: 'accent', sub: 'Joueurs, parents, capitaine et bureau' },
  parents: { icon: 'happy-outline', tone: 'success', sub: 'Parents des jeunes et encadrement' },
  entraineurs: { icon: 'fitness-outline', tone: 'live', sub: 'Entraîneurs et bureau' },
  bureau: { icon: 'briefcase-outline', tone: 'muted', sub: 'Membres du bureau' },
  prive: { icon: 'lock-closed-outline', tone: 'muted', sub: 'Vous deux seulement' },
  salon: { icon: 'people-outline', tone: 'primary', sub: 'Groupe, vu de ses membres seulement' },
  match: { icon: 'tennisball-outline', tone: 'accent', sub: 'Joueurs du match, parents, capitaine et bureau' },
  journee: { icon: 'people-outline', tone: 'primary', sub: 'Tous les joueurs du championnat et leurs capitaines' },
};

// « Samedi 16 janvier à 18:00 »: when the match or the journée of a discussion takes place.
export function matchQuand(m: CanalMatch) {
  const d = parseDay(m.date);
  return `${d ? dayLong(d) : m.date}${m.heure ? ` à ${m.heure}` : ''}`;
}

export function useCanaux() {
  const { data, isReady, err, run } = useApi<Canal[]>('/canaux?matchs=true', []);
  usePoll(
    useCallback(() => run(true), [run]),
    POLL.canaux,
  );

  return { canaux: data, isReady, err, reload: run, nonLus: data.reduce((n, c) => n + c.non_lus, 0) };
}

// Discussions of a match page: its own, then the one of the journée.
export function useDiscussions(rencontreId: number) {
  const { data } = useFocused<Canal[]>(rencontreId ? `/rencontres/${rencontreId}/discussions` : null, []);
  return data;
}

export const setSuivi = async (id: number, suivi: boolean) =>
  (await act(() => api.put(`/canaux/${id}/suivi`, { suivi }), 'Réglage impossible')) !== null;

// Who read my message, who only received it; who reacted, and how. Asked when the sheet opens.
export const useLectures = (messageId: number | null) =>
  useFocused<Lectures | null>(messageId ? `/messages/${messageId}/lectures` : null, null).data;
export const useReagi = (messageId: number | null) =>
  useFocused<Reagi[] | null>(messageId ? `/messages/${messageId}/reactions` : null, null).data;

export const usePhotosCanal = (id: number) => useFocused<Photo[]>(id ? `/canaux/${id}/photos` : null, []).data;

// Copied, words and photo, into other conversations.
export const transferer = (messageId: number, canaux: number[]) =>
  act(() => api.post(`/messages/${messageId}/transfert`, { canaux }), 'Transfert impossible');

const MIN_Q = 2;

// Messages of my conversations (or of one) that hold all the words, once the typing pauses.
export function useRecherche(q: string, canal?: number) {
  const [res, setRes] = useState<{ q: string; list: Trouve[] } | null>(null);
  const mots = q.trim();
  const isOn = mots.length >= MIN_Q;

  useEffect(() => {
    if (!isOn) return;
    let isOff = false;
    const t = setTimeout(async () => {
      const list = await api
        .get<Trouve[]>(`/messages/recherche?q=${encodeURIComponent(mots)}${canal ? `&canal=${canal}` : ''}`)
        .catch(() => []);
      if (!isOff) setRes({ q: mots, list });
    }, 400);
    return () => {
      isOff = true;
      clearTimeout(t);
    };
  }, [mots, isOn, canal]);

  return { isOn, trouves: isOn ? (res?.list ?? []) : [], isLoad: isOn && res?.q !== mots };
}
