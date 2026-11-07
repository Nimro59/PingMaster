import { ReactNode } from 'react';
import { Btn } from '@/components/ui/Btn';
import { Empty, Loader } from '@/components/ui/Empty';

type Props = {
  isReady: boolean;
  err: string | null;
  isLoad?: boolean;
  onRetry: () => void;
  empty: ReactNode;
};

export function LoadState({ isReady, err, isLoad, onRetry, empty }: Props) {
  if (!isReady) return <Loader />;
  if (!err) return <>{empty}</>;
  return (
    <Empty
      icon="cloud-offline-outline"
      title="Chargement impossible"
      sub={err}
      action={<Btn label="Réessayer" icon="refresh" variant="secondary" isLoad={isLoad} onPress={onRetry} />}
    />
  );
}
