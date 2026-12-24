import type { Accord, Jeu, Main, Style } from '@/types';

export const MAIN: Record<Main, string> = { droitier: 'Main droite', gaucher: 'Main gauche' };

export const STYLE: Record<Style, string> = { attaque: 'Attaque', bloc: 'Bloc', defense: 'Défense', tout: 'Varié' };

export const STYLES_AIDE =
  'Attaque : prendre l’initiative. Bloc : rester près de la table et renvoyer la vitesse. Défense : reculer, couper, faire durer l’échange. Varié : changer selon l’adversaire.';

// « main gauche, attaque »
export const jeuLabel = ({ main, style }: Jeu) =>
  [main && MAIN[main], style && (style === 'tout' ? 'jeu varié' : STYLE[style])].filter(Boolean).join(', ').toLowerCase();

const ACCORD: Record<Accord, string> = {
  mains: 'mains gauche et droite',
  attaque_bloc: 'attaque et bloc',
  defense_defense: 'deux jeux de défense',
};

export const accordLabel = (accords: Accord[] = []) => accords.flatMap(a => ACCORD[a] ?? []).join(', ');
