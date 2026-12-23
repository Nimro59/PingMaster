import type { IconName } from '@/types';

// Installation, step by step: one text for the page /installer, the poster and the printed guide (docs/diffusion/affiche.js
// reads this file). Plain data only. In « ecran », « ici » is the button to touch: the ball lies on it.
export type Os = 'android' | 'iphone' | 'ordi';

export type Ecran =
  | { type: 'message'; titre: string; texte?: string; choix: string[]; ici: number }
  | { type: 'barre'; icones: IconName[]; ici: number }
  | { type: 'liste'; lignes: { icone: IconName; label: string }[]; ici: number }
  | { type: 'reglage'; label: string }
  | { type: 'entete'; gauche: string; titre: string; droite: string }
  | { type: 'accueil'; icone?: IconName; label: string };

// bref: the poster's version, which must fit on one page.
export type Etape = { titre: string; texte: string; bref: string; ecran?: Ecran };

export const ETAPES: Record<Os, Etape[]> = {
  android: [
    {
      titre: 'Télécharge l’application',
      texte:
        'C’est un fichier d’environ 90 Mo : mets-toi en Wi-Fi si tu peux. Le téléphone prévient pour toute application qui ne vient pas du Play Store : touche « Télécharger quand même ».',
      bref: 'Touche le bouton bleu de la page, puis « Télécharger quand même ».',
      ecran: { type: 'message', titre: 'Fichier peut-être dangereux', texte: 'PingMaster.apk', choix: ['Annuler', 'Télécharger quand même'], ici: 1 },
    },
    {
      titre: 'Ouvre le fichier',
      texte:
        'Touche « Ouvrir » à la fin du téléchargement, ou dans la notification en haut de l’écran. Sinon, cherche PingMaster.apk dans l’application Fichiers, dossier Téléchargements.',
      bref: 'Touche « Ouvrir » à la fin du téléchargement.',
      ecran: { type: 'message', titre: 'Téléchargement terminé', texte: 'PingMaster.apk', choix: ['Ouvrir'], ici: 0 },
    },
    {
      titre: 'Autorise l’installation',
      texte: 'Demandé une seule fois : touche « Paramètres », active « Autoriser cette source », puis reviens en arrière.',
      bref: 'Touche « Paramètres », active « Autoriser cette source », puis reviens en arrière.',
      ecran: { type: 'reglage', label: 'Autoriser cette source' },
    },
    {
      titre: 'Installe',
      texte:
        'Touche « Installer ». Si Play Protect dit ne pas connaître l’application, touche « Analyser l’appli », ou « Plus de détails » puis « Installer quand même ».',
      bref: 'Si Play Protect prévient : « Analyser l’appli », ou « Plus de détails » puis « Installer quand même ».',
      ecran: { type: 'message', titre: 'Installer cette application ?', texte: 'PingMaster', choix: ['Annuler', 'Installer'], ici: 1 },
    },
    {
      titre: 'Ouvre PingMaster',
      texte: 'Touche « Ouvrir », ou l’icône PingMaster parmi tes applications. Le premier démarrage prend quelques secondes.',
      bref: 'Touche « Ouvrir », ou son icône parmi tes applications.',
      ecran: { type: 'accueil', label: 'PingMaster' },
    },
  ],
  iphone: [
    {
      titre: 'Ouvre la page dans Safari',
      texte:
        'Safari est la boussole bleue. Si la page s’est ouverte dans WhatsApp, Messenger ou Chrome, copie l’adresse et colle-la dans Safari.',
      bref: 'La boussole bleue : pas Chrome, ni WhatsApp.',
      ecran: { type: 'accueil', icone: 'compass-outline', label: 'Safari' },
    },
    {
      titre: 'Touche le bouton Partager',
      texte:
        'Le carré avec une flèche vers le haut. Tu ne le vois pas ? Touche d’abord « ••• », ou le petit menu à gauche de l’adresse, puis « Partager ».',
      bref: 'Caché ? Touche d’abord « ••• », ou le petit menu à gauche de l’adresse.',
      ecran: { type: 'barre', icones: ['chevron-back', 'chevron-forward', 'share-outline', 'book-outline', 'copy-outline'], ici: 2 },
    },
    {
      titre: 'Choisis « Sur l’écran d’accueil »',
      texte: 'Fais défiler la liste vers le bas pour le trouver. S’il n’y est pas : tout en bas, « Modifier les actions », puis ajoute-le.',
      bref: 'Fais défiler la liste vers le bas pour le trouver.',
      ecran: {
        type: 'liste',
        lignes: [
          { icone: 'copy-outline', label: 'Copier' },
          { icone: 'add-circle-outline', label: 'Sur l’écran d’accueil' },
        ],
        ici: 1,
      },
    },
    {
      titre: 'Touche « Ajouter »',
      texte: 'En haut à droite. Laisse « Ouvrir comme app web » activé.',
      bref: 'En haut à droite de l’écran.',
      ecran: { type: 'entete', gauche: 'Annuler', titre: 'Sur l’écran d’accueil', droite: 'Ajouter' },
    },
    {
      titre: 'Ouvre PingMaster par son icône',
      texte: 'Ferme Safari : l’icône est maintenant avec tes autres applications. Connecte-toi depuis l’icône, pas depuis Safari.',
      bref: 'Ferme Safari, et connecte-toi depuis l’icône.',
      ecran: { type: 'accueil', label: 'PingMaster' },
    },
  ],
  ordi: [
    {
      titre: 'Ouvre l’adresse dans ton navigateur',
      texte: 'Chrome, Edge, Firefox ou Safari, au choix.',
      bref: 'Chrome, Edge, Firefox ou Safari.',
    },
    {
      titre: 'Connecte-toi',
      texte: 'Avec le compte créé sur ton téléphone. Sinon, crée-le ici : il marchera partout.',
      bref: 'Le même compte marche partout.',
    },
    {
      titre: 'Garde-la sous la main',
      texte: 'Dans Chrome et Edge, la petite icône à droite de l’adresse ajoute PingMaster à tes applications.',
      bref: 'La petite icône à droite de l’adresse l’ajoute à tes applications.',
    },
  ],
};

