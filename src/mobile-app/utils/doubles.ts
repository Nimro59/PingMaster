import type { Tone } from '@/constants/theme';
import type { ChoixDoubles, ConseilDoubles, DoubleLigne, MatchSerre, RaisonDoubles } from '@/types';
import { plural } from '@/utils/fmt';

const NUL: DoubleLigne = { victoires: 0, defaites: 0, manches_g: 0, manches_p: 0, attendues: 0 };

export const joues = (x: DoubleLigne) => x.victoires + x.defaites;

export const somme = (l: DoubleLigne[]) =>
  l.reduce<DoubleLigne>(
    (t, x) => ({
      victoires: t.victoires + x.victoires,
      defaites: t.defaites + x.defaites,
      manches_g: t.manches_g + x.manches_g,
      manches_p: t.manches_p + x.manches_p,
      attendues: t.attendues + x.attendues,
    }),
    NUL,
  );

// Games won against those the players' points announced: said only from two doubles, and when the gap is more than chance.
export function ecartOf(x: DoubleLigne): { label: string; tone: Tone } | null {
  const ecart = x.manches_g - x.attendues;
  const seuil = Math.max(1.5, Math.sqrt(x.manches_g + x.manches_p) / 2);
  if (joues(x) < 2 || Math.abs(ecart) < seuil) return null;
  return ecart > 0 ? { label: 'mieux que prévu', tone: 'success' } : { label: 'moins bien que prévu', tone: 'danger' };
}

// « 4 gagnés sur 5 ensemble »
export function ensembleLabel(x: DoubleLigne) {
  const n = joues(x);
  if (!n) return 'Jamais ensemble cette saison';
  return `${x.victoires ? `${plural(x.victoires, 'gagné')} sur ${n}` : plural(n, 'perdu')} ensemble`;
}

const ISSUE = ['une défaite', 'un nul', 'une victoire'];

// What one more doubles won, or lost, would have made of a close match.
export function serreLabel(m: MatchSerre) {
  const ecart = m.score_pour - m.score_contre;
  const plus = Math.sign(ecart + 2);
  return m.perdus && plus !== Math.sign(ecart)
    ? `Un double de plus en faisait ${ISSUE[plus + 1]}`
    : `Un double de moins en faisait ${ISSUE[Math.sign(ecart - 2) + 1]}`;
}

const RAISON: Record<RaisonDoubles, string> = {
  equilibre: 'Deux paires de force proche : chacune garde une vraie chance de gagner.',
  forte: 'Une paire forte, pour assurer un double.',
  jeu: 'C’est le choix qui marie le mieux les mains et les styles de jeu.',
  entente: 'Ce sont les doubles déjà joués ensemble qui font la différence.',
  habitude: 'Un autre choix donne presque les mêmes chances : celui-ci garde les paires qui ont le plus joué ensemble.',
  serre: 'Un autre choix donne presque les mêmes chances : décide selon la forme et l’envie de chacun.',
};

export const raisonLabel = ({ choix, raison }: ConseilDoubles) =>
  [choix[0]?.paires.length === 1 && choix.length > 1 ? 'À trois, l’équipe ne joue qu’un double.' : null, raison && RAISON[raison]]
    .filter(Boolean)
    .join(' ');

export const gagnesLabel = (c: ChoixDoubles) => (Math.round(c.gagnes * 10) / 10).toFixed(1).replace('.', ',');
