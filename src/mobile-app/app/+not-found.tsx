import { useRouter } from 'expo-router';
import { Btn } from '@/components/ui/Btn';
import { Empty } from '@/components/ui/Empty';
import { Screen } from '@/components/ui/Screen';
import { useHome } from '@/hooks/useSession';

export default function NotFoundScreen() {
  const router = useRouter();
  const home = useHome();
  return (
    <Screen edges={['top', 'bottom']}>
      <Empty
        icon="help-outline"
        title="Page introuvable"
        sub="Le lien est incomplet, ou la page a changé d’adresse."
        action={<Btn label="Aller à l’accueil" onPress={() => router.replace(home)} />}
      />
    </Screen>
  );
}
