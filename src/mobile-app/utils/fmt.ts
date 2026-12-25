import type { PhasePoints, TypeLicence, VD } from '@/types';

const MOIS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'];
const MOIS_LONGS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'];
const JOURS = ['dim.', 'lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.'];
const JOURS_LONGS = ['dimanche', 'lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi'];

const pad = (n: number) => n.toString().padStart(2, '0');
const num = (v?: string) => Number(v ?? 0);

export const fold = (s: string) => s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');

export function search<T>(list: T[], q: string, key: (x: T) => string) {
  const words = fold(q).split(/\s+/).filter(Boolean);
  if (!words.length) return list;
  return list.filter(x => {
    const k = fold(key(x));
    return words.every(w => k.includes(w));
  });
}

export const plural = (n: number, word: string, many = `${word}s`) => `${n} ${n > 1 ? many : word}`;

// French punctuation never starts a line: « mot », « mot ? ».
export const colle = (s: string) => s.replace(/« /g, '«\u00a0').replace(/ ([»:;?!])/g, '\u00a0$1');

// What the server writes, as it reads on a page: curly apostrophes, and « Loïc G. » in one piece.
export const typo = (s: string) => colle(s.replace(/'/g, '’')).replace(/ ([A-ZÀ-Þ]\.)/g, '\u00a0$1');

// « Ouroux 4 »: the number never goes alone to the next line.
export const nomEquipe = (nom: string) => nom.replace(/ (\S{1,2})$/, '\u00a0$1');

// « 1, 2 ou 3 »
export const ouList = (l: (string | number)[]) =>
  l.length < 2 ? l.join('') : `${l.slice(0, -1).join(', ')} ou ${l[l.length - 1]}`;

export const today = () => new Date().toISOString().split('T')[0];

export const isoDay = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

export const addDays = (d: Date, n: number) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);

// « JJ-MM-AAAA » typed by hand to « AAAA-MM-JJ », null when the date does not exist (31-02-2027).
export function frToIso(s: string) {
  const m = s.trim().match(/^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})$/);
  if (!m) return null;
  const d = new Date(+m[3], +m[2] - 1, +m[1]);
  return d.getDate() === +m[1] && d.getMonth() === +m[2] - 1 ? isoDay(d) : null;
}

export const isHeure = (s: string) => /^([01]\d|2[0-3]):[0-5]\d$/.test(s);

export const todayFr = () => {
  const d = new Date();
  return `${pad(d.getDate())}-${pad(d.getMonth() + 1)}-${d.getFullYear()}`;
};

export function parseTs(s?: string | null) {
  const m = s?.match(/^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::(\d{2}))?/);
  if (!m) return null;
  const [, y, mo, d, h, mi, se = '0'] = m;
  return new Date(Date.UTC(+y, +mo - 1, +d, +h, +mi, +se));
}

export function parseDay(date?: string | null, heure?: string | null) {
  const fr = date?.match(/^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})$/);
  const iso = date?.match(/^(\d{4})-(\d{1,2})-(\d{1,2})/);
  const ymd = fr ? { y: fr[3], mo: fr[2], d: fr[1] } : iso ? { y: iso[1], mo: iso[2], d: iso[3] } : null;
  if (!ymd) return null;
  const hm = heure?.match(/^(\d{1,2})[:hH](\d{2})/);
  return new Date(num(ymd.y), num(ymd.mo) - 1, num(ymd.d), num(hm?.[1]), num(hm?.[2]));
}

export function ago(s?: string | null) {
  const d = parseTs(s);
  if (!d) return s ?? '';
  const min = Math.round((Date.now() - d.getTime()) / 60000);
  if (min < 1) return 'À l’instant';
  if (min < 60) return `Il y a ${min} min`;
  const h = Math.round(min / 60);
  if (h < 24) return `Il y a ${h} h`;
  if (h < 48) return 'Hier';
  return `${d.getDate()} ${MOIS[d.getMonth()]}`;
}

export function dateLabel(s?: string | null) {
  const d = parseTs(s) ?? parseDay(s);
  return d ? `${d.getDate()} ${MOIS[d.getMonth()]} ${d.getFullYear()}` : s ?? '';
}

export const dayLabel = (d: Date) => `${JOURS[d.getDay()]} ${d.getDate()} ${MOIS[d.getMonth()]}`;

export const weekday = (d: Date) => JOURS[d.getDay()];

