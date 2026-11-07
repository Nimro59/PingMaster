import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { TILE } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Screen } from '@/components/ui/Screen';
import { gs, rad, sp, tone, txt, type Tone } from '@/constants/theme';
import { useSession } from '@/hooks/useSession';
import type { IconName } from '@/types';

type Part = { icon: IconName; t: Tone; title: string; items: string[] };

const parts = (ofClub: string): Part[] => [
  {
    icon: 'document-text-outline',
    t: 'primary',
    title: 'Données collectées',
    items: [
      'Ton compte : e-mail, prénom, nom et mot de passe. Le mot de passe n’est jamais stocké en clair, seule une empreinte chiffrée est conservée.',
      'Les dates d’inscription, d’acceptation de cette politique et de dernière connexion.',
      'Tes rattachements aux licenciés du club (toi, tes enfants) et leur statut.',
      'Les présences aux entraînements pointées pour toi ou tes enfants.',
      'Les messages de la discussion et les annonces publiées.',
      'Les scores et résultats des tournois internes.',
      'Les fiches des licenciés (nom, prénom, n° de licence, points, catégorie) sont tenues par le bureau du club.',
    ],
  },
  {
    icon: 'flag-outline',
    t: 'accent',
    title: 'À quoi elles servent',
    items: [
      'Organiser la vie du club : entraînements, compétitions et tournois internes.',
      'Communiquer entre membres : annonces, agenda et discussion.',
      'Suivre l’assiduité et les résultats sportifs.',
      'Aucune utilisation commerciale, aucune publicité, aucun profilage.',
    ],
  },
  {
    icon: 'scale-outline',
    t: 'muted',
    title: 'Base légale',
    items: [
      'Ton adhésion au club et l’intérêt légitime du club à organiser ses activités.',
      'Ton consentement, donné à l’inscription. Tu peux le retirer à tout moment en supprimant ton compte.',
    ],
  },
  {
    icon: 'eye-outline',
    t: 'success',
    title: 'Qui peut les voir',
    items: [
      `Les membres connectés ${ofClub} voient les noms, les points, l’assiduité, les annonces, les messages et les résultats de tournoi.`,
      'Ton e-mail et tes rattachements ne sont visibles que par le bureau et l’administrateur, pour la gestion du club.',
      'L’application est fermée : il faut un compte et le code du club pour y entrer.',
    ],
  },
  {
    icon: 'server-outline',
    t: 'primary',
    title: 'Hébergement',
    items: [
      'Les données sont stockées chez les hébergeurs techniques de l’API et de la base de données de l’application.',
      'Elles ne sont ni vendues, ni louées, ni utilisées pour de la publicité.',
      'Sur ton téléphone, l’application ne garde que ton jeton de connexion, dans le stockage sécurisé de l’appareil.',
    ],
  },
  {
    icon: 'time-outline',
    t: 'live',
    title: 'Durée de conservation',
    items: [
      'Tes données sont conservées tant que ton compte existe.',
      'Tu peux supprimer ton compte immédiatement depuis Mon compte : ton compte et tes rattachements sont effacés ; tes messages et annonces restent visibles, signés « Ancien membre ».',
      'Les fiches de licenciés et les résultats sportifs restent gérés par le club.',
    ],
  },
  {
    icon: 'people-outline',
    t: 'accent',
    title: 'Mineurs',
    items: [
      'Les comptes des jeunes licenciés sont gérés par un parent, rattaché à l’enfant après validation du bureau.',
      'Aucune photo d’un mineur n’est publiée sans l’autorisation de ses parents.',
    ],
  },
  {
    icon: 'hand-left-outline',
    t: 'success',
    title: 'Tes droits',
    items: [
      'Accès et rectification : ton profil est consultable et modifiable dans Mon compte.',
      'Suppression : Mon compte, puis « Supprimer mon compte ». Elle est immédiate.',
      `Pour toute autre demande (copie de tes données, opposition, question) : contacte le bureau ${ofClub} ou l’administrateur de l’application.`,
      'Tu peux aussi adresser une réclamation à la CNIL (cnil.fr).',
    ],
  },
];

export default function ConfidentialiteScreen() {
  const router = useRouter();
  const { club, isAuth } = useSession();
  const ofClub = club ? `de ${club.nom}` : 'du club';

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back caption="Tes données" title="Confidentialité" />
      <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false}>
        <Text style={[txt.sub, txt.para, s.intro]}>
          PingMaster est l’application interne {ofClub}. Cette page explique quelles données sont utilisées, pourquoi, et
          comment exercer tes droits.
        </Text>
        {parts(ofClub).map(p => (
          <PartCard key={p.title} p={p} />
        ))}
        {isAuth && (
          <Btn
            label="Gérer mon compte"
            icon="person-circle-outline"
            variant="secondary"
            onPress={() => router.dismissTo('/compte')}
          />
        )}
      </ScrollView>
    </Screen>
  );
}

function PartCard({ p }: { p: Part }) {
  const { fg, bg } = tone[p.t];
  return (
    <Card style={s.card}>
      <View style={[gs.row, s.head]}>
        <View style={[gs.center, s.tile, { backgroundColor: bg }]}>
          <Ionicons name={p.icon} size={18} color={fg} />
        </View>
        <Text style={[txt.h2, gs.fill]} accessibilityRole="header">
          {p.title}
        </Text>
      </View>
      {p.items.map(item => (
        <View key={item} style={[gs.row, s.item]}>
          <View style={[s.dot, { backgroundColor: fg }]} />
          <Text style={[txt.sub, txt.para, s.line]}>{item}</Text>
        </View>
      ))}
    </Card>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl, gap: sp.lg },
  intro: { marginHorizontal: sp.xs },
  card: { gap: sp.md },
  head: { gap: sp.md },
  tile: { width: TILE, height: TILE, borderRadius: rad.sm },
  item: { gap: sp.sm, alignItems: 'flex-start' },
  dot: { width: 6, height: 6, borderRadius: rad.full, marginTop: 7 },
  line: { flex: 1 },
});
