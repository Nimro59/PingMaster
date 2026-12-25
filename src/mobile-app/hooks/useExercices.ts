import { useMemo, useState } from 'react';
import { EXERCICES, NIVEAUX, THEMES, type Exercice, type Theme } from '@/constants/exercices';
import { useSession } from '@/hooks/useSession';
import type { LigneProgramme } from '@/types';
import { plural } from '@/utils/fmt';

export type Filtre = Theme | 'tous' | 'seul';

export const FILTRES: { key: Filtre; label: string }[] = [{ key: 'tous', label: 'Tous' }, { key: 'seul', label: 'Tout seul' }, ...THEMES];

const LIBELLE = Object.fromEntries(THEMES.map(t => [t.key, t.label])) as Record<Theme, string>;

export const themeLabel = (e: Exercice) => LIBELLE[e.theme];
export const niveauLabel = (e: Exercice) => NIVEAUX[e.niveau].toLowerCase();

export function useFiltre() {
  const [f, setF] = useState<Filtre>('tous');
  const list = useMemo(() => EXERCICES.filter(e => f === 'tous' || (f === 'seul' ? !!e.isSeul : e.theme === f)), [f]);
  return { f, setF, list };
}

// The hand told in « Mon compte », for the drawing; it can be turned over on each page.
export function useMaMain() {
  const { moi } = useSession();
  const mienne = moi?.joueurs.find(l => l.lien === 'moi' && l.statut === 'valide')?.main === 'gaucher';
  const [choix, setChoix] = useState<boolean | null>(null);
  return { isGaucher: choix ?? mienne, setGaucher: setChoix };
}

export const toLigne = (e: Exercice): LigneProgramme => ({ cle: e.cle, nom: e.nom, minutes: e.minutes });

export const total = (l: LigneProgramme[]) => l.reduce((t, x) => t + x.minutes, 0);

// « 1 h 35 », « 45 min »
export const duree = (min: number) => (min < 60 ? `${min} min` : `${Math.floor(min / 60)} h${min % 60 ? ` ${String(min % 60).padStart(2, '0')}` : ''}`);

export const exercicesText = (n: number) => plural(n, 'exercice');
