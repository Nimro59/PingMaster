import type { Ionicons } from '@expo/vector-icons';
import type { ComponentProps } from 'react';

export type IconName = ComponentProps<typeof Ionicons>['name'];

export type TypeLicence = 'competition' | 'loisir' | 'non_licencie';

// A field hidden by the server (licence for other members, attendance of a minor) is an absent key, never null.
export type Joueur = {
  id: number;
  nom: string;
  prenom: string;
  points: number | null;
  club?: string | null;
  licence?: string | null;
  sexe?: string | null;
  categorie?: string | null;
  type_licence?: TypeLicence | null;
  actif?: boolean;
};

export type Assid = {
  total: number;
  present: number;
  pourcentage: number;
};

export type Licencie = {
  id: number;
  licence: string | null;
  nom: string;
  prenom: string;
  points: number | null;
  sexe: string | null;
  categorie: string | null;
  type_licence: TypeLicence | null;
  actif: boolean;
  maj_le: string | null;
};

export type DernierImport = {
  id: number;
  date: string;
  lignes: number;
  nouveaux: number;
  modifies: number;
  rapproches: number;
  reactives: number;
  desactives: number;
  erreurs: number;
  par: string | null;
};

// par_fftt: the register follows the FFTT (FFTT_REGISTRE on the server), file import disabled.
export type Licencies = {
  licencies: Licencie[];
  dernier_import: DernierImport | null;
  sans_categorie: number;
  par_fftt: boolean;
};

export type NonLicencie = {
  nom: string;
  prenom: string;
  sexe?: string | null;
  categorie?: string | null;
  forcer?: boolean;
};

export type LicencieModif = {
  nom?: string;
  prenom?: string;
  sexe?: string | null;
  categorie?: string | null;
  actif?: boolean;
};

export type ChampLu = 'licence' | 'nom' | 'prenom' | 'sexe' | 'categorie' | 'type_licence' | 'naissance';

export type ImportFichier = {
  format: 'xlsx' | 'csv';
  encodage: string | null;
  separateur: ';' | ',' | null;
  ligne_entete: number;
  lignes: number;
  colonnes: Partial<Record<ChampLu, string>>;
  ignorees: string[];
};

export type ImportResume = {
  nouveaux: number;
  modifies: number;
  rapproches: number;
  reactives: number;
  absents: number;
  inchanges: number;
  erreurs: number;
};

export type ImportNouveau = {
  ligne: number;
  licence: string;
  nom: string;
  prenom: string;
  sexe: string | null;
  categorie: string | null;
  type_licence: Exclude<TypeLicence, 'non_licencie'> | null;
};

type Etat = Pick<Licencie, 'licence' | 'nom' | 'prenom' | 'sexe' | 'categorie' | 'type_licence' | 'actif'>;

export type Changements = { [K in keyof Etat]?: [Etat[K], Etat[K]] };

export type ImportMaj = {
  id: number;
  ligne: number;
  nom: string;
  prenom: string;
  changements: Changements;
};

export type ImportAbsent = {
  id: number;
  nom: string;
  prenom: string;
  licence: string;
};

export type ImportErreur = { ligne: number; motif: string };

export type ImportAvert = { ligne: number | null; motif: string };

export type ImportApercu = {
  simulation: boolean;
  date: string;
  empreinte: string;
  fichier: ImportFichier;
  resume: ImportResume;
  nouveaux: ImportNouveau[];
  modifies: ImportMaj[];
  rapproches: ImportMaj[];
  absents: ImportAbsent[];
  erreurs: ImportErreur[];
  avertissements: ImportAvert[];
  import_id?: number;
};

export type Phase = {
  saison: number;
  numero: number;
  debut: string;
  fin: string;
};

// From the FFTT: progression = monthly points minus the official points of the phase, mois and saison = gap over the
// month and the season; fftt_id opens the FFTT card (licence validated this season).
export type Sportif = {
  classe: boolean;
  clt: number | null;
  progression: number | null;
  mois: number | null;
  saison: number | null;
  fftt_id: string | null;
};

export type ClassementJoueur = Sportif & {
  id: number;
  nom: string;
  prenom: string;
  points: number | null;
  categorie: string | null;
  sexe: string | null;
  assiduite?: Assid | null;
};

export type Classement = {
  phase: Phase;
  maj: string | null;
  joueurs: ClassementJoueur[];
};

export type PhasePoints = {
  saison: number;
  numero: number;
  points: number;
  delta: number | null;
};

// GET /moi : équipes de la phase en cours (capitaine, ou un licencié rattaché dans l'effectif).
export type Equipe = { id: number; nom: string; numero: number; capitaine: boolean };

export type FicheEquipe = {
  id: number;
  nom: string;
  phase: number;
  division: string | null;
  titulaire: boolean | null;
  rencontres: number;
};

export type FicheTournoi = {
  id: number;
  nom: string;
  date: string | null;
  status: Statut;
  place: number | null;
};

export type Fiche = Sportif & {
  id: number;
  nom: string;
  prenom: string;
  points: number | null;
  club: string | null;
  licence?: string | null;
  type_licence?: TypeLicence | null;
  sexe: string | null;
  categorie: string | null;
  actif: boolean;
  rang: number | null;
  phase: Phase;
  maj: string | null;
  assiduite?: Assid | null;
  presences?: PresencesJoueur | null;
  tournois: FicheTournoi[];
  equipes: FicheEquipe[];
};

// Season attendance of one player: the coaches, the player and the parents only (absent key for the others).
export type PresencesJoueur = {
  present: number;
  absent: number;
  absent_prevenu: number;
  blesse: number;
  sans_reponse: number;
  mois: (TauxPeriode & { mois: string })[];
  motifs: Partial<Record<Motif, number>>;
};

// Public FFTT pages (no account): club players by points, and each one's FFTT card. id = FFTT id, never the licence.
export type JoueurFFTT = {
  id: string;
  prenom: string;
  nom: string;
  points: number | null;
  clt: number | null;
  categorie: string | null;
  sexe: string | null;
  classe: boolean;
  progression: number | null;
  mois: number | null;
  saison: number | null;
};

export type JoueursFFTT = {
  club: string;
  source: 'FFTT';
  maj: string;
  phase: Phase;
  joueurs: JoueurFFTT[];
};

export type GainFFTT = { id: string; prenom: string; nom: string; ecart: number };

export type ClubFFTT = {
  club: string;
  source: 'FFTT';
  maj: string;
  phase: Phase;
  licencies: number;
  competition: number;
  loisir: number;
  hommes: number;
  femmes: number;
  categories: { libelle: string; joueurs: number }[];
  classements: { clt: number; joueurs: number }[];
  moyenne: number | null;
  mediane: number | null;
  progressions: Record<'mois' | 'progression' | 'saison', GainFFTT[]>;
};

