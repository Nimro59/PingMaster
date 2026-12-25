import { useFocusEffect } from 'expo-router';
import { useCallback, useMemo, useState } from 'react';
import { api, errMsg } from '@/hooks/useApi';
import { clearCarnet } from '@/hooks/useCarnet';
import { byName, usePlayers } from '@/hooks/usePlayers';
import { useSession } from '@/hooks/useSession';
import { useRefresh } from '@/hooks/useStats';
import { useSubmit } from '@/hooks/useSubmit';
import type { Joueur, Lien, Moi } from '@/types';
import { ask, tell } from '@/utils/ask';
import { fold, search } from '@/utils/fmt';
import { hap } from '@/utils/hap';

export type Demande = { joueur_id: number; lien: Lien['lien'] };

const isOpen = (l: Lien) => l.statut !== 'refuse';

// Link statuses change on the bureau side, so the account is reloaded each time the screen comes back.
function useMoiFocus() {
  const { refresh } = useSession();
  useFocusEffect(
    useCallback(() => {
      refresh();
    }, [refresh]),
  );
}

export function useCompte() {
  const { moi, setMoi, refresh, logoutWith } = useSession();
  const ident = useSubmit();
  const contact = useSubmit();
  const del = useSubmit();
  const [busy, setBusy] = useState<number | null>(null);
  const { isRefresh, refresh: reload } = useRefresh(refresh);
  useMoiFocus();

  const saveName = (prenom: string, nom: string) =>
    ident.run(async () => {
      const p = prenom.trim();
      const n = nom.trim();
      if (!p || !n) return 'Le prénom et le nom sont obligatoires.';
      setMoi(await api.patch<Moi>('/moi', { prenom: p, nom: n }));
    });

  // An empty number is erased and takes the account out of the directory.
  const saveContact = (telephone: string, annuaire: boolean) =>
    contact.run(async () => {
      const tel = telephone.trim();
      if (annuaire && !tel) return 'Ajoute ton numéro pour figurer dans l’annuaire.';
      setMoi(await api.patch<Moi>('/moi', { telephone: tel, annuaire: !!tel && annuaire }));
    });

  const unlink = async (l: Lien) => {
    const msg = `${l.prenom} ${l.nom} ne sera plus rattaché à ton compte. Tu pourras refaire une demande plus tard.`;
    if (!(await ask('Retirer ce licencié ?', msg, 'Retirer', true))) return;
    setBusy(l.id);
    try {
      setMoi(await api.del<Moi>(`/moi/joueurs/${l.id}`));
      hap.ok();
    } catch (e) {
      hap.err();
      tell('Erreur', errMsg(e, 'Impossible de retirer ce licencié.'));
    } finally {
      setBusy(null);
    }
  };

  const remove = async (mdp: string) => {
    if (!mdp) return del.setErr('Saisis ton mot de passe pour confirmer.');
    const msg = 'Cette action est définitive. Ton compte et tes rattachements seront supprimés immédiatement.';
    if (!(await ask('Supprimer ton compte ?', msg, 'Supprimer', true))) return;
    const isOk = await del.run(async () => {
      await api.del('/moi', { mdp });
    });
    if (!isOk) return;
    if (moi) await clearCarnet(moi.id);
    await logoutWith('Ton compte a été supprimé.');
  };

  return { ident, saveName, contact, saveContact, busy, unlink, del, remove, isRefresh, reload };
}

export function useSecurite() {
  const { setJeton } = useSession();

  // Lost phone, shared computer: every other session ends, this one gets a fresh token.
  const others = async () => {
    const msg = 'Tes autres appareils (téléphone, ordinateur, navigateur) devront se reconnecter. Celui-ci reste connecté.';
    if (!(await ask('Déconnecter tes autres appareils ?', msg, 'Déconnecter', true))) return;
    try {
      const { jeton } = await api.post<{ jeton: string }>('/moi/deconnexion');
      await setJeton(jeton);
      hap.ok();
      tell('C’est fait', 'Tes autres appareils sont déconnectés.');
    } catch (e) {
      hap.err();
      tell('Erreur', errMsg(e, 'Impossible de déconnecter tes autres appareils.'));
    }
  };

  return { others };
}

export function useQui(q: string) {
  const { moi, setMoi } = useSession();
  const { list, isLoad, isReady, err, reload } = usePlayers();
  const { isLoad: isSend, err: sendErr, run } = useSubmit();
  const [picks, setPicks] = useState<Demande[]>([]);
  const [isSent, setSent] = useState(false);
  useMoiFocus();

  const mine = useMemo(() => moi?.joueurs ?? [], [moi]);
  const hasMoi = mine.some(l => l.lien === 'moi' && isOpen(l));
  // The account's own surname first: a newcomer finds himself, and his children, without searching.
  const nom = fold(moi?.nom ?? '');
  const rows = useMemo(() => {
    const rank = (j: Joueur) => (nom && fold(j.nom) === nom ? 0 : 1);
    return search([...list].sort((a, b) => rank(a) - rank(b) || byName(a, b)), q, j => `${j.nom} ${j.prenom}`);
  }, [list, q, nom]);

  const lienOf = useCallback((id: number) => mine.find(l => l.joueur_id === id), [mine]);
  const pickOf = useCallback((id: number) => picks.find(p => p.joueur_id === id)?.lien, [picks]);

  const toggle = useCallback((joueur_id: number, lien: Lien['lien']) => {
    hap.tap();
    setSent(false);
    setPicks(ps => {
      const cur = ps.find(p => p.joueur_id === joueur_id)?.lien;
      const rest = ps.filter(p => p.joueur_id !== joueur_id);
      if (cur === lien) return rest;
      // Only one "C'est moi" per account: picking it elsewhere moves the choice.
      return [...rest.filter(p => lien !== 'moi' || p.lien !== 'moi'), { joueur_id, lien }];
    });
  }, []);

  const send = () =>
    run(async () => {
      if (!picks.length) return;
      setMoi(await api.post<Moi>('/moi/joueurs', { joueurs: picks }));
      setPicks([]);
      setSent(true);
    });

  return {
    mine,
    rows,
    total: list.length,
    isLoad,
    isReady,
    err,
    reload,
    canMoi: !hasMoi,
    lienOf,
    pickOf,
    toggle,
    picks,
    send,
    isSend,
    sendErr,
    isSent,
  };
}
