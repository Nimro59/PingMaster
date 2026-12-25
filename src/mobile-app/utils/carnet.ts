import type { Jeu } from '@/types';
import { fold } from '@/utils/fmt';

// The member's notebook: on this device only, one per account. A sheet is found again by the name of the opponent.
export type CarnetNote = { id: string; le: string; texte: string };
export type CarnetFiche = Required<Jeu> & { id: string; nom: string; club: string; notes: CarnetNote[]; maj: string };
export type Carnet = { v: 1; moi: string; fiches: CarnetFiche[] };

export const VIDE: Carnet = { v: 1, moi: '', fiches: [] };
export const MAX_NOTE = 1000;
export const MAX_MOI = 2000;

export const keyOf = (uid: number) => `pm_carnet_${uid}`;
export const newId = () => `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;

const mots = (s: string) => fold(s).split(/[^a-z0-9]+/).filter(Boolean);

// « Jean DUPONT » and « DUPONT Jean » are the same player.
export const cleNom = (nom: string) => mots(nom).sort().join(' ');

// « Chalon TT 2 » and « Chalon »: one meaningful word in common is enough to suggest a sheet.
const COMMUNS = new Set('tt ping pong club tennis table les des sur saint sainte asso association sport sports sportive jeunesse union amicale entente foyer rural'.split(' '));
const motsClub = (s: string) => mots(s).filter(m => m.length > 2 && !COMMUNS.has(m) && !/^\d+$/.test(m));
export const sameClub = (a: string, b: string) => {
  const l = new Set(motsClub(a));
  return motsClub(b).some(m => l.has(m));
};

const isObj = (x: unknown): x is Record<string, unknown> => !!x && typeof x === 'object';
const str = (x: unknown, max: number) => (typeof x === 'string' ? x.slice(0, max) : '');
const JOUR = /^\d{4}-\d{2}-\d{2}$/;

const toNote = (x: unknown): CarnetNote | null =>
  isObj(x) && str(x.texte, MAX_NOTE) ? { id: str(x.id, 40) || newId(), le: JOUR.test(str(x.le, 10)) ? str(x.le, 10) : '', texte: str(x.texte, MAX_NOTE) } : null;

const toFiche = (x: unknown): CarnetFiche | null => {
  const nom = isObj(x) ? str(x.nom, 80).trim() : '';
  if (!isObj(x) || !nom) return null;
  return {
    id: str(x.id, 40) || newId(),
    nom,
    club: str(x.club, 80),
    main: x.main === 'droitier' || x.main === 'gaucher' ? x.main : null,
    style: x.style === 'attaque' || x.style === 'bloc' || x.style === 'defense' || x.style === 'tout' ? x.style : null,
    notes: Array.isArray(x.notes) ? x.notes.map(toNote).filter(n => n !== null) : [],
    maj: str(x.maj, 30),
  };
};

// What the device, or a copy, gives back: anything unexpected is left out rather than breaking the screen. null: not a notebook.
export function parseCarnet(text: string): Carnet | null {
  try {
    const x: unknown = JSON.parse(text);
    if (!isObj(x) || !Array.isArray(x.fiches)) return null;
    return { v: 1, moi: str(x.moi, MAX_MOI), fiches: x.fiches.map(toFiche).filter(f => f !== null) };
  } catch {
    return null;
  }
}

// A copy joins what is already there: sheets of the same player become one, no note twice.
export function mergeCarnet(a: Carnet, b: Carnet): Carnet {
  const fiches = [...a.fiches];
  for (const f of b.fiches) {
    const i = fiches.findIndex(x => cleNom(x.nom) === cleNom(f.nom));
    if (i < 0) {
      fiches.push(f);
      continue;
    }
    const x = fiches[i];
    const notes = [...x.notes, ...f.notes.filter(n => !x.notes.some(m => m.id === n.id || (m.le === n.le && m.texte === n.texte)))];
    fiches[i] = { ...x, club: x.club || f.club, main: x.main ?? f.main, style: x.style ?? f.style, notes: byDate(notes), maj: x.maj > f.maj ? x.maj : f.maj };
  }
  return { v: 1, moi: a.moi || b.moi, fiches };
}

export const byDate = (l: CarnetNote[]) => [...l].sort((x, y) => y.le.localeCompare(x.le) || y.id.localeCompare(x.id));
