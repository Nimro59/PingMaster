import type { Coup, Exercice, Lieu } from '@/constants/exercices';

// The table seen from above, the player at the bottom, in units of the drawing (152 × 276: the ratio of a real table).
export const VUE = { w: 220, h: 366 } as const;
export const TABLE = { x: 34, y: 48, w: 152, h: 276 } as const;
export const FILET = TABLE.y + TABLE.h / 2;

const MARGE = 14; // where the players hit from, behind the table
const GAUCHE = TABLE.x + 27;
const DROITE = TABLE.x + TABLE.w - 27;
const MILIEU = TABLE.x + TABLE.w / 2;
const PAS = 19;

export type Point = { x: number; y: number };
export type Trajet = { n: number; moi: boolean; de: Point; a: Point; ou?: Point; t: string };

const xDe = (l: Lieu, isGaucher: boolean) => {
  if (l === 'milieu') return MILIEU;
  // dcd is across the net from rv, on the same side of the drawing.
  const isDroite = l === 'cd' || l === 'drv';
  return isDroite !== isGaucher ? DROITE : GAUCHE;
};

const yDe = (chezMoi: boolean, court?: boolean) => {
  const d = court ? 30 : 106;
  return chezMoi ? FILET + d : FILET - d;
};

const fond = (chezMoi: boolean) => (chezMoi ? TABLE.y + TABLE.h + MARGE : TABLE.y - MARGE);

// Each shot starts where the ball has just landed: behind the table, or over it when the ball was short. Two balls on the same
// place land side by side, so that every number can be read.
export function trajets(e: Exercice, isGaucher: boolean): Trajet[] {
  const coups = e.coups ?? [];
  const premier = coups[0];
  if (!premier) return [];
  const depart: Point = { x: xDe(e.depart ?? 'milieu', isGaucher), y: fond(!!premier.moi) };
  const vus = new Map<string, number>();
  let de = depart;

  return coups.map((c: Coup, i) => {
    const chezMoi = !c.moi;
    const cle = `${chezMoi}-${c.vers}-${!!c.court}`;
    const k = vus.get(cle) ?? 0;
    vus.set(cle, k + 1);
    const x = xDe(c.vers, isGaucher);
    const dx = k * PAS * (x > MILIEU ? -1 : 1);
    const a = { x: x + dx, y: yDe(chezMoi, c.court) };
    const ou = c.ou && { x: xDe(c.ou, isGaucher), y: yDe(chezMoi) };
    const t: Trajet = { n: i + 1, moi: !!c.moi, de, a, ou, t: c.t };
    de = e.isSerie ? depart : { x: a.x, y: c.court ? a.y + (chezMoi ? 34 : -34) : fond(chezMoi) };
    return t;
  });
}

// Where a line must stop to leave room for a disc of radius r around its end.
export function avant({ de, a }: { de: Point; a: Point }, r: number): Point {
  const d = Math.hypot(a.x - de.x, a.y - de.y) || 1;
  return { x: a.x - ((a.x - de.x) / d) * r, y: a.y - ((a.y - de.y) / d) * r };
}

// Head of an arrow at the end of the line, as the points of a triangle.
export function pointe(l: { de: Point; a: Point }, r: number, long = 8, large = 4) {
  const p = avant(l, r);
  const q = avant(l, r + long);
  const d = Math.hypot(l.a.x - l.de.x, l.a.y - l.de.y) || 1;
  const nx = (-(l.a.y - l.de.y) / d) * large;
  const ny = ((l.a.x - l.de.x) / d) * large;
  return `${p.x},${p.y} ${q.x + nx},${q.y + ny} ${q.x - nx},${q.y - ny}`;
}
