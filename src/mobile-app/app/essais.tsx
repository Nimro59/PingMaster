import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Linking, ScrollView, StyleSheet, Text, View } from 'react-native';
import { PageSheet } from '@/components/essais/PageSheet';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Chip, Chips } from '@/components/ui/Chip';
import { Group, Row } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { Notice } from '@/components/ui/Notice';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { Toggle } from '@/components/ui/Toggle';
import { C, gs, sp, tone, txt } from '@/constants/theme';
import { ageLabel, contactUrl, ESSAI_URL, quand, useEssais } from '@/hooks/useEssais';
import { useSession } from '@/hooks/useSession';
import { useRefresh } from '@/hooks/useStats';
import type { EssaiStatut, EssaiVisite } from '@/types';
import { shareLink } from '@/utils/ask';
import { colle, isoDay } from '@/utils/fmt';

const SUITES: { key: EssaiStatut; label: string; t: 'success' | 'muted' }[] = [
  { key: 'venu', label: 'Venu', t: 'success' },
  { key: 'absent', label: 'Pas venu', t: 'muted' },
];

// Coaches and bureau: who comes to try, and the public page they came from.
export default function EssaisScreen() {
  const router = useRouter();
  const { can } = useSession();
  const { data: e, isReady, err, isLoad, run, busy, setPage, mark, remove } = useEssais();
  const { isRefresh, refresh } = useRefresh(() => run(true));
  const [isEdit, setEdit] = useState(false);
  const isBureau = can('bureau');

  if (!e) {
    return (
      <Screen edges={['top', 'bottom']}>
        <Header back title="Visiteurs" />
        <LoadState isReady={isReady} err={err ?? 'Chargement impossible.'} isLoad={isLoad} onRetry={() => run()} empty={null} />
      </Screen>
    );
  }

  const suite = e.visites.filter(v => !v.passee);
  const passees = e.visites.filter(v => v.passee);
  const lignes = (l: EssaiVisite[]) =>
    l.map(v => <Visite key={v.id} v={v} busy={busy} onMark={st => mark(v.id, st)} onRemove={() => remove(v.id, v.prenom)} />);

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Visiteurs" sub="Ils viennent essayer le club" />
      <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false} refreshControl={pull(isRefresh, refresh)}>
        {suite.length ? (
          <Group title="À accueillir" isFull>
            {lignes(suite)}
          </Group>
        ) : (
          <Text style={[txt.sub, txt.para]}>
            {e.ouvert
              ? 'Personne ne s’est annoncé pour les prochaines séances. Dès que quelqu’un le fait, l’entraîneur et le bureau sont prévenus.'
              : 'La page « Viens essayer » est fermée. Ouverte, elle montre les horaires et la salle à tout le monde, et permet d’annoncer sa venue sans compte.'}
          </Text>
        )}
        <Group title="La page « Viens essayer »">
          {isBureau && (
            <Row
              icon="earth-outline"
              label="Ouverte à tous"
              sub="Horaires, salle et annonce d’une visite, sans compte"
              right={
                <Toggle
                  value={e.ouvert}
                  disabled={busy === 'page'}
                  label="Page ouverte à tous"
                  onChange={v => (v ? setEdit(true) : setPage({ ouvert: false, texte: e.texte, contact: e.contact }))}
                />
              }
            />
          )}
          {isBureau && e.ouvert && (
            <Row icon="create-outline" label="Texte et contact" sub="Ce que lit le visiteur" onPress={() => setEdit(true)} />
          )}
          {e.ouvert && <Row icon="eye-outline" label="Voir la page" sub={ESSAI_URL.replace('https://', '')} onPress={() => router.push('/essayer')} />}
          {e.ouvert && (
            <Row
              icon="share-social-outline"
              label="Partager le lien"
              sub="Forum des associations, réseaux sociaux, mairie"
              onPress={() => shareLink('Viens essayer le tennis de table', ESSAI_URL)}
            />
          )}
          {!isBureau && !e.ouvert && <Row icon="lock-closed-outline" label="Fermée" sub="Le bureau peut l’ouvrir ici" />}
        </Group>
        {!!passees.length && (
          <Group title="Déjà passés" sub="Effacés 30 jours après la séance" isFull>
            {lignes(passees)}
          </Group>
        )}
      </ScrollView>
      <PageSheet visible={isEdit} value={e} isLoad={busy === 'page'} onSave={setPage} onClose={() => setEdit(false)} />
    </Screen>
  );
}

type Props = { v: EssaiVisite; busy: string | null; onMark: (s: EssaiStatut) => void; onRemove: () => void };

function Visite({ v, busy, onMark, onRemove }: Props) {
  const url = v.contact && contactUrl(v.contact);
  const isDue = v.date <= isoDay(new Date()) && !v.annulee;
  return (
    <View style={s.visite}>
      <View style={[gs.row, s.head]}>
        <View style={gs.fill}>
          <Text style={txt.body}>
            {v.prenom}, {ageLabel(v.age).toLowerCase()}
          </Text>
          <Text style={[txt.sub, txt.num]}>
            {quand(v.date, v.heure)}
            {v.seance ? `, ${v.seance}` : ''}
          </Text>
        </View>
        <IconBtn icon="trash-outline" size={38} bg="transparent" color={C.textSub} label={`Effacer ${v.prenom}`} onPress={onRemove} />
      </View>
      {!!v.mot && <Text style={[txt.sub, txt.para]}>{colle(`« ${v.mot} »`)}</Text>}
      {v.annulee && !v.passee && <Notice tone="live" icon="warning-outline" text={`Cette séance est annulée : préviens ${v.prenom}.`} />}
      {!!v.contact &&
        (url ? (
          <Btn
            label={v.contact}
            icon={url.startsWith('tel:') ? 'call-outline' : 'mail-outline'}
            size="sm"
            variant="secondary"
            onPress={() => Linking.openURL(url)}
            style={s.contact}
          />
        ) : (
          <Text style={txt.sub}>Contact : {v.contact}</Text>
        ))}
      {isDue && (
        <Chips>
          {SUITES.map(x => (
            <Chip
              key={x.key}
              label={x.label}
              tint={tone[x.t]}
              isOn={v.statut === x.key}
              onPress={() => !busy && onMark(v.statut === x.key ? 'annonce' : x.key)}
            />
          ))}
        </Chips>
      )}
    </View>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl * 2, gap: sp.xl },
  visite: { gap: sp.sm, paddingHorizontal: sp.lg, paddingVertical: sp.md },
  head: { gap: sp.sm },
  contact: { alignSelf: 'flex-start' },
});
