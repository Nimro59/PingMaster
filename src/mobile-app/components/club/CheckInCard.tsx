import { Ionicons } from '@expo/vector-icons';
import { StyleSheet, Text, View } from 'react-native';
import Animated, { Keyframe } from 'react-native-reanimated';
import { Avatar } from '@/components/ui/Avatar';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { C, gs, motion, rad, sp, tone, txt } from '@/constants/theme';
import type { IconName, Lien } from '@/types';
import { dayLabel } from '@/utils/fmt';

type Props = {
  liens: Lien[];
  nbDone: number;
  isPending: boolean;
  onPress: () => void;
  onLink: () => void;
};

const POP = new Keyframe({
  0: { opacity: 0, transform: [{ scale: 0.9 }] },
  100: { opacity: 1, transform: [{ scale: 1 }], easing: motion.out },
}).duration(motion.base);

const fullName = (l: Lien) => `${l.prenom} ${l.nom}`;

export function CheckInCard({ liens, nbDone, isPending, onPress, onLink }: Props) {
  const n = liens.length;

  if (!n) {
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

  const isDone = nbDone >= n;
  const isMany = n > 1;

  return (
    <Card elevated style={[s.card, isDone && s.done]}>
      <Top
        icon={isDone ? 'checkmark-circle' : 'finger-print'}
        title={isDone ? (isMany ? 'Présences validées' : 'Présence validée') : 'Prêt pour l’entraînement ?'}
        isDone={isDone}
      />
      <View style={[gs.row, s.who]}>
        <Avatar name={isMany ? `${n}` : fullName(liens[0])} size={36} />
        <View style={gs.fill}>
          <Text style={txt.body} numberOfLines={1}>
            {isMany ? liens.map(l => l.prenom).join(', ') : fullName(liens[0])}
          </Text>
          <Text style={[txt.sub, txt.num]}>
            {isMany ? `${nbDone}/${n} pointés aujourd’hui` : liens[0].lien === 'moi' ? 'Ta licence' : 'Ton enfant'}
          </Text>
        </View>
      </View>
      {isDone ? (
        <Animated.View entering={POP} style={[gs.row, s.ok]}>
          <Ionicons name="checkmark-circle" size={20} color={C.success} />
          <Text style={s.okTxt}>Bon entraînement !</Text>
        </Animated.View>
      ) : (
        <Btn label="Je suis là" icon="finger-print" size="lg" onPress={onPress} />
      )}
    </Card>
  );
}

function Top({ icon, title, isDone }: { icon: IconName; title: string; isDone?: boolean }) {
  const { fg, bg } = tone[isDone ? 'success' : 'primary'];
  return (
    <View style={[gs.row, s.top]}>
      <View style={[s.icon, { backgroundColor: bg }]}>
        <Ionicons name={icon} size={26} color={fg} />
      </View>
      <View style={gs.fill}>
        <Text style={[txt.caption, { color: fg }]}>{dayLabel(new Date())}</Text>
        <Text style={txt.h2}>{title}</Text>
      </View>
    </View>
  );
}

const s = StyleSheet.create({
  card: { gap: sp.lg },
  done: { borderColor: C.success },
  top: { gap: sp.md },
  icon: { width: 48, height: 48, borderRadius: rad.md, alignItems: 'center', justifyContent: 'center' },
  who: { gap: sp.md },
  ok: { height: 56, justifyContent: 'center', gap: sp.sm, borderRadius: rad.md, backgroundColor: C.successMuted },
  okTxt: { color: C.success, fontSize: 15, fontWeight: '700' },
});