// validee: counted by the FFTT, with its points; perf = beat a better ranked player, contre = lost to a lower ranked one.
export type PartieFFTT = {
  date: string | null;
  adversaire: string;
  classement: string;
  clt: number | null;
  epreuve: string;
  victoire: boolean;
  forfait: boolean;
  validee: boolean;
  points: number | null;
  coefficient: number | null;
  perf: 'perf' | 'contre' | null;
  niveau: Niveau | null;
};

export type VD = { victoires: number; defaites: number };

// Opponents ranked above, at the same level or below the player.
export type Niveau = 'mieux' | 'egal' | 'moins';

export type ParNiveau = (VD & { niveau: Niveau })[];

// The last matches, oldest first; ecart: result against what the points of both players announced.
export type FormeFFTT = VD & {
  parties: boolean[];
  suite: { victoires: boolean; nombre: number };
  ecart: number | null;
  niveau: 'hausse' | 'stable' | 'baisse';
};

export type Rival = VD & { nom: string; clt: number | null };

// attente: matches played since the last monthly situation (null when the validated ones are unavailable).
// bete, favori: opponent met several times who mostly wins, or mostly loses.
export type AnalyseFFTT = {
  forme: FormeFFTT | null;
  bete: Rival | null;
  favori: Rival | null;
  niveaux: ParNiveau;
  perfs: number;
  contres: number;
  belle: { date: string | null; adversaire: string; clt: number; epreuve: string } | null;
  attente: (VD & { parties: number }) | null;
  adversaires: Rival[];
  epreuves: (VD & { epreuve: string })[];
  mois: (VD & { mois: string; points: number | null })[];
};

// propose: classement the FFTT would give from the monthly situation; rangs.mois: places won over the month.
export type FicheFFTT = JoueurFFTT & {
  type_licence: TypeLicence | null;
  officiels: number | null;
  initiaux: number | null;
  propose: number | null;
  rangs: { departement: number | null; region: number | null; national: number | null; mois: number | null } | null;
  phases: PhasePoints[];
  parties: PartieFFTT[];
  bilan: VD;
  analyse: AnalyseFFTT;
  club: string;
  source: 'FFTT';
  maj: string;
  incomplet: boolean;
  phase: Phase;
  criterium: CritTour[] | null;
};

// Comparison of two club players, or of one with a number of points. chances: estimate in % for a, worked out for the
// display only; facteurs: what moved it, in points.
export type DuelJoueur = {
  id: string;
  nom: string;
  prenom: string;
  points: number | null;
  clt: number | null;
  categorie: string | null;
  bilan: VD;
  forme: FormeFFTT | null;
  perfs: number;
  contres: number;
  niveaux: ParNiveau;
};

export type Duel = {
  club: string;
  source: 'FFTT';
  maj: string;
  incomplet: boolean;
  a: DuelJoueur;
  b: DuelJoueur | null;
  points: number | null;
  chances: number | null;
  facteurs: { points: number | null; forme: number; directs: number };
  directs: { date: string | null; epreuve: string; victoire: boolean }[];
  communs: { nom: string; clt: number | null; a: VD; b: VD }[];
};

// Internal matches between two members (tournaments of the club), account only.
export type FaceAFace = { parties: { tournoi: string; date: string | null; score: [number, number]; victoire: boolean }[] };

// Guest of an internal tournament, found from the licence number the organiser typed (never kept).
export type InviteFFTT = { nom: string; club: string; points: number | null; source: 'FFTT' };

export type EtatFFTT = {
  configure: boolean;
  coupe: boolean;
  registre: boolean;
  appels_jour: number;
  dernier_succes: string | null;
  derniere_erreur: string | null;
  numero: boolean;
  interne?: boolean;
  adversaires?: boolean;
  reponses?: number;
  fin?: string;
};

// Public team pages (FFTT, no account): club teams, their poule, the sheets of the club's played matches.
// cle = "<FFTT team id>-<poule id>"; nothing here is stored by the app beyond the 24 h cache.
export type EquipeFFTTBase = {
  cle: string;
  libelle: string;
  epreuve: string;
  division: string;
  poule: string | null;
  phase: number | null;
  numero: number | null;
};

// A match seen from one of its teams; id opens its sheet (played, and readable here).
export type MatchFFTT = {
  id: string | null;
  journee: number;
  date: string | null;
  heure: string | null;
  domicile: boolean;
  adversaire: string;
  score_pour: number | null;
  score_contre: number | null;
};

// ga: goal-average (parties won minus lost), what separates teams on the same points; egalite: teams on these points.
// egalite: other teams with as many points; regle: what decides between them.
export type Place = {
  rang: number | null;
  pts: number | null;
  ga: number | null;
  egalite: number;
  regle: Egalite['regle'];
  equipes: number;
};

export type EquipeFFTT = EquipeFFTTBase &
  Place & {
    championnat: Championnat | null;
    rencontres: MatchFFTT[];
  };

export type EquipesFFTT = { club: string; source: 'FFTT'; maj: string; equipes: EquipeFFTT[] };

export type LignePoule = {
  rang: number | null;
  equipe: string;
  joue: number | null;
  pts: number | null;
  vic: number | null;
  nul: number | null;
  def: number | null;
  pf: number | null;
  pg: number | null;
  pp: number | null;
  ga: number | null;
  club: boolean;
};

// Teams on the same points and the FFTT rule that explains their order: general goal-average, head-to-head, or unknown.
export type Egalite = { pts: number; equipes: string[]; regle: 'parties' | 'directe' | null };

export type RencontreFFTT = {
  id: string | null;
  journee: number;
  date: string | null;
  heure: string | null;
  a: string;
  b: string;
  score_a: number | null;
  score_b: number | null;
  club: 'a' | 'b' | null;
};

export type PouleFFTT = EquipeFFTTBase & {
  club: string;
  source: 'FFTT';
  maj: string;
  classement: LignePoule[];
  egalites: Egalite[];
  rencontres: RencontreFFTT[];
};

// joueurs: seen on its earlier sheets (null unless the server may read them, FFTT_ADVERSAIRES).
export type AdversaireFFTT = MatchFFTT & {
  club: string;
  source: 'FFTT';
  maj: string;
  equipe: EquipeFFTTBase;
  equipes: number;
  rang: Omit<LignePoule, 'club'> | null;
  nous: Pick<Place, 'rang' | 'pts' | 'ga'> | null;
  resultats: MatchFFTT[];
  joueurs: { nom: string; points: number | null; rencontres: number }[] | null;
  incomplet: boolean;
};

