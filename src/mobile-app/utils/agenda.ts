import { Linking, Platform } from 'react-native';
import type { Evenement } from '@/types';
import { saveText } from '@/utils/fichier';
import { isHeure } from '@/utils/fmt';

export type Rdv = Pick<Evenement, 'titre' | 'date' | 'heure' | 'lieu' | 'description'> & { id: number | string };

const DUREE_H = 2;
const pad = (n: number) => String(n).padStart(2, '0');

// Local wall-clock time of the club (Europe/Paris), « 20270924T190000 », or a whole day « 20270924 ».
function bornes(e: Pick<Evenement, 'date' | 'heure'>) {
  const [a, m, j] = e.date.split('-').map(Number);
  if (!isHeure(e.heure ?? '')) {
    const fin = new Date(a, m - 1, j + 1);
    return { debut: `${a}${pad(m)}${pad(j)}`, fin: `${fin.getFullYear()}${pad(fin.getMonth() + 1)}${pad(fin.getDate())}`, jour: true };
  }
  const [h, mi] = e.heure.split(':').map(Number);
  const f = new Date(a, m - 1, j, h + DUREE_H, mi);
  const t = (y: number, mo: number, d: number, hh: number, mm: number) => `${y}${pad(mo)}${pad(d)}T${pad(hh)}${pad(mm)}00`;
  return { debut: t(a, m, j, h, mi), fin: t(f.getFullYear(), f.getMonth() + 1, f.getDate(), f.getHours(), f.getMinutes()), jour: false };
}

// Control characters (a CR would start a new property in the file) become spaces; \n is escaped below.
const clean = (s: string) => Array.from(s, c => ((c < ' ' && c !== '\n') || c === '\u007f' ? ' ' : c)).join('');
const ics = (s: string) => clean(s).replace(/\\/g, '\\\\').replace(/;/g, '\\;').replace(/,/g, '\\,').replace(/\n/g, '\\n');

function fichierIcs(e: Rdv, club: string) {
  const b = bornes(e);
  const quand = b.jour
    ? [`DTSTART;VALUE=DATE:${b.debut}`, `DTEND;VALUE=DATE:${b.fin}`]
    : [`DTSTART;TZID=Europe/Paris:${b.debut}`, `DTEND;TZID=Europe/Paris:${b.fin}`];
  return [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//PingMaster//FR',
    'BEGIN:VEVENT',
    `UID:evt-${e.id}@pingmaster`,
    ...quand,
    `SUMMARY:${ics(e.titre)}`,
    `LOCATION:${ics(e.lieu ?? '')}`,
    `DESCRIPTION:${ics([e.description, club].filter(Boolean).join('\n'))}`,
    'END:VEVENT',
    'END:VCALENDAR',
  ].join('\r\n');
}

// Android: Google Agenda opens prefilled (app or browser). Web, iPhone included: an .ics file for the phone's calendar.
// Neither needs a native module.
export async function addToCalendar(e: Rdv, club: string) {
  if (Platform.OS === 'web') {
    const nom = e.titre.replace(/[\\/:*?"<>|]/g, '').trim() || 'evenement';
    return saveText(`${nom}.ics`, fichierIcs(e, club), 'text/calendar');
  }
  const b = bornes(e);
  // Built by hand: React Native's URLSearchParams is incomplete.
  const q = Object.entries({
    action: 'TEMPLATE',
    text: e.titre,
    dates: `${b.debut}/${b.fin}`,
    ctz: 'Europe/Paris',
    location: e.lieu ?? '',
    details: [e.description, club].filter(Boolean).join('\n'),
  })
    .map(([k, v]) => `${k}=${encodeURIComponent(v)}`)
    .join('&');
  await Linking.openURL(`https://calendar.google.com/calendar/render?${q}`);
  return true;
}
