export type Nouveaute = { cle: string; date: string; titre: string; items: string[] };

// Most recent first. A new key is shown once after the update (« Quoi de neuf »), then stays in Réglages.
export const NOUVEAUTES: Nouveaute[] = [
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
      'Analyse vidéo (Réglages, Outils) : filme un échange au ralenti, téléphone posé sur le côté de la table, et retrouve la vitesse de chaque coup.',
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
      'Installer sur un autre appareil (Réglages) : les étapes pour Android, iPhone et ordinateur, et le lien à partager aux membres.',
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
      'Cet écran : les nouveautés de chaque mise à jour, à retrouver dans Réglages.',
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
      'Réglages : annuaire et documents du club.',
    ],
  },
];