export type BilanLigne = VD & { rencontres: number; doubles_v: number; doubles_d: number; perfs: number };

export type EquipeBilan = EquipeFFTTBase & { championnat: Championnat };

// Read from the match sheets, a few at a time: incomplet until they are all in.
export type LectureFFTT = {
  club: string;
  source: 'FFTT';
  maj: string;
  feuilles: number;
  lues: number;
  incomplet: boolean;
  equipes: EquipeBilan[];
};

export type BilanFFTT = LectureFFTT & {
  joueurs: (BilanLigne & { id: string | null; nom: string; equipes: (BilanLigne & { cle: string })[] })[];
};

// Doubles of a pair, or of a player. attendues: games the points of the players announced, to compare with manches_g.
export type DoubleLigne = VD & { manches_g: number; manches_p: number; attendues: number };

// A match that one more doubles, won or lost, would have changed.
export type MatchSerre = {
  journee: number;
  adversaire: string;
  score_pour: number;
  score_contre: number;
  gagnes: number;
  perdus: number;
};

export type EquipeDoublesFFTT = EquipeBilan & {
  doubles_v: number;
  doubles_d: number;
  simples_v: number;
  simples_d: number;
  serrees: MatchSerre[];
};

export type BilanDoubles = Omit<LectureFFTT, 'equipes'> & {
  equipes: EquipeDoublesFFTT[];
  paires: { joueurs: { id: string | null; nom: string }[]; equipes: (DoubleLigne & { cle: string })[] }[];
};

export type FeuilleFFTT = {
  club: string;
  source: 'FFTT';
  maj: string;
  equipe: EquipeFFTTBase;
  journee: number;
  date: string | null;
  a: string;
  b: string;
  score_a: number | null;
  score_b: number | null;
  joueurs: { a: string; a_points: number | null; b: string; b_points: number | null }[];
  parties: { a: string; b: string; vainqueur: 'a' | 'b' | null; manches: string[] }[];
};

// Critérium fédéral (FFTT, no account): the club's players tour by tour. tableau = FFTT id of one group of a tour,
// rang null = not ranked (absent); points = points of the critérium for the place, not FFTT points.
export type CritTour = {
  tour: number;
  date: string | null;
  tableau: string;
  groupe: string | null;
  division: string;
  niveau: string;
  rang: number | null;
  points: number | null;
};

export type CritDate = { niveau: string; date: string };

export type CritProchain = { tour: number; dates: CritDate[] };

export type CriteriumFFTT = {
  club: string;
  source: 'FFTT';
  maj: string | null;
  saison: string;
  prochain: CritProchain | null;
  incomplet: boolean;
  joueurs: { id: string | null; nom: string; prenom: string; tours: CritTour[] }[];
  generaux: {
    division: string;
    libelle: string;
    niveau: string;
    joueurs: { rang: number | null; nom: string; points: number | null }[];
  }[];
};

export type LigneCrit = {
  rang: number | null;
  nom: string;
  prenom: string;
  clt: number | null;
  club: string;
  points: number | null;
  du_club: boolean;
  id: string | null;
};

export type TourCritFFTT = {
  club: string;
  source: 'FFTT';
  maj: string;
  tour: number;
  groupe: string | null;
  date: string | null;
  division: string;
  niveau: string;
  classement: LigneCrit[];
  parties: { phase: string; vainqueur: string; perdant: string; forfait: boolean; club: 'vainqueur' | 'perdant' }[];
};

// General classement of a division (the FFTT publishes only some of them).
export type GeneralCritFFTT = {
  club: string;
  source: 'FFTT';
  maj: string;
  division: string;
  niveau: string;
  classement: LigneCrit[];
};

export type CritAccueil = {
  prochain: CritProchain | null;
  dernier: { tour: number; joueurs: { nom: string; division: string; rang: number | null }[] } | null;
};

// resultats and tournoi: automatic posts (championship, internal tournament), shown under Sportif.
export type PostType = 'info' | 'bureau' | 'sportif' | 'jeunes' | 'resultats' | 'tournoi';

export type Post = {
  id: number;
  auteur: string;
  auteur_id?: number | null;
  date: string;
  titre: string;
  contenu: string;
  type?: PostType | string;
  important?: boolean;
  epingle?: boolean;
  nouveau?: boolean;
  photos?: Photo[];
};

// Signed links (Cloudinary): a square thumbnail and the large image.
export type Photo = { id: number; mini: string; url: string; largeur: number | null; hauteur: number | null; retirer: boolean };

export type Rsvp = 'oui' | 'non';

export type Reponse = { nom: string; statut: Rsvp; accompagnants: number };

export type Evenement = {
  id: number;
  titre: string;
  date: string;
  heure: string;
  type: string;
  lieu: string;
  description?: string | null;
  statut?: 'prevu' | 'annule';
  motif_annulation?: string | null;
  auteur_id?: number | null;
  reponse?: boolean;
  ma_reponse?: { statut: Rsvp; accompagnants: number } | null;
  attendus?: number;
  venants?: string[];
  reponses?: Reponse[];
  entraide?: { taches: number; manque: number } | null; // its « Qui fait quoi » list, when it has one
};

export type Inscrit = { id: number; nom: string; mot: string | null; moi: boolean };

// cle: « t12 », or « m3 » while nobody has touched this line of the club's usual list for that day.
export type Tache = { cle: string; libelle: string; places: number; inscrits: Inscrit[] };

export type ListeJour = {
  jour: string;
  rencontres: { id: number; equipe: string; adversaire: string; heure: string | null }[];
  gerer: boolean;
  taches: Tache[];
};

export type ListeEvt = { id: number; titre: string; date: string; heure: string; lieu: string; gerer: boolean; taches: Tache[] };

export type ModeleTache = { id?: number; libelle: string; places: number };

// modele: the usual list, bureau only.
export type Entraide = { jours: ListeJour[]; evenements: ListeEvt[]; modele: ModeleTache[] | null };

