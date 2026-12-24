import { useFocusEffect } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
import { AppState, Linking } from 'react-native';
import { api, errMsg, useFocused } from '@/hooks/useApi';
import { useSession } from '@/hooks/useSession';
import type { Essai, ReglagesNotif, RoleNotif } from '@/types';
import { tell } from '@/utils/ask';
import { hap } from '@/utils/hap';
import { askPerm, readPerm, registerPush, type Perm } from '@/utils/push';
import { isIos, isWeb } from '@/utils/web';

export const PERM_LABEL: Record<Perm, string> = isWeb
  ? {
      ok: 'Activées sur cet appareil',
      ask: 'Pas encore activées sur cet appareil',
      blocked: 'Bloquées dans les réglages du navigateur',
      home: 'Ajoute PingMaster à l’écran d’accueil pour les activer',
      off: 'Indisponibles dans ce navigateur',
    }
  : {
      ok: 'Activées sur ce téléphone',
      ask: 'Pas encore activées sur ce téléphone',
      blocked: 'Bloquées dans les réglages du téléphone',
      home: 'Indisponibles ici (application Android uniquement)',
      off: 'Indisponibles ici (application Android uniquement)',
    };

// A web page cannot open the system settings: the steps are given instead.
const BLOQUE = isIos
  ? 'Dans les réglages de l’iPhone, ouvre Notifications, puis PingMaster, et autorise les notifications.'
  : 'Touche le cadenas à gauche de l’adresse, autorise les notifications, puis recharge la page.';

const openSettings = () => (isWeb ? tell('Notifications bloquées', BLOQUE) : Linking.openSettings());

export function usePerm() {
  const [perm, setPerm] = useState<Perm>('off');
  const reread = useCallback(() => {
    readPerm().then(setPerm);
  }, []);

  useFocusEffect(reread);

  useEffect(() => {
    const sub = AppState.addEventListener('change', st => st === 'active' && reread());
    return () => sub.remove();
  }, [reread]);

  return { perm, setPerm, reread };
}

export function useActiver() {
  const { moi } = useSession();
  return async () => {
    const p = await askPerm();
    if (p === 'ok' && moi) registerPush(moi.id, true, () => true);
    return p;
  };
}

const essaiMsg = (r: Essai) => {
  const errs = Object.keys(r.erreurs);
  if (errs.includes('InvalidCredentials')) return 'Clé Firebase absente ou mal déposée chez Expo (InvalidCredentials).';
  if (errs.includes('VAPID absente')) return 'Notifications web pas encore activées sur le serveur (clé VAPID).';
  if (errs.length) return `Erreur d’envoi : ${errs.join(', ')}.`;
  if (r.ecartes && !r.acceptes) return 'Envois suspendus sur le serveur (mode d’essai).';
  if (!r.appareils) return 'Aucun appareil enregistré : active les notifications sur cet appareil.';
  return `Envoyée à ${r.acceptes} appareil${r.acceptes > 1 ? 's' : ''}.`;
};

const AUCUN: ReglagesNotif = { roles: [], categories: [], canaux: [] };

export function useNotifs() {
  const { data, setData, isReady, err, run } = useFocused<ReglagesNotif>('/moi/notifications/roles', AUCUN);
  const { perm, setPerm } = usePerm();
  const activer = useActiver();
  const [isTest, setTest] = useState(false);

  // Shown at once; put back if the server refuses.
  const save = async (next: ReglagesNotif, job: () => Promise<ReglagesNotif | unknown>) => {
    const prev = data;
    hap.tap();
    setData(next);
    try {
      return await job();
    } catch (e) {
      setData(prev);
      tell('Erreur', errMsg(e, 'Réglage non enregistré.'));
      return null;
    }
  };

  // Everything that comes from a role; the server answers with the subjects and channels it moves.
  const setRole = async (code: RoleNotif, active: boolean) => {
    const roles = data.roles.map(r => (r.code === code ? { ...r, active } : r));
    const r = await save({ ...data, roles }, () => api.put<ReglagesNotif>(`/moi/notifications/roles/${code}`, { active }));
    if (r) setData(r as ReglagesNotif);
  };

  const setSujet = (code: string, active: boolean) =>
    save({ ...data, categories: data.categories.map(p => (p.categorie === code ? { ...p, active } : p)) }, () =>
      api.put(`/moi/notifications/${code}`, { active }),
    );

  const setCanal = (id: number, suivi: boolean) =>
    save({ ...data, canaux: data.canaux.map(c => (c.id === id ? { ...c, suivi } : c)) }, () => api.put(`/canaux/${id}/suivi`, { suivi }));

  const essai = async () => {
    setTest(true);
    try {
      tell('Notification d’essai', essaiMsg(await api.post<Essai>('/moi/notifications/essai')));
    } catch (e) {
      tell('Erreur', errMsg(e, 'Envoi impossible.'));
    } finally {
      setTest(false);
    }
  };

  const enable = async () => setPerm(await activer());

  return { reglages: data, isReady, err, reload: () => run(), perm, isTest, setRole, setSujet, setCanal, essai, enable, openSettings };
}
