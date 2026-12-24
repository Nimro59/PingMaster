import { getDocumentAsync } from 'expo-document-picker';
import { useState } from 'react';
import { api, errMsg, retrying, useFocused } from '@/hooks/useApi';
import { act } from '@/hooks/useSubmit';
import type { Photo, Salle, SansAccord } from '@/types';
import { ask, tell } from '@/utils/ask';
import { dropFile, type Fichier } from '@/utils/fichier';

export const MAX_PHOTO = 10 * 1024 * 1024;
export type Cible = 'post' | 'rencontre' | 'canal';

// The photo library through the document picker (already in the APK): no camera, no new native module.
export async function pickPhotos(max: number): Promise<Fichier[]> {
  if (max <= 0) return [];
  const res = await getDocumentAsync({ type: 'image/*', multiple: true, copyToCacheDirectory: true, base64: false });
  if (res.canceled) return [];
  const ok = res.assets.filter(a => a.size === undefined || a.size <= MAX_PHOTO);
  const trop = res.assets.filter(a => !ok.includes(a));
  trop.forEach(dropFile);
  if (trop.length) tell('Photo trop lourde', '10 Mo au maximum par photo.');
  ok.slice(max).forEach(dropFile);
  if (ok.length > max) tell('Trop de photos', `${max} au plus : les premières sont gardées.`);
  return ok.slice(0, max);
}

// accord: the sender has just confirmed it on screen; the server refuses a photo without it.
export const formPhoto = (a: Fichier, cible: Cible, cibleId: number, plus: Record<string, string | number | undefined> = {}) => {
  const form = new FormData();
  if (a.file) form.append('fichier', a.file, a.name);
  else form.append('fichier', { uri: a.uri, name: a.name, type: a.mimeType ?? 'image/jpeg' } as unknown as Blob);
  form.append('cible', cible);
  form.append('cible_id', String(cibleId));
  form.append('accord', 'true');
  Object.entries(plus).forEach(([k, v]) => v !== undefined && form.append(k, String(v)));
  return form;
};

// Server busy with other uploads: the same photo is sent again, for a minute at most.
const sendOne = (a: Fichier, cible: Cible, cibleId: number) =>
  retrying(() => api.send<Photo>('/photos', formPhoto(a, cible, cibleId)), 60);

// Sends one by one (a slow connection uploads them in turn); the local copies are removed afterwards.
export async function sendPhotos(list: Fichier[], cible: Cible, cibleId: number, onStep?: (n: number) => void) {
  let sent = 0;
  let err: string | null = null;
  for (const a of list) {
    onStep?.(sent + 1);
    try {
      await sendOne(a, cible, cibleId);
      sent += 1;
    } catch (e) {
      err = errMsg(e, 'Envoi impossible');
    }
    dropFile(a);
  }
  if (err) tell(sent ? `${sent} photo${sent > 1 ? 's' : ''} sur ${list.length} envoyée${sent > 1 ? 's' : ''}` : 'Photo non envoyée', err);
  return sent;
}

export async function removePhoto(p: Photo) {
  if (!(await ask('Retirer la photo ?', 'Elle disparaît pour tout le club.', 'Retirer', true))) return false;
  return (await act(() => api.del(`/photos/${p.id}`), 'Retrait impossible')) !== null;
}

// For the coaching staff who post photos: licensed players without image rights (refused or no answer).
export const useSansAccord = (isOn: boolean) => {
  const { data, isReady } = useFocused<SansAccord[]>(isOn ? '/droit-image/sans-accord' : null, []);
  return { liste: data, isReady };
};

export function useSalle() {
  const { data, setData, isReady, run } = useFocused<Salle | null>('/salle', null);
  const [isBusy, setBusy] = useState(false);

  const call = async (job: () => Promise<Salle>) => {
    setBusy(true);
    const r = await act(job, 'Salle : action impossible');
    setBusy(false);
    if (r) setData(r);
    return !!r;
  };

  const annoncer = (statut: 'ouverte' | 'fermee', message: string) =>
    call(() => api.post<Salle>('/salle', { statut, message: message.trim() || null }));
  const effacer = () => call(() => api.del<Salle>('/salle'));
  const porteur = (uid: number, porte_cle: boolean) => call(() => api.put<Salle>(`/salle/porteurs/${uid}`, { porte_cle }));

  return { salle: data, isReady, reload: run, isBusy, annoncer, effacer, porteur };
}

// Quick actions of the home card (key holders, bureau).
export const salleApi = {
  annoncer: async (statut: 'ouverte' | 'fermee', message = '') =>
    (await act(() => api.post<Salle>('/salle', { statut, message: message.trim() || null }), 'Salle : action impossible')) !== null,
  effacer: async () => (await act(() => api.del<Salle>('/salle'), 'Salle : action impossible')) !== null,
};
