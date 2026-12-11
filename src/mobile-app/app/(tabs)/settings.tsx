import { Ionicons } from '@expo/vector-icons';
import Constants from 'expo-constants';
import { useRouter } from 'expo-router';
import * as Updates from 'expo-updates';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { RoleBadge } from '@/components/club/RoleBadge';
import { Avatar } from '@/components/ui/Avatar';
import { Card } from '@/components/ui/Card';
import { Group, Row } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Screen } from '@/components/ui/Screen';
import { Toggle } from '@/components/ui/Toggle';
import { C, gs, sp, txt } from '@/constants/theme';
import { PERM_LABEL, usePerm } from '@/hooks/useNotifs';
import { useSession } from '@/hooks/useSession';
import { stamp } from '@/utils/fmt';
import { isWeb } from '@/utils/web';

const VERSION = Constants.expoConfig?.version ?? '';

// Only an update downloaded with `eas update` is dated: the bundle shipped in the APK has an id too.
// The web version is rebuilt at each push: Render gives the commit (EXPO_PUBLIC_WEB_BUILD in render.yaml).
const MAJ = isWeb
  ? `version web${process.env.EXPO_PUBLIC_WEB_BUILD ? ` · ${process.env.EXPO_PUBLIC_WEB_BUILD.slice(0, 8)}` : ''}`
  : !Updates.isEmbeddedLaunch && Updates.updateId && Updates.createdAt
    ? `${stamp(Updates.createdAt)} · ${Updates.updateId.slice(0, 8)}`
    : 'version intégrée';

export default function SettingsScreen() {
  const router = useRouter();
  const { moi, club, can } = useSession();
  const { perm } = usePerm();
  const name = moi ? `${moi.prenom} ${moi.nom}` : '';
  const toCompte = () => router.push('/compte');

  return (
    <Screen>
      <Header caption={club?.nom ?? 'Mon club'} title="Réglages" />
      <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false}>
        <Card onPress={toCompte} style={[gs.row, s.hero]}>
          <Avatar name={name} size={52} />
          <View style={[gs.fill, s.who]}>
            <Text style={txt.h2} numberOfLines={1}>
              {name}
            </Text>
            {!!club && (
              <Text style={txt.sub} numberOfLines={1}>
                {club.nom}
              </Text>
            )}
            {!!moi && <RoleBadge role={moi.role} style={s.role} />}
          </View>
          <Ionicons name="chevron-forward" size={20} color={C.textMuted} />
        </Card>

        <Group title="Compte">
          <Row
            icon="person-circle-outline"
            t="primary"
            label="Mon compte"
            sub="Profil, licences, mot de passe"
            onPress={toCompte}
          />
          <Row
            icon="shield-checkmark-outline"
            t="success"
            label="Confidentialité"
            sub="Tes données et tes droits"
            onPress={() => router.push('/confidentialite')}
          />
        </Group>

        <Group title="Préférences">
          <Row
            icon="notifications-outline"
            t="primary"
            label="Notifications"
            sub={PERM_LABEL[perm]}
            onPress={() => router.push('/notifications')}
          />
          <Row icon="moon-outline" t="accent" label="Thème sombre" right={<Toggle value disabled />} />
        </Group>

        <Group title="Outils">
          <Row
            icon="analytics-outline"
            t="live"
            label="Analyse vidéo"
            sub="Vitesse, effet et rebonds de la balle"
            onPress={() => router.push('/analyse')}
          />
          <Row
            icon="shirt-outline"
            t="accent"
            label="Tenues du club"
            sub="Actuelle et anciennes, avec ton flocage"
            onPress={() => router.push('/tenues')}
          />
          <Row
            icon="stats-chart-outline"
            t="primary"
            label="Sondages"
            sub="Date d’un repas, choix d’un créneau"
            onPress={() => router.push('/sondages')}
          />
          <Row
            icon="construct-outline"
            t="live"
            label="Matériel et salle"
            sub="Signaler un problème ; porteurs de clé"
            onPress={() => router.push('/signalements')}
          />
          <Row
            icon="radio-outline"
            t="live"
            label="Live & arbitrage"
            sub="Suivre ou diffuser un match"
            onPress={() => router.push('/scoreboard')}
          />
          <Row
            icon="chatbubbles-outline"
            t="primary"
            label="Discussion"
            sub="Canaux du club, des équipes, des parents"
            onPress={() => router.push('/chat')}
          />
          <Row
            icon="call-outline"
            t="success"
            label="Annuaire"
            sub="Numéros partagés par les membres"
            onPress={() => router.push('/annuaire')}
          />
          <Row
            icon="folder-open-outline"
            t="primary"
            label="Documents du club"
            sub="Règlement, horaires, tarifs, formulaires"
            onPress={() => router.push('/documents')}
          />
        </Group>

        {can('entraineur') && (
          <Group title="Gestion du club">
            <Row
              icon="stats-chart-outline"
              t="success"
              label="Présences"
              sub={can('bureau') ? 'Taux, motifs, export' : 'Taux et motifs d’absence'}
              onPress={() => router.push('/assiduite')}
            />
            {can('bureau') && (
              <Row
                icon="people-outline"
                t="accent"
                label="Groupes et créneaux"
                sub="Joueurs, horaires, vacances"
                onPress={() => router.push('/groupes')}
              />
            )}
            {can('bureau') && (
              <Row
                icon="people-circle-outline"
                t="primary"
                label="Championnat"
                sub="Équipes, calendrier, règles, officiels"
                onPress={() => router.push('/championnat')}
              />
            )}
            {can('bureau') && (
              <Row
                icon="document-text-outline"
                t="success"
                label="Suivi administratif"
                sub="Dossiers d’inscription, droit à l’image"
                onPress={() => router.push('/dossiers')}
              />
            )}
            {can('bureau') && (
              <Row
                icon="key-outline"
                t="live"
                label="Administration"
                sub={can('admin') ? 'Licenciés, rattachements, membres, code club' : 'Licenciés et rattachements'}
                onPress={() => router.push('/admin')}
              />
            )}
          </Group>
        )}

        <Group title="Application">
          <Row
            icon="sparkles-outline"
            t="accent"
            label="Nouveautés"
            sub="Ce qui a changé à chaque mise à jour"
            onPress={() => router.push('/nouveautes')}
          />
          <Row
            icon="phone-portrait-outline"
            t="primary"
            label="Installer sur un autre appareil"
            sub="Android, iPhone ou ordinateur ; le lien à partager"
            onPress={() => router.push('/installer')}
          />
        </Group>

        <View style={s.about}>
          <Text style={[s.foot, txt.num]}>PingMaster v{VERSION}</Text>
          <Text style={[s.foot, txt.num]}>Mise à jour : {MAJ}</Text>
        </View>
      </ScrollView>
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl, gap: sp.xl },
  hero: { gap: sp.md },
  who: { gap: sp.xxs },
  role: { marginTop: sp.xs },
  about: { gap: sp.xxs },
  foot: { color: C.textMuted, fontSize: 12, textAlign: 'center' },
});