export type RepriseChoix = 'oui' | 'hesite' | 'non';
export type RepriseLicence = 'competition' | 'loisir';
// toujours: every match day; parfois: when someone is missing.
export type RepriseEquipe = 'toujours' | 'parfois' | 'non';
export type RepriseForm = { choix: RepriseChoix; licence: RepriseLicence | null; equipe: RepriseEquipe | null; mot: string | null; le?: string };
export type RepriseCampagne = { saison: string; mot: string | null; fin: string; ouverte_le: string; ouverte: boolean };
export type RepriseJoueur = {
  joueur_id: number;
  prenom: string;
  nom: string;
  type_licence: TypeLicence | null;
  repondre: boolean;
  reponse: RepriseForm | null;
};
export type Reprise = { campagne: RepriseCampagne | null; joueurs: RepriseJoueur[] };
export type RepriseLigne = Omit<RepriseJoueur, 'repondre'> & { categorie: string | null; comptes: number; mineur: boolean; points: number | null };
export type RepriseResume = Record<'oui' | 'hesite' | 'non' | 'sans' | 'competition' | 'loisir' | 'toujours' | 'parfois', number>;
// maj: date of the FFTT points.
export type RepriseBilan = { campagne: RepriseCampagne | null; saison: string; resume: RepriseResume | null; joueurs: RepriseLigne[]; maj: string | null };

// Season review for the general assembly: totals only. licencies: null for a past season.
export type BilanSeances = { seances: number; presences: number; moyenne: number | null };
export type BilanEquipeSaison = Bilan & { id: number; nom: string; division: string | null; fftt: RangFFTT | null };
export type BilanSaison = {
  saison: string;
  saisons: string[];
  club: string;
  au: string;
  maj: string | null;
  licencies: { total: number; competition: number; loisir: number; jeunes: number; hommes: number; femmes: number } | null;
  entrainements: BilanSeances & {
    joueurs: number;
    pourcentage: number | null;
    mois: (TauxPeriode & { mois: string })[];
    groupes: (BilanSeances & { nom: string })[];
  };
  championnat: { phase: number; equipes: BilanEquipeSaison[] }[];
  vie: Record<'tournois' | 'participants' | 'evenements' | 'venus' | 'coups_de_main' | 'trajets' | 'passagers' | 'visiteurs', number>;
};

export type EssaiAge = 'enfant' | 'ado' | 'adulte';
export type EssaiStatut = 'annonce' | 'venu' | 'absent';
export type EssaiReglage = { ouvert: boolean; texte: string | null; contact: string | null };
export type EssaiSeance = { id: number; date: string; heure_debut: string; heure_fin: string | null; lieu: string | null; nom: string | null };
export type EssaiCreneau = { jour: number; heure_debut: string; heure_fin: string; lieu: string | null; nom: string };
// Closed page: only the name of the club.
export type EssaiPage = {
  ouvert: boolean;
  club: { nom: string; ville?: string | null; salle_nom?: string | null; salle_adresse?: string | null };
  texte?: string | null;
  contact?: string | null;
  creneaux?: EssaiCreneau[];
  seances?: EssaiSeance[];
};
export type EssaiForm = { seance_id: number; prenom: string; age: EssaiAge; contact: string | null; mot: string | null };
export type EssaiRecu = { date: string; heure: string };
export type EssaiVisite = {
  id: number;
  seance_id: number | null;
  date: string;
  heure: string | null;
  prenom: string;
  age: EssaiAge;
  contact: string | null;
  mot: string | null;
  statut: EssaiStatut;
  seance: string | null;
  annulee: boolean;
  passee: boolean;
};
export type Essais = EssaiReglage & { visites: EssaiVisite[] };

export type Statut = 'inscription' | 'poules' | 'tableau' | 'termine';

export type Arbitrage = 'aucun' | 'perdant' | 'vainqueur';

export type Podium = { place: number; nom: string };

export type Tournoi = {
  id: number;
  nom: string;
  date: string;
  jour: string | null;
  heure: string | null;
  cloture: string | null;
  description: string | null;
  status: Statut;
  nb_tables: number;
  double: boolean;
  manches: number;
  places: boolean;
  consolante: boolean;
  detail: boolean;
  handicap_pas: number | null;
  handicap_max: number | null;
  arbitrage: Arbitrage;
  ouvert: boolean;
  nb_inscrits: number;
  inscrit?: boolean;
  podium?: Podium[];
};

export type Participant = {
  id: number;
  joueur_id: number | null;
  joueur2_id: number | null;
  nom: string;
  points: number;
  poule: string | null;
  place: number | null;
  moi: boolean;
};

export type Handicap = { joueur: 1 | 2; points: number };

export type Match = {
  id: number;
  poule: string;
  tour: string;
  ordre: number | null;
  place: number | null;
  taille: number | null;
  j1: string;
  j2: string;
  j1_id: number | null;
  j2_id: number | null;
  s1: number;
  s2: number;
  termine: boolean;
  forfait: 0 | 1 | 2;
  manches: [number, number][] | null;
  table: number | null;
  appele_le: string | null;
  arbitre: string | null;
  handicap: Handicap | null;
  moi: boolean;
};

export type PouleJoueur = {
  id: number;
  nom: string;
  points: number;
  rang: number;
  moi: boolean;
  joues: number;
  victoires: number;
  pp: number;
};

export type Poule = { lettre: string; joueurs: PouleJoueur[]; matchs: Match[] };

export type Tableau = { cle: 'Tableau' | 'Consolante'; debut: number; fin: number; taille: number; matchs: Match[] };

export type TableInfo = { num: number; match: Match | null };

export type Classe = { place: number; id: number; nom: string; moi: boolean };

export type TournoiDetail = {
  tournoi: Tournoi;
  inscrits: Participant[];
  poules: Poule[];
  tableaux: Tableau[];
  tables: TableInfo[];
  file: Match[];
  attente: number;
  classement: Classe[];
};

export type Palmares = {
  tournois: { id: number; nom: string; jour: string | null; date: string | null; double: boolean; podium: Podium[] }[];
  joueurs: { joueur_id: number; nom: string; titres: number; finales: number; podiums: number }[];
};

export type Message = {
  id: number;
  canal_id?: number;
  auteur_id: number | null;
  auteur: string;
  contenu: string;
  date: string;
  mentions?: number[];
  epingle?: boolean;
  etat?: EtatMessage;
  reponse?: Citation;
  reactions?: Reaction[];
  photo?: Photo;
  // A photo sent without a word: contenu then says « Photo ».
  muet?: boolean;
  modifie?: boolean;
  transfere?: boolean;
  // Change in a group, written in the middle of the conversation.
  systeme?: boolean;
};

// The message another one answers; auteur null: deleted since.
export type Citation = { id: number; auteur: string | null; auteur_id: number | null; contenu: string; photo: string | null };

export type Reaction = { emoji: string; n: number; moi: boolean };

export type Reagi = Membre & { emoji: string };

// Only on my own messages: recipients who opened it (lus), whose app received it since (recus), out of sur.
export type EtatMessage = { lus: number; recus: number; sur: number };

export type Lectures = Record<'lus' | 'recus' | 'envoyes', Membre[]>;

