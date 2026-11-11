import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { KeyboardAvoidingView, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Dot } from '@/components/ui/Badge';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Group, Row } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Input } from '@/components/ui/Input';
import { Screen } from '@/components/ui/Screen';
import { Segmented, type SegOpt } from '@/components/ui/Segmented';
import { Toggle } from '@/components/ui/Toggle';
import { C, gs, rad, sp, tone, txt } from '@/constants/theme';
import { api } from '@/hooks/useApi';
import { EVT, usePublish, type EvtKey } from '@/hooks/useFeed';
import { useSession } from '@/hooks/useSession';
import type { Evenement } from '@/types';
import { ask } from '@/utils/ask';
import { dmy, todayFr } from '@/utils/fmt';
import { hap } from '@/utils/hap';

type Kind = 'post' | 'event';

const KINDS: SegOpt<Kind>[] = [
  { key: 'post', label: 'Annonce' },
  { key: 'event', label: 'Événement' },
];

const isEvt = (k: string): k is EvtKey => EVT.some(e => e.key === k);

export default function Composer() {
  const router = useRouter();
  const { kind, id } = useLocalSearchParams<{ kind?: string; id?: string }>();
  const { club, can } = useSession();
  const pub = usePublish();
  const evtId = Number(id) || null;
  const [tab, setTab] = useState<Kind>(kind === 'event' || evtId ? 'event' : 'post');
  const [titre, setTitre] = useState('');
  const [contenu, setContenu] = useState('');
  const [isImportant, setImportant] = useState(false);
  const [date, setDate] = useState(todayFr);
  const [heure, setHeure] = useState('18:00');
  const [type, setType] = useState<EvtKey>('entrainement');
  const [lieu, setLieu] = useState(club?.salle_nom || 'Salle du club');
  const [description, setDescription] = useState('');
  const [prevenir, setPrevenir] = useState(false);
  const [isTouched, setTouched] = useState(false);
  const [motif, setMotif] = useState('');

  useEffect(() => {
    if (!evtId) return;
    api.get<Evenement[]>('/evenements').then(
      list => {
        const e = list.find(x => x.id === evtId);
        if (!e) return;
        setTitre(e.titre);
        setDate(dmy(e.date));
        setHeure(e.heure);
        if (isEvt(e.type)) setType(e.type);
        setLieu(e.lieu);
        setDescription(e.description ?? '');
        setPrevenir(e.type !== 'entrainement');
      },
      () => {},
    );
  }, [evtId]);

  const isPost = tab === 'post';
  const isValid = !!titre.trim() && (isPost ? !!contenu.trim() : !!date);
  const evt = { titre, date, heure, type, lieu, description, prevenir };

  const close = () => (router.canGoBack() ? router.back() : router.replace('/'));
  const done = (isOk: boolean) => isOk && close();

  const onSub = async () => {
    if (isPost) return done(await pub.addPost(titre, contenu, isImportant));
    done(await (evtId ? pub.editEvent(evtId, evt) : pub.addEvent(evt)));
  };

  const onCancel = async () => {
    if (!evtId) return;
    const msg = prevenir ? 'Les membres qui suivent les événements seront prévenus.' : 'Personne ne sera prévenu.';
    if (await ask('Annuler l’événement ?', msg, 'Annuler l’événement', true)) done(await pub.cancelEvent(evtId, motif, prevenir));
  };

  const onDelete = async () => {
    if (evtId && (await ask('Supprimer l’événement ?', 'Il disparaît de l’agenda. Personne n’est prévenu.', 'Supprimer', true)))
      done(await pub.delEvent(evtId));
  };

  // « Prévenir » follows the type (off for a training session) until the author sets it by hand.
  const pickType = (k: EvtKey) => {
    hap.tap();
    setType(k);
    if (!isTouched) setPrevenir(k !== 'entrainement');
  };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header
        caption="Publier"
        title={isPost ? 'Nouvelle annonce' : evtId ? 'Modifier l’événement' : 'Nouvel événement'}
        right={<IconBtn icon="close" label="Fermer" onPress={close} />}
      >
        {!evtId && <Segmented opts={KINDS} value={tab} onChange={setTab} />}
      </Header>
      <KeyboardAvoidingView style={gs.fill} behavior="padding">
        <ScrollView contentContainerStyle={s.form} keyboardShouldPersistTaps="handled">
          <Input
            label="Titre"
            placeholder={isPost ? 'Titre (ex: Match ce weekend)' : 'Titre (ex: Entraînement particulier)'}
            value={titre}
            onChangeText={setTitre}
            maxLength={120}
          />
          {isPost ? (
            <>
              <Input
                label="Message"
                placeholder="Message..."
                value={contenu}
                onChangeText={setContenu}
                multiline
                maxLength={5000}
              />
              {can('bureau') && (
                <Group title="Diffusion">
                  <Row
                    icon="megaphone-outline"
                    t="live"
                    label="Importante"
                    sub="Prévient les membres. Le titre et le début du texte apparaîtront sur les téléphones, même verrouillés."
                    right={<Toggle value={isImportant} label="Importante" onChange={setImportant} />}
                  />
                </Group>
              )}
            </>
          ) : (
            <>
              <View style={[gs.row, s.pair]}>
                <Input
                  label="Date"
                  icon="calendar-outline"
                  placeholder="JJ-MM-AAAA"
                  value={date}
                  onChangeText={setDate}
                  keyboardType="numbers-and-punctuation"
                  maxLength={10}
                  wrapStyle={gs.fill}
                />
                <Input
                  label="Heure"
                  icon="time-outline"
                  placeholder="HH:MM"
                  value={heure}
                  onChangeText={setHeure}
                  keyboardType="numbers-and-punctuation"
                  maxLength={5}
                  wrapStyle={gs.fill}
                />
              </View>
              <View>
                <Text style={[txt.caption, s.label]}>Type</Text>
                <View style={[gs.row, s.chips]}>
                  {EVT.map(e => (
                    <Chip
                      key={e.key}
                      label={e.label}
                      tint={tone[e.tone]}
                      isOn={type === e.key}
                      onPress={() => pickType(e.key)}
                    />
                  ))}
                </View>
              </View>
              <Input label="Lieu" icon="location-outline" value={lieu} onChangeText={setLieu} maxLength={120} />
              <Input
                label="Description (facultatif)"
                value={description}
                onChangeText={setDescription}
                multiline
                maxLength={2000}
              />
              <Group title="Diffusion">
                <Row
                  icon="notifications-outline"
                  t="primary"
                  label="Prévenir les membres"
                  sub="Seuls les membres qui ont activé les notifications d’événements sont prévenus."
                  right={
                    <Toggle
                      value={prevenir}
                      label="Prévenir les membres"
                      onChange={v => {
                        setTouched(true);
                        setPrevenir(v);
                      }}
                    />
                  }
                />
              </Group>
              {!!evtId && (
                <View style={s.danger}>
                  <Input
                    label="Motif d’annulation (facultatif)"
                    value={motif}
                    onChangeText={setMotif}
                    maxLength={200}
                  />
                  <Btn label="Annuler l’événement" icon="close-circle-outline" variant="danger" onPress={onCancel} />
                  <Btn label="Supprimer" icon="trash-outline" variant="ghost" onPress={onDelete} />
                </View>
              )}
            </>
          )}
        </ScrollView>
        <View style={s.foot}>
          <Btn
            label={isPost ? 'Publier' : evtId ? 'Enregistrer' : 'Ajouter au calendrier'}
            icon={isPost ? 'paper-plane' : 'calendar'}
            size="lg"
            isLoad={pub.isLoad}
            disabled={!isValid}
            onPress={onSub}
          />
        </View>
      </KeyboardAvoidingView>
    </Screen>
  );
}

