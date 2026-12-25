import { useEffect, useState } from 'react';
import { KeyboardAvoidingView, Linking, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SeancePick } from '@/components/essais/SeancePick';
import { LiensFFTT, PartageBtn } from '@/components/fftt/Liens';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Chip, Chips } from '@/components/ui/Chip';
import { Empty } from '@/components/ui/Empty';
import { Group, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Input } from '@/components/ui/Input';
import { LoadState } from '@/components/ui/LoadState';
import { Notice } from '@/components/ui/Notice';
import { Screen } from '@/components/ui/Screen';
import { CLUB } from '@/constants/config';
import { gs, sp, txt } from '@/constants/theme';
import { routeUrl } from '@/hooks/useEquipes';
import { AGES, contactUrl, quand, useEssaiPage } from '@/hooks/useEssais';
import type { EssaiAge, EssaiCreneau, EssaiPage } from '@/types';

const TITRE = 'Viens essayer';
const JOURS = ['Lundi', 'Mardi', 'Mercredi', 'Jeudi', 'Vendredi', 'Samedi', 'Dimanche'];
const ACCUEIL = 'Envie de jouer au tennis de table ? Choisis une séance et dis-nous que tu viens : on t’attendra.';

const parJour = (l: EssaiCreneau[]) =>
  JOURS.map((jour, i) => ({ jour, list: l.filter(c => c.jour === i) })).filter(x => x.list.length);

// The club's front door for those who are not members: no account, no download.
export default function EssayerScreen() {
  const { data: p, isReady, err, isLoad, run, sub, send, recu, again } = useEssaiPage();
  useEffect(() => {
    run(true);
  }, [run]);

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title={TITRE} sub={p?.club.nom || CLUB} right={p?.ouvert ? <PartageBtn path="/essayer" title={`${TITRE} : ${CLUB}`} /> : undefined} />
      {p?.ouvert ? (
        <KeyboardAvoidingView style={gs.fill} behavior="padding">
          <ScrollView contentContainerStyle={s.body} keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false}>
            <Text style={[txt.body, txt.para]}>{p.texte || ACCUEIL}</Text>
            {recu ? <Recu p={p} recu={recu} onAgain={again} /> : <Formulaire p={p} sub={sub} onSend={send} />}
            {!!p.creneaux?.length && (
              <Group title="Toutes les semaines" isFull>
                {parJour(p.creneaux).map(j => (
                  <View key={j.jour} style={[gs.row, s.jour]}>
                    <Text style={[txt.body, s.jourNom]}>{j.jour}</Text>
                    <View style={gs.fill}>
                      {j.list.map((c, i) => (
                        <Text key={i} style={[txt.sub, txt.num, txt.para]}>
                          {c.heure_debut} à {c.heure_fin}, {c.nom}
                        </Text>
                      ))}
                    </View>
                  </View>
                ))}
              </Group>
            )}
            <Lieu p={p} />
            <Section title="Le club à la FFTT">
              <LiensFFTT />
            </Section>
          </ScrollView>
        </KeyboardAvoidingView>
      ) : (
        <LoadState
          isReady={isReady}
          err={err}
          isLoad={isLoad}
          onRetry={() => run()}
          empty={
            <Empty
              icon="calendar-clear-outline"
              title="Pas d’essai en ce moment"
              sub="Le club n’a pas ouvert cette page pour l’instant."
              action={<LiensFFTT isCenter />}
            />
          }
        />
      )}
    </Screen>
  );
}

function Lieu({ p }: { p: EssaiPage }) {
  const { salle_nom, salle_adresse, ville } = p.club;
  const adresse = salle_adresse || ville;
  const url = p.contact && contactUrl(p.contact);
  if (!salle_nom && !adresse && !p.contact) return null;
  return (
    <Group title="La salle">
      {(!!salle_nom || !!adresse) && (
        <Row
          icon="location-outline"
          label={salle_nom || adresse || ''}
          sub={salle_nom ? adresse : undefined}
          onPress={adresse ? () => Linking.openURL(routeUrl(adresse)) : undefined}
        />
      )}
      {!!p.contact && <Row icon="chatbubble-outline" label="Une question ?" sub={p.contact} onPress={url ? () => Linking.openURL(url) : undefined} />}
    </Group>
  );
}

