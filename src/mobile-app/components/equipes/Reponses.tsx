import { StyleSheet, Text, View } from 'react-native';
import { DispoTiles } from '@/components/equipes/DispoTiles';
import { Btn } from '@/components/ui/Btn';
import { C, gs, sp, txt } from '@/constants/theme';
import type { Dispo, MaConvoc, MaRencontre } from '@/types';

type DispoProps = { mes: MaRencontre['mes']; busy: number | null; onDispo: (joueurId: number, statut: Dispo) => void };

// Availability of my players for a match, in one tap each.
export function DispoReponses({ mes, busy, onDispo }: DispoProps) {
  return mes.map(m => (
    <View key={m.joueur_id} style={s.who}>
      {mes.length > 1 && <Text style={txt.body}>{m.prenom}</Text>}
      <DispoTiles
        value={m.dispo}
        label={`Disponibilité de ${m.prenom}`}
        isBusy={busy !== null}
        onPick={d => m.dispo !== d && onDispo(m.joueur_id, d)}
      />
    </View>
  ));
}

type ConvocProps = { mes: MaConvoc[]; busy: number | null; onAnswer: (joueurId: number, statut: 'confirme' | 'decline') => void };

const DIT: Record<MaConvoc['statut'], (nom: string | null) => string> = {
  convoque: nom => (nom ? `${nom} est dans l’équipe` : 'Tu es dans l’équipe'),
  confirme: nom => (nom ? `${nom} sera là` : 'Tu as confirmé ta présence'),
  decline: nom => (nom ? `${nom} ne vient pas` : 'Tu as dit que tu ne pouvais pas venir'),
};

// Answer to a call-up: confirm, or warn the captain.
export function ConvocReponses({ mes, busy, onAnswer }: ConvocProps) {
  return mes.map(m => (
    <View key={m.joueur_id} style={s.who}>
      <Text style={[txt.body, m.statut === 'confirme' && s.oui, m.statut === 'decline' && s.non]}>
        {DIT[m.statut](mes.length > 1 ? m.prenom : null)}
      </Text>
      <View style={[gs.row, s.acts]}>
        {m.statut !== 'confirme' && (
          <Btn
            label={m.statut === 'decline' ? 'Finalement, présent' : 'Je serai là'}
            size="sm"
            isLoad={busy === m.joueur_id}
            onPress={() => onAnswer(m.joueur_id, 'confirme')}
            style={gs.fill}
          />
        )}
        {m.statut !== 'decline' && (
          <Btn
            label="Je ne peux pas"
            size="sm"
            variant="secondary"
            onPress={() => onAnswer(m.joueur_id, 'decline')}
            style={gs.fill}
          />
        )}
      </View>
    </View>
  ));
}

const s = StyleSheet.create({
  who: { gap: sp.sm },
  acts: { gap: sp.sm },
  oui: { color: C.success },
  non: { color: C.danger },
});
