import { useMemo, useRef, useState } from 'react';
import { useLoad } from '@/hooks/useAdmin';
import { api, errMsg, errStatus, useApi } from '@/hooks/useApi';
import { byName } from '@/hooks/usePlayers';
import { useSubmit } from '@/hooks/useSubmit';
import type { ImportApercu, ImportMaj, ImportResume, Licencie, LicencieModif, Licencies, NonLicencie } from '@/types';
import { ask } from '@/utils/ask';
import { dropFile, pickFile, toForm, type Fichier } from '@/utils/fichier';
import { plural, search } from '@/utils/fmt';
import { hap } from '@/utils/hap';

export type Filtre = 'actifs' | 'inactifs' | 'sans';

const PATH = '/admin/licencies';
const IMPORT = `${PATH}/import`;
const SLOW_MS = 5000;
const SEUIL = 0.3;
const PERIME = 'La liste a changé, relance l’aperçu.';
const EMPTY: Licencies = { licencies: [], dernier_import: null, sans_categorie: 0, par_fftt: false };

// Same rule as the server: name and first name of a fiche with an FFTT number (4 to 9 digits) come from the import.
export const isFftt = (licence: string | null) => !!licence && /^\d{4,9}$/.test(licence.replace(/\s/g, ''));

const filtreOf = (l: Licencie): Filtre =>
  l.type_licence === 'non_licencie' || !isFftt(l.licence) ? 'sans' : l.actif ? 'actifs' : 'inactifs';

// Same rule as the server for the 30 % warning: licence filled in, active, not a non-licencié.
const isActif = (l: Licencie) => !!l.licence && l.actif && l.type_licence !== 'non_licencie';

export const inactifsLabel = (n: number) =>
  `${plural(n, 'licencié')} ${n > 1 ? 'passeront inactifs' : 'passera inactif'}`;

export type Sexe = 'F' | 'M' | '-';

export type LicForm = { nom: string; prenom: string; sexe: Sexe; categorie: string | null; actif: boolean };

export function formOf(l?: Licencie): LicForm {
  const sx = l?.sexe;
  return {
    nom: l?.nom ?? '',
    prenom: l?.prenom ?? '',
    sexe: sx === 'F' || sx === 'M' ? sx : '-',
    categorie: l?.categorie ?? null,
    actif: l?.actif ?? true,
  };
}

// Only the fields changed in the form: an old value the form cannot show stays as long as it is not touched.
export function patchOf(l: Licencie, f: LicForm): LicencieModif {
  const was = formOf(l);
  const m: LicencieModif = {};
  if (!isFftt(l.licence)) {
    if (f.nom.trim() !== was.nom) m.nom = f.nom.trim();
    if (f.prenom.trim() !== was.prenom) m.prenom = f.prenom.trim();
  }
  if (f.sexe !== was.sexe) m.sexe = f.sexe === '-' ? null : f.sexe;
  if (f.categorie !== was.categorie) m.categorie = f.categorie;
  if (f.actif !== was.actif) m.actif = f.actif;
  return m;
}

const NOMS = 'Le nom et le prénom sont obligatoires.';

export function useLicencies(isOn: boolean) {
  const path = isOn ? PATH : null;
  const { data, setData, isLoad, isReady, err, run } = useApi<Licencies>(path, EMPTY);
  const [q, setQ] = useState('');
  const [filtre, setFiltre] = useState<Filtre>('actifs');
  const save = useSubmit();
  const actifs = useMemo(() => data.licencies.filter(isActif).length, [data.licencies]);
  const imp = useImport(() => run(true), actifs);
  useLoad(path, run);

  const found = useMemo(
    () => search(data.licencies, q, l => `${l.prenom} ${l.nom} ${l.licence ?? ''}`),
    [data.licencies, q],
  );

  const counts = useMemo(() => {
    const n: Record<Filtre, number> = { actifs: 0, inactifs: 0, sans: 0 };
    for (const l of found) n[filtreOf(l)]++;
    return n;
  }, [found]);

  const rows = useMemo(() => found.filter(l => filtreOf(l) === filtre), [found, filtre]);

  const put = (l: Licencie) =>
    setData(d => {
      const list = [...d.licencies.filter(x => x.id !== l.id), l].sort(byName);
      return { ...d, licencies: list, sans_categorie: list.filter(x => x.actif && !x.categorie).length };
    });

  const modifier = (l: Licencie, f: LicForm) =>
    save.run(async () => {
      const m = patchOf(l, f);
      if (m.nom === '' || m.prenom === '') return NOMS;
      if (Object.keys(m).length) put(await api.patch<Licencie>(`${PATH}/${l.id}`, m));
    });

  const ajouter = (f: LicForm) =>
    save.run(async () => {
      const nom = f.nom.trim();
      const prenom = f.prenom.trim();
      if (!nom || !prenom) return NOMS;
      const body: NonLicencie = { nom, prenom, sexe: f.sexe === '-' ? null : f.sexe, categorie: f.categorie };
      try {
        put(await api.post<Licencie>(PATH, body));
      } catch (e) {
        if (errStatus(e) !== 409) throw e;
        const msg = `Une fiche ${prenom} ${nom} existe déjà. Créer quand même une seconde fiche à ce nom ?`;
        if (!(await ask('Homonyme', msg, 'Créer'))) return 'Ajout annulé : un joueur porte déjà ce nom.';
        put(await api.post<Licencie>(PATH, { ...body, forcer: true }));
      }
      setFiltre('sans');
    });

  return {
    list: data.licencies,
    rows,
    counts,
    last: data.dernier_import,
    sansCat: data.sans_categorie,
    parFftt: data.par_fftt,
    isLoad,
    isReady,
    err,
    reload: run,
    q,
    setQ,
    filtre,
    setFiltre,
    save,
    modifier,
    ajouter,
    imp,
  };
}

