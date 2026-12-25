import { useCallback, useState } from 'react';
import { api, useFocused } from '@/hooks/useApi';
import { act } from '@/hooks/useSubmit';
import type { Entraide, ListeEvt, ListeJour, ModeleTache, Tache } from '@/types';
import { ask } from '@/utils/ask';
import { dayLong, parseDay, plural } from '@/utils/fmt';

export type Liste = ListeJour | ListeEvt;
export type Cible = { jour: string } | { evenement_id: number };

export const cibleOf = (l: Liste): Cible => ('jour' in l ? { jour: l.jour } : { evenement_id: l.id });
export const keyOf = (l: Liste) => ('jour' in l ? l.jour : `e${l.id}`);

export const manqueOf = (t: Tache) => Math.max(0, t.places - t.inscrits.length);
export const totalManque = (l: Liste) => l.taches.reduce((n, t) => n + manqueOf(t), 0);
export const mienne = (t: Tache) => t.inscrits.find(i => i.moi) ?? null;

const jourLong = (iso: string) => {
  const d = parseDay(iso);
  return d ? dayLong(d) : iso;
};

// « Samedi 18 janvier », « Ouroux 1 et 2 à domicile, dès 9:00 »
export function titreOf(l: Liste) {
  if (!('jour' in l)) return { titre: l.titre, sub: [jourLong(l.date), l.heure && `à ${l.heure}`].filter(Boolean).join(' ') };
  const noms = [...new Set(l.rencontres.map(r => r.equipe))];
  const heure = l.rencontres[0]?.heure;
  return {
    titre: jourLong(l.jour),
    sub: `${noms.length > 1 ? `${noms.slice(0, -1).join(', ')} et ${noms[noms.length - 1]}` : (noms[0] ?? '')} à domicile${heure ? `, dès ${heure}` : ''}`,
  };
}

export const SUGGESTIONS = ['Mise en place', 'Boissons', 'Salé', 'Sucré', 'Rangement'];

const path = (c: Cible | null) => c && `/entraide?${'jour' in c ? `jour=${c.jour}` : `evenement_id=${c.evenement_id}`}`;

export function useEntraide() {
  const res = useFocused<Entraide>('/entraide', { jours: [], evenements: [], modele: null });
  const { setData } = res;

  const put = useCallback(
    (l: Liste) =>
      setData(d =>
        'jour' in l
          ? { ...d, jours: d.jours.map(x => (x.jour === l.jour ? l : x)) }
          : { ...d, evenements: d.evenements.map(x => (x.id === l.id ? l : x)) },
      ),
    [setData],
  );

  const saveModele = async (taches: ModeleTache[]) => {
    const ok = (await act(() => api.put('/entraide/modele', { taches }), 'Enregistrement impossible')) !== null;
    if (ok) res.run(true);
    return ok;
  };

  return { ...res, put, saveModele };
}

// One list: the match page, or the one a link points to.
export function useListe(c: Cible | null) {
  const res = useFocused<Liste | null>(path(c), null);
  return { ...res, liste: res.data, put: res.setData };
}

export function useTaches(l: Liste, onChange: (l: Liste) => void) {
  const [busy, setBusy] = useState<string | null>(null);
  const c = cibleOf(l);

  const run = async (cle: string, job: () => Promise<Liste>, title = 'Enregistrement impossible') => {
    setBusy(cle);
    const r = await act(job, title);
    setBusy(null);
    if (r) onChange(r);
    return !!r;
  };

  const drop = async (t: Tache) => {
    const n = t.inscrits.length;
    const msg = n ? `${plural(n, 'personne s’en occupe', 'personnes s’en occupent')} : préviens-les.` : 'La liste habituelle du club ne change pas.';
    if (!(await ask('Retirer cette tâche ?', msg, 'Retirer', true))) return false;
    return run(t.cle, () => api.post<Liste>(`/entraide/taches/${t.cle}/retrait`, c));
  };

  return {
    busy,
    take: (t: Tache, joueurId?: number) => run(t.cle, () => api.post<Liste>(`/entraide/taches/${t.cle}/inscrits`, { ...c, joueur_id: joueurId })),
    leave: (t: Tache, id: number) => run(t.cle, () => api.del<Liste>(`/entraide/inscrits/${id}`)),
    note: (t: Tache, id: number, mot: string) => run(t.cle, () => api.patch<Liste>(`/entraide/inscrits/${id}`, { mot })),
    add: (libelle: string, places: number) => run('+', () => api.post<Liste>('/entraide/taches', { ...c, libelle, places })),
    edit: (t: Tache, p: { libelle?: string; places?: number }) => run(t.cle, () => api.patch<Liste>(`/entraide/taches/${t.cle}`, { ...c, ...p })),
    drop,
  };
}