// salon: a group made by a member, seen by its members only.
export type CanalType = 'general' | 'equipe' | 'parents' | 'entraineurs' | 'bureau' | 'prive' | 'match' | 'journee' | 'salon';

// A match, or a whole journée (rencontre_id null).
export type CanalMatch = { rencontre_id: number | null; journee: number; date: string; heure: string | null };

export type Canal = {
  id: number;
  code: string;
  type: CanalType;
  nom: string;
  non_lus: number;
  suivi: boolean;
  epingler: boolean;
  dernier: { id: number; auteur: string; contenu: string; date: string } | null;
  match?: CanalMatch;
};

// Private conversation: autre = the other member's account; ouvert false: one of the two left, or no longer allowed.
export type Prive = Canal & {
  autre: number;
  ouvert: boolean;
  bloque: boolean;
};

// gere: may rename it, add and remove members; membres: how many.
export type Salon = Canal & { membres: number; gere: boolean };

// disponible: private messages are for adults; actif: switched on in this account.
export type Prives = { disponible: boolean; actif: boolean; conversations: Prive[]; salons: Salon[] };

export type ContactPrive = Membre & { role: Role };

export type CanalVue = {
  canal: Pick<Canal, 'id' | 'code' | 'type' | 'nom' | 'suivi' | 'epingler'> & {
    moderer: boolean;
    autre?: number | null;
    ouvert?: boolean;
    bloque?: boolean;
    match?: CanalMatch;
    gere?: boolean;
    membres?: number;
    photos: boolean;
  };
  messages: Message[];
  epingles: Message[];
  plus: boolean;
  // Last message read before this reading; null: never opened.
  vu: number | null;
  version: string;
  ecrivent: string[];
};

// Asked again with the version already received: nothing new but who is writing.
export type CanalInchange = { inchange: true; version: string; ecrivent: string[] };

export type Trouve = Pick<Message, 'id' | 'auteur' | 'auteur_id' | 'contenu' | 'date'> & { canal: Pick<Canal, 'id' | 'nom' | 'type'> };

export type Membre = { id: number; prenom: string; nom: string };

export type MembreCanal = Membre & { gere?: boolean };

export type Pref = { categorie: string; libelle: string; detail: string; active: boolean };

export type RoleNotif = 'joueur' | 'membre' | 'capitaine' | 'entraineur' | 'bureau' | 'admin';

// What this account hears about: by role, then subject by subject and channel by channel.
export type ReglagesNotif = {
  roles: { code: RoleNotif; libelle: string; detail: string; active: boolean }[];
  categories: Pref[];
  canaux: Pick<Canal, 'id' | 'nom' | 'type' | 'suivi'>[];
};

export type Essai = { appareils: number; acceptes: number; ecartes: number; erreurs: Record<string, number> };

export type Live = {
  match_id: string;
  joueur1: string;
  joueur2: string;
  score1: number;
  score2: number;
  set1: number;
  set2: number;
  service: number;
  rencontre_id?: number;
};

export type Role = 'membre' | 'entraineur' | 'bureau' | 'admin';

export type ClubInfo = {
  id: number;
  nom: string;
  numero_affiliation: string | null;
  ville: string | null;
  salle_nom: string | null;
  salle_adresse: string | null;
};

export type Main = 'droitier' | 'gaucher';
export type Style = 'attaque' | 'bloc' | 'defense' | 'tout';

// null: not said yet.
export type Jeu = { main: Main | null; style: Style | null };

// main, style: once the link is accepted.
export type Lien = Jeu & {
  id: number;
  joueur_id: number;
  nom: string;
  prenom: string;
  lien: 'moi' | 'enfant';
  statut: 'en_attente' | 'valide' | 'refuse';
};

export type Moi = {
  id: number;
  email: string;
  prenom: string;
  nom: string;
  role: Role;
  telephone: string | null;
  annuaire: boolean;
  doit_changer_mdp: boolean;
  prive: boolean;
  lecture: boolean;
  club: ClubInfo;
  joueurs: Lien[];
  equipes: Equipe[];
};

// appareil: device token, sent back at the next login on this device (see utils/jeton.ts).
export type Session = { jeton: string; appareil?: string; utilisateur: Moi };

export type Compte = {
  id: number;
  email: string;
  prenom: string;
  nom: string;
  role: Role;
  actif: boolean;
  cree_le: string;
  derniere_connexion: string | null;
  joueurs: Lien[];
};

export type Rattachement = {
  id: number;
  utilisateur_id: number;
  utilisateur: string;
  email: string;
  joueur_id: number;
  joueur: string;
  licence: string | null;
  lien: Lien['lien'];
  statut: Lien['statut'];
  cree_le: string;
};

export type StatutP = 'present' | 'absent_prevenu' | 'absent' | 'blesse';

export type Motif = 'blessure' | 'malade' | 'ecole_travail' | 'indisponible' | 'autre';

// statut null: no answer yet. par_encadrement: set by a coach, the member can no longer change it.
export type MonPointage = {
  joueur_id: number;
  prenom: string;
  nom: string;
  statut: StatutP | null;
  motif: Motif | null;
  motif_texte: string | null;
  par_encadrement: boolean;
  vient?: boolean; // « je viens », said before the session
};

export type SeanceBase = {
  id: number;
  date: string;
  heure_debut: string;
  heure_fin: string | null;
  lieu: string | null;
  titre: string | null;
  groupe_id: number | null;
  groupe: string | null;
  creneau_id: number | null;
  statut: 'prevue' | 'annulee';
  motif_annulation: string | null;
  ouvre: string | null;
  ferme: string | null;
  mes: MonPointage[];
  viennent?: string[]; // first names of those who said so and are not checked in yet
};

// One line of a session's programme: a drill of the app (cle), or what the coach wrote. nom: shown even by an app that does not
// know the drill yet.
export type LigneProgramme = { cle: string | null; nom: string; minutes: number };

// nb_prevenus and nb_attendus: coaches only. programme: the names, in order.
export type Seance = SeanceBase & { nb_presents: number; nb_prevenus?: number; nb_attendus?: number; programme?: string[] };

export type Seances = { seances: Seance[]; inscrit: boolean };

export type Effectif = MonPointage & { categorie: string | null; attendu: boolean };

// presents (first names): members; notes and effectif: coaches.
export type SeanceDetail = SeanceBase & {
  presents?: string[];
  notes?: string | null;
  effectif?: Effectif[];
  visiteurs?: Pick<EssaiVisite, 'id' | 'prenom' | 'age' | 'mot' | 'statut'>[];
  programme?: LigneProgramme[];
  precedent?: { date: string; exercices: LigneProgramme[] } | null; // last programme of the same group, coaches only
};

