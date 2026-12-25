import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { Badge } from '@/components/ui/Badge';
import { Btn } from '@/components/ui/Btn';
import { List, Row } from '@/components/ui/Group';
import { Sheet } from '@/components/ui/Sheet';
import { Stepper } from '@/components/ui/Stepper';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import { evtOf, usePublish, type Agenda } from '@/hooks/useFeed';
import { useSession } from '@/hooks/useSession';
import type { IconName, Rsvp } from '@/types';
import { addToCalendar } from '@/utils/agenda';
import { dayLabel, plural, today } from '@/utils/fmt';

const MAX_ACC = 10;

type Props = { evt: Agenda | null; onClose: () => void; onChanged: () => void };

// An event of the agenda: details, my answer, and the way to edit it for its author and the bureau.
export function EventSheet({ evt, onClose, onChanged }: Props) {
  const router = useRouter();
  const { club, moi, can } = useSession();
  const pub = usePublish();
  const [acc, setAcc] = useState(0);
  useEffect(() => setAcc(evt?.ma_reponse?.accompagnants ?? 0), [evt?.id, evt?.ma_reponse?.accompagnants]);
  if (!evt) return null;

  const isMine = can('bureau') || (can('entraineur') && !!evt.auteur_id && evt.auteur_id === moi?.id);
  const onAnswer = async (statut: Rsvp, accompagnants: number) => {
    if (await pub.answer(evt.id, statut, accompagnants)) onChanged();
  };
  const onEdit = () => {
    onClose();
    router.push({ pathname: '/modal', params: { kind: 'event', id: String(evt.id) } });
  };

  const { label, tone: t } = evtOf(evt.type);
  const isOff = evt.statut === 'annule';
  const isOpen = !isOff && evt.date >= today();
  const mine = evt.ma_reponse?.statut;
  const when = evt.at ? `${dayLabel(evt.at)}${evt.heure ? ` à ${evt.heure}` : ''}` : `${evt.date} ${evt.heure}`;
  const step = (n: number) => {
    setAcc(n);
    onAnswer('oui', n);
  };

  return (
    <Sheet visible onClose={onClose} title={evt.titre} sub={when}>
      <View style={s.body}>
        <View style={[gs.row, s.badges]}>
          <Badge label={label} tone={t} />
          {isOff && <Badge label="Annulé" tone="danger" />}
        </View>
        <Line icon="location-outline" text={evt.lieu} />
        {!!evt.description && <Text style={[txt.sub, txt.para]}>{evt.description}</Text>}
        {isOff && !!evt.motif_annulation && <Line icon="information-circle-outline" text={evt.motif_annulation} />}

        {evt.reponse && (
          <View style={s.rsvp}>
            <Text style={txt.caption}>
              {evt.attendus ? `${plural(evt.attendus, 'personne attendue', 'personnes attendues')}` : 'Personne pour l’instant'}
            </Text>
            {!!evt.venants?.length && <Text style={[txt.sub, txt.para]}>{evt.venants.join(', ')}</Text>}
            {isOpen && (
              <View style={[gs.row, s.pair]}>
                <Btn
                  label="Je viens"
                  icon={mine === 'oui' ? 'checkmark-circle' : 'checkmark'}
                  variant={mine === 'oui' ? 'primary' : 'secondary'}
                  isLoad={pub.isLoad}
                  onPress={() => onAnswer('oui', acc)}
                  style={gs.fill}
                />
                <Btn
                  label="Je ne viens pas"
                  variant={mine === 'non' ? 'danger' : 'secondary'}
                  onPress={() => onAnswer('non', 0)}
                  style={gs.fill}
                />
              </View>
            )}
            {isOpen && mine === 'oui' && (
              <Stepper
                label="Accompagnants"
                value={acc}
                max={MAX_ACC}
                less="Un accompagnant de moins"
                more="Un accompagnant de plus"
                onChange={step}
              />
            )}
            {!!evt.reponses?.length && (
              <View style={s.list}>
                <Text style={txt.caption}>Réponses (visibles de l’organisateur et du bureau)</Text>
                {evt.reponses.map(r => (
                  <View key={r.nom} style={[gs.row, s.rep]}>
                    <Ionicons
                      name={r.statut === 'oui' ? 'checkmark-circle' : 'close-circle'}
                      size={16}
                      color={r.statut === 'oui' ? C.success : C.textMuted}
                    />
                    <Text style={[txt.body, gs.fill]} numberOfLines={1}>
                      {r.nom}
                    </Text>
                    {r.accompagnants > 0 && <Text style={[txt.sub, txt.num]}>+{r.accompagnants}</Text>}
                  </View>
                ))}
              </View>
            )}
          </View>
        )}

        {isOpen && (!!evt.entraide || isMine) && (
          <List>
            <Row
              icon="hand-left-outline"
              label="Qui fait quoi"
              sub={
                evt.entraide
                  ? evt.entraide.manque
                    ? `Il manque ${plural(evt.entraide.manque, 'personne')}`
                    : 'Tout est pris'
                  : 'Faire la liste : qui apporte quoi, qui installe, qui range'
              }
              onPress={() => {
                onClose();
                router.push({ pathname: '/entraide', params: { evt: String(evt.id) } });
              }}
            />
          </List>
        )}

        {isOpen && (
          <Btn
            label="Ajouter à mon agenda"
            icon="calendar-outline"
            variant="secondary"
            onPress={() => addToCalendar(evt, club?.nom ?? '')}
          />
        )}
        {isMine && <Btn label="Modifier ou annuler" variant="ghost" onPress={onEdit} />}
      </View>
    </Sheet>
  );
}

function Line({ icon, text }: { icon: IconName; text?: string | null }) {
  if (!text) return null;
  return (
    <View style={[gs.row, s.line]}>
      <Ionicons name={icon} size={16} color={C.textMuted} />
      <Text style={[txt.sub, gs.fill]}>{text}</Text>
    </View>
  );
}

const s = StyleSheet.create({
  body: { gap: sp.md },
  badges: { gap: sp.xs },
  line: { gap: sp.sm },
  rsvp: { gap: sp.md, padding: sp.md, borderRadius: rad.md, backgroundColor: C.bgMain },
  pair: { gap: sp.sm },
  list: { gap: sp.sm },
  rep: { gap: sp.sm },
});
