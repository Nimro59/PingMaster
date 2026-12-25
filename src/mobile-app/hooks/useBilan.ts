import { useFocused } from '@/hooks/useApi';
import type { BilanSaison } from '@/types';
import { copyText } from '@/utils/ask';
import { dmy, plural } from '@/utils/fmt';

export const useBilan = (saison: string | null) => useFocused<BilanSaison | null>(`/admin/bilan${saison ? `?saison=${saison}` : ''}`, null);

const parSeance = (n: number | null) => (n === null ? '' : `, ${plural(n, 'joueur')} par séance en moyenne`);

// The club's own figures only: what comes from the FFTT (licences, championship) may be shown, not passed on.
export function bilanText({ club, saison, au, entrainements: e, vie: v }: BilanSaison) {
  const lignes = [
    `${club}, saison ${saison} (au ${dmy(au)})`,
    e.seances > 0 &&
      `Entraînements : ${plural(e.seances, 'séance')}, ${plural(e.presences, 'présence')}${parSeance(e.moyenne)}, ${plural(e.joueurs, 'joueur différent', 'joueurs différents')}.`,
    ...(e.groupes.length > 1 ? e.groupes.map(g => `- ${g.nom} : ${plural(g.seances, 'séance')}${parSeance(g.moyenne)}.`) : []),
    v.tournois > 0 && `Tournois du club : ${v.tournois}, ${plural(v.participants, 'participation')}.`,
    v.evenements > 0 && `Rendez-vous : ${v.evenements}${v.venus ? `, ${plural(v.venus, 'participation')}` : ''}.`,
    v.coups_de_main > 0 && `Coups de main : ${v.coups_de_main}.`,
    v.trajets > 0 && `Covoiturages : ${plural(v.trajets, 'trajet')}, ${plural(v.passagers, 'passager')}.`,
    v.visiteurs > 0 && `Visiteurs venus essayer : ${v.visiteurs}.`,
  ];
  return lignes.filter(Boolean).join('\n');
}

export const copyBilan = (b: BilanSaison) => copyText(bilanText(b), 'Texte copié');