export type Creneau = {
  id: number;
  jour_semaine: number;
  heure_debut: string;
  heure_fin: string;
  lieu: string | null;
  entraineur_id: number | null;
  entraineur: string | null;
  saison: string;
};

export type Groupe = { id: number; nom: string; nb_joueurs: number; mien: boolean; creneaux: Creneau[]; joueurs?: number[] };

export type Fermeture = { id: number; groupe_id: number | null; groupe: string | null; du: string; au: string; motif: string };

export type Entraineur = { id: number; prenom: string; nom: string; role: Role };

export type LignePresence = {
  joueur_id: number;
  nom: string;
  prenom: string;
  categorie: string | null;
  groupes: string[];
  seances: number;
  present: number;
  absent_prevenu: number;
  absent: number;
  blesse: number;
  sans_reponse: number;
  pourcentage: number | null;
  pourcentage_30j: number | null;
};

export type TauxPeriode = { seances: number; pourcentage: number | null };

export type BilanPresences = TauxPeriode & {
  du: string;
  au: string;
  joueurs: LignePresence[];
  groupes: (TauxPeriode & { groupe_id: number; nom: string })[];
  mois: (TauxPeriode & { mois: string })[];
  motifs: Partial<Record<Motif, number>>;
};

// ---------------------------------------------------------------------------
// Championnat par équipes (lot 5)
// ---------------------------------------------------------------------------
export type Championnat = 'masculin' | 'feminin';
// reserve: comes if someone is missing.
export type Dispo = 'dispo' | 'reserve' | 'incertain' | 'indispo';
export type Issue = 'exempt' | 'forfait_pour' | 'forfait_contre' | 'penalite';
export type Resultat = 'victoire' | 'nul' | 'defaite' | 'forfait_pour' | 'forfait_contre' | 'penalite';
export type Convoc = 'convoque' | 'confirme' | 'decline';
export type StatutR = 'prevue' | 'reportee' | 'jouee';

export type Bilan = { joues: number; points: number; victoires: number; nuls: number; defaites: number };

export type EquipeBase = {
  id: number;
  saison: string;
  phase: number;
  championnat: Championnat;
  numero: number;
  nom: string;
  division: string | null;
  poule: string | null;
  nb_joueurs: number;
  rang: number | null;
  capitaine: { id: number; nom: string } | null;
};

export type Rencontre = {
  id: number;
  equipe_id: number;
  journee: number;
  date: string;
  heure: string | null;
  domicile: boolean;
  adversaire: string;
  lieu: string | null;
  statut: StatutR;
  issue: Issue | null;
  score_pour: number | null;
  score_contre: number | null;
  resultat: Resultat | null;
  publiee: boolean;
  officiel?: boolean;
};

export type MaConvoc = { joueur_id: number; prenom: string; statut: Convoc };

export type EquipeVue = EquipeBase & {
  bilan: Bilan;
  mienne: boolean;
  capitaine_moi: boolean;
  prochaine: Rencontre | null;
  derniere: Rencontre | null;
  fftt?: RangFFTT | null;
};

// Place in the poule, from the FFTT classement (cache).
export type RangFFTT = Place & { cle: string };

// Home: each club team, its place, its last result and its next match (with the opponent's place).
export type EquipeAccueil = Pick<EquipeVue, 'id' | 'nom' | 'numero' | 'championnat' | 'division' | 'mienne' | 'derniere'> & {
  fftt: RangFFTT | null;
  prochaine: (Rencontre & { adverse: Pick<Place, 'rang' | 'pts' | 'ga'> | null }) | null;
};

export type Convocation = Rencontre & { equipe: string; mes: MaConvoc[] };

export type PhaseRef = { saison: string; phase: number };

export type ChampVue = PhaseRef & {
  courante: PhaseRef & { en_cours: boolean };
  equipes: EquipeVue[];
  convocations: Convocation[];
  dispos_a_donner: number;
  capitaine: boolean;
  journees: { journee: number; date: string }[];
};

// Visible to the bureau and to the captains of the phase only.
export type Statuts = { etranger: boolean; mute: boolean; mutation_exceptionnelle: boolean; club_quitte: string | null };

export type MembreEquipe = Partial<Statuts> & {
  sexe?: string | null;
  joueur_id: number;
  prenom: string;
  nom: string;
  points: number | null;
  categorie: string | null;
  titulaire: boolean;
  rencontres: number;
  brule_en?: number | null;
  peut?: number[] | null;
};

export type EquipeDetail = EquipeBase & {
  bilan: Bilan;
  gere: boolean;
  joueurs: MembreEquipe[];
  effectif_saisi: boolean;
  rencontres: Rencontre[];
  fftt?: (Partial<RangFFTT> & { cle: string; classement?: LignePoule[]; egalites?: Egalite[] }) | null;
};

export type Aligne = { joueur_id: number; prenom: string; nom: string; points: number | null; position: number; statut?: Convoc };

export type Passager = { joueur_id: number; nom: string; mien: boolean };

export type Covoit = {
  id: number;
  conducteur: string;
  moi: boolean;
  places: number;
  libres: number;
  depart_lieu: string | null;
  depart_heure: string | null;
  commentaire: string | null;
  telephone: string | null;
  passagers: Passager[];
};

export type Alerte = { code: string; niveau: 'alerte' | 'info'; joueur_id: number | null; message: string };

export type RencontreDetail = Rencontre & {
  adresse: string | null;
  compte_rendu: string | null;
  equipe: EquipeBase;
  gere: boolean;
  bureau: boolean;
  juge_arbitre: { joueur_id: number; nom: string } | null;
  compo: Aligne[];
  compo_officielle?: boolean;
  mes: MaConvoc[];
  covoiturage: boolean;
  covoiturages: Covoit[];
  photos: Photo[];
  photos_ajout: boolean;
  sans_accord?: string[];
  alertes?: Alerte[];
  fftt?: { equipe: string; rencontre: string | null; feuille: boolean } | null;
  places: { nous: RangFFTT | null; eux: Pick<Place, 'rang' | 'pts' | 'ga'> | null };
  salle?: { nom: string | null; adresse: string | null; lat: number | null; lon: number | null; km: number | null } | null;
};

export type Suggestion = { joueurs: number[]; alertes: Alerte[] };

export type SyncLigne = {
  equipe: string;
  journee: number;
  date: string;
  heure: string | null;
  domicile: boolean;
  adversaire: string;
};

export type SyncFFTT = {
  simulation: boolean;
  saison: string;
  equipes: {
    equipe: string;
    phase: number;
    championnat: Championnat;
    division: string;
    poule: string | null;
    nouvelle: boolean;
    modifiee: boolean;
  }[];
  nouvelles: SyncLigne[];
  modifiees: SyncLigne[];
  inchangees: number;
  autres: string[];
  ecartees: string[];
};