export const monthShort = (d: Date) => MOIS[d.getMonth()];

export const monthLong = (d: Date) => cap(`${MOIS_LONGS[d.getMonth()]} ${d.getFullYear()}`);

export const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

// A team's number stays on the line of its last word.
export const teamLabel = (nom: string) => nom.replace(/ (\d+)$/, '\u00A0$1');

// « Aujourd’hui », « Demain », else « Samedi 9 janvier ».
export function dayLong(d: Date, isNear = true) {
  const n = Math.round((new Date(d).setHours(0, 0, 0, 0) - new Date().setHours(0, 0, 0, 0)) / 86400000);
  if (isNear && n === 0) return 'Aujourd’hui';
  if (isNear && n === 1) return 'Demain';
  return `${cap(JOURS_LONGS[d.getDay()])} ${d.getDate() === 1 ? '1er' : d.getDate()} ${MOIS_LONGS[d.getMonth()]}`;
}

// Within the week: « Aujourd’hui », « Demain », « Samedi ».
export function dayNear(date: string) {
  const d = parseDay(date);
  return d ? dayLong(d).split(' ')[0] : date;
}

// « Aujourd’hui », « Hier », « Lundi 21 décembre »: the day that separates the messages of a conversation.
export function jourLabel(s: string) {
  const d = parseTs(s);
  if (!d) return s;
  const n = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 86400000);
  if (n === 0) return 'Aujourd’hui';
  if (n === 1) return 'Hier';
  return `${dayLong(d, false)}${d.getFullYear() === new Date().getFullYear() ? '' : ` ${d.getFullYear()}`}`;
}

export const heureOf = (s: string) => {
  const d = parseTs(s);
  return d ? hhmm(d) : '';
};

// End of a line in the list of conversations: the hour today, then « Hier », « lun. », « 12/11 ».
export function quandCourt(s: string) {
  const d = parseTs(s);
  if (!d) return s;
  const n = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 86400000);
  return n <= 0 ? hhmm(d) : n === 1 ? 'Hier' : n < 7 ? JOURS[d.getDay()] : `${pad(d.getDate())}/${pad(d.getMonth() + 1)}`;
}

export function ddmm(s?: string | null) {
  const m = s?.match(/^\d{4}-(\d{2})-(\d{2})/);
  return m ? `${m[2]}/${m[1]}` : s ?? '';
}

export function dmy(s?: string | null) {
  const m = s?.match(/^(\d{4})-(\d{2})-(\d{2})/);
  return m ? `${m[3]}/${m[2]}/${m[1]}` : s ?? '';
}

export const hhmm = (d: Date) => `${pad(d.getHours())}:${pad(d.getMinutes())}`;

export const stamp = (d: Date) =>
  `${pad(d.getDate())}/${pad(d.getMonth() + 1)}/${d.getFullYear()} ${pad(d.getHours())}:${pad(d.getMinutes())}`;

// Reception time of the FFTT data (ISO, UTC): the FFTT terms ask for the source next to its data.
export function sourceFFTT(maj?: string | null) {
  const d = maj ? new Date(maj) : null;
  return d && !Number.isNaN(d.getTime()) ? `Source : FFTT, données du ${stamp(d)}` : 'Source : FFTT';
}

export const ptsLabel = (p?: number | null, unit = false) =>
  p == null ? 'NC' : `${Math.round(p)}${unit ? ' pts' : ''}`;

export const cltLabel = (c?: number | null) => (c == null ? 'NC' : String(c));

// Points won or lost in one match: one decimal (+12,5).
export function deltaDec(d?: number | null) {
  if (d == null) return '—';
  const r = Math.round(d * 10) / 10;
  return `${r > 0 ? '+' : ''}${String(r || 0).replace('.', ',')}`;
}

export function deltaLabel(d?: number | null) {
  if (d == null) return '—';
  const r = Math.round(d);
  return r > 0 ? `+${r}` : String(r || 0);
}

export const vdLabel = (x: VD) => `${plural(x.victoires, 'victoire')}, ${plural(x.defaites, 'défaite')}`;

export const vdShort = (x: VD) => `${x.victoires}\u00a0V, ${x.defaites}\u00a0D`;

export const pct = (n: number, sur: number) => `${Math.round((100 * n) / sur)}\u00a0%`;

type Nom = { prenom: string; nom: string };