// Same rule as the server: once refused, an active fiche keeping an old non-FFTT licence is absent from the file.
export const isLost = ({ changements: c }: ImportMaj) =>
  !!c.licence?.[0] && !c.actif && c.type_licence?.[0] !== 'non_licencie';

// Refusing a match by name turns that line into a new player (and cancels a reactivation).
function net(a: ImportApercu, refus: number[]): ImportResume {
  const out = a.rapproches.filter(m => refus.includes(m.id));
  const r = a.resume;
  return {
    ...r,
    nouveaux: r.nouveaux + out.length,
    rapproches: r.rapproches - out.length,
    reactives: r.reactives - out.filter(m => m.changements.actif).length,
    absents: r.absents + out.filter(isLost).length,
  };
}

export function useImport(onDone: () => void, actifs: number) {
  const [asset, setAsset] = useState<Fichier | null>(null);
  const [apercu, setApercu] = useState<ImportApercu | null>(null);
  const [bilan, setBilan] = useState<ImportApercu | null>(null);
  const [refus, setRefus] = useState<number[]>([]);
  const [isSend, setSend] = useState(false);
  const [isSlow, setSlow] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  // Bumped on close: a late answer must not fill a sheet that was closed or reopened since.
  const gen = useRef(0);

  const resume = useMemo(() => (apercu ? net(apercu, refus) : null), [apercu, refus]);
  const r = apercu?.resume;
  const isAJour = !!r && !(r.nouveaux || r.modifies || r.rapproches || r.absents);
  // The server warns past 30 % on the preview without refusals; refusing a match can push the count past it.
  const absents = resume?.absents ?? 0;
  const isOver = !!r && absents > r.absents && actifs > 0 && absents > SEUIL * actifs;
  const massif = isOver ? Math.round((100 * absents) / actifs) : null;

  const oops = (msg: string) => {
    hap.err();
    setErr(msg);
  };

  // The server is not kept warm: past a few seconds, the request is most likely waiting for it to wake up.
  const send = async (qs: string, a: Fichier) => {
    const g = gen.current;
    setErr(null);
    setSend(true);
    const t = setTimeout(() => g === gen.current && setSlow(true), SLOW_MS);
    try {
      return await api.send<ImportApercu>(`${IMPORT}?${qs}`, toForm(a));
    } finally {
      clearTimeout(t);
      if (g === gen.current) {
        setSend(false);
        setSlow(false);
      }
    }
  };

  const preview = async (a: Fichier) => {
    const g = gen.current;
    try {
      const res = await send('simulation=true', a);
      if (g !== gen.current) return;
      setApercu(res);
      setRefus([]);
    } catch (e) {
      if (g === gen.current) oops(errMsg(e, 'Envoi du fichier impossible.'));
    }
  };

  const choisir = async () => {
    const g = gen.current;
    setErr(null);
    let a: Fichier | null;
    try {
      a = await pickFile();
    } catch (e) {
      if (g === gen.current) oops(errMsg(e, 'Impossible d’ouvrir ce fichier.'));
      return;
    }
    if (!a || g !== gen.current) return dropFile(a);
    dropFile(asset);
    setAsset(a);
    setApercu(null);
    setRefus([]);
    await preview(a);
  };

  const relancer = () => {
    if (asset) preview(asset);
  };

  const toggle = (id: number) => setRefus(l => (l.includes(id) ? l.filter(x => x !== id) : [...l, id]));

  const appliquer = async () => {
    if (!asset || !apercu || !resume) return;
    const n = resume;
    const sums = `${plural(n.nouveaux, 'nouveau', 'nouveaux')}, ${plural(n.modifies, 'modifié')}`;
    const msg = `${sums}, ${plural(n.rapproches, 'rapproché')}.${n.absents ? `\n${inactifsLabel(n.absents)}.` : ''}`;
    if (!(await ask('Appliquer l’import ?', msg, 'Appliquer', n.absents > 0))) return;
    const g = gen.current;
    const qs = [
      'simulation=false',
      `empreinte=${encodeURIComponent(apercu.empreinte)}`,
      ...refus.map(id => `refuser=${id}`),
    ].join('&');
    try {
      const res = await send(qs, asset);
      hap.ok();
      dropFile(asset);
      if (g === gen.current) setBilan(res);
    } catch (e) {
      if (g === gen.current && errStatus(e) === 409) {
        setApercu(null);
        setRefus([]);
        oops(PERIME);
      } else if (g === gen.current) {
        oops(errMsg(e, 'Import impossible.'));
      }
    }
    // Also after a failure: a 409 or a lost answer may hide changes made on the server.
    onDone();
  };

  const reset = () => {
    gen.current++;
    dropFile(asset);
    setAsset(null);
    setApercu(null);
    setBilan(null);
    setRefus([]);
    setErr(null);
    setSend(false);
    setSlow(false);
  };

  return {
    asset,
    apercu,
    bilan,
    resume,
    refus,
    isAJour,
    massif,
    isSend,
    isSlow,
    err,
    choisir,
    relancer,
    toggle,
    appliquer,
    reset,
  };
}
