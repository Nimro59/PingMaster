import { useFocusEffect } from 'expo-router';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { POLL } from '@/constants/config';
import type { Tone } from '@/constants/theme';
import { api, errMsg, useApi, useFocused } from '@/hooks/useApi';
import { act } from '@/hooks/useSubmit';
import { useSession } from '@/hooks/useSession';
import type { Canal, CanalMatch, CanalType, CanalVue, IconName, Membre, Message } from '@/types';
import { ask } from '@/utils/ask';
import { dayLong, fold, parseDay } from '@/utils/fmt';
import { hap } from '@/utils/hap';

export const MAX_MSG = 2000;
const MAX_MENTIONS = 10;
const TAIL = /(^|\s)@([^\s@]*)$/;

export const tagOf = (m: Membre) => `@${m.prenom} ${m.nom}`;

export const CANAL: Record<CanalType, { icon: IconName; tone: Tone; sub: string }> = {
  general: { icon: 'chatbubbles-outline', tone: 'primary', sub: 'Tout le club' },
  equipe: { icon: 'people-circle-outline', tone: 'accent', sub: 'Joueurs, parents, capitaine et bureau' },
  parents: { icon: 'happy-outline', tone: 'success', sub: 'Parents des jeunes et encadrement' },
  entraineurs: { icon: 'fitness-outline', tone: 'live', sub: 'Entraîneurs et bureau' },
  bureau: { icon: 'briefcase-outline', tone: 'muted', sub: 'Membres du bureau' },
  prive: { icon: 'lock-closed-outline', tone: 'muted', sub: 'Vous deux seulement' },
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

  useFocusEffect(
    useCallback(() => {
      run(true);
      const id = setInterval(() => run(true), POLL.canaux);
      return () => clearInterval(id);
    }, [run]),
  );

  return { canaux: data, isReady, err, reload: run, nonLus: data.reduce((n, c) => n + c.non_lus, 0) };
}

// Discussions of a match page: its own, then the one of the journée.
export function useDiscussions(rencontreId: number) {
  const { data } = useFocused<Canal[]>(rencontreId ? `/rencontres/${rencontreId}/discussions` : null, []);
  return data;
}

const merge = (old: Message[], last: Message[]) => [...old.filter(m => !last.length || m.id < last[0].id), ...last];

// One channel: latest page polled while open (and marked read), older pages on demand, mentions of its members.
export function useCanal(id: number) {
  const { moi } = useSession();
  const [vue, setVue] = useState<CanalVue | null>(null);
  const [older, setOlder] = useState<Message[]>([]);
  const [olderPlus, setOlderPlus] = useState<boolean | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [draft, setDraft] = useState('');
  const [membres, setMembres] = useState<Membre[]>([]);
  const [isOld, setOld] = useState(false);

  useEffect(() => {
    if (id) api.get<Membre[]>(`/canaux/${id}/membres`).then(setMembres, () => {});
  }, [id]);

  const fetchVue = useCallback(async () => {
    if (!id) return;
    try {
      const v = await api.get<CanalVue>(`/canaux/${id}/messages`);
      setVue(v);
      setErr(null);
    } catch (e) {
      setErr(errMsg(e));
    }
  }, [id]);

  useFocusEffect(
    useCallback(() => {
      fetchVue();
      const t = setInterval(fetchVue, POLL.chat);
      return () => clearInterval(t);
    }, [fetchVue]),
  );

  const msgs = useMemo(() => merge(older, vue?.messages ?? []), [older, vue]);

  const loadOlder = async () => {
    const first = msgs[0];
    if (!first || isOld) return;
    setOld(true);
    try {
      const v = await api.get<CanalVue>(`/canaux/${id}/messages?avant=${first.id}`);
      setOlder(o => [...v.messages, ...o]);
      setOlderPlus(v.plus);
    } catch (e) {
      setErr(errMsg(e));
    } finally {
      setOld(false);
    }
  };

  // Typing « @Lé » proposes the matching members of the channel (never oneself).
  const sugg = useMemo(() => {
    const q = draft.match(TAIL);
    if (!q) return [];
    const k = fold(q[2]);
    return membres.filter(m => m.id !== moi?.id && fold(`${m.prenom} ${m.nom}`).startsWith(k)).slice(0, 5);
  }, [draft, membres, moi?.id]);

  const pick = (m: Membre) => setDraft(d => d.replace(TAIL, (_, sp: string) => `${sp}${tagOf(m)} `));

  const send = async () => {
    const contenu = draft.trim();
    if (!contenu) return;
    setDraft('');
    const mentions = membres
      .filter(m => m.id !== moi?.id && contenu.includes(tagOf(m)))
      .slice(0, MAX_MENTIONS)
      .map(m => m.id);
    try {
      await api.post(`/canaux/${id}/messages`, { contenu, mentions });
      hap.tap();
      fetchVue();
    } catch {
      hap.err();
      setDraft(d => d || contenu);
    }
  };

  const pin = async (m: Message) => {
    if ((await act(() => api.post(`/messages/${m.id}/epingle`, { epingle: !m.epingle }), 'Épinglage impossible')) !== null)
      fetchVue();
  };

  const remove = async (m: Message) => {
    const msg = vue?.canal.type === 'prive' ? 'Il disparaît pour vous deux.' : 'Il disparaît pour tous les membres du canal.';
    if (!(await ask('Supprimer le message ?', msg, 'Supprimer', true))) return;
    if ((await act(() => api.del(`/messages/${m.id}`), 'Suppression impossible')) === null) return;
    setOlder(o => o.filter(x => x.id !== m.id));
    fetchVue();
  };

  const follow = async (suivi: boolean) => {
    if ((await act(() => api.put(`/canaux/${id}/suivi`, { suivi }), 'Réglage impossible')) !== null && vue)
      setVue({ ...vue, canal: { ...vue.canal, suivi } });
  };

  return {
    vue,
    msgs,
    err,
    isReady: !!vue || !!err,
    hasMore: olderPlus ?? vue?.plus ?? false,
    isOld,
    loadOlder,
    draft,
    setDraft,
    sugg,
    pick,
    send,
    pin,
    remove,
    follow,
    reload: fetchVue,
    membres,
    meId: moi?.id ?? null,
  };
}
