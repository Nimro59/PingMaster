import { useFocusEffect } from 'expo-router';
import { useCallback, useMemo, useRef, useState } from 'react';
import { api, errMsg, req, useApi } from '@/hooks/useApi';
import { useSession } from '@/hooks/useSession';
import { useSubmit } from '@/hooks/useSubmit';
import type { ClubInfo, Compte, EtatFFTT, Journal, Rattachement, Role } from '@/types';
import { ask, tell } from '@/utils/ask';
import { saveText } from '@/utils/fichier';
import { dayLabel, hhmm, isoDay, parseTs, search } from '@/utils/fmt';
import { hap } from '@/utils/hap';

export type ClubAdmin = ClubInfo & { code_defini: boolean; sauvegarde: string | null };
export type ClubForm = Omit<ClubInfo, 'id'>;
export type Decision = { id: number; accepte: boolean };
export type MdpTmp = { id: number; mdp: string; fin: string };

export const MIN_CODE = 6;

// The server keeps a temporary password 72 hours: the admin must know it before handing it over.
const finLabel = (expire: string | null) => {
  const d = parseTs(expire);
  return d ? `Valable 72 heures, jusqu’au ${dayLabel(d)} à ${hhmm(d)}.` : 'Valable 72 heures.';
};

export function useLoad(path: string | null, run: (silent?: boolean) => Promise<void>) {
  useFocusEffect(
    useCallback(() => {
      if (path) run(true);
    }, [path, run]),
  );
}

const fail = (e: unknown, msg: string) => {
  hap.err();
  tell('Erreur', errMsg(e, msg));
};

export function useRattachements(isOn: boolean) {
  const path = isOn ? '/admin/rattachements' : null;
  const { data, setData, isLoad, isReady, err, run } = useApi<Rattachement[]>(path, []);
  const [busy, setBusy] = useState<Decision | null>(null);
  useLoad(path, run);

  // A joueur claimed as "C'est moi" by several accounts needs a closer look before validating.
  const dupes = useMemo(() => {
    const n = new Map<number, number>();
    for (const r of data) if (r.lien === 'moi') n.set(r.joueur_id, (n.get(r.joueur_id) ?? 0) + 1);
    return new Set([...n].filter(([, c]) => c > 1).map(([id]) => id));
  }, [data]);

  const decide = async (r: Rattachement, accepte: boolean) => {
    setBusy({ id: r.id, accepte });
    try {
      await api.post(`/admin/rattachements/${r.id}/valider`, { accepte });
      setData(l => l.filter(x => x.id !== r.id));
      hap.ok();
    } catch (e) {
      fail(e, 'Impossible d’enregistrer la décision.');
    } finally {
      setBusy(null);
    }
  };

  return {
    list: data,
    isLoad,
    isReady,
    err,
    reload: run,
    busy,
    decide,
    isDupe: (r: Rattachement) => r.lien === 'moi' && dupes.has(r.joueur_id),
  };
}

export function useComptes(isOn: boolean, q: string) {
  const { moi, refresh } = useSession();
  const path = isOn ? '/admin/utilisateurs' : null;
  const { data, setData, isLoad, isReady, err, run } = useApi<Compte[]>(path, []);
  const [isBusy, setBusy] = useState(false);
  const [tmp, setTmp] = useState<MdpTmp | null>(null);
  useLoad(path, run);

  const rows = useMemo(() => search(data, q, c => `${c.prenom} ${c.nom} ${c.email}`), [data, q]);

  const update = async (c: Compte, patch: Partial<Pick<Compte, 'role' | 'actif'>>) => {
    setBusy(true);
    try {
      const next = await api.patch<Compte>(`/admin/utilisateurs/${c.id}`, patch);
      setData(l => l.map(x => (x.id === next.id ? next : x)));
      hap.ok();
      if (c.id === moi?.id) await refresh();
    } catch (e) {
      fail(e, 'Modification impossible.');
    } finally {
      setBusy(false);
    }
  };

  const setRole = async (c: Compte, role: Role) => {
    if (role === c.role) return;
    const isMe = c.id === moi?.id;
    const msg = 'Tu ne pourras plus gérer les membres ni le club si tu n’es plus administrateur.';
    if (isMe && !(await ask('Changer ton propre rôle ?', msg, 'Changer', true))) return;
    await update(c, { role });
  };

  const setActif = async (c: Compte, actif: boolean) => {
    const msg = 'Ce compte sera déconnecté et ne pourra plus se connecter. Tu pourras le réactiver plus tard.';
    if (!actif && !(await ask(`Désactiver ${c.prenom} ${c.nom} ?`, msg, 'Désactiver', true))) return;
    await update(c, { actif });
  };

  const resetMdp = async (c: Compte) => {
    const msg = `L’ancien mot de passe de ${c.prenom} ne fonctionnera plus et ses appareils seront déconnectés.`;
    if (!(await ask('Créer un mot de passe temporaire ?', msg, 'Créer'))) return;
    setBusy(true);
    try {
      const r = await api.post<{ mdp_temporaire: string; expire_le: string | null }>(
        `/admin/utilisateurs/${c.id}/mdp-temporaire`,
      );
      const fin = finLabel(r.expire_le);
      setTmp({ id: c.id, mdp: r.mdp_temporaire, fin });
      hap.ok();
      tell(
        'Mot de passe temporaire',
        `Transmets ce mot de passe à ${c.prenom} ${c.nom} :\n\n${r.mdp_temporaire}\n\n${fin} Il devra en choisir un nouveau à sa prochaine connexion.`,
      );
    } catch (e) {
      fail(e, 'Impossible de créer le mot de passe temporaire.');
    } finally {
      setBusy(false);
    }
  };

  return {
    list: data,
    rows,
    isLoad,
    isReady,
    err,
    reload: run,
    isBusy,
    tmp,
    meId: moi?.id ?? null,
    setRole,
    setActif,
    resetMdp,
  };
}