type ChipProps = {
  label: string;
  tint: { fg: string; bg: string };
  isOn: boolean;
  onPress: () => void;
};

function Chip({ label, tint: { fg, bg }, isOn, onPress }: ChipProps) {
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="radio"
      accessibilityState={{ checked: isOn }}
      style={[gs.row, s.chip, isOn && { backgroundColor: bg, borderColor: fg }]}
    >
      <Dot color={fg} />
      <Text style={[s.chipTxt, isOn && { color: fg }]}>{label}</Text>
    </Pressable>
  );
}

const s = StyleSheet.create({
  form: { padding: sp.lg, gap: sp.lg },
  pair: { gap: sp.md, alignItems: 'flex-start' },
  label: { marginBottom: sp.sm },
  chips: { gap: sp.sm, flexWrap: 'wrap' },
  chip: {
    gap: sp.sm,
    height: 44,
    paddingHorizontal: sp.md,
    borderRadius: rad.full,
    borderWidth: 1,
    borderColor: C.border,
    backgroundColor: C.bgCard,
  },
  chipTxt: { color: C.textSub, fontSize: 14, fontWeight: '600' },
  danger: { gap: sp.sm, paddingTop: sp.md, borderTopWidth: 1, borderTopColor: C.divider },
  foot: {
    paddingHorizontal: sp.lg,
    paddingTop: sp.md,
    paddingBottom: sp.sm,
    borderTopWidth: 1,
    borderTopColor: C.divider,
  },
});
