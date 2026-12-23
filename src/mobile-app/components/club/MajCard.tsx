import { InviteCard } from '@/components/club/InviteCard';
import { useMajPrete } from '@/hooks/useMaj';

export function MajCard() {
  const { isPrete, restart } = useMajPrete();
  if (!isPrete) return null;
  return (
    <InviteCard
      icon="sparkles-outline"
      title="Nouvelle version prête"
      text="Elle s’installe en redémarrant PingMaster : quelques secondes, rien à télécharger."
      action="Redémarrer"
      onAction={restart}
    />
  );
}
