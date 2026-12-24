import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { POLL } from '@/constants/config';
import { api, errMsg, errStatus, retrying, usePoll } from '@/hooks/useApi';
import { formPhoto } from '@/hooks/usePhotos';
import { useSession } from '@/hooks/useSession';
import { act } from '@/hooks/useSubmit';
import type { CanalInchange, CanalVue, Citation, Membre, MembreCanal, Message, Reaction } from '@/types';
import { ask, tell } from '@/utils/ask';
import { loadGarde, newCle, saveGarde, type Envoi } from '@/utils/envois';
import { dropFile, type Fichier } from '@/utils/fichier';
import { fold, jourLabel, parseTs } from '@/utils/fmt';
import { hap } from '@/utils/hap';
import { dropNotifs } from '@/utils/push';

export const MAX_MSG = 2000;
const MAX_MENTIONS = 10;
const TAIL = /(^|\s)@([^\s@]*)$/;
const EXTRAIT = 120;
// One reading out of ten asks for everything: a phone that has just received the messages does not change the version.
const PLEIN = 10;
const ECRIT = 4000; // ms between two « is writing »
const ENCORE = 5000; // ms before trying again what the network refused
const SUITE = 10 * 60000; // messages of the same person, close in time, make one run
const MODIFIABLE = 15 * 60000;

export const tagOf = (m: Membre) => `@${m.prenom} ${m.nom}`;

const tsOf = (s: string) => parseTs(s)?.getTime() ?? 0;

export const isModifiable = (m: Message) => Date.now() - tsOf(m.date) < MODIFIABLE;

const citer = (m: Message): Citation => ({
  id: m.id,
  auteur: m.auteur,
  auteur_id: m.auteur_id,
  contenu: m.contenu.slice(0, EXTRAIT),
  photo: m.photo?.mini ?? null,
});

const lastOf = (v: CanalVue | null) => v?.messages[v.messages.length - 1]?.id;

type EnFile = Envoi & { id?: number };

// isFirst, isLast: place in a run of messages by the same person.
export type Item =
  | { key: string; type: 'jour'; label: string }
  | { key: string; type: 'neufs' }
  | { key: string; type: 'annonce'; m: Message }
  | { key: string; type: 'message'; m: Message; isFirst: boolean; isLast: boolean }
  | { key: string; type: 'envoi'; e: Envoi; isFirst: boolean };

// Messages written before accounts existed, or by deleted accounts, have no author id: their name groups them.
const who = (m: Message) => m.auteur_id ?? m.auteur;

const isSuite = (a: Message | undefined, b: Message | undefined) =>
  !!a && !!b && !a.systeme && !b.systeme && who(a) === who(b) && tsOf(b.date) - tsOf(a.date) < SUITE && jourLabel(a.date) === jourLabel(b.date);

// The conversation as lines, latest first (the list is drawn upside down): days, where I had stopped reading, messages, and
// those still on their way.
export function toItems(msgs: Message[], envois: EnFile[], neufId: number | null, meId: number | null): Item[] {
  const items: Item[] = [];
  msgs.forEach((m, i) => {
    const prev = msgs[i - 1];
    if (!prev || jourLabel(prev.date) !== jourLabel(m.date)) items.push({ key: `j${m.id}`, type: 'jour', label: jourLabel(m.date) });
    if (m.id === neufId) items.push({ key: 'neufs', type: 'neufs' });
    if (m.systeme) items.push({ key: `a${m.id}`, type: 'annonce', m });
    else {
      const next = msgs[i + 1];
      items.push({
        key: `m${m.id}`,
        type: 'message',
        m,
        isFirst: m.id === neufId || !isSuite(prev, m),
        isLast: next?.id === neufId || !isSuite(m, next),
      });
    }
  });
  const connus = new Set(msgs.map(m => m.id));
  envois
    .filter(e => !e.id || !connus.has(e.id))
    .forEach((e, i) => items.push({ key: `e${e.cle}`, type: 'envoi', e, isFirst: i === 0 && msgs[msgs.length - 1]?.auteur_id !== meId }));
  return items.reverse();
}

