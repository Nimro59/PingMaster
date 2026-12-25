import { Ionicons } from '@expo/vector-icons';
import { useRouter, type Href } from 'expo-router';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Avatar } from '@/components/ui/Avatar';
import { Grid } from '@/components/ui/Grid';
import { Group, List, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Screen } from '@/components/ui/Screen';
import { C, gs, sp, txt } from '@/constants/theme';
import { useSession } from '@/hooks/useSession';
import type { IconName, Role } from '@/types';
import { roleLabel } from '@/utils/roles';

type Entry = { icon: IconName; label: string; to: Href };

const CLUB: Entry[] = [
  { icon: 'chatbubbles-outline', label: 'Discussion', to: '/chat' },
  { icon: 'megaphone-outline', label: 'Annonces', to: '/actus' },
  { icon: 'calendar-outline', label: 'Agenda', to: '/agenda' },
  { icon: 'hand-left-outline', label: 'Qui fait quoi', to: '/entraide' },
  { icon: 'call-outline', label: 'Annuaire', to: '/annuaire' },
  { icon: 'checkbox-outline', label: 'Sondages', to: '/sondages' },
  { icon: 'folder-open-outline', label: 'Documents', to: '/documents' },
  { icon: 'construct-outline', label: 'Matériel et salle', to: '/signalements' },
  { icon: 'shirt-outline', label: 'Tenues', to: '/tenues' },
  { icon: 'pie-chart-outline', label: 'Le club en chiffres', to: '/public/club' },
];

const JEU: Entry[] = [
  { icon: 'easel-outline', label: 'Exercices', to: '/exercices' },
  { icon: 'book-outline', label: 'Mon carnet', to: '/carnet' },
  { icon: 'git-compare-outline', label: 'Prévoir un match', to: '/public/duel' },
  { icon: 'radio-outline', label: 'Score en direct', to: '/scoreboard' },
  { icon: 'videocam-outline', label: 'Analyse vidéo', to: '/analyse' },
  { icon: 'trophy-outline', label: 'Tournois', to: '/tournoi' },
  { icon: 'ribbon-outline', label: 'Critérium', to: '/public/criterium' },
  { icon: 'podium-outline', label: 'Joueurs du club', to: '/public/joueurs' },
];

const GESTION: (Entry & { sub: string; min: Role })[] = [
  { icon: 'stats-chart-outline', label: 'Présences', sub: 'Taux et motifs, par joueur et par groupe', to: '/assiduite', min: 'entraineur' },
  { icon: 'time-outline', label: 'Groupes et créneaux', sub: 'Joueurs, horaires, vacances', to: '/groupes', min: 'bureau' },
  { icon: 'people-circle-outline', label: 'Championnat', sub: 'Équipes, calendrier, règles, officiels', to: '/championnat', min: 'bureau' },
  { icon: 'document-text-outline', label: 'Suivi administratif', sub: 'Dossiers d’inscription, droit à l’image', to: '/dossiers', min: 'bureau' },
  { icon: 'walk-outline', label: 'Visiteurs', sub: 'Ils viennent essayer, page à partager', to: '/essais', min: 'entraineur' },
  { icon: 'calendar-number-outline', label: 'Saison prochaine', sub: 'Qui reprend, en loisir ou en équipe', to: '/saison', min: 'bureau' },
  { icon: 'pie-chart-outline', label: 'Bilan de saison', sub: 'Les chiffres du club, pour l’assemblée', to: '/bilan', min: 'bureau' },
  { icon: 'key-outline', label: 'Administration', sub: 'Licenciés, rattachements, données de la FFTT', to: '/admin', min: 'bureau' },
];

export default function MenuScreen() {
  const router = useRouter();
  const { moi, club, can } = useSession();
  const tiles = (list: Entry[]) => list.map(e => ({ icon: e.icon, label: e.label, onPress: () => router.push(e.to) }));
  const gestion = GESTION.filter(e => can(e.min));

  return (
    <Screen>
      <Header title="Menu" />
      <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false}>
        <List isFull>
          <Pressable
            onPress={() => router.push('/compte')}
            accessibilityRole="button"
            style={({ pressed }) => [gs.row, s.moi, pressed && s.pressed]}
          >
            <Avatar name={moi && `${moi.prenom} ${moi.nom}`} size={52} />
            <View style={gs.fill}>
              <Text style={txt.h2} numberOfLines={1}>
                {moi?.prenom} {moi?.nom}
              </Text>
              <Text style={txt.sub} numberOfLines={1}>
                {moi && moi.role !== 'membre' ? `${roleLabel[moi.role]}, ${club?.nom ?? ''}` : club?.nom}
              </Text>
            </View>
            <Ionicons name="chevron-forward" size={18} color={C.textMuted} />
          </Pressable>
          <Row
            icon="settings-outline"
            label="Réglages"
            sub="Notifications, mot de passe, mise à jour"
            onPress={() => router.push('/reglages')}
          />
        </List>

        <Section title="La vie du club">
          <Grid tiles={tiles(CLUB)} />
        </Section>

        <Section title="Jouer">
          <Grid tiles={tiles(JEU)} />
        </Section>

        {gestion.length > 0 && (
          <Group title="Gérer le club">
            {gestion.map(e => (
              <Row key={e.label} icon={e.icon} label={e.label} sub={e.sub} onPress={() => router.push(e.to)} />
            ))}
          </Group>
        )}

        <Group title="L’application">
          <Row icon="sparkles-outline" label="Nouveautés" sub="Ce qui a changé à chaque mise à jour" onPress={() => router.push('/nouveautes')} />
          <Row
            icon="phone-portrait-outline"
            label="Installer sur un autre appareil"
            sub="Android, iPhone ou ordinateur, et le lien à partager"
            onPress={() => router.push('/installer')}
          />
        </Group>
      </ScrollView>
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl, gap: sp.xl },
  moi: { gap: sp.md, padding: sp.lg },
  pressed: { backgroundColor: C.bgElevated },
});