type FormProps = { p: EssaiPage; sub: ReturnType<typeof useEssaiPage>['sub']; onSend: ReturnType<typeof useEssaiPage>['send'] };

function Formulaire({ p, sub, onSend }: FormProps) {
  const seances = p.seances ?? [];
  const [seance, setSeance] = useState<number | null>(null);
  const [age, setAge] = useState<EssaiAge | null>(null);
  const [prenom, setPrenom] = useState('');
  const [contact, setContact] = useState('');
  const [mot, setMot] = useState('');
  const isChild = age === 'enfant';

  const onSub = () => {
    const manque = !seance ? 'Choisis une séance.' : !age ? 'Dis qui vient : un enfant, un ado ou un adulte.' : prenom.trim().length < 2 ? 'Il manque le prénom.' : null;
    if (manque || !seance || !age) return sub.setErr(manque);
    onSend({ seance_id: seance, prenom: prenom.trim(), age, contact: contact.trim() || null, mot: mot.trim() || null });
  };

  if (!seances.length) {
    return <Notice tone="primary" icon="information-circle-outline" text="Pas de séance dans les trois semaines qui viennent. Écris au club, ou reviens plus tard." />;
  }

  return (
    <>
      <Section title="Quand viens-tu ?">
        <SeancePick seances={seances} value={seance} onPick={setSeance} />
      </Section>
      <Section title="Qui vient ?">
        <Card style={s.form}>
          <Chips>
            {AGES.map(a => (
              <Chip key={a.key} label={a.label} isDot={false} isOn={age === a.key} onPress={() => setAge(a.key)} />
            ))}
          </Chips>
          {isChild && <Notice tone="primary" icon="information-circle-outline" text="Pour un enfant, c’est à un parent de remplir cette page." />}
          <Input
            label={isChild ? 'Le prénom de l’enfant' : 'Ton prénom'}
            value={prenom}
            onChangeText={setPrenom}
            autoCapitalize="words"
            autoComplete="off"
            maxLength={40}
          />
          <Input
            label={isChild ? 'Le téléphone ou l’e-mail d’un parent (facultatif)' : 'Ton téléphone ou ton e-mail (facultatif)'}
            value={contact}
            onChangeText={setContact}
            autoCapitalize="none"
            autoCorrect={false}
            maxLength={80}
            hint="Pour te prévenir si la séance est annulée."
          />
          <Input
            label="Un mot (facultatif)"
            placeholder="Débutant, ancien joueur, une question…"
            value={mot}
            onChangeText={setMot}
            maxLength={200}
          />
          {!!sub.err && <Notice text={sub.err} />}
          <Btn label={isChild ? 'On vient' : 'Je viens'} size="lg" isLoad={sub.isLoad} onPress={onSub} />
          <Text style={[txt.sub, txt.para]}>
            Seuls les entraîneurs et le bureau du club lisent ce message. Prénom et contact sont effacés 30 jours après la séance.
          </Text>
        </Card>
      </Section>
    </>
  );
}

type RecuProps = { p: EssaiPage; recu: { prenom: string; date: string; heure: string }; onAgain: () => void };

function Recu({ p, recu, onAgain }: RecuProps) {
  return (
    <Card style={s.form}>
      <View accessibilityLiveRegion="polite">
        <Text style={txt.h2} accessibilityRole="header">
          C’est noté, {recu.prenom}
        </Text>
        <Text style={[txt.body, txt.num, s.recu]}>
          {quand(recu.date, recu.heure)}
          {p.club.salle_nom ? `, ${p.club.salle_nom}` : ''}
        </Text>
        <Text style={[txt.sub, txt.para, s.recu]}>
          Le club est prévenu.{p.contact ? ` Un empêchement ? Préviens-le : ${p.contact}` : ''}
        </Text>
      </View>
      <Btn label="Annoncer quelqu’un d’autre" variant="secondary" onPress={onAgain} />
    </Card>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl * 2, gap: sp.xl },
  form: { gap: sp.lg },
  recu: { marginTop: sp.xs },
  jour: { gap: sp.md, paddingHorizontal: sp.lg, paddingVertical: sp.md, alignItems: 'flex-start' },
  jourNom: { width: 88 },
});
