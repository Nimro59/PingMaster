import { useRouter } from 'expo-router';
import { Group, Row } from '@/components/ui/Group';
import { useCarnet } from '@/hooks/useCarnet';
import type { CarnetFiche } from '@/utils/carnet';
import { colle } from '@/utils/fmt';
import { jeuLabel } from '@/utils/jeu';

const MAX = 110;

const court = (t: string) => {
  const x = t.replace(/\s+/g, ' ');
  return x.length > MAX ? `${x.slice(0, MAX).trimEnd()}…` : x;
};

// « Main gauche, attaque : « ses services courts » »
export const extrait = (f: CarnetFiche) => {
  const jeu = jeuLabel(f);
  const note = f.notes[0] && colle(`« ${court(f.notes[0].texte)} »`);
  const tete = jeu && jeu[0].toUpperCase() + jeu.slice(1);
  return [tete, note].filter(Boolean).join(' : ') || 'Aucune note';
};

// On the pages where an opponent shows up: what I had written about him, or about players of his club. Nothing without an account.
export function CarnetExtrait({ nom, club }: { nom?: string; club?: string }) {
  const router = useRouter();
  const { isOn, isReady, find, duClub } = useCarnet();
  if (!isOn || !isReady) return null;
  const f = nom ? find(nom) : undefined;
  const fiches = nom ? (f ? [f] : []) : club ? duClub(club) : [];
  if (!fiches.length && !nom) return null;

  return (
    <Group title="Dans ton carnet" isFull>
      {fiches.map(x => (
        <Row key={x.id} label={x.nom} sub={extrait(x)} onPress={() => router.push({ pathname: '/carnet/[id]', params: { id: x.id } })} />
      ))}
      {!!nom && !f && (
        <Row
          label={`Noter ce que tu sais de ${nom}`}
          sub="Pour toi seul, sur cet appareil"
          onPress={() => router.push({ pathname: '/carnet/[id]', params: { id: 'nouveau', nom } })}
        />
      )}
    </Group>
  );
}