const poster = (canal: number, e: Envoi) =>
  e.photo
    ? retrying(() => api.send<{ id: number }>('/photos', formPhoto(e.photo as Fichier, 'canal', canal, { legende: e.contenu, reponse_a: e.reponse?.id, cle: e.cle })), 60)
    : api.post<{ id: number }>(`/canaux/${canal}/messages`, { contenu: e.contenu, mentions: e.mentions, reponse_a: e.reponse?.id, cle: e.cle });

// Refused for good (conversation closed, group left, text too long): trying again would change nothing.
const isRefus = (e: unknown) => {
  const st = errStatus(e) ?? 0;
  return st >= 400 && st < 500 && ![401, 408, 429].includes(st);
};

// One conversation: latest page asked again while it is on screen (and marked read), older pages on demand, messages waiting
// for the network, replies, reactions and mentions.
export function useConversation(id: number) {
  const { moi } = useSession();
  const uid = moi?.id ?? null;
  const [vue, setVue] = useState<CanalVue | null>(null);
  const [older, setOlder] = useState<Message[]>([]);
  const [olderPlus, setOlderPlus] = useState<boolean | null>(null);
  const [isOld, setOld] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  // First message not read yet when the conversation opened: what comes later, before my eyes, is not « new ».
  const [neufId, setNeufId] = useState<number | null>(null);
  const [ecrivent, setEcrivent] = useState<string[]>([]);
  const [membres, setMembres] = useState<MembreCanal[]>([]);
  const [draft, setDraft] = useState('');
  const [reponse, setReponse] = useState<Citation | null>(null);
  const [edit, setEdit] = useState<Message | null>(null);
  const [envois, setEnvois] = useState<EnFile[]>([]);

  const page = useRef<CanalVue | null>(null);
  const tours = useRef(0);
  const file = useRef<EnFile[]>([]);
  const isBusy = useRef(false);
  const encore = useRef(0);
  const signal = useRef(0);

  const setFile = useCallback((f: (l: EnFile[]) => EnFile[]) => {
    file.current = f(file.current);
    setEnvois(file.current);
  }, []);

  useEffect(() => {
    if (id) api.get<MembreCanal[]>(`/canaux/${id}/membres`).then(setMembres, () => {});
  }, [id]);

  // full: everything, whatever the version already received.
  const lire = useCallback(
    async (full = false) => {
      if (!id) return false;
      const prev = page.current;
      const isShort = !full && !!prev?.version && ++tours.current % PLEIN !== 0;
      try {
        const v = await api.get<CanalVue | CanalInchange>(`/canaux/${id}/messages?si=${isShort ? prev.version : ''}`);
        setEcrivent(l => (l.join() === (v.ecrivent ?? []).join() ? l : (v.ecrivent ?? [])));
        setErr(null);
        if ('inchange' in v) return true;
        const vu = v.vu;
        if (!prev && vu != null) setNeufId(v.messages.find(m => m.id > vu && m.auteur_id !== uid)?.id ?? null);
        // Pushed out of the latest page by newer ones: they join the older ones, or the conversation would have a hole.
        const first = v.messages[0]?.id ?? 0;
        const sortis = prev?.messages.filter(m => m.id < first) ?? [];
        if (sortis.length) setOlder(o => [...o.filter(m => m.id < sortis[0].id), ...sortis]);
        page.current = v;
        setVue(v);
        if (lastOf(v) !== lastOf(prev)) dropNotifs(`/canal/${id}`);
        const connus = new Set(v.messages.map(m => m.id));
        setFile(l => (l.some(e => e.id && connus.has(e.id)) ? l.filter(e => !e.id || !connus.has(e.id)) : l));
        return true;
      } catch (e) {
        setErr(errMsg(e));
        return false;
      }
    },
    [id, uid, setFile],
  );

  // One after the other, in the order they were written.
  const vider = useCallback(async () => {
    if (isBusy.current) return;
    isBusy.current = true;
    const next = () => file.current.find(e => !e.id);
    for (let e = next(); e; e = next()) {
      const { cle, contenu, photo } = e;
      setFile(l => l.map(x => (x.cle === cle ? { ...x, etat: 'envoi' } : x)));
      try {
        const r = await poster(id, e);
        if (photo) dropFile(photo);
        setFile(l => l.map(x => (x.cle === cle ? { ...x, id: r.id } : x)));
        await lire(true);
      } catch (x) {
        if (!isRefus(x)) {
          setFile(l => l.map(y => (y.id ? y : { ...y, etat: 'echec' })));
          encore.current = Date.now() + ENCORE;
          break;
        }
        hap.err();
        setFile(l => l.filter(y => y.cle !== cle));
        if (!photo) setDraft(d => d || contenu);
        tell(photo ? 'Photo non envoyée' : 'Message non envoyé', errMsg(x));
      }
    }
    isBusy.current = false;
  }, [id, lire, setFile]);

  usePoll(
    useCallback(async () => {
      if ((await lire()) && file.current.some(e => !e.id) && Date.now() > encore.current) vider();
    }, [lire, vider]),
    POLL.chat,
  );

  // What was being written here, and what the network had not taken, last time.
  const isLu = useRef(false);
  useEffect(() => {
    if (!uid || !id) return;
    loadGarde(uid, id).then(g => {
      isLu.current = true;
      if (!g) return;
      setDraft(d => d || g.texte);
      setFile(l => [...g.envois.filter(e => !l.some(x => x.cle === e.cle)).map(e => ({ ...e, etat: 'echec' as const })), ...l]);
    });
  }, [uid, id, setFile]);

  useEffect(() => {
    if (!uid || !id || !isLu.current || edit) return;
    const t = setTimeout(() => saveGarde(uid, id, { texte: draft, envois: envois.filter(e => !e.id) }), 400);
    return () => clearTimeout(t);
  }, [uid, id, draft, envois, edit]);

  const msgs = useMemo(() => {
    const last = vue?.messages ?? [];
    return [...older.filter(m => !last.length || m.id < last[0].id), ...last];
  }, [older, vue]);

  const items = useMemo(() => toItems(msgs, envois, neufId, uid), [msgs, envois, neufId, uid]);

  const patch = (mid: number, x: Partial<Message>) => {
    const f = (l: Message[]) => l.map(m => (m.id === mid ? { ...m, ...x } : m));
    setOlder(f);
    setVue(v => v && { ...v, messages: f(v.messages) });
    if (page.current) page.current = { ...page.current, messages: f(page.current.messages) };
  };

  const loadOlder = async (jusqua?: number) => {
    const first = msgs[0];
    if (!first || isOld) return false;
    setOld(true);
    try {
      const v = await api.get<CanalVue>(`/canaux/${id}/messages?avant=${first.id}${jusqua ? `&jusqua=${jusqua}` : ''}`);
      setOlder(o => [...v.messages, ...o.filter(m => m.id >= first.id)]);
      setOlderPlus(v.plus);
      return !jusqua || v.messages.some(m => m.id === jusqua);
    } catch (e) {
      setErr(errMsg(e));
      return false;
    } finally {
      setOld(false);
    }
  };

  const onDraft = (t: string) => {
    setDraft(t);
    const version = page.current?.version;
    if (!t.trim() || edit || !version || Date.now() - signal.current < ECRIT) return;
    signal.current = Date.now();
    api.post(`/canaux/${id}/ecrit`, { version }).catch(() => {});
  };

  // Typing « @Lé » proposes the matching members of the channel (never oneself, nor in private).
  const sugg = useMemo(() => {
    const q = vue?.canal.type === 'prive' ? null : draft.match(TAIL);
    if (!q) return [];
    const k = fold(q[2]);
    return membres.filter(m => m.id !== uid && fold(`${m.prenom} ${m.nom}`).startsWith(k)).slice(0, 5);
  }, [draft, membres, uid, vue?.canal.type]);

  const pick = (m: Membre) => setDraft(d => d.replace(TAIL, (_, sp: string) => `${sp}${tagOf(m)} `));

  const mentionsOf = (texte: string) =>
    membres
      .filter(m => m.id !== uid && texte.includes(tagOf(m)))
      .slice(0, MAX_MENTIONS)
      .map(m => m.id);

  const send = async () => {
    const contenu = draft.trim();
    if (!contenu) return;
    setDraft('');
    if (edit) {
      setEdit(null);
      const mentions = mentionsOf(contenu);
      if ((await act(() => api.patch(`/messages/${edit.id}`, { contenu, mentions }), 'Modification impossible')) !== null)
        patch(edit.id, { contenu, mentions, modifie: true, muet: false });
      return;
    }
    hap.tap();
    const e: Envoi = { cle: newCle(), contenu, mentions: mentionsOf(contenu), reponse: reponse ?? undefined, le: new Date().toISOString(), etat: 'envoi' };
    setReponse(null);
    setFile(l => [...l, e]);
    vider();
  };

  // The words, and the message answered, go with the first photo.
  const sendPhotos = (photos: Fichier[], legende: string) => {
    const le = new Date().toISOString();
    const list = photos.map<Envoi>((photo, i) => ({
      cle: newCle(),
      contenu: i ? '' : legende.trim(),
      mentions: [],
      reponse: i ? undefined : (reponse ?? undefined),
      photo,
      le,
      etat: 'envoi',
    }));
    setReponse(null);
    setFile(l => [...l, ...list]);
    vider();
  };

  const retry = () => {
    encore.current = 0;
    vider();
  };

  const cancel = async (e: Envoi) => {
    if (!(await ask('Annuler l’envoi ?', 'Ce message n’est pas encore parti.', 'Ne pas l’envoyer', true))) return;
    if (e.photo) dropFile(e.photo);
    setFile(l => l.filter(x => x.cle !== e.cle));
  };

  const reply = (m: Message) => {
    setEdit(null);
    setReponse(citer(m));
  };

  const startEdit = (m: Message) => {
    setReponse(null);
    setEdit(m);
    setDraft(m.muet ? '' : m.contenu);
  };

  const dropBar = () => {
    if (edit) setDraft('');
    setEdit(null);
    setReponse(null);
  };

  // The same emoji again takes it back.
  const react = async (m: Message, emoji: string) => {
    const isMine = !!m.reactions?.some(r => r.moi && r.emoji === emoji);
    const path = `/messages/${m.id}/reaction`;
    const r = await act(
      () => (isMine ? api.del<{ reactions: Reaction[] }>(path) : api.put<{ reactions: Reaction[] }>(path, { emoji })),
      'Réaction impossible',
    );
    if (r) patch(m.id, { reactions: r.reactions.length ? r.reactions : undefined });
  };

  const pin = async (m: Message) => {
    if ((await act(() => api.post(`/messages/${m.id}/epingle`, { epingle: !m.epingle }), 'Épinglage impossible')) === null) return;
    patch(m.id, { epingle: !m.epingle });
    lire(true);
  };

  const remove = async (m: Message) => {
    const msg = vue?.canal.type === 'prive' ? 'Il disparaît pour vous deux.' : 'Il disparaît pour tous les membres de la conversation.';
    if (!(await ask('Supprimer le message ?', msg, 'Supprimer', true))) return;
    if ((await act(() => api.del(`/messages/${m.id}`), 'Suppression impossible')) === null) return;
    setOlder(o => o.filter(x => x.id !== m.id));
    if (page.current) page.current = { ...page.current, messages: page.current.messages.filter(x => x.id !== m.id) };
    lire(true);
  };

  return {
    vue,
    msgs,
    items,
    err,
    isReady: !!vue || !!err,
    hasMore: olderPlus ?? vue?.plus ?? false,
    isOld,
    loadOlder,
    ecrivent,
    membres,
    meId: uid,
    draft,
    onDraft,
    sugg,
    pick,
    reponse,
    edit,
    reply,
    startEdit,
    dropBar,
    send,
    sendPhotos,
    retry,
    cancel,
    react,
    pin,
    remove,
    reload: () => lire(true),
  };
}

export type Conversation = ReturnType<typeof useConversation>;
