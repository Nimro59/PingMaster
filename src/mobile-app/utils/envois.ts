import AsyncStorage from '@react-native-async-storage/async-storage';
import type { Citation } from '@/types';
import type { Fichier } from '@/utils/fichier';

// A message on its way. cle: sent with it, so that a second try after a cut never doubles it. echec: waiting for the network.
export type Envoi = {
  cle: string;
  contenu: string;
  mentions: number[];
  reponse?: Citation;
  photo?: Fichier;
  le: string;
  etat: 'envoi' | 'echec';
};

type Garde = { texte: string; envois: Envoi[] };

const PREFIXE = 'pm_canal_';
const keyOf = (uid: number, canal: number) => `${PREFIXE}${uid}_${canal}`;

export const newCle = () => `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`.padEnd(8, '0');

// What was being written in a conversation, and the messages the network has not taken yet: kept on this device, per account.
export async function loadGarde(uid: number, canal: number): Promise<Garde | null> {
  try {
    const v = await AsyncStorage.getItem(keyOf(uid, canal));
    return v ? (JSON.parse(v) as Garde) : null;
  } catch {
    return null;
  }
}

// A photo is not kept: its copy on the device is a temporary file.
export async function saveGarde(uid: number, canal: number, { texte, envois }: Garde) {
  const garde = { texte, envois: envois.filter(e => !e.photo) };
  try {
    if (!garde.texte && !garde.envois.length) await AsyncStorage.removeItem(keyOf(uid, canal));
    else await AsyncStorage.setItem(keyOf(uid, canal), JSON.stringify(garde));
  } catch {}
}

// Voluntary logout: nothing of the conversations stays on the device.
export async function clearGardes() {
  try {
    const keys = await AsyncStorage.getAllKeys();
    await AsyncStorage.multiRemove(keys.filter(k => k.startsWith(PREFIXE)));
  } catch {}
}
