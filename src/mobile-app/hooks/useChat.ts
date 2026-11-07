import { useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { POLL } from '@/constants/config';
import { api, errMsg } from '@/hooks/useApi';
import { useSession } from '@/hooks/useSession';
import type { Message } from '@/types';
import { hap } from '@/utils/hap';

export const MAX_MSG = 2000;

export function useChat() {
  const { club, moi } = useSession();
  const [msgs, setMsgs] = useState<Message[]>([]);
  const [draft, setDraft] = useState('');
  const [isReady, setReady] = useState(false);
  const [err, setErr] = useState<string | null>(null);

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
    try {
      await api.post('/chat', { contenu });
      hap.tap();
      fetchMsgs();
    } catch {
      hap.err();
      setDraft(d => d || contenu);
    }
  };

  return { club, msgs, draft, setDraft, send, isReady, err, meId: moi?.id ?? null };
}
