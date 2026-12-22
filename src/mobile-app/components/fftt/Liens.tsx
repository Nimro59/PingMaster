import { useRouter, type Href } from 'expo-router';
import { StyleSheet, View } from 'react-native';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { ChipBar } from '@/components/ui/Chip';
import { WEB_URL } from '@/constants/config';
import { gs, sp } from '@/constants/theme';
import type { IconName } from '@/types';
import { shareLink } from '@/utils/ask';

type Page = 'joueurs' | 'equipes' | 'criterium' | 'club';

const PAGES: { key: Page; href: Href; label: string; icon: IconName }[] = [
  { key: 'joueurs', href: '/public/joueurs', label: 'Joueurs', icon: 'people-outline' },
  { key: 'equipes', href: '/public/equipes', label: 'Équipes', icon: 'people-circle-outline' },
  { key: 'criterium', href: '/public/criterium', label: 'Critérium', icon: 'ribbon-outline' },
  { key: 'club', href: '/public/club', label: 'Club en chiffres', icon: 'pie-chart-outline' },
];

// The club's public FFTT pages, from one to the others.
export function LiensFFTT({ sauf, isCenter }: { sauf?: Page; isCenter?: boolean }) {
  const router = useRouter();
  const links = PAGES.filter(p => p.key !== sauf).map(p => (
    <Btn key={p.key} label={p.label} icon={p.icon} variant="secondary" size="sm" onPress={() => router.push(p.href)} />
  ));
  return isCenter ? <View style={[gs.row, s.center]}>{links}</View> : <ChipBar>{links}</ChipBar>;
}

// These pages open without an account: the web address works for anyone who receives it.
export function PartageBtn({ path, title }: { path: string; title: string }) {
  return (
    <IconBtn icon="share-social-outline" label="Partager cette page" onPress={() => shareLink(title, `${WEB_URL}${path}`)} />
  );
}

const s = StyleSheet.create({
  center: { gap: sp.sm, flexWrap: 'wrap', justifyContent: 'center' },
});
