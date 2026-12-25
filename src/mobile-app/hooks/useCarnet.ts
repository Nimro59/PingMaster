import AsyncStorage from '@react-native-async-storage/async-storage';
import { useEffect, useMemo, useSyncExternalStore } from 'react';
import { act } from '@/hooks/useSubmit';
import { useSession } from '@/hooks/useSession';
import { fail } from '@/hooks/useApi';
import { ask, tell } from '@/utils/ask';
import { byDate, cleNom, keyOf, mergeCarnet, newId, parseCarnet, sameClub, VIDE, type Carnet, type CarnetFiche } from '@/utils/carnet';
import { dropFile, pickFile, readText, saveText } from '@/utils/fichier';
import { isoDay, plural } from '@/utils/fmt';

// One notebook in memory, shared by every screen: a note written on one shows at once on the others.
type Etat = { uid: number | null; carnet: Carnet; isReady: boolean };
let etat: Etat = { uid: null, carnet: VIDE, isReady: false };
const subs = new Set<() => void>();

const show = (e: Etat) => {
  etat = e;
  subs.forEach(f => f());
};
const subscribe = (f: () => void) => {
  subs.add(f);
  return () => void subs.delete(f);
};
const current = () => etat;

async function open(uid: number) {
  if (etat.uid === uid) return;
  show({ uid, carnet: VIDE, isReady: false });
  try {
    const text = await AsyncStorage.getItem(keyOf(uid));
    if (etat.uid === uid) show({ uid, carnet: (text && parseCarnet(text)) || VIDE, isReady: true });
  } catch {
    // Not read: tried again by the next screen, never replaced by an empty notebook.
    if (etat.uid === uid) show({ uid: null, carnet: VIDE, isReady: false });
  }
}

// Shown before it is written; put back if the device refuses.
async function write(carnet: Carnet) {
  const avant = etat;
  if (!avant.uid || !avant.isReady) return false;
  show({ ...avant, carnet });
  try {
    await AsyncStorage.setItem(keyOf(avant.uid), JSON.stringify(carnet));
    return true;
  } catch {
    show(avant);
    tell('Carnet', 'Cet appareil n’a pas pu enregistrer : il manque peut-être de place.');
    return false;
  }
}

export const newFiche = (nom: string, club = ''): CarnetFiche => ({ id: newId(), nom: nom.trim(), club: club.trim(), main: null, style: null, notes: [], maj: '' });

const now = () => new Date().toISOString();

// Added, or put in place of the one with the same id.
const saveFiche = (f: CarnetFiche) => {
  const { carnet } = etat;
  const x = { ...f, notes: byDate(f.notes), maj: now() };
  const isNew = !carnet.fiches.some(o => o.id === f.id);
  return write({ ...carnet, fiches: isNew ? [x, ...carnet.fiches] : carnet.fiches.map(o => (o.id === f.id ? x : o)) });
};

const saveMoi = (moi: string) => write({ ...etat.carnet, moi: moi.trim() });

const removeFiche = async (f: CarnetFiche) =>
  (await ask('Supprimer cette fiche ?', `${f.nom} et tes notes disparaissent de cet appareil.`, 'Supprimer', true)) &&
  write({ ...etat.carnet, fiches: etat.carnet.fiches.filter(x => x.id !== f.id) });

const save = () =>
  act(() => saveText(`carnet-pingmaster-${isoDay(new Date())}.json`, JSON.stringify(etat.carnet, null, 2), 'application/json', true), 'Copie impossible');

async function restore() {
  const a = await act(pickFile, 'Lecture impossible');
  if (!a || !('uri' in a)) return;
  await act(async () => {
    const copie = parseCarnet(await readText(a));
    if (!copie) throw fail('Ce fichier n’est pas une copie de ton carnet.', 0);
    if (await write(mergeCarnet(etat.carnet, copie))) tell('Carnet', `${plural(copie.fiches.length, 'fiche reprise', 'fiches reprises')}.`);
  }, 'Lecture impossible');
  dropFile(a);
}

// Account deleted: its notebook goes with it.
export async function clearCarnet(uid: number) {
  await AsyncStorage.removeItem(keyOf(uid)).catch(() => {});
  if (etat.uid === uid) show({ uid: null, carnet: VIDE, isReady: false });
}

export function useCarnet() {
  const { moi } = useSession();
  const uid = moi?.id;
  const { carnet, isReady } = useSyncExternalStore(subscribe, current, current);
  useEffect(() => {
    if (uid) open(uid);
  }, [uid]);

  const fiches = useMemo(() => [...carnet.fiches].sort((a, b) => b.maj.localeCompare(a.maj)), [carnet]);
  const parNom = useMemo(() => new Map(carnet.fiches.map(f => [cleNom(f.nom), f])), [carnet]);

  return {
    isOn: !!uid,
    isReady,
    moi: carnet.moi,
    fiches,
    find: (nom: string) => parNom.get(cleNom(nom)),
    duClub: (club: string) => fiches.filter(f => !!f.club && sameClub(f.club, club)),
    saveMoi,
    saveFiche,
    removeFiche,
    save,
    restore,
  };
}
