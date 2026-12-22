import { useRouter } from 'expo-router';
import { ReactNode } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { IconBtn } from '@/components/ui/Btn';
import { gs, sp, txt } from '@/constants/theme';
import { useHome } from '@/hooks/useSession';

type Props = {
  title: string;
  sub?: ReactNode;
  back?: boolean;
  onBack?: () => void;
  right?: ReactNode;
  children?: ReactNode;
};

export function Header({ title, sub, back, onBack, right, children }: Props) {
  const router = useRouter();
  const home = useHome();
  // Opened from a shared link: nothing to go back to, the way out is the home page.
  const isBack = !!onBack || router.canGoBack();
  const leave = onBack ?? (() => (isBack ? router.back() : router.replace(home)));

  return (
    <View style={s.wrap}>
      <View style={[gs.row, s.top]}>
        {back && <IconBtn icon={isBack ? 'chevron-back' : 'home-outline'} onPress={leave} label={isBack ? 'Retour' : 'Accueil'} />}
        <View style={gs.fill}>
          <Text style={txt.h1} numberOfLines={1} accessibilityRole="header">
            {title}
          </Text>
          {typeof sub === 'string' ? (
            <Text style={[txt.sub, txt.num]} numberOfLines={1}>
              {sub}
            </Text>
          ) : (
            sub
          )}
        </View>
        {!!right && <View style={[gs.row, s.right]}>{right}</View>}
      </View>
      {children}
    </View>
  );
}

const s = StyleSheet.create({
  wrap: { paddingHorizontal: sp.lg, paddingTop: sp.sm, paddingBottom: sp.md, gap: sp.md },
  top: { gap: sp.md, minHeight: 52 },
  right: { gap: sp.sm },
});
