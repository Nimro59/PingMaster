import type { Ionicons } from '@expo/vector-icons';
import type { ComponentProps } from 'react';

export type IconName = ComponentProps<typeof Ionicons>['name'];

export type Joueur = {
  id: number;
  nom: string;
  prenom: string;
  points: number;
  club?: string | null;
  licence?: string | null;
  sexe?: string | null;
  categorie?: string | null;
  type_licence?: 'traditionnelle' | 'promotionnelle' | 'loisir' | null;
  actif?: boolean;
};

export type Assiduite = {
  nom: string;
  total: number;
  present: number;
  pourcentage: number;
};

export type Post = {
  id: number;
  auteur: string;
  date: string;
  titre: string;
  contenu: string;
  type?: string;
};

export type Evenement = {
  id: number;
  titre: string;
  date: string;
  heure: string;
  type: string;
  lieu: string;
  description?: string | null;
};

export type Statut = 'inscription' | 'poules' | 'tableau' | 'termine';

export type Tournoi = {
  id: number;
  nom: string;
  date: string;
  status: Statut;
  nb_tables: number;
};

export type Participant = {
  id: number;
  joueur_id?: number | null;
  nom: string;
  points: number;
  rang?: number;
};

export type Match = {
  id: number;
  j1: string;
  j2: string;
  s1: number;
  s2: number;
  termine: boolean | number;
  tour: string;
};

export type Poule = {
  joueurs: Participant[];
  matchs: Match[];
};

export type Poules = Record<string, Poule>;

export type Message = {
  id: number;
  club_id?: number;
  auteur_id: number | null;
  auteur: string;
  contenu: string;
  date: string;
};

export type Live = {
  match_id: string;
  joueur1: string;
  joueur2: string;
  score1: number;
  score2: number;
  set1: number;
  set2: number;
  service: number;
};

export type LiveWtt = {
  id: string;
  joueur1: string;
  joueur2: string;
  score: string;
  statut: string;
};

export type Historique = {
  stats: {
    total_matchs: number;
    victoires: number;
    defaites: number;
    ratio: number;
    best_perf: number;
    worst_contre: number;
  };
  courbe: { match: string; points: number }[];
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

export type Lien = {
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
  doit_changer_mdp: boolean;
  club: ClubInfo;
  joueurs: Lien[];
  equipes: { id: number; nom: string }[];
};

export type Session = { jeton: string; utilisateur: Moi };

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
