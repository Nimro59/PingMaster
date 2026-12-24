export type Bout = { t: string; url?: string; tag?: boolean };

const LIEN = String.raw`https?://[^\s<>"]+|www\.[^\s<>"]+`;
const MAIL = String.raw`[\w.+-]+@[\w-]+\.[\w.-]*\w`;
const TEL = String.raw`(?:\+33|0)[ .]?[1-9](?:[ .-]?\d{2}){4}(?!\d)`;
const FIN = /[.,;:!?)»\]]+$/;

const echappe = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

const urlOf = (t: string) =>
  /^https?:/i.test(t) ? t : /^www\./i.test(t) ? `https://${t}` : t.includes('@') ? `mailto:${t}` : `tel:${t.replace(/[^\d+]/g, '')}`;

// A message cut into plain text, « @Prénom Nom » of its mentions, and what can be opened: web address, e-mail, phone number.
export function bouts(texte: string, tags: string[]): Bout[] {
  const noms = tags.map(echappe);
  const re = new RegExp([...noms, LIEN, MAIL, TEL].join('|'), 'gi');
  const res: Bout[] = [];
  let i = 0;
  for (const m of texte.matchAll(re)) {
    const at = m.index ?? 0;
    const isTag = tags.includes(m[0]);
    // The full stop, or the bracket, that ends a sentence is not part of the address.
    const t = isTag ? m[0] : m[0].replace(FIN, '');
    if (at > i) res.push({ t: texte.slice(i, at) });
    const url = urlOf(t);
    // A phone number is never cut at the end of a line.
    res.push(isTag ? { t, tag: true } : { t: url.startsWith('tel:') ? t.replace(/ /g, '\u00a0') : t, url });
    i = at + t.length;
  }
  if (i < texte.length) res.push({ t: texte.slice(i) });
  return res;
}

// Emoji blocks, with what joins and colours them (variation selector, joiner, skin tones, flags, key caps).
const EMOJI = /^(?:[\u{1F000}-\u{1FAFF}\u{2600}-\u{27BF}\u{2B00}-\u{2BFF}\u{2190}-\u{21FF}\u{E0020}-\u{E007F}\u{FE0F}\u{200D}\u{20E3}]|\s)+$/u;

// One to three emojis and nothing else: shown large, without a bubble.
export const isEmojis = (texte: string) => texte.length <= 24 && EMOJI.test(texte) && [...texte.replace(/\s/g, '')].filter(c => !/[\u{FE0F}\u{200D}\u{1F3FB}-\u{1F3FF}]/u.test(c)).length <= 3;