export const COMPTE: Etape[] = [
  {
    titre: 'Crée ton compte',
    texte: 'Touche « Créer mon compte » : prénom, nom, e-mail, mot de passe, puis le code du club que te donne le bureau.',
    bref: 'Touche « Créer mon compte ». Il faut le code du club : demande-le au bureau.',
  },
  {
    titre: 'Choisis ton nom',
    texte: 'Dans la liste des licenciés. Parent ? Choisis aussi tes enfants, un seul compte suffit. Le bureau valide, et c’est prêt.',
    bref: 'Dans la liste des licenciés, avec tes enfants si tu es parent. Le bureau valide.',
  },
  {
    titre: 'Active les notifications',
    texte: 'Convocations, annonces, séance annulée : accepte quand l’application le propose, ou plus tard dans Menu, Réglages.',
    bref: 'Convocations, annonces, séance annulée : tu es prévenu tout de suite.',
  },
];

export type Aide = { cle: string; titre: string; texte: string };

export const AIDE: Record<Os, Aide[]> = {
  android: [
    {
      cle: 'samsung',
      titre: 'Samsung bloque l’installation',
      texte: 'Paramètres, « Sécurité et confidentialité », « Bloqueur automatique » : désactive-le, installe PingMaster, puis réactive-le.',
    },
    {
      cle: 'rien',
      titre: 'Rien ne se télécharge',
      texte:
        'Ouvre cette page dans Chrome plutôt que dans WhatsApp, Facebook ou Messenger : menu « ⋮ » en haut à droite, « Ouvrir dans Chrome ».',
    },
    {
      cle: 'refus',
      titre: '« Application non installée »',
      texte: 'Supprime l’ancien PingMaster si tu en as un, vérifie qu’il reste 300 Mo de place, puis rouvre le fichier téléchargé.',
    },
    {
      cle: 'web',
      titre: 'Ça bloque toujours',
      texte:
        'Installe-la sans fichier, depuis Chrome : menu « ⋮ » en haut à droite, « Ajouter à l’écran d’accueil », puis « Installer ». C’est la même application.',
    },
  ],
  iphone: [
    {
      cle: 'connexion',
      titre: 'L’icône me demande encore de me connecter',
      texte: 'C’est normal : elle garde sa propre connexion, à part de Safari. Connecte-toi une fois, et c’est fini.',
    },
    {
      cle: 'notifs',
      titre: 'Je ne reçois pas de notification',
      texte:
        'Ouvre PingMaster par son icône, puis Menu, Réglages, Notifications, « Activer ». Il faut iOS 16.4 ou plus récent : Réglages de l’iPhone, Général, Informations.',
    },
  ],
  ordi: [],
};

export const AIDE_COMPTE: Aide[] = [
  {
    cle: 'code',
    titre: 'Je n’ai pas le code du club',
    texte: 'Demande-le à un membre du bureau ou à ton entraîneur. Il réserve l’application aux membres : ne le publie pas.',
  },
  {
    cle: 'mdp',
    titre: 'J’ai oublié mon mot de passe',
    texte: 'Préviens le bureau : un administrateur te donne un mot de passe temporaire, et tu en choisis un nouveau à ta connexion.',
  },
  {
    cle: 'autre',
    titre: 'Rien n’y fait',
    texte: 'Viens à l’entraînement avec ton téléphone : on l’installe ensemble en deux minutes.',
  },
];
