export type Nouveaute = { cle: string; date: string; titre: string; items: string[] };

// Most recent first. A new key is shown once after the update (« Quoi de neuf »), then stays in Menu > Nouveautés.
export const NOUVEAUTES: Nouveaute[] = [
  {
    cle: 'lot17',
    date: '25/12/2026',
    titre: 'La vie du club, plus simple',
    items: [
      'Entraînement : dis « Je viens » avant la séance et vois qui sera là. L’entraîneur peut y mettre un programme.',
      'Exercices : 28 classiques dessinés sur la table, à deux ou tout seul. Touche « Voir l’échange » pour suivre la balle.',
      'Mon carnet : note ce que tu as vu d’un adversaire, ta fiche ressort le jour où tu le recroises. Rien ne quitte ton téléphone.',
      'Qui fait quoi : pour une rencontre à domicile ou un événement, propose ton coup de main en un geste.',
      'Saison prochaine : quand le bureau le demandera, tu diras ici si tu reprends, en loisir ou en compétition.',
      'Bureau : qui reprend, le bilan de la saison pour l’assemblée, et une page « Viens essayer » à ouvrir à tous et à partager.',
      'Le mardi et le jeudi soir, l’application répond tout de suite : son serveur reste éveillé pendant les entraînements.',
    ],
  },
  {
    cle: 'lot16-jeu',
    date: '24/12/2026',
    titre: 'Droitier ou gaucher ?',
    items: [
      'Donne ta main et ton style de jeu (attaque, bloc, défense) dans Réglages, Mon compte. Un parent le fait pour son enfant.',
      'Capitaines : les doubles conseillés en tiennent compte et disent quels joueurs vont bien ensemble. Complète ceux de ton équipe depuis « Doubles conseillés ».',
    ],
  },
  {
    cle: 'lot16',
    date: '24/12/2026',
    titre: 'Les doubles, et une vraie messagerie',
    items: [
      'Doubles : le bilan de la première phase, paire par paire et joueur par joueur, comparé à ce qu’annonçaient les points.',
      'Capitaines : pour chaque composition, les doubles conseillés, les chances de chaque paire et ce qu’elle a déjà fait ensemble.',
      'Notifications selon ton rôle : joueur ou parent, membre, capitaine, entraîneur, bureau. Un trésorier peut ne garder que celles du bureau.',
      'Messages : envoyé, reçu ou lu, et par qui. Les confirmations de lecture se coupent dans les réglages.',
      'Réponds à un message précis en le glissant vers la droite ; garde le doigt dessus pour réagir avec un emoji, le modifier ou le transférer.',
      'Photos dans les conversations, groupes entre adultes du club, recherche dans tous tes messages, et envoi automatique quand le réseau revient.',
    ],
  },
  {
    cle: 'lot15',
    date: '23/12/2026',
    titre: 'Les matchs, de la dispo à la composition',
    items: [
      'Disponibilités : une nouvelle réponse, « En réserve », si tu peux dépanner. Réponds pour toute la phase d’un coup, indique les moments où tu n’es pas libre et si tu prends ta voiture.',
      'Une discussion pour chaque match et une pour toute la journée, à côté du canal de ton équipe.',
      'Capitaines : « Équipes proposées » compose toutes les rencontres à venir d’après les disponibilités, le brûlage, le niveau et le temps de jeu de chacun.',
      'Capitaines : « Qui est disponible ? » réunit les réponses du club et relance en un geste ceux qui n’ont pas répondu.',
      'Brûlage refait : pour chaque joueur, les équipes où il peut encore jouer. Rencontres sans adversaire et forfaits sont comptés comme le veut le règlement.',
      'Installation et création de compte plus simples, expliquées pas à pas, avec le mot de passe demandé deux fois.',
    ],
  },
  {
    cle: 'lot14',
    date: '22/12/2026',
    titre: 'PingMaster fait peau neuve',
    items: [
      'Nouvel accueil : ce qui attend ta réponse, ton prochain match lu comme sur une table, l’entraînement, les annonces et les équipes du club.',
      'Goal-average affiché partout pour les équipes : à égalité de points, tu vois qui passe devant et pourquoi.',
      'Fiche joueur : forme du moment, bête noire, bilan selon le niveau de l’adversaire. « Prévoir un match » donne les chances de chacun.',
      'Messages privés entre adultes du club, dans la Discussion.',
      'Menu regroupe tous les outils ; Réglages, plus court, rassemble compte, notifications et appareil.',
      'Capitaines : la feuille de rencontre à remplir, déjà complétée avec ta composition.',
      'Tenues : fais tourner le maillot et garde tes propres créations. Analyse vidéo : l’échange rebond par rebond, avec la fin probable du point.',
    ],
  },
  {
    cle: 'lot13',
    date: '21/12/2026',
    titre: 'Ta saison avec la FFTT',
    items: [
      'Fiche FFTT en trois vues : tes points et ton parcours depuis tes débuts, ta saison (victoires, performances, plus belle victoire, adversaires retrouvés) et toutes tes parties.',
      'Accueil : tes points du mois et ceux de tes enfants ; une notification dès que la FFTT publie une nouvelle situation.',
      'Équipes : le prochain adversaire (place, résultats), le calendrier et les résultats de toutes les équipes, et le bilan individuel de chaque joueur.',
      'Match : itinéraire et distance jusqu’à la salle, et « Mon agenda » pour l’ajouter à ton calendrier.',
      '« Le club en chiffres » : effectif, classements et plus fortes progressions du mois, de la phase ou de la saison. Page ouverte sans compte, à partager.',
      'Capitaines : le tableau du brûlage de la phase. Organisateurs d’un tournoi : un invité retrouvé par son n° de licence.',
    ],
  },
  {
    cle: 'lot12',
    date: '16/12/2026',
    titre: 'Critérium fédéral',
    items: [
      'Page « Critérium fédéral » (onglet Équipes, ou sans compte) : le parcours de chaque joueur du club, tour par tour, avec sa division, sa place et ses points.',
      'Pour chaque tour : le classement complet du groupe et les parties des joueurs du club. Le critérium apparaît aussi dans la fiche FFTT de chaque joueur.',
      'Les tours du critérium s’ajoutent à l’agenda du club ; la veille, les joueurs du club (et leurs parents) reçoivent un rappel.',
      'Après chaque tour, une notification donne les places des joueurs du club ; l’accueil montre le prochain tour et les derniers résultats.',
    ],
  },
  {
    cle: 'lot11',
    date: '16/12/2026',
    titre: 'Championnat par équipes de la FFTT',
    items: [
      'Équipes, divisions, poules et calendrier se mettent à jour chaque soir depuis la FFTT ; les convoqués sont prévenus si une date ou une heure change.',
      'Résultat officiel de la FFTT dès qu’il est saisi, feuille de match (joueurs, parties, manches) et classement de la poule sur la page de chaque équipe.',
      'Bouton « Proposer une composition » pour le capitaine : derniers joueurs de l’équipe, disponibilités et brûlage pris en compte.',
      'Page « Équipes du club » ouverte sans compte, à partager : toutes les équipes du club, leurs poules et leurs résultats.',
    ],
  },
  {
    cle: 'lot10',
    date: '16/12/2026',
    titre: 'Points officiels de la FFTT',
    items: [
      'Points, classement et progression viennent maintenant de la FFTT, mis à jour chaque jour : plus besoin d’import pour les points.',
      'Fiche FFTT de chaque joueur (depuis sa fiche) : points par phase, rangs départemental, régional et national, parties de la saison avec les points gagnés ou perdus.',
      'Page « Joueurs du club » ouverte sans compte, à partager : les licenciés de la saison par points.',
    ],
  },
  {
    cle: 'lot9',
    date: '12/12/2026',
    titre: 'Analyse vidéo de la balle',
    items: [
      'Analyse vidéo (dans le Menu) : filme un échange au ralenti, téléphone posé sur le côté de la table, et retrouve la vitesse de chaque coup.',
      'L’effet estimé (lifté ou coupé, avec sa force), la hauteur au-dessus du filet et la carte des rebonds sur la table.',
      'Rejeu au ralenti avec la trace de la balle. Tout se calcule sur ton appareil : la vidéo n’est ni envoyée ni enregistrée.',
    ],
  },
  {
    cle: 'lot8',
    date: '13/11/2026',
    titre: 'PingMaster sur iPhone et sur ordinateur',
    items: [
      'Version web : les membres sur iPhone l’ajoutent à l’écran d’accueil depuis Safari, et l’app fonctionne aussi dans le navigateur d’un ordinateur.',
      'Notifications sur iPhone (iOS 16.4 ou plus récent) et dans les navigateurs, avec les mêmes réglages que sur Android.',
      'Installer sur un autre appareil (dans le Menu) : les étapes pour Android, iPhone et ordinateur, et le lien à partager aux membres.',
    ],
  },
  {
    cle: 'lot7-photos',
    date: '13/11/2026',
    titre: 'Photos et salle ouverte',
    items: [
      'Photos dans les annonces (4 au plus) et sur la page d’une rencontre : les photos de l’équipe.',
      'Avant chaque photo, un rappel du droit à l’image, avec les joueurs qui n’ont pas donné leur accord.',
      'Salle aujourd’hui : les porteurs de clé indiquent sur l’accueil si la salle est ouverte, ou s’il n’y a pas d’entraînement.',
    ],
  },
  {
    cle: 'lot7-fin',
    date: '12/11/2026',
    titre: 'Tenues, sondages et matériel',
    items: [
      'Tenues du club : la tenue actuelle et les anciennes, de face et de dos, avec ton nom et ton numéro.',
      'Sondages : réponds en un geste (date d’un repas, choix d’un créneau) ; l’encadrement les lance.',
      'Matériel et salle : signale une table abîmée, un filet cassé ou des balles qui manquent.',
      'Cet écran : les nouveautés de chaque mise à jour, à retrouver dans le Menu.',
    ],
  },
  {
    cle: 'lot7',
    date: '12/11/2026',
    titre: 'La vie du club',
    items: [
      'Accueil « Aujourd’hui » : ce qu’il te reste à faire, ta prochaine rencontre et ta dispo en un geste.',
      'Discussion par canaux : Général, ton équipe, parents des jeunes, entraîneurs, bureau.',
      'Agenda : « Je viens » (avec accompagnants), rappel la veille, « Ajouter à mon agenda ».',
      'Annonces par catégorie, épinglées et marquées « Nouveau ».',
      'Mon compte : téléphone et annuaire, droit à l’image, dossier d’inscription.',
      'Annuaire et documents du club, dans le Menu.',
    ],
  },
];
