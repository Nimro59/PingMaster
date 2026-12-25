import { useRouter } from 'expo-router';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Fold } from '@/components/ui/Fold';
import { List, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Screen } from '@/components/ui/Screen';
import { C, gs, sp, txt } from '@/constants/theme';
import { useSession } from '@/hooks/useSession';
import { colle } from '@/utils/fmt';

type Part = { title: string; items: string[] };

const ESSENTIEL = [
  'Tes données servent à la vie du club. Ni publicité, ni revente, ni profilage.',
  'Sans compte, on ne voit que ce que la FFTT publie déjà sur les joueurs et les équipes du club, sans aucun n° de licence, et les horaires du club quand il ouvre la page « Viens essayer ».',
  'Le motif d’une absence n’est vu que de l’intéressé, de ses parents rattachés et de l’encadrement.',
  'Tu peux supprimer ton compte à tout moment, depuis Mon compte.',
];

const parts = (ofClub: string): Part[] => [
  {
    title: 'Données collectées',
    items: [
      'Ton compte : e-mail, prénom, nom et mot de passe. Le mot de passe n’est jamais stocké en clair, seule une empreinte chiffrée est conservée.',
      'Les dates d’inscription, d’acceptation de cette politique et de dernière connexion.',
      'Tes rattachements aux licenciés du club (toi, tes enfants) et leur statut.',
      'Ton groupe d’entraînement et celui de tes enfants, les présences aux séances et les absences prévenues avec leur motif (malade, blessure, école ou travail, indisponible, autre), sans aucun détail médical.',
      'Pour le championnat par équipes : les équipes, tes disponibilités par journée (avec les moments où tu n’es pas libre, ta voiture et le mot que tu y ajoutes), les compositions, tes réponses aux convocations, les résultats et les comptes rendus ; les voitures proposées et leurs passagers.',
      'Si tu les donnes, ta main (droite ou gauche) et ton style de jeu, ou ceux de tes enfants, pour former les doubles. Un capitaine ou le bureau peut les compléter ; tu peux les corriger ou les effacer dans Mon compte.',
      'Pour les contrôles réglementaires, le bureau peut noter qu’un joueur compte comme étranger ou qu’il est muté cette saison, jamais sa nationalité.',
      'Entre adultes du club, tes messages privés et ceux des groupes dont tu es membre, ton choix d’en recevoir et les personnes que tu as bloquées.',
      'Les messages des canaux de discussion et les annonces publiées. Pour un message : celui auquel il répond, les personnes mentionnées (@), sa photo, s’il a été épinglé, modifié ou transféré, et les emojis choisis en réaction, avec leur auteur.',
      'Le dernier message que ton application a reçu et, pour chaque conversation, le dernier que tu as lu et ton choix d’en être notifié ; la dernière annonce lue. Le signal « en train d’écrire » n’est jamais enregistré.',
      'Si tu le donnes : ton numéro de téléphone, et ton choix de figurer dans l’annuaire du club.',
      'Tes réponses aux événements de l’agenda (je viens, je ne viens pas, nombre d’accompagnants) et, avant une séance, que tu viens ou que tes enfants viennent.',
      'Les coups de main dont tu te charges pour une rencontre ou un événement, avec le mot que tu y ajoutes.',
      'Quand le bureau le demande : si tu reprends la saison prochaine, avec quelle licence, si tu veux jouer en équipe, et ton mot. De même pour tes enfants.',
      'D’un visiteur qui annonce sa venue sur la page « Viens essayer » : son prénom, s’il est enfant, ado ou adulte, la séance choisie et, s’il le veut, de quoi le joindre et un mot.',
      'Le droit à l’image de chaque licencié rattaché : autorisé ou refusé, par qui et quand (y compris un formulaire papier enregistré par le bureau).',
      'Pour le suivi administratif, le bureau note des statuts : licence, cotisation, attestation de santé, autorisation parentale. Aucun document ni détail médical n’est enregistré.',
      'Les scores des matchs diffusés en direct, effacés à l’arrêt du direct (ou après 6 h sans mise à jour).',
      'L’analyse vidéo se fait sur ton appareil : la vidéo n’est ni envoyée, ni enregistrée.',
      'Tes votes aux sondages, et les signalements de matériel que tu fais (avec ton prénom et l’initiale de ton nom).',
      'Les photos publiées dans les annonces, sur les rencontres et dans les conversations, et qui les a publiées ; l’état de la salle annoncé par un porteur de clé (qui, quand).',
      'Les scores, places et résultats des tournois internes, et le nom des invités saisi par l’organisateur. Il peut retrouver un invité par son n° de licence auprès de la FFTT : seuls son nom et ses points de départ entrent dans le tournoi, le n° n’est ni enregistré ni affiché.',
      'La liste des licenciés du club, tenue à jour d’après la FFTT ou importée par le bureau depuis le tableur du club : nom, prénom, n° de licence, sexe, catégorie, type de licence, et si la licence est en cours. Le fichier est lu au moment de l’import puis oublié : le serveur ne garde ni le fichier ni ses points, seulement un journal des mises à jour (date, auteur, nombre de lignes).',
      'Les personnes sans licence (parents, joueurs à l’essai) peuvent être ajoutées à la main par le bureau : nom, prénom, sexe et catégorie.',
      'Si tu actives les notifications : l’identifiant de notification de ton téléphone (fourni par Expo) ou, dans la version web, l’abonnement de ton navigateur (son adresse d’envoi et ses clés de chiffrement) ; sa plateforme et ses dates, ainsi que tes choix de notifications, par rôle, par sujet et par canal.',
    ],
  },
  {
    title: 'À quoi elles servent',
    items: [
      'Organiser la vie du club : entraînements, compétitions et tournois internes.',
      'Communiquer entre membres : annonces, agenda et discussion.',
      'Afficher les points, le classement et la progression publiés par la FFTT, suivre l’assiduité et les résultats sportifs.',
      'Aucune utilisation commerciale, aucune publicité, aucun profilage.',
    ],
  },
  {
    title: 'Base légale',
    items: [
      'Ton adhésion au club et l’intérêt légitime du club à organiser ses activités.',
      'Ton consentement, donné à l’inscription. Tu peux le retirer à tout moment en supprimant ton compte.',
      'Pour un visiteur, sa demande : c’est lui qui annonce sa venue, et il peut demander au club de l’effacer.',
    ],
  },
  {
    title: 'Qui peut les voir',
    items: [
      `Les membres connectés ${ofClub} voient le nom, le sexe, la catégorie, les points, le classement et la progression des joueurs du club (licenciés et personnes ajoutées par le bureau), l’assiduité des adultes, les annonces, les messages et les résultats de tournoi.`,
      'Le n° et le type de licence ne sont visibles que par le bureau, par l’intéressé et par ses parents rattachés.',
      'Ton e-mail et tes rattachements ne sont visibles que par le bureau et l’administrateur, pour la gestion du club.',
      'Pour les mentions (@), la liste des membres (prénom et nom) est visible de tous les membres connectés.',
      'Feuille de rencontre : le capitaine et le bureau peuvent télécharger une feuille déjà remplie avec le nom des joueurs alignés ; leur n° de licence n’y est écrit que pour le bureau.',
      'Championnat : les compositions publiées et les résultats sont visibles de tous les membres ; tes disponibilités et ton mot, seulement des capitaines et du bureau ; les statuts étranger et muté, la main et le style de jeu, du bureau et des capitaines ; la liste des arbitres du club, du bureau ; le covoiturage, des convoqués, de leurs parents, des conducteurs et du capitaine (le numéro d’un conducteur seulement s’il figure dans l’annuaire).',
      'Canaux : Général pour tous les membres ; le canal d’une équipe pour ses joueurs, leurs parents, le capitaine et le bureau ; Parents des jeunes pour les parents d’un mineur et l’encadrement ; Entraîneurs et Bureau pour ces seuls rôles.',
      'Discussions des matchs : celle d’une rencontre est ouverte aux joueurs de l’équipe et aux convoqués, à leurs parents, au capitaine et au bureau ; celle d’une journée, à tous les joueurs du championnat et à leurs parents, aux capitaines et au bureau.',
      'Messages privés et groupes : dans l’application, seuls leurs membres les lisent, ni le bureau ni l’administrateur n’y ont accès. Ils sont enregistrés sur le serveur du club, sans chiffrement de bout en bout. Un nouveau membre d’un groupe ne voit que ce qui s’écrit depuis son arrivée. Une personne bloquée n’en est pas informée.',
      'Envoyé, reçu, lu : l’auteur d’un message voit qui l’a reçu et qui l’a lu, parmi ceux à qui la conversation s’adresse. Tu peux couper les confirmations de lecture dans tes réglages : plus personne ne voit que tu as lu, et tu ne vois plus qui lit tes messages.',
      'Réactions : ceux qui voient un message voient aussi qui y a réagi.',
      'Agenda : le nombre de personnes attendues et les prénoms de ceux qui viennent sont visibles des membres ; la liste complète des réponses, de l’organisateur et du bureau.',
      'Annuaire : seulement si tu l’as choisi, ton prénom, ton nom, ton numéro et tes équipes sont visibles des membres connectés.',
      'Droit à l’image et dossier d’inscription : visibles du bureau, de l’intéressé et de ses parents rattachés.',
      'Sondages : un vote anonyme n’est visible de personne, pas même de l’auteur du sondage (seulement les totaux) ; sinon, les prénoms de ceux qui ont choisi chaque réponse sont visibles des membres.',
      'À une séance, les membres de ton groupe voient seulement les prénoms de ceux qui viennent et des présents ; un porteur de clé voit combien de joueurs viennent. Les absences et leur motif ne sont visibles que par l’encadrement, l’intéressé et ses parents rattachés ; le motif n’apparaît jamais dans une notification ni dans l’export du bureau.',
      'Qui fait quoi : les membres voient qui se charge de chaque tâche (prénom, initiale du nom, mot).',
      'Saison prochaine : ta réponse n’est visible que de toi, de tes parents rattachés si tu es mineur, et du bureau.',
      'Visiteurs : seuls les entraîneurs et le bureau voient qui vient essayer.',
      'Bilan de saison : le bureau n’y voit que des totaux, aucun nom.',
      'Sans compte, seules les pages « Joueurs du club », « Équipes du club », « Critérium fédéral », « Le club en chiffres » et « Prévoir un match » sont ouvertes (données publiques de la FFTT, voir plus bas), ainsi que « Viens essayer » quand le bureau l’ouvre : horaires, salle et contact choisi par le club, sans aucun nom de membre. Pour tout le reste, il faut un compte et le code du club.',
    ],
  },
  {
    title: 'Données de la FFTT',
    items: [
      'Points, classement, progression, rangs et parties de la saison, ainsi que les équipes du club, leurs poules, leurs résultats et les feuilles de match, et le critérium fédéral, viennent de l’API de la Fédération française de tennis de table (FFTT), avec son autorisation : ce sont les données sportives que la FFTT publie déjà.',
      'Seul le serveur du club interroge la FFTT, avec le n° d’affiliation du club et les n° de licence de ses joueurs. Il ne garde que ce qui lui sert : jamais le certificat médical ni les coordonnées.',
      'La nationalité, la mutation et les grades d’arbitrage ne servent qu’au championnat : prévenir le bureau et le capitaine (joueur étranger ou muté), et tenir la liste des arbitres pour le bureau. Ils sont gardés 24 heures au plus, jamais publiés ni copiés dans ta fiche.',
      'Ces données sont gardées 24 heures au plus, puis relues ou effacées ; elles ne sont jamais copiées dans la base du club, sauf la liste des licenciés quand elle suit la FFTT (sans les points), l’organisation du championnat (équipes, divisions, poules, dates et adversaires), recopiée dans le calendrier du club, et celle du critérium (divisions où jouent des joueurs du club et dates des tours, sans nom ni résultat). La source « FFTT » et la date des données sont affichées à côté.',
      'Les pages « Joueurs du club » sont ouvertes sans compte : les licenciés du club cette saison par points ou par progression, et la fiche FFTT de chacun (points par phase, parties). Le n° de licence n’y apparaît jamais.',
      'Les pages « Équipes du club » sont ouvertes sans compte : les équipes engagées par le club, le classement et les rencontres de leur poule, la feuille des rencontres jouées par le club (joueurs, points, parties), le bilan des joueurs et des doubles du club, et pour le prochain adversaire sa place, ses résultats dans la poule et, une fois la FFTT prévenue, les joueurs qu’il a déjà alignés.',
      'La page « Critérium fédéral » est ouverte sans compte : le parcours des joueurs du club, tour par tour, pour chaque tour le classement de leur groupe et leurs parties, et le classement général de leur division quand la FFTT le publie.',
      'La page « Le club en chiffres » est ouverte sans compte : le nombre de licenciés par catégorie et par classement, la moyenne des points et les plus fortes progressions.',
      'Victoires, défaites, performances, bilans, forme du moment et adversaires fréquents sont comptés à l’affichage à partir de ces parties et de ces feuilles : ils ne sont pas enregistrés.',
      'La page « Prévoir un match », ouverte sans compte, compare deux joueurs du club, ou un joueur et un niveau de points. L’estimation est un simple calcul à partir de l’écart de points et des parties déjà jouées, fait à l’affichage et jamais enregistré : elle ne sert ni à classer ni à choisir un joueur.',
      'Les « Équipes proposées » aux capitaines et au bureau sont calculées à l’affichage : disponibilités, brûlage, points, équipe habituelle et temps de jeu. Rien n’est enregistré tant qu’un capitaine ne garde pas un brouillon, et c’est toujours lui qui compose l’équipe.',
      'Les doubles conseillés sont calculés de la même façon, à partir des points, des doubles déjà joués ensemble et, si tu les as donnés, de la main et du style de jeu de chacun. Ce n’est qu’un conseil : c’est le capitaine qui choisit.',
      'Quand la FFTT publie tes points du mois (ou ceux de ton enfant), une notification te les donne. Pour voir qu’ils ont changé, le serveur ne garde qu’une empreinte chiffrée, dont on ne peut pas retrouver les points. Il fait de même avec les n° de licence, pour prévenir le bureau quand une licence du club est validée.',
      'Le bureau peut couper l’accès à la FFTT à tout moment : les données reçues sont alors effacées sur-le-champ.',
    ],
  },
  {
    title: 'Hébergement',
    items: [
      'Les données sont stockées chez les hébergeurs techniques de l’API et de la base de données de l’application.',
      'Elles ne sont ni vendues, ni louées, ni utilisées pour de la publicité.',
      'Les notifications passent par Expo (650 Industries) et Google (Firebase Cloud Messaging), aux États-Unis : c’est un transfert hors de l’Union européenne. Seuls le titre et le court texte de la notification y transitent ; le texte des messages de la discussion n’apparaît jamais dans une notification.',
      'Dans la version web, les notifications passent par le service de ton navigateur : Apple (Safari, iPhone), Google (Chrome), Mozilla (Firefox) ou Microsoft (Edge), en général hors de l’Union européenne. Elles y sont chiffrées pour ton seul navigateur : ces services ne peuvent pas les lire.',
      'Les photos sont stockées chez Cloudinary (États-Unis : transfert hors de l’Union européenne), réduites à l’envoi. Elles ne sont servies que par des liens signés fournis par l’application aux membres connectés : impossibles à deviner ou à lister. Une photo retirée, ou dont l’annonce, la rencontre ou le message est supprimé, est effacée chez Cloudinary ; transférée, elle l’est avec le dernier message qui la montre.',
      'Sur ton téléphone, l’application garde ton jeton de connexion (stockage sécurisé), et, si tu les as activées, l’identifiant de notification et tes choix « Plus tard ». Tes réglages (vibrations) et tes maquettes de tenue y restent aussi, sans être envoyés, comme le message que tu es en train d’écrire et ceux qui attendent le réseau, effacés à la déconnexion. Dans la version web, elles restent dans le stockage de ton navigateur ; la déconnexion efface le jeton et l’abonnement aux notifications.',
      'Ton carnet (tes notes sur ton jeu et sur tes adversaires) ne quitte pas ton appareil : ni le club, ni le serveur n’y ont accès. Il est effacé si tu supprimes ton compte sur cet appareil ou si tu désinstalles l’application. Une copie n’existe que si tu l’enregistres toi-même dans un fichier.',
      'Pour le bureau, pendant un import : l’application travaille sur une copie temporaire du fichier choisi, effacée du téléphone dès que l’import est appliqué ou abandonné.',
      'Sur Android, « Ajouter à mon agenda » ouvre Google Agenda avec le titre, la date et le lieu de l’événement ou du match : ils ne sont transmis à Google que si tu le demandes.',
      'Les liens vers World Table Tennis, YouTube ou l’itinéraire d’une salle ouvrent un autre site, qui applique ses propres règles.',
      'Les documents du club restent là où le club les range (Drive, site…) : l’application n’en garde que le lien.',
    ],
  },
  {
    title: 'Durée de conservation',
    items: [
      'Tes données sont conservées tant que ton compte existe.',
      'Pour protéger les comptes, un journal de sécurité garde 90 jours les événements sensibles (connexion refusée, mot de passe ou rôle changé, requêtes trop nombreuses) avec l’adresse IP de l’appareil. Seuls les administrateurs le consultent ; il ne contient jamais de mot de passe ni de message.',
      'Tu peux supprimer ton compte immédiatement depuis Mon compte : ton compte, ton numéro, tes rattachements, tes réponses aux événements, tes votes, tes lectures, tes réactions, tes directs et tes messages privés sont effacés, et tu quittes tes groupes ; tes messages dans les canaux et les groupes et tes annonces restent visibles, signés « Ancien membre ».',
      'Un message privé, d’un groupe, d’un match ou d’une journée est effacé au bout d’un an. Une conversation privée l’est dès que l’un des deux membres supprime son compte ; un groupe, quand son dernier membre le quitte ou quand un membre qui le gère le supprime.',
      '« Je viens » est effacé une fois la séance passée ; ta réponse sur la saison prochaine, à la fin de cette saison-là ; les coups de main, au bout de deux saisons.',
      'Le prénom, le contact et le mot d’un visiteur sont effacés 30 jours après la séance, ou plus tôt s’il le demande. Seul le nombre de visiteurs est gardé, pour le bilan du club.',
      'Les fiches de licenciés et les résultats sportifs restent gérés par le club.',
      'Pour ne rien perdre en cas de panne, un administrateur peut télécharger une sauvegarde des données du club, contre son mot de passe : ni mots de passe, ni messages privés ou de groupe, ni motifs d’absence, ni visiteurs, ni données de la FFTT gardées 24 heures, et un sondage anonyme n’y a que ses totaux. Il la garde en lieu sûr et supprime la précédente : ce que tu as effacé depuis disparaît avec elle.',
      'L’identifiant de notification d’un téléphone ou d’un navigateur est effacé à la déconnexion, quand tu retires l’autorisation, à la suppression du compte, quand ta session est coupée (mot de passe changé, compte désactivé) et après 6 mois sans ouverture de l’application.',
      'Un joueur qui n’est plus licencié n’apparaît plus dans les listes ni dans le classement, et sa fiche est masquée aux membres : seul son nom reste dans les résultats des tournois passés. Sa fiche reste visible du bureau, de lui-même et de ses parents rattachés. Elle est conservée au plus 3 saisons (la saison où il a quitté le club compte), puis anonymisée : son nom devient « Ancien licencié », son n° de licence, son sexe, sa catégorie, sa main et son style de jeu sont effacés, ainsi que ses rattachements, groupes, droit à l’image, dossiers, disponibilités et coups de main ; ses présences et ses résultats restent, anonymes.',
    ],
  },
  {
    title: 'Mineurs',
    items: [
      'Les comptes des jeunes licenciés sont gérés par un parent, rattaché à l’enfant après validation du bureau.',
      'Un parent rattaché répond pour son enfant : droit à l’image, saison prochaine. Sur la page « Viens essayer », c’est à un parent d’annoncer un enfant.',
      'Les messages privés et les groupes sont réservés aux adultes : un mineur, ou un compte dont l’âge n’est pas établi, ne peut ni en écrire ni en recevoir.',
      'L’assiduité d’un mineur (ou d’un joueur dont la catégorie n’est pas connue) n’est visible que par l’encadrement, l’intéressé et ses parents rattachés.',
      'Le droit à l’image d’un mineur est donné par un parent rattaché (ou sur papier, enregistré par le bureau). Sans réponse, aucune photo n’est publiée : avant une photo dans une annonce ou sur une rencontre, l’application rappelle qui n’a pas donné son accord ; dans une conversation, elle rappelle la règle. Une photo peut être retirée à tout moment par son auteur ou, hors messages privés et groupes, par le bureau.',
    ],
  },
  {
    title: 'Tes droits',
    items: [
      'Accès et rectification : ton profil est consultable et modifiable dans Mon compte.',
      'Suppression : Mon compte, puis « Supprimer mon compte ». Elle est immédiate.',
      `Pour toute autre demande (copie de tes données, opposition, question) : contacte le bureau ${ofClub} ou l’administrateur de l’application.`,
      'Points, classement et parties viennent de la FFTT, comme ton nom et ta catégorie quand la liste des licenciés suit la FFTT : pour les faire rectifier, adresse-toi à elle (ton espace licencié ou ta ligue).',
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
      <Header back title="Confidentialité" />
      <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false}>
        <Section title="L’essentiel" sub={`PingMaster est l’application interne ${ofClub}`}>
          <Lines items={ESSENTIEL} />
        </Section>
        <Section title="Dans le détail">
          <List isFull>
            {parts(ofClub).map(p => (
              <Fold key={p.title} title={p.title}>
                <Lines items={p.items} />
              </Fold>
            ))}
          </List>
        </Section>
        {isAuth && <Btn label="Gérer mon compte" variant="secondary" onPress={() => router.dismissTo('/compte')} />}
      </ScrollView>
    </Screen>
  );
}

function Lines({ items }: { items: string[] }) {
  return items.map(item => (
    <View key={item} style={[gs.row, s.item]}>
      <View style={s.dot} />
      <Text style={[txt.sub, s.line]}>{colle(item)}</Text>
    </View>
  ));
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl, gap: sp.xl },
  item: { gap: sp.md, alignItems: 'flex-start' },
  dot: { width: 5, height: 5, borderRadius: 3, marginTop: 8, backgroundColor: C.textMuted },
  line: { flex: 1, fontSize: 14, lineHeight: 21 },
});