// By first name; the server's own order puts « Émilie » after « Zoé ».
export const parNom = (a: Nom, b: Nom) => `${a.prenom} ${a.nom}`.localeCompare(`${b.prenom} ${b.nom}`, 'fr');

// « Loïc G. »
export const nomCourt = (j: Nom) => `${j.prenom}\u00a0${j.nom.charAt(0)}.`;

// The same, in full for the players of the list who would read the same.
export function courts(list: Nom[]) {
  const vus = new Map<string, Set<string>>();
  list.forEach(j => vus.set(nomCourt(j), (vus.get(nomCourt(j)) ?? new Set()).add(j.nom)));
  return (j: Nom) => ((vus.get(nomCourt(j))?.size ?? 0) > 1 ? `${j.prenom} ${j.nom}` : nomCourt(j));
}

// « Jean Marc LE GALL », as the FFTT pages write a player: the name starts at the first word in capitals.
export function deuxNoms(s: string): Nom {
  const mots = s.split(' ');
  const i = mots.findIndex((m, k) => k > 0 && m.length > 1 && m === m.toUpperCase());
  const n = i > 0 ? i : Math.max(1, mots.length - 1);
  return { prenom: mots.slice(0, n).join(' '), nom: mots.slice(n).join(' ') };
}

export const saisonLabel = (s: number) => `${s}/${String(s + 1).slice(2)}`;

export const phaseNom = (p: Pick<PhasePoints, 'saison' | 'numero'>) => `phase ${p.numero} de ${saisonLabel(p.saison)}`;

// « 2026-10 » to « oct. 2026 ».
export const moisLabel = (m: string) => `${MOIS[num(m.slice(5)) - 1] ?? ''} ${m.slice(0, 4)}`.trim();

export const TYPE_LABEL: Record<TypeLicence, string> = {
  competition: 'Compétition',
  loisir: 'Loisir',
  non_licencie: 'Non licencié',
};

export const SEXE_LABEL: Record<string, string> = { F: 'Femme', M: 'Homme' };

export type CatGroup = 'jeunes' | 'seniors' | 'veterans';

const CAT: Record<string, { label: string; group: CatGroup }> = {
  P: { label: 'Poussin', group: 'jeunes' },
  B: { label: 'Benjamin', group: 'jeunes' },
  M: { label: 'Minime', group: 'jeunes' },
  C: { label: 'Cadet', group: 'jeunes' },
  J: { label: 'Junior', group: 'jeunes' },
  S: { label: 'Senior', group: 'seniors' },
  V: { label: 'Vétéran', group: 'veterans' },
};

export const CAT_CODES = [
  ...['P', 'B1', 'B2', 'M1', 'M2', 'C1', 'C2', 'J1', 'J2', 'J3', 'J4', 'S'],
  ...Array.from({ length: 11 }, (_, i) => `V${40 + 5 * i}`),
];

const catOf = (c?: string | null) => c?.match(/^([PBMCJSV])(\d*)$/);

export function catLabel(c?: string | null) {
  if (!c) return null;
  const m = catOf(c);
  return m ? `${CAT[m[1]].label}${m[2] ? ` ${m[2]}` : ''}` : c;
}

export const catGroup = (c?: string | null) => {
  const m = catOf(c);
  return m ? CAT[m[1]].group : null;
};

export const placeLabel = (p: number) => (p === 1 ? '1er' : `${p}e`);

// Place, points and goal-average (GA) of a team, in a few words.
export const placeSub = (p: { pts: number | null; ga: number | null }) => [
  p.pts == null ? null : `${p.pts} pts`,
  p.ga == null ? null : `GA ${deltaLabel(p.ga)}`,
];

// Critérium: place in the group (null = absent, not ranked); dates of a tour by level.
export const critPlace = (rang: number | null) => (rang == null ? 'Non classé' : placeLabel(rang));

export const tourDates = (dates: { niveau: string; date: string }[]) =>
  [...new Set(dates.map(x => x.date))]
    .map(j => {
      const d = parseDay(j);
      const niveaux = dates.filter(x => x.date === j).map(x => x.niveau.toLowerCase());
      return `${d ? dayLabel(d) : j} (${niveaux.join(', ')})`;
    })
    .join(', ');

export function whenLabel(jour?: string | null, heure?: string | null) {
  const d = parseDay(jour);
  return d ? [dayLabel(d), heure].filter(Boolean).join(', ') : null;
}
