import { Ionicons } from '@expo/vector-icons';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import Animated, { Keyframe } from 'react-native-reanimated';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { DateTile } from '@/components/ui/DateTile';
import { C, gs, motion, rad, sp, tone, txt } from '@/constants/theme';
import { horaire, isToday, seanceDay, seanceNom, STATUT, type Phase } from '@/hooks/useSeances';
import type { Lien, Seance } from '@/types';
import { hhmm } from '@/utils/fmt';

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

export const seanceTitre = (s: Seance | null, phase: Phase | null) => {
  if (!s) return 'Entraînement';
  if (phase === 'annulee') return 'Entraînement annulé';
  return isToday(s) ? 'Entraînement aujourd’hui' : 'Prochain entraînement';
};

export function SeanceCard({ liens, isPending, inscrit, isReady, cible, phase, isDone, isBusy, onCheck, onOpen, onLink }: Props) {
  if (!liens.length) {
    return (
      <Card style={s.card}>
        <Text style={txt.h3}>{isPending ? 'Rattachement en attente' : 'Rattache ton compte à ta licence'}</Text>
        <Text style={[txt.sub, txt.para]}>
          {isPending
            ? 'Le bureau du club doit valider ta demande. Tu pourras ensuite pointer ta présence en un geste.'
            : 'Indique qui tu es, et tes enfants licenciés, pour pointer les présences et donner les disponibilités.'}
        </Text>
        <Btn
          label={isPending ? 'Voir mes rattachements' : 'Rattacher ma licence'}
          variant={isPending ? 'secondary' : 'primary'}
          onPress={onLink}
        />
      </Card>
    );
  }

  if (!isReady) return null;

  if (!cible || !phase) {
    return (
      <Card>
        <Text style={[txt.sub, txt.para]}>
          {inscrit
            ? 'Aucune séance dans les deux prochaines semaines.'
            : 'Le bureau du club t’inscrit dans ton groupe d’entraînement ; tes séances apparaîtront ici.'}
        </Text>
      </Card>
    );
  }

  const isMany = cible.mes.length > 1;
  const hasNoAnswer = cible.mes.some(m => !m.statut);

  return (
    <Card pad={sp.md} elevated={phase === 'ouvert' && !isDone} style={s.card}>
      <Pressable
        onPress={() => onOpen(cible.id)}
        accessibilityRole="button"
        style={({ pressed }) => [gs.row, s.top, pressed && s.pressed]}
      >
        <DateTile d={seanceDay(cible)} />
        <View style={gs.fill}>
          <Text style={txt.h3} numberOfLines={1}>
            {seanceNom(cible)}
          </Text>
          <Text style={[txt.sub, txt.num]} numberOfLines={1}>
            {[horaire(cible), cible.lieu].filter(Boolean).join(', ')}
          </Text>
          {phase === 'annulee'
            ? !!cible.motif_annulation && <Text style={[txt.sub, s.annule]}>{cible.motif_annulation}</Text>
            : cible.mes.map(m => (
                <Text key={m.joueur_id} style={[txt.sub, !!m.statut && { color: tone[STATUT[m.statut].tone].fg }]} numberOfLines={1}>
                  {isMany ? `${m.prenom} : ` : ''}
                  {m.statut ? STATUT[m.statut].label : 'Pas encore de réponse'}
                </Text>
              ))}
        </View>
        <Ionicons name="chevron-forward" size={18} color={C.textMuted} />
      </Pressable>
      {phase === 'ouvert' &&
        (isDone ? (
          <Animated.View entering={POP} style={[gs.row, s.ok]}>
            <Ionicons name="checkmark-circle" size={20} color={C.success} />
            <Text style={[txt.body, s.okTxt]}>{isMany ? 'Présences validées' : 'Présence validée'}, bon entraînement !</Text>
          </Animated.View>
        ) : (
          <Btn label="Je suis là" size="lg" isLoad={isBusy} onPress={onCheck} />
        ))}
      {phase === 'avant' && isToday(cible) && !!cible.ouvre && (
        <Text style={[txt.sub, txt.num]}>« Je suis là » s’ouvre à {hhmm(new Date(cible.ouvre))}.</Text>
      )}
      {phase === 'avant' && hasNoAnswer && (
        <Btn label="Prévenir d’une absence" size="sm" variant="secondary" onPress={() => onOpen(cible.id)} />
      )}
    </Card>
  );
}

const s = StyleSheet.create({
  card: { gap: sp.md },
  top: { gap: sp.md },
  pressed: { opacity: 0.7 },
  annule: { color: C.danger },
  ok: { height: 52, justifyContent: 'center', gap: sp.sm, borderRadius: rad.md, backgroundColor: C.successMuted },
  okTxt: { color: C.success },
});
