import { router } from 'expo-router';
import { useState } from 'react';
import { KeyboardAvoidingView, ScrollView, StyleSheet, Text, View } from 'react-native';
import { MdpInput } from '@/components/ui/MdpInput';
import { Badge } from '@/components/ui/Badge';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Section } from '@/components/ui/Group';
import { Input } from '@/components/ui/Input';
import { LoadState } from '@/components/ui/LoadState';
import { Notice } from '@/components/ui/Notice';
import { pull } from '@/components/ui/Pull';
import { Toggle } from '@/components/ui/Toggle';
import { gs, sp, txt } from '@/constants/theme';
import { MIN_CODE, type ClubAdmin, type ClubForm, type useClubAdmin } from '@/hooks/useAdmin';
import type { useSubmit } from '@/hooks/useSubmit';
import { dmy, plural, stamp } from '@/utils/fmt';

type Props = ReturnType<typeof useClubAdmin>;
type Submit = ReturnType<typeof useSubmit>;

const toForm = (c: ClubAdmin): ClubForm => ({
  nom: c.nom,
  numero_affiliation: c.numero_affiliation ?? '',
  ville: c.ville ?? '',
  salle_nom: c.salle_nom ?? '',
  salle_adresse: c.salle_adresse ?? '',
});

const same = (a: ClubForm, b: ClubForm) =>
  (Object.keys(a) as (keyof ClubForm)[]).every(k => (a[k] ?? '').trim() === (b[k] ?? '').trim());

