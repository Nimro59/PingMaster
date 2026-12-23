import type { Brulage, BrulageEquipe, BrulageJoueur, MatchJoue, MotifFerme, Ouverture } from '@/types';
import { cap, plural, ptsLabel } from '@/utils/fmt';

type Joueur = Pick<BrulageJoueur, 'points' | 'brule_en' | 'equipe' | 'sexe'>;

export const bruleOf = (j: { sexe?: string | null }) => (j.sexe === 'F' ? 'brûlée' : 'brûlé');

export const peutOf = (l: Ouverture[]) => l.filter(o => !o.motif).map(o => o.numero);

// Why a team is closed to a player.
export function motifLabel(m: MotifFerme, j: Joueur, e?: BrulageEquipe) {
  if (m === 'brulage') return `${cap(bruleOf(j))} en équipe ${j.brule_en}`;
  if (m === 'meme_poule') return 'A joué dans l’autre équipe de cette poule';
  if (m === 'mutation') return 'Son ancien club est dans cette poule';
  if (m === 'licence') return 'Licence qui ne permet pas de jouer';
  const borne = e?.points_max != null && (j.points ?? 0) > e.points_max ? `${e.points_max} au plus` : e?.points_min != null ? `${e.points_min} au moins` : null;
  return `${ptsLabel(j.points, true)}${borne ? ` : ${borne} dans cette division` : ''}`;
}

// He would lose his own team by playing there.
export const isPerte = (o: Ouverture, j: Joueur) =>
  o.apres !== null && j.equipe !== null && o.apres < j.equipe && (j.brule_en === null || j.brule_en >= j.equipe);

// What one more match in that team would do to him.
export function suiteLabel(o: Ouverture, j: Joueur) {
  if (o.apres === null) return `Pas encore ${bruleOf(j)}`;
  if (o.apres === j.brule_en) return 'Rien ne change';
  return `${cap(bruleOf(j))} en équipe ${o.apres}${isPerte(o, j) ? ` : plus possible en ${j.equipe}` : ''}`;
}

export function etatLabel(j: BrulageJoueur, seuil: number | null) {
  if (j.brule_en) return `${cap(bruleOf(j))} en équipe ${j.brule_en}`;
  const n = j.matchs.filter(m => !m.prevu).length;
  if (!n) return 'N’a pas encore joué';
  return seuil ? `Pas ${bruleOf(j)}, ${j.reste === 1 ? 'le sera au prochain match' : `encore ${plural(j.reste ?? 0, 'match')}`}` : plural(n, 'match');
}

export const matchNote = (m: MatchJoue) =>
  m.prevu
    ? 'Composition publiée, à venir'
    : { feuille: null, forfait: 'Adversaire forfait : inscrit sur la feuille, le match compte', exempt: 'Équipe exempte : inscrit sur la feuille, le match compte', reconduite: 'Équipe exempte, sans feuille : compté d’office' }[m.type];

// Players grouped by their usual team, those without a team last.
export function parEquipe(b: Brulage, list: BrulageJoueur[]) {
  const numeros = [...new Set(list.map(j => j.equipe))].sort((x, y) => (x ?? 99) - (y ?? 99));
  return numeros.map(n => ({
    numero: n,
    equipe: b.equipes.find(e => e.numero === n && e.championnat === list[0].championnat),
    joueurs: list.filter(j => j.equipe === n).sort((x, y) => (y.points ?? 0) - (x.points ?? 0)),
  }));
}
