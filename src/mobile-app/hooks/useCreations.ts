import AsyncStorage from '@react-native-async-storage/async-storage';
import { useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import type { Creation, TenueModele } from '@/types';
import { ask } from '@/utils/ask';

const KEY = 'creations';
const MAX = 30;

async function lire(): Promise<Creation[]> {
  try {
    const v: unknown = JSON.parse((await AsyncStorage.getItem(KEY)) ?? '[]');
    return Array.isArray(v) ? v : [];
  } catch {
    return [];
  }
}

// The member's own designs: on this device only, nothing goes to the server.
export function useCreations() {
  const [creations, setCreations] = useState<Creation[]>([]);

  useFocusEffect(
    useCallback(() => {
      lire().then(setCreations);
    }, []),
  );

  const ecrire = async (list: Creation[]) => {
    try {
      await AsyncStorage.setItem(KEY, JSON.stringify(list));
      setCreations(list);
      return true;
    } catch {
      return false;
    }
  };

  const garder = async (nom: string, modele: TenueModele, id = String(Date.now())) => {
    const autres = (await lire()).filter(c => c.id !== id);
    return (await ecrire([{ id, nom: nom.trim(), modele }, ...autres].slice(0, MAX))) ? id : null;
  };

  const jeter = async (c: Creation) => {
    if (!(await ask('Supprimer cette création ?', `« ${c.nom} » disparaît de cet appareil.`, 'Supprimer', true))) return false;
    return ecrire((await lire()).filter(x => x.id !== c.id));
  };

  return { creations, garder, jeter };
}
