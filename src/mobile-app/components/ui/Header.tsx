import { useRouter } from 'expo-router';
import { ReactNode } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { IconBtn } from '@/components/ui/Btn';
import { gs, sp, txt } from '@/constants/theme';
import { useHome } from '@/hooks/useSession';

const LONG = 16; // letters that fit on one line beside two buttons

type Props = {
  title: string;
  sub?: ReactNode;
  back?: boolean;
  onBack?: () => void;
  // Touching the title opens what it names: a conversation, whose name can be long (« Ouroux 4 – TT LA PRAIRIE 1 »).
  onTitle?: () => void;
  right?: ReactNode;
  children?: ReactNode;
};

export function Header({ title, sub, back, onBack, onTitle, right, children }: Props) {
  const router = useRouter();
  const home = useHome();
  // Opened from a shared link: nothing to go back to, the way out is the home page.
  const isBack = !!onBack || router.canGoBack();
  const leave = onBack ?? (() => (isBack ? router.back() : router.replace(home)));

  return (
    <View style={s.wrap}>
      <View style={[gs.row, s.top]}>
        {back && <IconBtn icon={isBack ? 'chevron-back' : 'home-outline'} onPress={leave} label={isBack ? 'Retour' : 'Accueil'} />}
        <Pressable style={gs.fill} onPress={onTitle} disabled={!onTitle}>
          <Text style={onTitle && title.length > LONG ? txt.h2 : txt.h1} numberOfLines={onTitle ? 2 : 1} accessibilityRole="header">
            {title}
          </Text>
          {typeof sub === 'string' ? (
            <Text style={[txt.sub, txt.num]} numberOfLines={1}>
              {sub}
            </Text>
          ) : (
            sub
          )}
        </Pressable>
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
