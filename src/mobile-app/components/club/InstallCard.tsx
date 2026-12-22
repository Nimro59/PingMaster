import { useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { InviteCard } from '@/components/club/InviteCard';
import { isLater, setLater } from '@/utils/later';
import { isAndroidWeb, isIos, isStandalone } from '@/utils/web';

const LATER = 'pm_installer_plus_tard';

// Web version opened in a phone's browser tab. On the iPhone, the home screen app keeps its own storage:
// installing before logging in avoids a second login.
export function InstallCard({ canHide = true }: { canHide?: boolean }) {
  const router = useRouter();
  const [isHidden, setHidden] = useState(canHide);
  const isShown = !isStandalone && (isIos || isAndroidWeb);

  useEffect(() => {
    if (isShown && canHide) isLater(LATER).then(setHidden);
  }, [isShown, canHide]);

  if (!isShown || isHidden) return null;

  const later = () => {
    setHidden(true);
    setLater(LATER);
  };

  return (
    <InviteCard
      icon={isIos ? 'phone-portrait-outline' : 'logo-android'}
      title={isIos ? 'Ajoute PingMaster à ton iPhone' : 'Installe l’application Android'}
      text={
        isIos
          ? 'Dans Safari : bouton Partager, puis « Sur l’écran d’accueil ». L’app s’ouvre alors en plein écran, avec les notifications.'
          : 'Plus rapide qu’un onglet du navigateur, avec les notifications du club.'
      }
      action="Comment faire"
      onAction={() => router.push('/installer')}
      onLater={canHide ? later : undefined}
    />
  );
}
