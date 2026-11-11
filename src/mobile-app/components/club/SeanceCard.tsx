import { Ionicons } from '@expo/vector-icons';
import { StyleSheet, Text, View } from 'react-native';
import Animated, { Keyframe } from 'react-native-reanimated';
import { Avatar } from '@/components/ui/Avatar';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { C, gs, motion, rad, sp, tone, txt, type Tone } from '@/constants/theme';
import { horaire, isToday, seanceDay, seanceNom, STATUT, type Phase } from '@/hooks/useSeances';
import type { IconName, Lien, Seance } from '@/types';
import { dayLabel, hhmm } from '@/utils/fmt';

type Props = {
  liens: Lien[];
  isPending: boolean;
  inscrit: boolean;
  isReady: boolean;
  cible: Seance | null;
  phase: Phase | null;
  isDone: boolean;
  isBusy: boolean;
  onCheck: () => void;
  onOpen: (id: number) => void;
  onLink: () => void;
};

const POP = new Keyframe({
  0: { opacity: 0, transform: [{ scale: 0.9 }] },
  100: { opacity: 1, transform: [{ scale: 1 }], easing: motion.out },
}).duration(motion.base);

export function SeanceCard({ liens, isPending, inscrit, isReady, cible, phase, isDone, isBusy, onCheck, onOpen, onLink }: Props) {
  if (!liens.length) {
    return (
      <Card elevated style={s.card}>
        <Top
          icon={isPending ? 'hourglass-outline' : 'link-outline'}
          title={isPending ? 'Rattachement en attente' : 'Rattache ton compte à ta licence'}
        />
        <Text style={txt.sub}>
          {isPending
            ? 'Le bureau du club doit valider ta demande. Tu pourras ensuite pointer ta présence en un geste.'
            : 'Indique qui tu es (et tes enfants licenciés) pour pointer ta présence à l’entraînement.'}
        </Text>
        <Btn
          label={isPending ? 'Voir mes rattachements' : 'Rattacher ma licence'}
          icon={isPending ? 'eye-outline' : 'link'}
          variant={isPending ? 'secondary' : 'primary'}
          size="lg"
          onPress={onLink}
        />
      </Card>
    );
  }

  if (!isReady) return null;

  if (!cible || !phase) {
    return (
      <Card elevated style={s.card}>
        <Top
          icon={inscrit ? 'calendar-clear-outline' : 'people-outline'}
          title={inscrit ? 'Pas d’entraînement prévu' : 'Pas encore dans un groupe'}
          t="muted"
        />
        <Text style={txt.sub}>
          {inscrit
            ? 'Aucune séance dans les deux prochaines semaines.'
            : 'Le bureau du club t’inscrit dans ton groupe d’entraînement ; tes séances apparaîtront ici.'}
        </Text>
      </Card>
    );
  }

  const isMany = cible.mes.length > 1;
  const today = isToday(cible);
  const [icon, title, t]: [IconName, string, Tone] =
    phase === 'annulee'
      ? ['close-circle-outline', 'Entraînement annulé', 'danger']
      : isDone
        ? ['checkmark-circle', isMany ? 'Présences validées' : 'Présence validée', 'success']
        : phase === 'ouvert'
          ? ['finger-print', 'Prêt pour l’entraînement ?', 'primary']
          : ['calendar-outline', today ? 'Entraînement aujourd’hui' : 'Prochain entraînement', 'primary'];
  const hasNoAnswer = cible.mes.some(m => !m.statut);

  return (
    <Card elevated style={[s.card, isDone && s.done]} onPress={() => onOpen(cible.id)}>
      <Top icon={icon} title={title} t={t} caption={dayLabel(seanceDay(cible))} />
      <Text style={[txt.body, txt.num]} numberOfLines={1}>
        {seanceNom(cible)} · {horaire(cible)}
        {cible.lieu ? <Text style={txt.sub}> · {cible.lieu}</Text> : null}
      </Text>
      {phase === 'annulee' && !!cible.motif_annulation && <Text style={txt.sub}>{cible.motif_annulation}</Text>}
      <View style={[gs.row, s.who]}>
        <Avatar name={isMany ? `${cible.mes.length}` : `${cible.mes[0].prenom} ${cible.mes[0].nom}`} size={36} />
        <View style={[gs.fill, s.names]}>
          {cible.mes.map(m => (
            <Text key={m.joueur_id} style={txt.sub} numberOfLines={1}>
              <Text style={s.name}>{m.prenom}</Text>
              {m.statut ? ` · ${STATUT[m.statut].label}` : ' · pas encore de réponse'}
            </Text>
          ))}
        </View>
      </View>
      {phase === 'ouvert' &&
        (isDone ? (
          <Animated.View entering={POP} style={[gs.row, s.ok]}>
            <Ionicons name="checkmark-circle" size={20} color={C.success} />
            <Text style={s.okTxt}>Bon entraînement !</Text>
          </Animated.View>
        ) : (
          <Btn label="Je suis là" icon="finger-print" size="lg" isLoad={isBusy} onPress={onCheck} />
        ))}
      {phase === 'avant' && (
        <>
          {today && !!cible.ouvre && (
            <Text style={[txt.sub, txt.num]}>« Je suis là » s’ouvre à {hhmm(new Date(cible.ouvre))}.</Text>
          )}
          <Btn
            label={hasNoAnswer ? 'Prévenir d’une absence' : 'Voir la séance'}
            icon={hasNoAnswer ? 'mail-outline' : 'chevron-forward'}
            variant="secondary"
            onPress={() => onOpen(cible.id)}
          />
        </>
      )}
    </Card>
  );
}

type TopProps = { icon: IconName; title: string; t?: Tone; caption?: string };

function Top({ icon, title, t = 'primary', caption = dayLabel(new Date()) }: TopProps) {
  const { fg, bg } = tone[t];
  return (
    <View style={[gs.row, s.top]}>
      <View style={[s.icon, { backgroundColor: bg }]}>
        <Ionicons name={icon} size={26} color={fg} />
      </View>
      <View style={gs.fill}>
        <Text style={[txt.caption, { color: fg }]}>{caption}</Text>
        <Text style={txt.h2}>{title}</Text>
      </View>
    </View>
  );
}

const s = StyleSheet.create({
  card: { gap: sp.md },
  done: { borderColor: C.success },
  top: { gap: sp.md },
  icon: { width: 48, height: 48, borderRadius: rad.md, alignItems: 'center', justifyContent: 'center' },
  who: { gap: sp.md },
  names: { gap: sp.xxs },
  name: { color: C.textMain, fontWeight: '700' },
  ok: { height: 56, justifyContent: 'center', gap: sp.sm, borderRadius: rad.md, backgroundColor: C.successMuted },
  okTxt: { color: C.success, fontSize: 15, fontWeight: '700' },
});
