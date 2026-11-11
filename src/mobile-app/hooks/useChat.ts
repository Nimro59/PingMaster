import { useFocusEffect } from 'expo-router';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { POLL } from '@/constants/config';
import { api, errMsg } from '@/hooks/useApi';
import { useSession } from '@/hooks/useSession';
import type { Membre, Message } from '@/types';
import { fold } from '@/utils/fmt';
import { hap } from '@/utils/hap';

export const MAX_MSG = 2000;
const MAX_MENTIONS = 10;
const TAIL = /(^|\s)@([^\s@]*)$/;

export const tagOf = (m: Membre) => `@${m.prenom} ${m.nom}`;

export function useChat() {
  const { club, moi } = useSession();
  const [msgs, setMsgs] = useState<Message[]>([]);
  const [draft, setDraft] = useState('');
  const [isReady, setReady] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [membres, setMembres] = useState<Membre[]>([]);

  useEffect(() => {
    api.get<Membre[]>('/chat/membres').then(setMembres, () => {});
  }, []);

  // Typing « @Lé » proposes the matching members (never oneself).
  const sugg = useMemo(() => {
    const q = draft.match(TAIL);
    if (!q) return [];
    const k = fold(q[2]);
    return membres.filter(m => m.id !== moi?.id && fold(`${m.prenom} ${m.nom}`).startsWith(k)).slice(0, 5);
  }, [draft, membres, moi?.id]);

  const pick = (m: Membre) => setDraft(d => d.replace(TAIL, (_, sp: string) => `${sp}${tagOf(m)} `));

  const fetchMsgs = useCallback(async () => {
    try {
      setMsgs(await api.get<Message[]>('/chat'));
      setErr(null);
    } catch (e) {
      setErr(errMsg(e));
    }
    setReady(true);
  }, []);

  useFocusEffect(
    useCallback(() => {
      fetchMsgs();
      const id = setInterval(fetchMsgs, POLL.chat);
      return () => clearInterval(id);
    }, [fetchMsgs]),
  );

  const send = async () => {
    const contenu = draft.trim();
    if (!contenu) return;
    setDraft('');
    const mentions = membres
      .filter(m => m.id !== moi?.id && contenu.includes(tagOf(m)))
      .slice(0, MAX_MENTIONS)
      .map(m => m.id);
    try {
      await api.post('/chat', { contenu, mentions });
      hap.tap();
      fetchMsgs();
    } catch {
      hap.err();
      setDraft(d => d || contenu);
    }
  };

  return { club, msgs, draft, setDraft, send, isReady, err, meId: moi?.id ?? null, membres, sugg, pick };
}
