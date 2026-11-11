import { api } from '@/hooks/useApi';
import { useSession } from '@/hooks/useSession';
import { useSubmit } from '@/hooks/useSubmit';
import { registerPush } from '@/utils/push';

export const MIN_MDP = 8;

export function useMdp() {
  const { moi, setMoi, setJeton, refresh } = useSession();
  const { isLoad, err, run } = useSubmit();

  const save = (ancien: string, nouveau: string, confirm: string) =>
    run(async () => {
      if (nouveau.length < MIN_MDP) return `Le nouveau mot de passe doit contenir au moins ${MIN_MDP} caractères.`;
      if (nouveau !== confirm) return 'Les deux mots de passe ne correspondent pas.';
      if (nouveau === ancien) return 'Le nouveau mot de passe doit être différent de l’actuel.';
      const { jeton } = await api.post<{ jeton: string }>('/moi/mdp', { ancien, nouveau });
      await setJeton(jeton);
      if (moi) setMoi({ ...moi, doit_changer_mdp: false });
      await refresh();
      // The session version changed: the phone must be registered again with it.
      if (moi) registerPush(moi.id, true, () => true);
    });

  return { isLoad, err, save };
}
