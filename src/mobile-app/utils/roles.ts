import type { Tone } from '@/constants/theme';
import type { Role } from '@/types';

export const ROLES: Role[] = ['membre', 'entraineur', 'bureau', 'admin'];

export const roleLabel: Record<Role, string> = {
  membre: 'Membre',
  entraineur: 'Entraîneur',
  bureau: 'Bureau',
  admin: 'Admin',
};

export const roleTone: Record<Role, Tone> = {
  membre: 'primary',
  entraineur: 'accent',
  bureau: 'success',
  admin: 'live',
};

export const roleHint: Record<Role, string> = {
  membre: 'Consulte le club, pointe sa présence et celle de ses enfants, écrit dans la discussion.',
  entraineur: 'En plus : corrige les présences, publie annonces et événements, organise les tournois.',
  bureau: 'En plus : valide les rattachements et gère les licenciés.',
  admin: 'En plus : gère les comptes, les rôles, le code d’invitation et les réglages du club.',
};

export const rank = (r: Role) => ROLES.indexOf(r);

export const atLeast = (r: Role | null | undefined, min: Role) => !!r && rank(r) >= rank(min);
