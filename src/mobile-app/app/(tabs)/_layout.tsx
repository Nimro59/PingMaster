import { Ionicons } from '@expo/vector-icons';
import { Tabs } from 'expo-router';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { HapticTab } from '@/components/haptic-tab';
import { C } from '@/constants/theme';
import type { IconName } from '@/types';
import { isWeb } from '@/utils/web';

// The web clips a tab label to its box, where Android lets it overflow: a little more room there.
const EXTRA = isWeb ? 6 : 0;

const TABS: { name: string; title: string; icon: IconName; on: IconName }[] = [
  { name: 'index', title: 'Accueil', icon: 'home-outline', on: 'home' },
  { name: 'seances', title: 'Séances', icon: 'fitness-outline', on: 'fitness' },
  { name: 'equipes', title: 'Équipes', icon: 'people-circle-outline', on: 'people-circle' },
  { name: 'stats', title: 'Stats', icon: 'stats-chart-outline', on: 'stats-chart' },
  { name: 'settings', title: 'Réglages', icon: 'settings-outline', on: 'settings' },
];

export default function TabLayout() {
  const { bottom } = useSafeAreaInsets();
  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarButton: HapticTab,
        tabBarHideOnKeyboard: true,
        tabBarActiveTintColor: C.primary,
        tabBarInactiveTintColor: C.textMuted,
        tabBarLabelStyle: { fontSize: 11, fontWeight: '600' },
        tabBarStyle: {
          backgroundColor: C.bgMain,
          borderTopColor: C.divider,
          borderTopWidth: 1,
          elevation: 0,
          height: 60 + EXTRA + bottom,
          paddingTop: 6,
          paddingBottom: bottom + 6,
        },
        sceneStyle: { backgroundColor: C.bgMain },
      }}
    >
      {TABS.map(t => (
        <Tabs.Screen
          key={t.name}
          name={t.name}
          options={{
            title: t.title,
            tabBarIcon: ({ color, focused }) => <Ionicons name={focused ? t.on : t.icon} size={22} color={color} />,
          }}
        />
      ))}
    </Tabs>
  );
}