const orNull = (v: string | null) => v?.trim() || null;

export function useClubAdmin(isOn: boolean) {
  const { moi, setMoi } = useSession();
  const path = isOn ? '/admin/club' : null;
  const { data, setData, isLoad, isReady, err, run } = useApi<ClubAdmin | null>(path, null);
  const info = useSubmit();
  const code = useSubmit();
  useLoad(path, run);

  const save = (f: ClubForm) =>
    info.run(async () => {
      const nom = f.nom.trim();
      if (!nom) return 'Le nom du club est obligatoire.';
      const club = await api.put<ClubInfo>('/admin/club', {
        nom,
        numero_affiliation: orNull(f.numero_affiliation),
        ville: orNull(f.ville),
        salle_nom: orNull(f.salle_nom),
        salle_adresse: orNull(f.salle_adresse),
      });
      setData(d => (d ? { ...d, ...club } : d));
      if (moi) setMoi({ ...moi, club });
    });

  const saveCode = (c: string) =>
    code.run(async () => {
      const v = c.trim();
      if (v.length < MIN_CODE) return `Le code doit contenir au moins ${MIN_CODE} caractères.`;
      await api.post('/admin/club/code', { code: v });
      setData(d => (d ? { ...d, code_defini: true } : d));
    });

  return {
    club: data,
    isLoad,
    isReady,
    err,
    reload: run,
    info,
    save,
    code,
    saveCode,
    fftt: useFFTT(isOn),
    backup: useBackup(run),
  };
}

// The whole club in one file, against the admin's password: saved in a folder, never shared nor kept by the app.
function useBackup(reload: (silent?: boolean) => Promise<void>) {
  const sub = useSubmit();

  const download = (mdp: string) =>
    sub.run(async () => {
      const text = await req<string>('/admin/sauvegarde', { method: 'POST', body: { mdp }, isText: true });
      const isDone = await saveText(`pingmaster-${isoDay(new Date())}.json`, text, 'application/json', true);
      await reload(true);
      if (!isDone) return 'Aucun dossier choisi : le fichier n’est pas enregistré.';
    });

  return { sub, download };
}

// FFTT access: state, the admin's switch (off: no call at all, cache emptied at once) and a reading right now.
function useFFTT(isOn: boolean) {
  const path = isOn ? '/admin/fftt' : null;
  const { data, setData, run } = useApi<EtatFFTT | null>(path, null);
  const sw = useSubmit();
  const act = useSubmit();
  useLoad(path, run);

  const setCoupe = (coupe: boolean) =>
    sw.run(async () => {
      setData(await api.put<EtatFFTT>('/admin/fftt', { coupe }));
    });

  const actualiser = () =>
    act.run(async () => {
      setData(await api.post<EtatFFTT>('/admin/fftt/actualiser'));
    });

  return { etat: data, sw, setCoupe, act, actualiser };
}

// Security log: the newest page, filtered by type, older pages appended on demand.
export function useJournal() {
  const [type, setType] = useState<string | null>(null);
  const [j, setJ] = useState<Journal | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [isMore, setMore] = useState(false);
  // Bumped on a type change: a late answer for the previous type must not fill the list.
  const gen = useRef(0);
  const path = type ? `/admin/journal?type=${encodeURIComponent(type)}` : '/admin/journal';

  const run = useCallback(async () => {
    const g = gen.current;
    try {
      const r = await api.get<Journal>(path);
      if (g !== gen.current) return;
      setJ(r);
      setErr(null);
    } catch (e) {
      if (g === gen.current) setErr(errMsg(e, 'Journal indisponible.'));
    }
  }, [path]);
  useLoad(path, run);

  // The chip already on would empty the list without a new path to reload it.
  const pick = (t: string | null) => {
    if (t === type) return;
    gen.current++;
    setJ(null);
    setErr(null);
    setType(t);
  };

  const more = async () => {
    const last = j?.evenements[j.evenements.length - 1];
    if (!j || !last || isMore) return;
    const g = gen.current;
    setMore(true);
    try {
      const r = await api.get<Journal>(`${path}${type ? '&' : '?'}avant=${last.id}`);
      if (g === gen.current) setJ({ ...r, evenements: [...j.evenements, ...r.evenements] });
    } catch (e) {
      if (g === gen.current) fail(e, 'Chargement impossible.');
    } finally {
      setMore(false);
    }
  };

  return { j, err, isReady: j !== null || err !== null, type, pick, run, more, isMore };
}
