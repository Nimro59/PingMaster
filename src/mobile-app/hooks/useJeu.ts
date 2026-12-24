import { api } from '@/hooks/useApi';
import { useSession } from '@/hooks/useSession';
import { act } from '@/hooks/useSubmit';
import type { Jeu, Lien } from '@/types';

// Hand or style of a player, shown at once; a refusal puts back what was there.
export async function direJeu(joueurId: number, avant: Jeu, x: Partial<Jeu>, show: (y: Partial<Jeu>) => void) {
  show(x);
  const isOk = !!(await act(() => api.put(`/joueurs/${joueurId}/jeu`, x), 'Réponse impossible'));
  if (!isOk) show('main' in x ? { main: avant.main ?? null } : { style: avant.style ?? null });
  return isOk;
}

// Those of my players: me, my children.
export function useMonJeu() {
  const { moi, setMoi } = useSession();

  const set = (l: Lien, x: Partial<Jeu>) =>
    direJeu(l.joueur_id, l, x, y =>
      setMoi(m => ({ ...m, joueurs: m.joueurs.map(o => (o.joueur_id === l.joueur_id ? { ...o, ...y } : o)) })),
    );

  return { liens: moi?.joueurs.filter(l => l.statut === 'valide') ?? [], set };
}
