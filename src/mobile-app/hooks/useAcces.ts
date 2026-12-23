import { useState } from 'react';
import { MIN_MDP } from '@/hooks/useMdp';
import { useSession } from '@/hooks/useSession';
import { useSubmit } from '@/hooks/useSubmit';

const VIDE = { prenom: '', nom: '', email: '', mdp: '', confirm: '', code: '', isOk: false };

type Form = typeof VIDE;
type Errs = Partial<Record<keyof Form, string>>;

const isEmail = (v: string) => /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v.trim());

const checkEmail = (v: string) =>
  !v.trim() ? 'Écris ton adresse e-mail.' : isEmail(v) ? undefined : 'Cette adresse est incomplète (exemple : prenom.nom@exemple.fr).';

function check(f: Form, isNew: boolean): Errs {
  if (!isNew) return { email: checkEmail(f.email), mdp: f.mdp ? undefined : 'Écris ton mot de passe.' };
  return {
    prenom: f.prenom.trim() ? undefined : 'Écris ton prénom.',
    nom: f.nom.trim() ? undefined : 'Écris ton nom.',
    email: checkEmail(f.email),
    mdp: f.mdp.length >= MIN_MDP ? undefined : `Il faut ${MIN_MDP} caractères au moins.`,
    confirm: !f.confirm ? 'Écris une deuxième fois ton mot de passe.' : f.confirm === f.mdp ? undefined : 'Les deux mots de passe sont différents.',
    code: f.code.trim() ? undefined : 'Écris le code du club.',
    isOk: f.isOk ? undefined : 'Coche la case pour continuer.',
  };
}

// Forms of the two ways in: logging in, signing up. The button is always active: what is missing shows under each field.
export function useAcces(isNew: boolean) {
  const { login, register } = useSession();
  const { isLoad, err, setErr, run } = useSubmit();
  const [f, setF] = useState<Form>(VIDE);
  const [isTried, setTried] = useState(false);

  const errs = check(f, isNew);
  const isWrong = Object.values(errs).some(Boolean);
  // Both passwords typed and different: said at once, without waiting for the button.
  const isDiff = f.confirm.length >= f.mdp.length && !!f.confirm && f.confirm !== f.mdp;

  const set = <K extends keyof Form>(k: K, v: Form[K]) => {
    setErr(null);
    setF(o => ({ ...o, [k]: v }));
  };

  const send = () =>
    run(async () => {
      setTried(true);
      if (isWrong) return isNew ? 'Il manque quelque chose : regarde les champs en rouge.' : 'Écris ton e-mail et ton mot de passe.';
      if (!isNew) return login(f.email, f.mdp);
      await register({
        email: f.email,
        mdp: f.mdp,
        prenom: f.prenom.trim(),
        nom: f.nom.trim(),
        code_club: f.code.trim(),
        consentement: f.isOk,
      });
    });

  return {
    f,
    set,
    send,
    isLoad,
    err,
    isSame: f.mdp.length >= MIN_MDP && f.confirm === f.mdp,
    errOf: (k: keyof Form) => (isTried || (k === 'confirm' && isDiff) ? errs[k] : undefined),
  };
}
