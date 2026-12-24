import { Ionicons } from '@expo/vector-icons';
import { C } from '@/constants/theme';
import type { EtatMessage } from '@/types';

export type EtatNom = 'envoye' | 'recu' | 'lu';

// In a group, a message is received, or read, once it is by everyone.
export const etatOf = ({ lus, recus, sur }: EtatMessage): EtatNom =>
  !sur || lus + recus < sur ? 'envoye' : lus < sur ? 'recu' : 'lu';

const LABEL: Record<EtatNom, string> = { envoye: 'Envoyé', recu: 'Reçu', lu: 'Lu' };

export function etatLabel(e: EtatMessage, isDuo: boolean) {
  const nom = etatOf(e);
  if (isDuo || !e.sur || e.sur === 1) return LABEL[nom];
  if (nom === 'lu') return 'Lu par tout le monde';
  if (e.lus) return `Lu par ${e.lus} sur ${e.sur}`;
  return nom === 'recu' ? 'Reçu par tout le monde' : e.recus ? `Reçu par ${e.recus} sur ${e.sur}` : 'Envoyé';
}

// One tick: sent. Two: received. Two in blue: read.
export function Coches({ e }: { e: EtatMessage }) {
  const nom = etatOf(e);
  return (
    <Ionicons
      name={nom === 'envoye' ? 'checkmark' : 'checkmark-done'}
      size={15}
      color={nom === 'lu' ? C.primary : C.textMuted}
      accessibilityLabel={LABEL[nom]}
    />
  );
}