export type Candidat = Statuts & {
  sexe: string | null;
  joueur_id: number;
  prenom: string;
  nom: string;
  points: number | null;
  categorie: string | null;
  type_licence: TypeLicence | null;
  equipe: { id: number; numero: number; nom: string } | null;
  habituelle: number | null;
  titulaire: boolean;
  dispo: Dispo | null;
  commentaire: string | null;
  libre: boolean;
  voiture: boolean;
  brule_en: number | null;
  equipes: Ouverture[];
  matchs: { journee: number; numero: number; type: TypeMatch }[];
  deja: string | null;
};

export type Candidats = { joueurs: Candidat[]; compo: { joueur_id: number; statut: Convoc }[]; alertes: Alerte[] };

// How a match counts: played, on the sheet of a match won by forfeit or of a team without a match, or carried over from the
// journée before (team without a match, no sheet sent).
export type TypeMatch = 'feuille' | 'forfait' | 'exempt' | 'reconduite';

export type MotifFerme = 'licence' | 'brulage' | 'meme_poule' | 'points' | 'mutation';

// A team seen from a player: motif null, he can play in it; apres: team where one more match with it would burn him.
export type Ouverture = { numero: number; motif: MotifFerme | null; apres: number | null };

// prevu: published line-up of a match to come, not counted yet.
export type MatchJoue = { journee: number; numero: number; prevu: boolean; type: TypeMatch };

export type BrulageJoueur = {
  joueur_id: number;
  prenom: string;
  nom: string;
  sexe: string | null;
  points: number | null;
  championnat: Championnat;
  equipe: number | null;
  brule_en: number | null;
  reste: number | null;
  equipes: Ouverture[];
  matchs: MatchJoue[];
};

export type BrulageEquipe = Pick<EquipeBase, 'id' | 'championnat' | 'numero' | 'nom' | 'division'> & {
  points_min: number | null;
  points_max: number | null;
};

// feuilles: matches played and sheets read from the FFTT; reconduites: matches whose sheet the captain can still enter.
export type Brulage = PhaseRef & {
  seuil: number | null;
  joueurs: BrulageJoueur[];
  equipes: BrulageEquipe[];
  journees: { journee: number; date: string; passee: boolean }[];
  feuilles: { jouees: number; lues: number };
  reconduites: { rencontre_id: number; journee: number; issue: Issue; numero: number; gere: boolean }[];
};

// A moment when the club plays: « sam-ap », « dim-ma »…
export type Creno = { code: string; date: string; heure: string | null; equipes: string[] };

export type ReponseDispo = { statut: Dispo; commentaire: string | null; sauf: string[]; voiture: boolean };

export type MaDispo = ReponseDispo & { journee: number };

// peut: teams still open to the player; null while an official sheet of the phase is missing.
export type DispoJoueur = {
  joueur_id: number;
  prenom: string;
  nom: string;
  sexe: string | null;
  equipe: string | null;
  brule_en: number | null;
  peut: number[] | null;
  dispos: MaDispo[];
};

export type JourneeDispo = { journee: number; date: string; passee: boolean; creneaux: Creno[] };

// encadre: captain of a team of the phase, or bureau.
export type Dispos = PhaseRef & { encadre: boolean; joueurs: DispoJoueur[]; journees: JourneeDispo[] };

// Captains and bureau: every player's answers. attendu: plays the championship; compte: can be reminded.
export type DispoLigne = {
  joueur_id: number;
  prenom: string;
  nom: string;
  points: number | null;
  equipe: number | null;
  feminin: boolean;
  attendu: boolean;
  compte: boolean;
  peut: number[];
  dispos: Record<string, ReponseDispo | undefined>;
};

export type TableauDispos = PhaseRef & {
  joueurs: DispoLigne[];
  journees: (JourneeDispo & { places: number; relance: boolean })[];
};

export type ModePrevision = 'equilibre' | 'niveau';

type FichePrevue = {
  joueur_id: number;
  prenom: string;
  nom: string;
  sexe: string | null;
  points: number | null;
  equipe: number | null;
};

// brule: team where this match burns the player, who can no longer play in his own.
export type LignePrevue = FichePrevue & { dispo: Dispo | null; voiture: boolean; brule: number | null };

export type RencontrePrevue = Rencontre & {
  gardee: 'publiee' | 'brouillon' | null;
  gere: boolean;
  joueurs: LignePrevue[];
  doubles: number[][];
  manque: number;
  remplacants: LignePrevue[];
  alertes: Alerte[];
};

export type JourneePrevue = { journee: number; date: string; rencontres: RencontrePrevue[] };

// plan: journée to team number, for the matches to come.
export type JoueurPrevu = FichePrevue & {
  championnat: Championnat;
  joues: number;
  brule_en: number | null;
  brule_fin: number | null;
  plan: Record<string, number | undefined>;
};

// types: without a calendar, the starting teams of the phase `types_pour`.
export type Prevision = PhaseRef & {
  mode: ModePrevision;
  garder: boolean;
  seuil: number | null;
  equipes: (EquipeBase & { gere: boolean })[];
  journees: JourneePrevue[];
  joueurs: JoueurPrevu[];
  types: { equipe_id: number; titulaires: FichePrevue[]; doubles: number[][]; remplacants: FichePrevue[] }[];
  types_pour: PhaseRef | null;
};

// chance: percentage of winning that doubles against the pairs of the division (adversaires), or a team of the same level.
// What goes well together in the hands and styles of two partners.
export type Accord = 'mains' | 'attaque_bloc' | 'defense_defense';

export type PaireConseil = DoubleLigne & { joueurs: number[]; chance: number; accords: Accord[] };

export type ChoixDoubles = { gagnes: number; paires: PaireConseil[] };

// raison: what sets the first choice apart from the second.
export type RaisonDoubles = 'equilibre' | 'forte' | 'jeu' | 'entente' | 'habitude' | 'serre';

export type ConseilDoubles = {
  choix: ChoixDoubles[];
  raison: RaisonDoubles | null;
  adversaires: { points: number; paires: number; division: string | null } | null;
};

export type JoueurDouble = VD &
  Jeu & {
    joueur_id: number;
    prenom: string;
    nom: string;
    sexe: string | null;
    points: number | null;
  };

export type ConseilJoueurs = ConseilDoubles & { joueurs: JoueurDouble[] };

// joueurs: line-up of the next match (origine), or the starting players of the phase while there is no calendar (depart).
export type EquipeDoubles = EquipeBase &
  ConseilDoubles & {
    gere: boolean;
    rencontre: Rencontre | null;
    origine: 'publiee' | 'brouillon' | 'proposee' | 'depart' | null;
    joueurs: number[];
  };

