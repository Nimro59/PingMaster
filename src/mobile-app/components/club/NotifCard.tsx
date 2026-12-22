import { useEffect, useState } from 'react';
import { InviteCard } from '@/components/club/InviteCard';
import { useActiver, usePerm } from '@/hooks/useNotifs';
import { isLater, setLater } from '@/utils/later';

const LATER = 'pm_push_plus_tard';

// Never on first launch or on the login screen: shown on the home screen while the device can still ask.
export function NotifCard() {
  const { perm, setPerm } = usePerm();
  const activer = useActiver();
  const [isHidden, setHidden] = useState(true);

  useEffect(() => {
    isLater(LATER).then(setHidden);
  }, []);

  if (perm !== 'ask' || isHidden) return null;

  return (
    <InviteCard
      icon="notifications-outline"
      title="Active les notifications"
      text="Convocations, annonces importantes, séances annulées : tu choisis ce que tu reçois."
      action="Activer"
      onAction={async () => setPerm(await activer())}
      onLater={() => {
        setHidden(true);
        setLater(LATER);
      }}
    />
  );
}