export function ClubTab({ club, isLoad, isReady, err, reload, info, save, code, saveCode, fftt, backup }: Props) {
  const [isSaved, setSaved] = useState(false);

  if (!club) {
    return <LoadState isReady={isReady} err={err ?? 'Club introuvable.'} isLoad={isLoad} onRetry={reload} empty={null} />;
  }

  const onSave = async (f: ClubForm) => setSaved(await save(f));

  return (
    <KeyboardAvoidingView style={gs.fill} behavior="padding">
      <ScrollView
        contentContainerStyle={s.body}
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
        refreshControl={pull(isLoad, () => reload())}
      >
        {!!err && <Notice text={err} />}
        <InfoForm
          key={JSON.stringify(toForm(club))}
          club={club}
          info={info}
          isSaved={isSaved}
          onEdit={() => setSaved(false)}
          onSave={onSave}
        />
        <CodeBlock isSet={club.code_defini} code={code} onSave={saveCode} />
        <FFTTBlock {...fftt} />
        <BackupBlock last={club.sauvegarde} {...backup} />
        <Section title="Sécurité">
          <Card style={s.form}>
            <Text style={[txt.sub, txt.para]}>
              Connexions refusées, rôles modifiés, requêtes suspectes : le journal des 90 derniers jours.
            </Text>
            <Btn
              label="Journal de sécurité"
              icon="shield-checkmark-outline"
              variant="secondary"
              onPress={() => router.push('/securite')}
            />
          </Card>
        </Section>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

type FormProps = {
  club: ClubAdmin;
  info: Submit;
  isSaved: boolean;
  onEdit: () => void;
  onSave: (f: ClubForm) => void;
};

function InfoForm({ club, info, isSaved, onEdit, onSave }: FormProps) {
  const [f, setF] = useState(() => toForm(club));
  const isDirty = !same(f, toForm(club));

  const set = (k: keyof ClubForm) => (v: string) => {
    onEdit();
    setF(prev => ({ ...prev, [k]: v }));
  };

  return (
    <Section title="Informations du club">
      <Card style={s.form}>
        <Input
          label="Nom du club"
          icon="business-outline"
          value={f.nom}
          onChangeText={set('nom')}
          autoCapitalize="words"
          maxLength={80}
        />
        <Input
          label="N° d’affiliation FFTT"
          icon="ribbon-outline"
          value={f.numero_affiliation ?? ''}
          onChangeText={set('numero_affiliation')}
          keyboardType="number-pad"
          maxLength={20}
          style={txt.num}
        />
        <Input label="Ville" icon="location-outline" value={f.ville ?? ''} onChangeText={set('ville')} />
        <Input
          label="Nom de la salle"
          icon="home-outline"
          value={f.salle_nom ?? ''}
          onChangeText={set('salle_nom')}
        />
        <Input
          label="Adresse de la salle"
          icon="map-outline"
          value={f.salle_adresse ?? ''}
          onChangeText={set('salle_adresse')}
          hint="Affichée aux membres pour les entraînements et les matchs à domicile."
        />
        {!!info.err && <Notice text={info.err} />}
        {isSaved && !isDirty && (
          <Notice tone="success" icon="checkmark-circle" text="Informations du club enregistrées." />
        )}
        <Btn
          label="Enregistrer"
          icon="checkmark"
          isLoad={info.isLoad}
          disabled={!isDirty || !f.nom.trim()}
          onPress={() => onSave(f)}
        />
      </Card>
    </Section>
  );
}

type CodeProps = { isSet: boolean; code: Submit; onSave: (v: string) => Promise<boolean> };

function CodeBlock({ isSet, code, onSave }: CodeProps) {
  const [v, setV] = useState('');
  const [saved, setSaved] = useState<string | null>(null);

  const onSub = async () => {
    const t = v.trim();
    if (!(await onSave(t))) return;
    setSaved(t);
    setV('');
  };

  return (
    <Section title="Code d’invitation">
      <Card style={s.form}>
        <View style={gs.between}>
          <Text style={txt.body}>Code club</Text>
          <Badge
            label={isSet ? 'Défini' : 'Non défini'}
            tone={isSet ? 'success' : 'live'}
            icon={isSet ? 'checkmark' : 'alert-circle-outline'}
          />
        </View>
        <Text style={[txt.sub, txt.para]}>
          Les nouveaux membres le saisissent à l’inscription. Le changer n’affecte pas les comptes existants. Il est
          stocké chiffré et ne peut plus être réaffiché.
        </Text>
        {!isSet && (
          <Notice tone="live" text="Aucun code défini : les membres du club ne peuvent pas encore s’inscrire." />
        )}
        <Input
          label={isSet ? 'Nouveau code' : 'Code'}
          icon="key-outline"
          value={v}
          onChangeText={t => {
            setV(t);
            setSaved(null);
          }}
          autoCapitalize="none"
          autoCorrect={false}
          hint={`${MIN_CODE} caractères minimum`}
        />
        {!!code.err && <Notice text={code.err} />}
        {!!saved && (
          <Notice
            tone="success"
            icon="checkmark-circle"
            text={`Code enregistré : ${saved}. Note-le et transmets-le aux futurs membres : il ne sera plus affiché.`}
          />
        )}
        <Btn
          label="Enregistrer le code"
          icon="checkmark"
          isLoad={code.isLoad}
          disabled={v.trim().length < MIN_CODE}
          onPress={onSub}
        />
      </Card>
    </Section>
  );
}

function FFTTBlock({ etat, sw, setCoupe, act, actualiser }: Props['fftt']) {
  const [isSent, setSent] = useState(false);
  if (!etat) return null;
  const isOn = etat.configure && !etat.coupe;
  return (
    <Section title="Données FFTT">
      <Card style={s.form}>
        <View style={gs.between}>
          <Text style={txt.body}>Points et fiches de la FFTT</Text>
          <Toggle
            value={!etat.coupe}
            onChange={v => setCoupe(!v)}
            disabled={sw.isLoad}
            label="Données FFTT actives"
          />
        </View>
        <Text style={[txt.sub, txt.para]}>
          Points, fiches des joueurs, équipes, calendrier, résultats et feuilles de match viennent de l’API de la FFTT ;
          scores et classements sont gardés 24 heures au plus. Couper arrête tout appel et efface ces données
          sur-le-champ.
        </Text>
        {!etat.configure && (
          <Notice tone="live" text="Identifiants FFTT absents du serveur : variables FFTT_ID, FFTT_MDP, FFTT_SERIE." />
        )}
        {etat.configure && !etat.numero && (
          <Notice tone="live" text="Renseigne le n° d’affiliation FFTT du club ci-dessus (8 chiffres)." />
        )}
        {isOn && !!etat.derniere_erreur && <Notice text={`Dernier incident : ${etat.derniere_erreur}`} />}
        {etat.registre && (
          <Badge label="Liste des licenciés tenue par la FFTT" tone="primary" icon="sync-outline" />
        )}
        {!!etat.interne && (
          <Badge label="Mutés, étrangers, arbitres : FFTT" tone="primary" icon="sync-outline" />
        )}
        {!!etat.adversaires && (
          <Badge label="Feuilles des adversaires lues" tone="primary" icon="people-circle-outline" />
        )}
        <Text style={[txt.sub, txt.num, txt.para]}>
          {plural(etat.appels_jour, 'appel')} aujourd’hui
          {etat.reponses == null ? '' : ` · ${plural(etat.reponses, 'réponse')} en mémoire`}
          {etat.dernier_succes ? ` · dernière réponse le ${stamp(new Date(etat.dernier_succes))}` : ''}
          {etat.fin ? `\nAutorisation de la FFTT valable jusqu’au ${dmy(etat.fin)}` : ''}
        </Text>
        {!!sw.err && <Notice text={sw.err} />}
        {isOn && etat.numero && (
          <>
            <Btn
              label="Actualiser maintenant"
              icon="refresh"
              variant="secondary"
              isLoad={act.isLoad}
              disabled={isSent}
              onPress={async () => setSent(await actualiser())}
            />
            {isSent ? (
              <Notice
                tone="success"
                icon="checkmark-circle"
                text="C’est lancé : licenciés, équipes, résultats et critérium sont relus en quelques minutes."
              />
            ) : (
              <Text style={[txt.sub, txt.para]}>Sinon, tout est relu chaque soir. Une fois par heure au plus.</Text>
            )}
            {!!act.err && <Notice text={act.err} />}
          </>
        )}
      </Card>
    </Section>
  );
}

function BackupBlock({ last, sub, download }: Props['backup'] & { last: string | null }) {
  const [mdp, setMdp] = useState('');
  const [isSaved, setSaved] = useState(false);

  const onSub = async () => {
    const isDone = await download(mdp);
    setSaved(isDone);
    if (isDone) setMdp('');
  };

  return (
    <Section title="Sauvegarde">
      <Card style={s.form}>
        <Text style={[txt.sub, txt.para]}>
          Les données du club dans un fichier : comptes, licenciés, présences, équipes, tournois, annonces, messages.
          L’hébergeur ne permet de revenir que 6 heures en arrière : télécharges-en une par mois.
        </Text>
        <Notice
          tone="live"
          text="Il contient des coordonnées et des noms de mineurs : garde-le en lieu sûr, ne l’envoie à personne et supprime les anciens."
        />
        <Text style={[txt.sub, txt.num]}>
          {last ? `Dernier téléchargement le ${stamp(new Date(last))}` : 'Aucune sauvegarde téléchargée pour l’instant.'}
        </Text>
        <MdpInput
          label="Ton mot de passe"
          placeholder="Confirme que c’est toi"
          value={mdp}
          onChangeText={t => {
            setMdp(t);
            setSaved(false);
          }}
          autoComplete="current-password"
          textContentType="password"
        />
        {!!sub.err && <Notice text={sub.err} />}
        {isSaved && <Notice tone="success" icon="checkmark-circle" text="Sauvegarde enregistrée." />}
        <Btn
          label="Télécharger la sauvegarde"
          icon="download-outline"
          variant="secondary"
          isLoad={sub.isLoad}
          disabled={!mdp}
          onPress={onSub}
        />
      </Card>
    </Section>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl, gap: sp.xl },
  form: { gap: sp.lg },
});