export type DoublesClub = PhaseRef & {
  feuilles: { jouees: number; lues: number };
  equipes: EquipeDoubles[];
  joueurs: JoueurDouble[];
};

export type Regle = {
  code: string;
  libelle: string;
  article: string;
  nombre: boolean;
  defaut: number | null;
  valeur?: number | null;
  divisions?: { division: string; valeur: number | null }[];
};

// id null: grade read from the FFTT (internal uses), not removable here.
export type Officiel = { id: number | null; joueur_id: number; grade: string; prenom: string; nom: string; fftt?: boolean };

// fftt: étranger and muté come from the FFTT (internal uses) and are corrected in SPID.
export type StatutJoueur = Statuts & { joueur_id: number; prenom: string; nom: string; points: number | null; fftt?: boolean };

export type CompteMini = { id: number; prenom: string; nom: string };

export type CalLigne = {
  ligne: number;
  equipe: string;
  journee: number;
  date: string;
  heure: string | null;
  domicile: boolean;
  adversaire: string;
  lieu: string | null;
  adresse: string | null;
  issue: Issue | null;
};

export type ImportCal = PhaseRef & {
  simulation: boolean;
  nouvelles: CalLigne[];
  modifiees: CalLigne[];
  inchangees: number;
  erreurs: { ligne: number; motif: string }[];
};

export type MaRencontre = Rencontre & {
  equipe: string;
  saison: string;
  phase: number;
  mes: { joueur_id: number; prenom: string; dispo: Dispo | null }[];
};

export type MesPoints = {
  joueur_id: number;
  prenom: string;
  id: string;
  points: number | null;
  clt: number | null;
  mois: number | null;
  progression: number | null;
};

export type Accueil = {
  a_faire: {
    dispos: number;
    convocations: number;
    agenda: number;
    image: number;
    dossier: number;
    sondages: number;
    signalements: number;
    jeu: number;
    reprise?: number;
    essais?: number;
  };
  convocation: Convocation | null;
  rencontre: MaRencontre | null;
  non_lus: { annonces: number; messages: number; matchs?: number };
  salle: { etat: SalleEtat | null; annoncer: boolean; viennent?: number };
  // The next list where someone is missing: a home day of one of my teams, or an event I come to.
  entraide?: { jour: string; manque: number; rencontre_id?: number; evenement_id?: number; titre?: string } | null;
  criterium: CritAccueil | null;
  points?: MesPoints[];
  equipes: EquipeAccueil[];
};

export type SalleEtat = { statut: 'ouverte' | 'fermee'; message: string | null; le: string; par: string };

export type Salle = { etat: SalleEtat | null; annoncer: boolean; gerer: boolean; porteurs?: Membre[] };

export type SansAccord = { joueur_id: number; prenom: string; nom: string; categorie: string | null; refus: boolean };

// Statuses only: no document and no medical detail is ever stored. licence_fftt: validated by the FFTT, nothing to tick.
export type DossierEtat = {
  licence: boolean;
  cotisation: boolean;
  sante: boolean;
  autorisation: boolean | null;
  complet: boolean;
  manque: string[];
  licence_fftt?: boolean;
};

type Image = { image: boolean | null; image_source: 'app' | 'papier' | null; image_le: string | null };

export type SuiviLicencie = Image & {
  joueur_id: number;
  prenom: string;
  nom: string;
  lien: 'moi' | 'enfant';
  mineur: boolean;
  repondre: boolean;
  dossier: DossierEtat | null;
};

export type Suivi = { saison: string; licencies: SuiviLicencie[] };

export type DossierLigne = Image & {
  joueur_id: number;
  prenom: string;
  nom: string;
  categorie: string | null;
  mineur: boolean;
  type_licence: TypeLicence | null;
  comptes: number;
  reprise?: RepriseChoix | null; // what he had said before the season
  dossier: DossierEtat | null;
};

export type Dossiers = {
  saison: string;
  joueurs: DossierLigne[];
  resume: { dossiers: number; complets: number; image_oui: number; image_non: number; image_sans: number };
};

export type DocCategorie = 'club' | 'inscription' | 'autre';

export type Doc = { id: number; titre: string; url: string; categorie: DocCategorie };

export type Contact = { id: number; prenom: string; nom: string; telephone: string; equipes: string[] };

export type MotifMaillot = 'uni' | 'bande' | 'diagonale' | 'rayures' | 'cotes' | 'epaules' | 'degrade';
export type MotifShort = 'uni' | 'bande' | 'cotes';
export type ColForme = 'rond' | 'v' | 'polo';

// Drawing model of a club outfit (colours are #RRGGBB).
export type TenueModele = {
  maillot: {
    fond: string;
    manches: string;
    col: string;
    col_forme: ColForme;
    motif: MotifMaillot;
    motif_couleur: string;
    texte: string;
    texte_couleur: string;
  };
  short: { fond: string; motif: MotifShort; motif_couleur: string };
};

export type Tenue = { id: number; nom: string; periode: string | null; actuelle: boolean; modele: TenueModele };

// A member's own design, kept on the device only.
export type Creation = { id: string; nom: string; modele: TenueModele };

export type SondageOption = { id: number; libelle: string; votes: number; moi: boolean; noms?: string[] };

export type Sondage = {
  id: number;
  question: string;
  multiple: boolean;
  anonyme: boolean;
  cloture: string | null;
  ouvert: boolean;
  cree_le: string;
  auteur: string;
  auteur_id: number | null;
  gerer: boolean;
  votants: number;
  a_vote: boolean;
  options: SondageOption[];
};

export type SignalCategorie = 'table' | 'filet' | 'separations' | 'balles' | 'eclairage' | 'sol' | 'vestiaires' | 'autre';
export type SignalStatut = 'ouvert' | 'en_cours' | 'resolu';

export type Signalement = {
  id: number;
  categorie: SignalCategorie;
  objet: string | null;
  detail: string;
  statut: SignalStatut;
  reponse: string | null;
  cree_le: string;
  maj_le: string;
  auteur: string;
  moi: boolean;
  gerer: boolean;
};

// Journal de sécurité (admin) : 50 événements par page, résumé des dernières 24 heures par type
export type JournalEvt = {
  id: number;
  le: string;
  type: string;
  libelle: string;
  alerte: boolean;
  compte: string | null;
  cible: string | null;
  ip: string | null;
  detail: string | null;
};

export type Journal = { evenements: JournalEvt[]; suite: boolean; resume: Record<string, number>; types: Record<string, string> };
