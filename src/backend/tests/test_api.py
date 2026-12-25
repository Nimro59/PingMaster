"""Scénario de test complet de l'API PingMaster.

Lancement (depuis src/backend) :
    python tests/test_api.py

Par défaut, les tests utilisent une base SQLite temporaire (la base pingpong.db n'est pas touchée).
Pour tester PostgreSQL, définir DATABASE_URL vers une base NEUVE et DÉDIÉE aux tests : elle sera remplie de données
fictives. Le test crée d'abord le schéma d'avant le lot 1 (avec quelques lignes) pour vérifier la mise à niveau.
Il s'arrête sans rien écrire si la base contient déjà des comptes.
"""
import asyncio
import base64
import contextlib
import csv
import io
import json
import os
import random
import re
import struct
import subprocess
import sys
import tempfile
import time
import tracemalloc
import zipfile
from collections import deque
from types import SimpleNamespace
from datetime import date, datetime, timedelta, timezone

ADMIN = "chef@test.fr"
SECRET = "secret-de-test-pingmaster-0123456789abcdef"
os.environ["ADMIN_EMAIL"] = ADMIN
os.environ["JWT_SECRET"] = SECRET
os.environ["BCRYPT_ROUNDS"] = "4"
TASKS = "tache-de-test-inventee-0123456789-abcdefghij"  # 44 caractères
os.environ["TASKS_TOKEN"] = TASKS
for variable in ("PUSH_POUR", "EXPO_ACCESS_TOKEN"):
    os.environ.pop(variable, None)
if not os.getenv("DATABASE_URL"):
    os.environ["SQLITE_PATH"] = os.path.join(tempfile.mkdtemp(), "test_pingmaster.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import jwt  # noqa: E402
import openpyxl  # noqa: E402
from fastapi import BackgroundTasks, FastAPI  # noqa: E402
from fastapi.routing import APIRoute, iter_route_contexts  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import api  # noqa: E402
import canaux  # noqa: E402
import championnat  # noqa: E402
import database  # noqa: E402
import doubles  # noqa: E402
import entrainements  # noqa: E402
import fftt  # noqa: E402
import import_licencies  # noqa: E402
import push  # noqa: E402
import qualites  # noqa: E402
import journal as jsec  # noqa: E402  (« journal » sert de variable plus bas)
import mdp as politique  # noqa: E402
import protections  # noqa: E402
import sauvegarde  # noqa: E402
import securite  # noqa: E402
import smartping  # noqa: E402

class _BaseJetable(database._Sqlite):
    """Base temporaire : les écritures n'attendent pas le disque (suite presque deux fois plus rapide)."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.execute("PRAGMA synchronous = OFF")


database._Sqlite = _BaseJetable
protections.DEBIT_ACTIF = False  # testée à part (AI4) : les tests enchaînent des centaines de requêtes par seconde
jsec.ALERTES = False

ENGINE = "PostgreSQL" if os.getenv("DATABASE_URL") else "SQLite"
ok_count = 0


class FauxExpo:
    """Remplace push.poster : aucun appel réseau. Enregistre chaque appel, puis répond par le premier élément de
    `reponses` ((statut, json), exception, fonction du corps, ou None = réponse par défaut). Par défaut : un ticket
    par message (`tickets` : jeton -> ticket, « ok » sinon) ; pour les reçus, ceux de `recus` (absent = pas prêt)."""

    def __init__(self):
        self.appels, self.reponses, self.tickets, self.recus, self.n = [], deque(), {}, {}, 0

    def __call__(self, url, corps, entetes, delai=push.DELAI):
        self.appels.append({"url": url, "corps": corps, "entetes": dict(entetes), "delai": delai})
        r = self.reponses.popleft() if self.reponses else None
        if isinstance(r, Exception):
            raise r
        if callable(r):
            return r(corps)
        if r is not None:
            return r
        if url == push.URL_ENVOI:
            return 200, {"data": [self.tickets.get(m["to"]) or self.ticket() for m in corps]}
        return 200, {"data": {i: self.recus[i] for i in corps["ids"] if i in self.recus}}

    def ticket(self):
        self.n += 1
        return {"status": "ok", "id": f"tk-{self.n:05}"}

    def envois(self):
        return [a for a in self.appels if a["url"] == push.URL_ENVOI]

    def messages(self):
        return [m for a in self.envois() for m in a["corps"]]

    def vider(self):
        for liste in (self.appels, self.reponses):
            liste.clear()
        self.tickets.clear()
        self.recus.clear()


# Aucune section ne touche le réseau : sans appareil enregistré, poster n'est même pas appelé
poster_reel, expo, pauses = push.poster, FauxExpo(), []
push.poster, push.attendre = expo, pauses.append

NUMERO = "00000000"  # numéro d'affiliation du club de test (section A)
MDP_FFTT = "mdp-de-test"
os.environ.update(FFTT_ID="T999", FFTT_MDP=MDP_FFTT, FFTT_SERIE="SERIEDETEST0001")
for variable in ("FFTT_ACTIF", "FFTT_REGISTRE", "FFTT_INTERNE", "FFTT_ADVERSAIRES", "FFTT_FIN"):
    os.environ.pop(variable, None)


class FauxFFTT:
    """Remplace smartping.transport : répond comme l'API Smartping. licences : licence -> champs de xml_licence_b (club
    NUMERO) ; clubs : numéro d'un autre club -> enregistrements ; fiches : licence -> {flux : [enregistrements]} ;
    equipes : numéro de club -> équipes (xml_equipe) ; poules : (D1, cx_poule) -> {« tour » : rencontres,
    « classement » : lignes} ; feuilles : renc_id -> [(élément, enregistrement)] ; salles : numéro de club -> salle ;
    organismes : liste ; epreuves : organisme -> épreuves ; divisions : (organisme, épreuve) -> divisions ; indiv :
    division -> {« tours » : tableaux, « tableaux » : cx_tableau -> {« classement », « partie »}} (critérium) ; generaux :
    division -> classement général (xml_res_cla).
    Vérifie la signature de chaque appel et l'enregistre (flux, paramètres propres). reponses : réponses imposées
    (octets, ou exception levée), dans l'ordre ; pannes : flux toujours en panne."""

    def __init__(self):
        self.appels, self.licences, self.clubs, self.fiches, self.reponses, self.pannes = [], {}, {}, {}, deque(), set()
        self.equipes, self.poules, self.feuilles, self.salles = {}, {}, {}, {}
        self.organismes, self.epreuves, self.divisions, self.indiv, self.generaux = [], {}, {}, {}, {}

    def __call__(self, url, params):
        script = url.rsplit("/", 1)[1].removesuffix(".php")
        if params["tmc"] != smartping.signer(params["tm"], MDP_FFTT) or params["id"] != "T999":
            return xml_fftt("autorisation", [{"statut": "0", "motif": "Cryptage incorrect"}], racine=False)
        self.appels.append((script, {k: v for k, v in params.items() if k not in ("serie", "tm", "tmc", "id")}))
        if self.reponses:
            r = self.reponses.popleft()
            if isinstance(r, Exception):
                raise r
            return r
        if script in self.pannes:
            raise smartping._Panne("panne simulée")
        if script == "xml_licence_b":
            club = params.get("club")
            return xml_fftt("licence", list(self.licences.values()) if club == NUMERO else self.clubs.get(club, []))
        if script == "xml_equipe":
            return xml_fftt("equipe", self.equipes.get(params.get("numclu"), []))
        if script == "xml_result_equ":
            tag = "classement" if params.get("action") == "classement" else "tour"
            return xml_fftt(tag, self.poules.get((params.get("D1"), params.get("cx_poule")), {}).get(tag, []))
        if script == "xml_chp_renc":
            return xml_multi(self.feuilles.get(params.get("renc_id"), []))
        if script == "xml_club_detail":
            return xml_fftt("club", [self.salles[params["club"]]] if params.get("club") in self.salles else [])
        if script == "xml_organisme":
            return xml_fftt("organisme", self.organismes)
        if script == "xml_epreuve":
            return xml_fftt("epreuve", self.epreuves.get(params.get("organisme"), []))
        if script == "xml_division":
            return xml_fftt("division", self.divisions.get((params.get("organisme"), params.get("epreuve")), []))
        if script == "xml_result_indiv":
            d = self.indiv.get(params.get("res_division"), {})
            if params.get("action") == "poule":
                return xml_fftt("tour", d.get("tours", []))
            tag, tabs = "partie" if params.get("action") == "partie" else "classement", d.get("tableaux", {})
            choisis = [tabs.get(params["cx_tableau"], {})] if params.get("cx_tableau") else list(tabs.values())
            return xml_fftt(tag, [x for t in choisis for x in t.get(tag, [])])
        if script == "xml_res_cla":
            return xml_fftt("classement", self.generaux.get(params.get("res_division"), []))
        lic = params.get("licence") or params.get("numlic")
        tag = next(iter(smartping.CHAMPS[script]))
        return xml_fftt(tag, self.fiches.get(lic, {}).get(script, []))

    def vider(self):
        self.appels.clear()
        self.reponses.clear()
        self.pannes.clear()

    def flux(self):
        return [script for script, _ in self.appels]


def xml_fftt(tag, enregistrements, racine=True):
    """Réponse XML de l'API, en ISO-8859-1 comme la vraie (racine=False : un seul élément, sans <liste>)."""
    def element(r):
        return f"<{tag}>" + "".join(f"<{k}>{xml_texte(v)}</{k}>" for k, v in r.items()) + f"</{tag}>"
    corps = "".join(element(r) for r in enregistrements)
    if not racine:
        corps = corps.replace(f"<{tag}>", f"<{tag}>\n", 1)
    return ('<?xml version="1.0" encoding="ISO-8859-1"?>\n' + (f"<liste>{corps}</liste>" if racine else corps)).encode("latin-1")


XML_ENTETE = '<?xml version="1.0" encoding="ISO-8859-1"?>' + chr(10)


def xml_multi(elements):
    """Réponse à plusieurs éléments (feuille de rencontre) : [(élément, enregistrement)]."""
    corps = "".join(f"<{tag}>" + "".join(f"<{k}>{xml_texte(v)}</{k}>" for k, v in r.items()) + f"</{tag}>"
                    for tag, r in elements)
    return (XML_ENTETE + f"<liste>{corps}</liste>").encode("latin-1")


def xml_texte(v):
    return str(v).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def licence_fftt(licence, nom, prenom, points=None, officiels=None, type_="T", sexe="M", cat="S", valide=True, initiaux=None):
    """Licencié du club pour la fausse API ; points : situation mensuelle (officiels : même valeur par défaut)."""
    officiels = points if officiels is None else officiels
    faux_fftt.licences[licence] = {
        "idlicence": f"9{licence}", "licence": licence, "nom": nom, "prenom": prenom, "sexe": sexe, "cat": cat,
        "type": type_, "validation": "01/09/2026" if valide else "", "certif": "C", "natio": "F", "mutation": "",
        "point": "" if officiels is None else f"{officiels:g}", "pointm": "" if points is None else f"{points:g}",
        "apointm": "", "initm": "" if initiaux is None else f"{initiaux:g}."}
    oublier_fftt()


def oublier_fftt():
    """Vide le cache des réponses (les licenciés de la fausse API ont changé)."""
    sql("DELETE FROM fftt_cache")


faux_fftt = FauxFFTT()
smartping.transport, smartping.ESPACE, smartping.RELANCE, smartping.REPOS = faux_fftt, 0, 0, 0


def ok(cond, msg):
    global ok_count
    if not cond:
        raise AssertionError(f"[{ENGINE}] ÉCHEC : {msg}")
    ok_count += 1


def sql(query, params=()):
    """Requête directe sur la base de test (vérifications hors API)."""
    conn = database.get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute(query, params)
        res = [tuple(r) for r in cur.fetchall()] if cur.description else None
        conn.commit()
        return res
    finally:
        conn.close()


def cols(table):
    conn = database.get_db_connection()
    try:
        return database.colonnes(conn.cursor(), table)
    finally:
        conn.close()


# =====================================================================
# 0. Mise à niveau d'une base antérieure au lot 1 (schéma « socle », sans schema_version)
# =====================================================================
ANCIENNES = ["joueurs", "presences", "posts", "evenements", "matchs", "tournois",
             "participants_tournoi", "matchs_tournoi", "messages"]
conn = database.get_db_connection()
cur = conn.cursor()
vierge = not database.colonnes(cur, "joueurs")
if database.colonnes(cur, "utilisateurs"):
    cur.execute("SELECT COUNT(*) FROM utilisateurs")
    if cur.fetchone()[0]:
        conn.close()
        sys.exit(f"[{ENGINE}] Base non vide (comptes existants) : lancer les tests sur une base neuve.")
if vierge:
    database._socle(cur)
    a = database.insert(cur, "INSERT INTO joueurs (licence, nom, prenom, points) VALUES (?, ?, ?, ?)",
                        ("OLD-1", "Ancien", "Alice", 800))
    b = database.insert(cur, "INSERT INTO joueurs (licence, nom, prenom, points) VALUES (?, ?, ?, ?)",
                        ("OLD-2", "Ancien", "Bob", 700))
    cur.execute("INSERT INTO presences (joueur_id, date, statut) VALUES (?, ?, ?)", (a, "2026-01-05", "present"))
    # Doublon du même jour (le plus récent gagne), date « JJ-MM-AAAA » de l'ancienne app, date illisible
    for j_, jour_, statut_ in ((a, "2026-01-05", "absent"), (b, "05-01-2026", "present"), (b, "hier", "present")):
        cur.execute("INSERT INTO presences (joueur_id, date, statut) VALUES (?, ?, ?)", (j_, jour_, statut_))
    cur.execute("INSERT INTO posts (auteur, titre, contenu) VALUES (?, ?, ?)", ("Coach", "Ancien post", "x"))
    cur.execute("INSERT INTO evenements (titre, date, heure) VALUES (?, ?, ?)", ("Ancien évènement", "2026-01-05", "18:00"))
    cur.execute("INSERT INTO matchs (gagnant_id, perdant_id, points_echanges, points_perdus) VALUES (?, ?, ?, ?)",
                (a, b, 6, 5))
    t_old = database.insert(cur, "INSERT INTO tournois (nom) VALUES (?)", ("Ancien tournoi",))
    cur.execute("INSERT INTO participants_tournoi (tournoi_id, joueur_id, points_depart) VALUES (?, ?, ?)",
                (t_old, a, 800))
    # club_id envoyés par l'ancienne application : club 1, clubs de démonstration, absent
    for club_id in (1, 2, 987654321, None):
        cur.execute("INSERT INTO messages (club_id, auteur, contenu) VALUES (?, ?, ?)", (club_id, "Vieux", "ancien message"))
    conn.commit()
conn.close()


def versions():
    return [r[0] for r in sql("SELECT version FROM schema_version ORDER BY version")]


if vierge:
    # Base du lot 1 (production avant le lot 2), puis lignes écrites avec l'ancien vocabulaire
    migrations, database.MIGRATIONS = database.MIGRATIONS, database.MIGRATIONS[:2]
    database.initialiser_db()
    database.MIGRATIONS = migrations
    ok(versions() == [1, 2], "base du lot 1 : schema_version = [1, 2]")
    for nom, licence, type_ in [("Trad", "", "traditionnelle"), ("Promo", "  ", "promotionnelle"),
                                ("Lois", None, "loisir"), ("Sans", "L1-4", None)]:
        sql("INSERT INTO joueurs (licence, nom, prenom, points, type_licence) VALUES (?, ?, ?, ?, ?)",
            (licence, nom, "Lot1", 600, type_))
    avant = {t: sql(f"SELECT COUNT(*) FROM {t}")[0][0] for t in ANCIENNES}
    for passage in (1, 2):
        database.initialiser_db()
        ok(versions() == list(range(1, 20)), f"schema_version = [1 … 19] (passage {passage})")
        ok({"messages_recus", "lecture"} <= cols("utilisateurs"), "migration 16 : messages reçus, confirmations de lecture")
        ok({"reponse_a", "modifie_le", "transfere", "systeme", "cle"} <= cols("messages") and cols("reactions") == {"message_id", "utilisateur_id", "emoji", "le"}
           and cols("salon_membres") == {"canal_id", "utilisateur_id", "gere", "depuis", "le"}, "migration 17 : réponses, réactions, groupes")
        ok(cols("fftt_cache") == {"cle", "contenu", "recu"} and cols("reglages") == {"cle", "valeur"}
           and sql("SELECT COUNT(*) FROM joueurs WHERE points IS NOT NULL") == [(0,)]
           and sql("SELECT COUNT(*) FROM points_historique") == [(0,)],
           "migration 13 : cache FFTT, réglages ; points des imports et leur historique effacés (la FFTT seule)")
        ok({t: sql(f"SELECT COUNT(*) FROM {t}")[0][0] for t in ANCIENNES} == avant, "lignes conservées")
        ok(sorted(sql("SELECT licence, club_id, actif FROM joueurs WHERE prenom <> ?", ("Lot1",)))
           == [("OLD-1", 1, 1), ("OLD-2", 1, 1)], "joueurs existants : club_id = 1, actif = 1")
        ok(sorted(sql("SELECT nom, licence, type_licence FROM joueurs WHERE prenom = ?", ("Lot1",)))
           == [("Lois", None, "non_licencie"), ("Promo", None, "loisir"), ("Sans", "L1-4", None),
               ("Trad", None, "competition")], "migration 3 : licences vides -> NULL, nouveau vocabulaire du type")
        ok("maj_le" in cols("joueurs"), "colonne joueurs.maj_le")
        ok(cols("points_historique") == {"id", "club_id", "joueur_id", "date", "points", "source"},
           "table points_historique (colonnes exactes)")
        ok(cols("imports") == {"id", "club_id", "utilisateur_id", "date", "lignes", "nouveaux", "modifies",
                               "rapproches", "reactives", "desactives", "erreurs", "cree_le"},
           "journal imports : ni nom de fichier ni contenu")
        for t in ("posts", "evenements", "presences", "tournois", "matchs", "messages"):
            ok(sql(f"SELECT DISTINCT club_id FROM {t}") == [(1,)], f"{t}.club_id = 1")
        ok(sql("SELECT id, nom, code_invitation_hash FROM club") == [(1, "Mon club", None)], "club n°1 créé, sans code")
        ok(sql("SELECT COUNT(*) FROM utilisateurs")[0][0] == 0, "table utilisateurs vide")
        ok(sql("SELECT COUNT(*) FROM utilisateur_joueurs")[0][0] == 0, "table utilisateur_joueurs vide")
        ok({"sexe", "categorie", "type_licence"} <= cols("joueurs"), "nouvelles colonnes joueurs")
        ok("auteur_id" in cols("posts") and "auteur_id" in cols("messages"), "colonnes auteur_id")
        ok(sql("SELECT auteur_id, club_id FROM messages") == [(None, 1)] * 4,
           "anciens messages (clubs de démonstration compris) rattachés au club 1, sans auteur_id")
        ok(cols("appareils") == {"id", "utilisateur_id", "expo_token", "plateforme", "version", "actif", "cree_le", "maj_le",
                                 "cles", "bandeau"}, "migrations 4, 11 et 17 : table appareils (colonnes exactes)")
        ok(cols("preferences_notif") == {"utilisateur_id", "categorie", "active"}, "table preferences_notif (colonnes exactes)")
        ok(cols("tickets_push") == {"id", "appareil_id", "cree_le"}, "table tickets_push : aucune donnée personnelle")
        ok("important" in cols("posts") and "mentions" in cols("messages")
           and {"statut", "motif_annulation", "maj_le", "auteur_id"} <= cols("evenements"), "migration 4 : nouvelles colonnes")
        ok(sql("SELECT important FROM posts") == [(0,)], "ancienne annonce : important = 0")
        ok(sql("SELECT statut, motif_annulation, maj_le, auteur_id FROM evenements") == [("prevu", None, None, None)],
           "ancien événement : prévu, sans motif, sans auteur")
        ok(sql("SELECT DISTINCT mentions FROM messages") == [(None,)], "anciens messages : sans mentions")
        ok(all(sql(f"SELECT COUNT(*) FROM {t}") == [(0,)] for t in ("appareils", "preferences_notif", "tickets_push")),
           "nouvelles tables vides")
        ok({"seance_id", "motif", "motif_texte", "pointe_par", "par_encadrement", "pointe_le", "date"} <= cols("presences"),
           "migration 5 : presences complétée sur place (date gardée pour l'ancienne API)")
        ok(cols("seances") == {"id", "club_id", "creneau_id", "groupe_id", "fermeture_id", "titre", "date", "heure_debut",
                               "heure_fin", "lieu", "statut", "motif_annulation", "notes", "maj_le", "programme"}, "table seances")
        ok(sql("SELECT date, titre, groupe_id, creneau_id, heure_debut, statut FROM seances")
           == [("2026-01-05", "Entraînement", None, None, "", "prevue")], "anciens pointages : une séance ponctuelle par jour")
        ok(sorted(sql("SELECT j.licence, p.statut, p.date, p.par_encadrement FROM presences p "
                      "JOIN joueurs j ON j.id = p.joueur_id WHERE p.seance_id IS NOT NULL"))
           == [("OLD-1", "absent", "2026-01-05", 0), ("OLD-2", "present", "2026-01-05", 0)],
           "doublon : le plus récent gagne ; date JJ-MM-AAAA reprise")
        ok(sql("SELECT COUNT(*) FROM presences WHERE seance_id IS NULL") == [(2,)],
           "doublon ancien et date illisible : gardés, sans séance (ignorés)")
        ok(all(sql(f"SELECT COUNT(*) FROM {t}") == [(0,)] for t in ("groupes", "joueur_groupes", "creneaux", "fermetures")),
           "tables du lot 4 vides")
        ok(cols("equipes") == {"id", "club_id", "saison", "phase", "championnat", "numero", "nom", "division", "poule",
                               "nb_joueurs", "capitaine_id", "rang", "maj_le"}
           and cols("rencontres") == {"id", "club_id", "equipe_id", "journee", "date", "heure", "domicile", "adversaire",
                                      "lieu", "adresse", "statut", "issue", "score_pour", "score_contre", "compte_rendu",
                                      "compo_publiee_le", "juge_arbitre_id", "maj_le"}
           and cols("disponibilites") == {"club_id", "joueur_id", "saison", "phase", "journee", "statut", "commentaire",
                                          "maj_par", "maj_le", "sauf", "voiture"}, "migrations 6 et 15 : tables du championnat")
        ok({"etranger", "mute_saison", "mutation_exceptionnelle", "club_quitte"} <= cols("joueurs") and "cle" in cols("posts")
           and sql("SELECT DISTINCT etranger, mutation_exceptionnelle FROM joueurs") == [(0, 0)],
           "migration 6 : statuts des joueurs (aucune nationalité), clé des annonces automatiques")
        ok(sorted(sql("SELECT code, valeur FROM regles WHERE club_id = 1 AND division = ''")) == sorted(
            (r.code, r.defaut) for r in championnat.REGLES if not r.par_division), "migration 6 : règles FFTT du club 1")
        ok(sorted(sql("SELECT code, nom FROM canaux WHERE club_id = 1")) == [
            ("bureau", "Bureau"), ("entraineurs", "Entraîneurs"), ("general", "Général"), ("parents", "Parents des jeunes")],
           "migration 8 : canaux fixes du club 1")
        ok(sql("SELECT DISTINCT m.canal_id = c.id FROM messages m JOIN canaux c ON c.code = 'general'") == [(1,)],
           "migration 8 : anciens messages dans Général")
        ok(cols("canal_etats") == {"utilisateur_id", "canal_id", "suivi", "dernier_lu"}
           and cols("reponses_evenement") == {"evenement_id", "utilisateur_id", "statut", "accompagnants", "maj_le"}
           and cols("droit_image") == {"joueur_id", "autorise", "source", "par", "maj_le"}
           and cols("documents") == {"id", "club_id", "titre", "url", "categorie", "cree_le"}
           and cols("dossiers") == {"club_id", "joueur_id", "saison", "licence", "cotisation", "sante", "autorisation",
                                    "maj_par", "maj_le"}
           and cols("lives") == {"club_id", "cle", "compte_id", "donnees", "rencontre_id", "ordre", "maj_le"},
           "migration 8 : tables (colonnes exactes ; dossiers : statuts seulement)")
        ok({"canal_id", "epingle_le", "epingle_par"} <= cols("messages") and "epingle_le" in cols("posts")
           and {"annonces_lues", "telephone", "annuaire"} <= cols("utilisateurs") and "reponse" in cols("evenements")
           and {"inactif_depuis", "anonymise_le"} <= cols("joueurs"), "migration 8 : nouvelles colonnes")
        ok({"main", "style"} <= cols("joueurs") and sql("SELECT DISTINCT main, style FROM joueurs") == [(None, None)],
           "migration 18 : main et style de jeu, à dire")
        ok(cols("venues") == {"seance_id", "joueur_id", "le"}
           and cols("entraide_taches") == {"id", "club_id", "jour", "evenement_id", "modele_id", "libelle", "places", "ordre", "retiree", "cree_le"}
           and cols("entraide_inscrits") == {"id", "tache_id", "joueur_id", "utilisateur_id", "mot", "par", "le"}
           and cols("reprise_campagnes") == {"club_id", "saison", "mot", "fin", "ouverte_le", "close_le"}
           and cols("reprises") == {"joueur_id", "saison", "choix", "licence", "equipe", "mot", "par", "le"}
           and cols("essais") == {"id", "club_id", "seance_id", "date", "heure", "prenom", "age", "contact", "mot", "statut", "cree_le"},
           "migration 19 : tables (colonnes exactes)")
        ok(sql("SELECT libelle, places, jour, evenement_id FROM entraide_taches ORDER BY ordre") == [(x, n, None, None) for x, n in database.ENTRAIDE]
           and sql("SELECT essai_ouvert, essai_texte, essai_contact FROM club") == [(0, None, None)], "migration 19 : liste de départ du club ; page « Venir essayer » éteinte")
        ok(sql("SELECT reponse FROM evenements") == [(0,)] and sql("SELECT DISTINCT inactif_depuis FROM joueurs") == [(None,)],
           "migration 8 : ancien événement sans réponse demandée ; joueurs actifs sans date d'inactivité")
        ok(cols("tenues") == {"id", "club_id", "nom", "periode", "actuelle", "modele", "maj_le"}
           and cols("sondages") == {"id", "club_id", "auteur_id", "question", "multiple", "anonyme", "cloture", "clos_le",
                                    "cree_le"}
           and cols("sondage_options") == {"id", "sondage_id", "libelle", "ordre"}
           and cols("sondage_votes") == {"sondage_id", "option_id", "utilisateur_id", "vote_le"}
           and cols("signalements") == {"id", "club_id", "auteur_id", "categorie", "objet", "detail", "statut", "reponse",
                                        "traite_par", "cree_le", "maj_le"}, "migration 9 : tables (colonnes exactes)")
        ok(cols("photos") == {"id", "club_id", "cible", "cible_id", "auteur_id", "public_id", "version", "largeur", "hauteur",
                              "octets", "cree_le"}
           and cols("salle_etats") == {"club_id", "jour", "statut", "message", "par", "le"} and "porte_cle" in cols("utilisateurs"),
           "migration 10 : photos (référence seulement), état de la salle, porteurs de clé")
    conn = database.get_db_connection()
    database._notifications(conn.cursor())
    database._entrainements(conn.cursor())
    database._championnat(conn.cursor())
    database._vie_du_club(conn.cursor())
    database._tenues_sondages(conn.cursor())
    database._photos_salle(conn.cursor())
    database._web_push(conn.cursor())
    conn.commit()
    conn.close()
    ok(sql("SELECT COUNT(*) FROM regles") == [(14,)], "migration 6 rejouée : sans effet")
    ok(sql("SELECT COUNT(*) FROM canaux") == [(4,)], "migration 8 rejouée : sans effet")
    ok(sql("SELECT COUNT(*) FROM seances") == [(1,)] and sql("SELECT COUNT(*) FROM presences WHERE seance_id IS NULL") == [(2,)],
       "migration 5 rejouée : sans effet")
    ok(cols("appareils") == {"id", "utilisateur_id", "expo_token", "plateforme", "version", "actif", "cree_le", "maj_le",
                             "cles", "bandeau"}
       and sql("SELECT statut FROM evenements") == [("prevu",)], "migration 4 rejouée : sans effet")
    # Envois groupés : marqueurs « ? », « % » littéral, points en double précision, index unique (joueur, jour, source)
    a_id = sql("SELECT id FROM joueurs WHERE licence = ?", ("OLD-1",))[0][0]
    HISTO = "INSERT INTO points_historique (joueur_id, date, points, source) VALUES (?, ?, ?, 'test-%')"
    conn = database.get_db_connection()
    cur = conn.cursor()
    cur.executemany(HISTO, ((a_id, f"2026-07-0{i + 1}", p) for i, p in enumerate((612.37, 1234.5))))
    conn.commit()
    try:
        cur.executemany(HISTO, [(a_id, "2026-07-09", 700), (a_id, "2026-07-01", 700)])
        conn.commit()
        doublon = False
    except database.INTEGRITY_ERRORS:
        conn.rollback()
        doublon = True
    cur.executemany(HISTO, [])
    conn.close()
    ok(doublon, "deux lignes d'historique le même jour pour la même source : refusé")
    ok(sql("SELECT date, points FROM points_historique WHERE source = ? ORDER BY date", ("test-%",))
       == [("2026-07-01", 612.37), ("2026-07-02", 1234.5)], "executemany : valeurs exactes, rien d'écrit après l'erreur")
    sql("DELETE FROM points_historique WHERE source = ?", ("test-%",))
    print(f"[{ENGINE}] Mise à niveau d'une base pré-lot 1 : OK")
else:
    print(f"[{ENGINE}] Base déjà initialisée : test de mise à niveau ignoré")

# =====================================================================
# Outils du scénario
# =====================================================================
MDP = "Kx7-Wq2-Pz9-Lm4"
AUJ = datetime.now(timezone.utc).date().isoformat()  # date envoyée par l'application (UTC)
CODE = "Ouroux-2026"
U = {}  # comptes de test : clé -> {id, tok, email, nom}
anon = None  # TestClient sans en-tête (défini plus bas)
CHAMPS_MOI = {"id", "email", "prenom", "nom", "role", "telephone", "annuaire", "prive", "lecture", "doit_changer_mdp", "club",
              "joueurs", "equipes"}
CHAMPS_CLUB = {"id", "nom", "numero_affiliation", "ville", "salle_nom", "salle_adresse"}
CHAMPS_LIEN = {"id", "joueur_id", "nom", "prenom", "lien", "statut", "main", "style"}
CHAMPS_JOUEUR = {"id", "licence", "nom", "prenom", "points", "club", "sexe", "categorie", "type_licence", "actif"}
CHAMPS_PUBLICS = CHAMPS_JOUEUR - {"licence", "type_licence"}  # ce qu'un membre voit d'un joueur qui n'est pas le sien
CHAMPS_ADMIN_U = {"id", "email", "prenom", "nom", "role", "actif", "cree_le", "derniere_connexion", "joueurs"}
CHAMPS_LICENCIE = {"id", "licence", "nom", "prenom", "points", "sexe", "categorie", "type_licence", "actif", "maj_le"}


def req(method, path, tok=None, ip=None, entetes=None, **kw):
    h = {"True-Client-IP": ip} if ip else {}
    h.update(entetes or {})
    if tok:
        h["Authorization"] = f"Bearer {tok}"
    return anon.request(method, path, headers=h, **kw)


def get(path, tok=None, **kw):
    return req("GET", path, tok, **kw)


def post(path, tok=None, **kw):
    return req("POST", path, tok, **kw)


def patch(path, tok=None, **kw):
    return req("PATCH", path, tok, **kw)


def tok(cle):
    return U[cle]["tok"]


def inscrire(email, prenom="Test", nom="Test", code=None, consentement=True, mdp=MDP, ip=None):
    return post("/auth/inscription", ip=ip, json={
        "email": email, "mdp": mdp, "prenom": prenom, "nom": nom,
        "code_club": CODE if code is None else code, "consentement": consentement,
    })


def connexion(email, mdp=MDP, ip=None, entetes=None):
    return post("/auth/connexion", ip=ip, entetes=entetes, json={"email": email, "mdp": mdp})


def nouveau_compte(cle, prenom, nom, role=None):
    r = inscrire(f"{cle}@test.fr", prenom, nom)
    ok(r.status_code == 200, f"inscription {cle} {r.text}")
    s = r.json()
    U[cle] = {"id": s["utilisateur"]["id"], "tok": s["jeton"], "email": f"{cle}@test.fr", "nom": f"{prenom} {nom}"}
    ok(s["utilisateur"]["role"] == "membre", f"{cle} inscrit comme membre")
    if role:
        r = patch(f"/admin/utilisateurs/{U[cle]['id']}", tok("chef"), json={"role": role})
        ok(r.status_code == 200 and r.json()["role"] == role, f"{cle} passe {role} {r.text}")
    return U[cle]


def jeton(sub, ver=0, minutes=60, secret=SECRET):
    payload = {"sub": str(sub), "ver": ver, "exp": datetime.now(timezone.utc) + timedelta(minutes=minutes)}
    return jwt.encode(payload, secret, algorithm="HS256")


def b64(d):
    return base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()


def liens_de(cle):
    return {lien["joueur_id"]: lien for lien in get("/moi", tok(cle)).json()["joueurs"]}


def rattacher(cle, *demandes):
    return post("/moi/joueurs", tok(cle), json={"joueurs": [{"joueur_id": j, "lien": lien} for j, lien in demandes]})


def valider(lien_id, accepte=True, qui="bur"):
    return post(f"/admin/rattachements/{lien_id}/valider", tok(qui), json={"accepte": accepte})


# Sans session : retrait d'un appareil (possession du jeton Expo), tâche quotidienne (en-tête X-Tasks-Token), données
# FFTT (pages publiques, CGU de l'API art. 3)
PUBLIQUES = {("GET", "/"), ("POST", "/auth/inscription"), ("POST", "/auth/connexion"),
             ("POST", "/appareils/retrait"), ("POST", "/taches/quotidiennes"), ("POST", "/taches/tour"), ("GET", "/public/joueurs"),
             ("GET", "/public/joueurs/1"), ("GET", "/public/club"), ("GET", "/public/equipes"), ("GET", "/public/equipes/bilan"),
             ("GET", "/public/equipes/doubles"),
             ("GET", "/public/equipes/1"), ("GET", "/public/equipes/1/rencontres/1"), ("GET", "/public/equipes/1/adversaire/1"),
             ("GET", "/public/criterium"), ("GET", "/public/criterium/1"), ("GET", "/public/criterium/divisions/1"),
             ("GET", "/public/duel"), ("GET", "/public/essai"), ("POST", "/public/essai")}
PROTEGEES = sorted(
    {(m, re.sub(r"\{[^}]+\}", "1", r.path)) for r in iter_route_contexts(api.app.routes)
     if isinstance(r.route, APIRoute) for m in r.methods}
    - PUBLIQUES
)


def tout_refuse(token, libelle):
    for method, path in PROTEGEES:
        r = req(method, path, token, **({} if method == "GET" else {"json": {}}))
        ok(r.status_code == 401 and "detail" in r.json(), f"{libelle} : {method} {path} -> {r.status_code}")


with TestClient(api.app) as anon:
    # =================================================================
    # A. Routes publiques ; toute autre route exige un jeton
    # =================================================================
    r = anon.get("/").json()
    ok(r["base"] == ENGINE and r["version"] == "1.21.0", f"base annoncée {r}")
    ok(len(PROTEGEES) >= 39, f"{len(PROTEGEES)} routes protégées")
    ok(("GET", "/chat") in PROTEGEES and ("DELETE", "/moi") in PROTEGEES, "routes du lot 1 présentes")
    tout_refuse(None, "sans jeton")
    r = anon.get("/moi")
    ok(r.headers.get("www-authenticate") == "Bearer", "en-tête WWW-Authenticate")
    for h in ({"Authorization": "Basic abc"}, {"Authorization": "Bearer"}, {"Authorization": "Bearer abc.def.ghi"}):
        ok(anon.get("/moi", headers=h).status_code == 401, f"en-tête invalide {h}")

    # =================================================================
    # B. Premier admin (ADMIN_EMAIL) sans code tant que le club n'en a pas ; réglages du club
    # =================================================================
    r = inscrire("membre0@test.fr", code="")
    ok(r.status_code == 400 and r.json()["detail"] == "Le club n'a pas encore ouvert les inscriptions.",
       f"inscriptions fermées sans code club {r.text}")
    r = inscrire(ADMIN, code="", consentement=False)
    ok(r.status_code == 400 and r.json()["detail"] == "Tu dois accepter la politique de confidentialité.",
       f"consentement obligatoire {r.text}")
    ok(inscrire("pas-un-email", code="").status_code == 400, "e-mail invalide")
    ok(inscrire(ADMIN, code="", mdp="court").status_code == 422, "mot de passe de moins de 8 caractères")
    ok(inscrire(ADMIN, prenom="  ", code="").status_code == 422, "prénom vide")
    r = inscrire("  Chef@Test.FR ", "Gabriel", "Chef", code="")
    ok(r.status_code == 200, f"bootstrap admin sans code {r.text}")
    s = r.json()
    moi = s["utilisateur"]
    ok(set(s) == {"jeton", "appareil", "utilisateur"} and set(moi) == CHAMPS_MOI, f"forme Session {s}")
    ok(moi["role"] == "admin" and moi["email"] == ADMIN, "ADMIN_EMAIL devient admin (e-mail normalisé)")
    ok(moi["doit_changer_mdp"] is False and moi["joueurs"] == [] and moi["equipes"] == [], "profil initial")
    ok(set(moi["club"]) == CHAMPS_CLUB and moi["club"]["id"] == 1 and moi["club"]["nom"] == "Mon club", "club par défaut")
    ok("mdp_hash" not in r.text, "aucun hash renvoyé")
    U["chef"] = {"id": moi["id"], "tok": s["jeton"], "email": ADMIN, "nom": "Gabriel Chef"}
    ok(sql("SELECT club_id, consenti_le FROM utilisateurs WHERE id = ?", (moi["id"],))[0][1] is not None,
       "consentement horodaté")
    ok(sql("SELECT club_id FROM utilisateurs WHERE id = ?", (moi["id"],))[0][0] == 1, "compte rattaché au club 1")
    ok(sql("SELECT mdp_hash FROM utilisateurs WHERE id = ?", (moi["id"],))[0][0].startswith("$2"), "mot de passe haché (bcrypt)")
    ok(get("/admin/club", tok("chef")).json()["code_defini"] is False, "pas encore de code club")
    ok(post("/admin/club/code", tok("chef"), json={"code": "abc"}).status_code == 422, "code club trop court")
    r = post("/admin/club/code", tok("chef"), json={"code": CODE})
    ok(r.status_code == 200 and r.json() == {"status": "ok"}, f"code club défini {r.text}")
    r = get("/admin/club", tok("chef"))
    ok(r.json()["code_defini"] is True and set(r.json()) == CHAMPS_CLUB | {"code_defini", "sauvegarde"}, f"code_defini {r.text}")
    ok("hash" not in r.text and CODE not in r.text, "code jamais renvoyé")
    ok(sql("SELECT code_invitation_hash FROM club WHERE id = 1")[0][0].startswith("$2"), "code club haché")
    infos = {"nom": "  Club Test ", "numero_affiliation": "00000000", "ville": "Ville", "salle_nom": "Salle",
             "salle_adresse": "1 rue du Test"}
    r = req("PUT", "/admin/club", tok("chef"), json=infos)
    ok(r.status_code == 200 and r.json() == {**infos, "nom": "Club Test", "id": 1}, f"réglages du club {r.text}")
    ok(req("PUT", "/admin/club", tok("chef"), json={"nom": " "}).status_code == 422, "nom du club obligatoire")

    # =================================================================
    # C. Inscriptions avec code, doublons, connexion
    # =================================================================
    for code in ("mauvais-code", ""):
        r = inscrire("intrus@test.fr", code=code)
        ok(r.status_code == 400 and r.json()["detail"] == "Code club invalide.", f"code club refusé « {code} »")
    r = inscrire("Mem@Test.fr", "Léa", "Membre", code=f"  {CODE.lower()} ")
    ok(r.status_code == 200 and r.json()["utilisateur"]["role"] == "membre", f"code insensible à la casse {r.text}")
    U["mem"] = {"id": r.json()["utilisateur"]["id"], "tok": r.json()["jeton"], "email": "mem@test.fr", "nom": "Léa Membre"}
    r = inscrire(" MEM@test.fr", code=CODE)
    ok(r.status_code == 409 and r.json()["detail"] == "Un compte existe déjà avec cet e-mail.", "e-mail en double")
    nouveau_compte("ent", "Eric", "Coach", "entraineur")
    nouveau_compte("bur", "Bea", "Bureau", "bureau")
    nouveau_compte("par", "Paul", "Parent")
    nouveau_compte("par2", "Pia", "Parent")
    nouveau_compte("autre", "Alex", "Autre")
    nouveau_compte("inactif", "Ines", "Inactif")
    nouveau_compte("eph", "Emma", "Ephemere")
    r = connexion("mem@test.fr", "mauvais-mdp")
    ok(r.status_code == 401 and r.json()["detail"] == "E-mail ou mot de passe incorrect.", "mauvais mot de passe : 401")
    ok(connexion("personne@test.fr").status_code == 401, "e-mail inconnu : 401")
    r = connexion(" MEM@test.fr ")
    ok(r.status_code == 200 and set(r.json()) == {"jeton", "appareil", "utilisateur"}, f"connexion {r.text}")
    ok(get("/moi", r.json()["jeton"]).json()["id"] == U["mem"]["id"], "jeton de connexion valide")
    ok(sql("SELECT derniere_connexion FROM utilisateurs WHERE id = ?", (U["mem"]["id"],))[0][0] is not None,
       "derniere_connexion renseignée")
    securite.reinitialiser_limite()

    # =================================================================
    # D. Jetons falsifiés, expirés, périmés
    # =================================================================
    mem_id = U["mem"]["id"]
    ok(get("/moi", jeton(mem_id)).status_code == 200, "jeton signé avec le secret de test accepté")
    h_, p_, s_ = tok("mem").split(".")
    falsifie = f"{h_}.{b64({'sub': str(U['chef']['id']), 'ver': 0, 'exp': 4102444800})}.{s_}"
    expire = jeton(mem_id, minutes=-1)
    for libelle, t in [
        ("falsifié", falsifie),
        ("autre secret", jeton(U["chef"]["id"], secret="un-autre-secret-de-plus-de-32-caracteres")),
        ("expiré", expire),
        ("sans exp", jwt.encode({"sub": str(mem_id), "ver": 0}, SECRET, algorithm="HS256")),
        ("mauvaise version", jeton(mem_id, ver=7)),
        ("compte inconnu", jeton(999999)),
        ("sub non numérique", jeton("abc")),
    ]:
        r = get("/moi", t)
        ok(r.status_code == 401, f"jeton {libelle} refusé ({r.status_code})")
    tout_refuse(falsifie, "jeton falsifié")
    tout_refuse(expire, "jeton expiré")

    # =================================================================
    # E. Scénario historique (compte admin)
    # =================================================================
    with TestClient(api.app, headers={"Authorization": f"Bearer {tok('chef')}"}) as c:
        # --- Joueurs
        base_n = len(c.get("/joueurs").json())
        ids = []
        for i in range(14):
            lic_e = f"T{i}{random.randint(0, 10**9)}"
            # Points envoyés ignorés : ceux de la FFTT
            r = c.post("/joueur/ajouter", json={"licence": lic_e, "nom": f"Nom{i}", "prenom": f"P{i}", "points": 9999,
                                               "club": "Test"})
            ok(r.status_code == 200 and isinstance(r.json()["id"], int), f"ajout joueur {r.text}")
            ids.append(r.json()["id"])
            licence_fftt(lic_e, f"Nom{i}", f"P{i}", 500 + i * 37)
        lic = c.get("/joueurs").json()[0].get("licence")
        if lic:
            r = c.post("/joueur/ajouter", json={"licence": lic, "nom": "X", "prenom": "Y", "points": 1, "club": "c"})
            ok(r.status_code == 400, "licence en double refusée")
            r = c.get("/joueurs")
            ok(r.status_code == 200, "connexion utilisable après erreur d'intégrité")
        js = c.get("/joueurs").json()
        ok(isinstance(js[0], dict) and "nom" in js[0], "joueurs renvoyés en objets JSON")
        ok([j["points"] for j in js[:14]] == [500 + i * 37 for i in range(13, -1, -1)]
           and all(j["points"] is None for j in js[14:]), "joueurs triés par points FFTT, sans points en dernier")
        ok(sql("SELECT COUNT(*) FROM joueurs WHERE points IS NOT NULL") == [(0,)], "aucun point gardé en base")
        ok(len(js) == base_n + 14, "nombre de joueurs")
        ok(c.get("/joueur/nom1").status_code == 200, "recherche insensible à la casse")

        # --- Matchs libres retirés au lot 7 : 410 ; barème de calcul des points retiré au lot 10 (points de la FFTT)
        ok(not hasattr(fftt, "calculer_points_fftt"), "barème FFTT retiré")
        for r in (c.post("/match", json={"nom_gagnant": "Nom0", "prenom_gagnant": "P0", "nom_perdant": "Nom13",
                                         "prenom_perdant": "P13"}), c.get(f"/joueur/{ids[0]}/historique")):
            ok(r.status_code == 410 and r.json()["detail"].startswith("Les matchs libres ne sont plus enregistrés"),
               f"match libre retiré : 410 {r.text}")
        ok(c.get("/joueurs").json()[-1]["points"] is None and [j["points"] for j in c.get("/joueurs").json()
                                                                 if j["id"] == ids[0]] == [500], "points inchangés")

        # --- Ancien pointage par date (app d'avant le lot 4)
        r = c.post("/presences", json={"joueur_id": ids[0], "date": "2026-10-20", "statut": "present"})
        ok(r.status_code == 410 and r.json()["detail"].startswith("Mets l'application à jour"), f"ancien pointage : 410 {r.text}")

        # --- Vestiaire / événements
        ok(c.post("/vestiaire", json={"auteur": "Coach", "titre": "T", "contenu": "C"}).status_code == 200, "post")
        ok(c.get("/vestiaire").json()[0]["titre"] == "T", "lecture vestiaire")
        c.post("/evenements", json={"titre": "E2", "date": "03-11-2026", "heure": "19:00", "type": "entrainement"})
        c.post("/evenements", json={"titre": "E1", "date": "2026-10-30", "heure": "18:00", "type": "match"})
        ev = [e for e in c.get("/evenements").json() if e["titre"] in ("E1", "E2")]
        ok(ev[-1]["date"] == "2026-11-03", f"date normalisée ISO {ev}")

        # --- Chat (club et auteur issus du compte)
        for i in range(60):
            c.post("/chat", json={"club_id": 4242, "auteur": "A", "contenu": f"m{i}"})
        msgs = c.get("/chat").json()
        ok(len(msgs) == 50 and msgs[0]["contenu"] == "m10" and msgs[-1]["contenu"] == "m59", "50 derniers messages")
        ok(all(m["club_id"] == 1 and m["auteur"] == "Gabriel Chef" for m in msgs), "club et auteur imposés par le serveur")
        ok(set(msgs[0]) == {"id", "club_id", "auteur", "auteur_id", "contenu", "date", "mentions"}
           and msgs[0]["mentions"] == [], f"forme d'un message (mentions : liste vide) {msgs[0]}")
        ok(c.get("/chat/1").status_code == 404, "ancienne route GET /chat/{club_id} supprimée")

        # --- Lives
        c.post("/lives/update", json={"match_id": "x", "joueur1": "a", "joueur2": "b", "score1": 3, "score2": 1, "set1": 1, "set2": 0, "service": 1})
        lv = c.get("/lives").json()
        ok(len(lv["club"]) == 1 and lv["wtt"] == [], "lives (WTT démo désactivé)")
        c.delete("/lives/x")
        ok(c.get("/lives").json()["club"] == [], "arrêt live")

        # --- Tournois : scénario détaillé (10 membres + 1 invité = 11 joueurs)
        t = c.post("/tournois", json={"nom": "Open test", "nb_tables": 4}).json()["id"]
        ok(isinstance(t, int), "id tournoi renvoyé")
        for j in ids[:10]:
            r = c.post("/tournois/inscription", json={"tournoi_id": t, "joueur_id": j, "points": 600})
            ok(r.status_code == 200, f"inscription {r.text}")
        ok(c.post("/tournois/inscription", json={"tournoi_id": t, "joueur_id": ids[0], "points": 600}).status_code == 409, "doublon refusé")
        ok(c.post("/tournois/inscription", json={"tournoi_id": t, "nom_invite": "Invité", "points": 1500}).status_code == 200, "invité")
        ok(c.post("/tournois/inscription", json={"tournoi_id": t}).status_code == 400, "inscription vide refusée")
        parts = c.get(f"/tournois/{t}/participants").json()
        ok(parts[0]["nom"] == "Invité" and len(parts) == 11, "participants triés")
        g = c.post(f"/tournois/{t}/generation").json()
        ok(g["nb_poules"] == 3, f"3 poules pour 11 joueurs {g}")
        ok(c.post(f"/tournois/{t}/generation").status_code == 409, "re-génération bloquée")
        ok(c.post("/tournois/inscription", json={"tournoi_id": t, "nom_invite": "Tard", "points": 1}).status_code == 409, "inscriptions closes")
        p = c.get(f"/tournois/{t}/poules").json()
        ok(sorted(p) == ["A", "B", "C"], f"clés poules {sorted(p)}")
        ok(sorted(len(p[k]["joueurs"]) for k in p) == [3, 4, 4], "tailles 4/4/3")
        ok(p["A"]["joueurs"][0]["nom"] == "Invité", "tête de série n°1 en poule A")
        ok(sorted(len(p[k]["matchs"]) for k in p) == [3, 6, 6], "round-robin : 6 matchs (poule de 4), 3 (poule de 3)")
        ok(c.post(f"/tournois/{t}/cloture-poules").status_code == 400, "clôture refusée tant que tout n'est pas joué")
        m0 = p["A"]["matchs"][0]
        ok(c.post("/tournois/match", json={"match_id": m0["id"], "score1": 2, "score2": 2}).status_code == 400, "égalité refusée")
        for k in p:
            for m in p[k]["matchs"]:
                r = c.post("/tournois/match", json={"match_id": m["id"], "score1": 3, "score2": 1})
                ok(r.status_code == 200, f"score poule {r.text}")
        r = c.post(f"/tournois/{t}/cloture-poules")
        ok(r.status_code == 200, f"clôture {r.text}")
        info = r.json()
        ok(info["qualifies"] == 6 and info["taille"] == 8 and info["exempts"] == 2, f"tableau {info}")
        p = c.get(f"/tournois/{t}/poules").json()
        tab = p["Tableau"]["matchs"]
        r1 = [m for m in tab if m["tour"] == "1/4"]
        ok(len(r1) == 4, "4 matchs de 1/4")
        ok(sum(1 for m in r1 if "Exempté" in (m["j1"], m["j2"])) == 2, "2 exempts")
        pools_of = {j["nom"]: k for k in "ABC" for j in p[k]["joueurs"]}
        for m in r1:
            if "Exempté" not in (m["j1"], m["j2"]):
                ok(pools_of[m["j1"]] != pools_of[m["j2"]], f"pas de 1/4 entre joueurs de même poule {m}")
        winners = {k: p[k]["joueurs"][0]["nom"] for k in "ABC"}
        exempts = {m["j1"] for m in r1 if m["j2"] == "Exempté"} | {m["j2"] for m in r1 if m["j1"] == "Exempté"}
        ok(winners["A"] in exempts and winners["B"] in exempts, f"exempts attribués aux têtes de série {exempts}")
        ok(any(m["tour"] == "1/2" for m in tab) is False, "pas de 1/2 tant que les 1/4 voisins ne sont pas joués")

        def play_round(tour):
            cur = c.get(f"/tournois/{t}/poules").json()["Tableau"]["matchs"]
            for m in cur:
                if m["tour"] == tour and not m["termine"]:
                    rr = c.post("/tournois/match", json={"match_id": m["id"], "score1": 1, "score2": 3})
                    ok(rr.status_code == 200, f"score tableau {rr.text}")
            return c.get(f"/tournois/{t}/poules").json()["Tableau"]["matchs"]

        tab = play_round("1/4")
        ok(len([m for m in tab if m["tour"] == "1/2"]) == 2, "1/2 créées automatiquement")
        # correction d'un 1/4 avant que la 1/2 soit jouée : le qualifié est remplacé
        q = next(m for m in tab if m["tour"] == "1/4" and "Exempté" not in (m["j1"], m["j2"]))
        c.post("/tournois/match", json={"match_id": q["id"], "score1": 3, "score2": 0})
        tab = c.get(f"/tournois/{t}/poules").json()["Tableau"]["matchs"]
        ok(any(q["j1"] in (m["j1"], m["j2"]) for m in tab if m["tour"] == "1/2"), "correction propagée en 1/2")
        tab = play_round("1/2")
        ok(len([m for m in tab if m["tour"] == "Finale"]) == 1, "finale créée")
        q = next(m for m in tab if m["tour"] == "1/4" and "Exempté" not in (m["j1"], m["j2"]))
        ok(c.post("/tournois/match", json={"match_id": q["id"], "score1": 0, "score2": 3}).status_code == 409, "correction bloquée si tour suivant joué")
        tab = play_round("Finale")
        st = next(x for x in c.get("/tournois").json() if x["id"] == t)["status"]
        ok(st == "termine", f"statut final {st}")

        # --- Robustesse : tournois de 2 à 40 joueurs, scores aléatoires
        rnd = random.Random(42)
        for n in list(range(2, 41)):
            t = c.post("/tournois", json={"nom": f"N{n}", "nb_tables": 3}).json()["id"]
            for i in range(n):
                c.post("/tournois/inscription", json={"tournoi_id": t, "nom_invite": f"I{i}", "points": rnd.randint(500, 2000)})
            g = c.post(f"/tournois/{t}/generation").json()
            p = c.get(f"/tournois/{t}/poules").json()
            sizes = [len(p[k]["joueurs"]) for k in p]
            ok(sum(sizes) == n, "tous répartis")
            if n >= 6:
                ok(all(s in (3, 4, 5) for s in sizes), f"poules de 3-4 pour n={n}: {sizes}")
            for k in p:
                for m in p[k]["matchs"]:
                    a_, b_ = rnd.choice([(3, rnd.randint(0, 2)), (rnd.randint(0, 2), 3)])
                    c.post("/tournois/match", json={"match_id": m["id"], "score1": a_, "score2": b_})
            r = c.post(f"/tournois/{t}/cloture-poules")
            ok(r.status_code == 200, f"clôture n={n} {r.text}")
            pools_of = {j["nom"]: k for k in p for j in p[k]["joueurs"]}
            for _ in range(8):
                tab = c.get(f"/tournois/{t}/poules").json()["Tableau"]["matchs"]
                first = tab[0]["tour"]
                for m in tab:
                    if m["tour"] == first and "Exempté" not in (m["j1"], m["j2"]) and len(p) > 1:
                        ok(pools_of[m["j1"]] != pools_of[m["j2"]], f"même poule au 1er tour n={n} {m}")
                todo = [m for m in tab if not m["termine"]]
                if not todo:
                    break
                for m in todo:
                    a_, b_ = rnd.choice([(3, 1), (1, 3)])
                    c.post("/tournois/match", json={"match_id": m["id"], "score1": a_, "score2": b_})
            st = next(x for x in c.get("/tournois").json() if x["id"] == t)["status"]
            ok(st == "termine", f"tournoi n={n} terminé ({st})")

    # =================================================================
    # F. Droits par rôle : 403 pour les écritures réservées
    # =================================================================
    r = post("/tournois", tok("ent"), json={"nom": "Tournoi du club"})
    ok(r.status_code == 200, f"entraîneur crée un tournoi {r.text}")
    t2 = r.json()["id"]
    ENTRAINEUR = [
        ("POST", "/vestiaire", {"titre": "T", "contenu": "C"}),
        ("POST", "/vestiaire/1/epingle", {"epingle": True}),
        ("POST", "/sondages", {"question": "Q", "options": ["a", "b"]}),
        ("PATCH", "/signalements/1", {"statut": "resolu"}),
        ("GET", "/droit-image/sans-accord", None),
        ("POST", "/evenements", {"titre": "E", "date": "2026-12-01"}),
        ("POST", "/tournois", {"nom": "Interdit"}),
        ("POST", f"/tournois/{t2}/generation", None),
        ("POST", f"/tournois/{t2}/cloture-poules", None),
        ("POST", "/tournois/match", {"match_id": 1, "score1": 3, "score2": 0}),
        ("PATCH", "/evenements/1", {"titre": "Pirate"}),
        ("POST", "/evenements/1/annulation", {"motif": "Pirate"}),
        ("DELETE", "/evenements/1", None),
        ("DELETE", "/vestiaire/1", None),
    ]
    BUREAU = [("POST", "/joueur/ajouter", {"nom": "Interdit", "prenom": "Y"}),
              ("POST", "/admin/licencies/import", None),
              ("GET", "/admin/licencies", None),
              ("POST", "/admin/licencies", {"nom": "Interdit", "prenom": "Y"}),
              ("PATCH", "/admin/licencies/1", {"actif": False}),
              ("GET", "/admin/dossiers", None),
              ("PUT", "/admin/dossiers/1", {"cotisation": True}),
              ("PUT", "/admin/droit-image/1", {"autorise": True}),
              ("POST", "/admin/dossiers/relance", {"joueur_ids": [1]}),
              ("POST", "/documents", {"titre": "T", "url": "https://club.example/doc"}),
              ("PATCH", "/documents/1", {"titre": "Pirate"}),
              ("DELETE", "/documents/1", None),
              ("POST", "/tenues", {"nom": "T"}),
              ("PATCH", "/tenues/1", {"nom": "Pirate"}),
              ("DELETE", "/tenues/1", None),
              ("PUT", "/salle/porteurs/1", {"porte_cle": True})]
    RATTACHEMENTS = [("GET", "/admin/rattachements", None), ("POST", "/admin/rattachements/1/valider", {"accepte": True})]
    ADMIN_SEUL = [
        ("GET", "/admin/journal", None),
        ("GET", "/admin/utilisateurs", None),
        ("PATCH", f"/admin/utilisateurs/{mem_id}", {"role": "admin"}),
        ("POST", f"/admin/utilisateurs/{mem_id}/mdp-temporaire", None),
        ("GET", "/admin/club", None),
        ("PUT", "/admin/club", {"nom": "Pirate"}),
        ("POST", "/admin/club/code", {"code": "PIRATE123"}),
    ]
    for qui, interdites in [("mem", ENTRAINEUR + BUREAU + RATTACHEMENTS + ADMIN_SEUL),
                            ("ent", BUREAU + RATTACHEMENTS + ADMIN_SEUL),
                            ("bur", ADMIN_SEUL)]:
        for method, path, body in interdites:
            r = req(method, path, tok(qui), json=body)
            ok(r.status_code == 403 and r.json()["detail"].startswith("Action réservée"),
               f"{qui} : {method} {path} -> {r.status_code}")
    for qui, detail in (("mem", "Action réservée : entraîneur."), ("ent", "Action réservée : bureau.")):
        r = post("/vestiaire", tok(qui), json={"titre": "Importante interdite", "contenu": "x", "important": True})
        ok(r.status_code == 403 and r.json()["detail"] == detail, f"{qui} : annonce importante refusée {r.text}")
    ok(sql("SELECT COUNT(*) FROM posts WHERE titre = ?", ("Importante interdite",)) == [(0,)],
       "annonce importante refusée : rien d'enregistré")
    ok(sql("SELECT COUNT(*) FROM evenements WHERE id = 1 AND titre <> 'Pirate' AND statut = 'prevu'") == [(1,)]
       and sql("SELECT COUNT(*) FROM posts WHERE id = 1") == [(1,)], "événement et annonce n°1 intacts")
    ok(get("/club", tok("mem")).json()["nom"] == "Club Test", "réglages du club inchangés")
    ok(get("/moi", tok("mem")).json()["role"] == "membre", "rôle inchangé")
    for path in ("/joueurs", "/vestiaire", "/evenements", "/tournois", "/stats/assiduite", "/club", "/lives", "/chat",
                 f"/tournois/{t2}/participants", f"/tournois/{t2}/poules", "/moi", "/chat/membres", "/moi/notifications",
                 "/accueil", "/canaux", "/documents", "/annuaire", "/moi/suivi", "/tenues", "/sondages", "/signalements",
                 "/salle"):
        ok(get(path, tok("mem")).status_code == 200, f"lecture membre {path}")
    r = get("/club", tok("mem"))
    ok(set(r.json()) == CHAMPS_CLUB and "code_defini" not in r.json(), "GET /club pour un membre")

    # =================================================================
    # G. Licenciés : champs, club par défaut, licenciés inactifs
    # =================================================================
    def joueur(nom, prenom, **extra):
        rr = post("/joueur/ajouter", tok("bur"), json={"nom": nom, "prenom": prenom, **extra})
        ok(rr.status_code == 200, f"bureau ajoute {prenom} {nom} {rr.text}")
        return rr.json()["id"]

    E1, E2, X = joueur("Famille", "Enfant1"), joueur("Famille", "Enfant2"), joueur("Horsjeu", "Xavier")
    M = joueur("Membre", "Lea", type_licence="loisir", sexe="F", categorie="S")
    Z, W, V = joueur("Conteste", "Zoe"), joueur("Libre", "William"), joueur("Ephemere", "Victor")
    PARTI = joueur("Parti", "Paul")
    sql("UPDATE joueurs SET actif = 0 WHERE id = ?", (PARTI,))
    for qui in ("mem", "ent"):
        js = get("/joueurs", tok(qui)).json()
        fiche = next(j for j in js if j["id"] == M)
        ok(set(fiche) == CHAMPS_PUBLICS and fiche["actif"] is True, f"{qui} : ni n° ni type de licence {fiche}")
        ok(all(set(j) == CHAMPS_PUBLICS for j in js), f"{qui} : aucune licence dans GET /joueurs")
        r = get("/joueur/nom", tok(qui))
        ok(r.status_code == 200 and set(r.json()) == CHAMPS_PUBLICS, f"{qui} : aucune licence dans GET /joueur/{{nom}} {r.text}")
    js = get("/joueurs", tok("bur")).json()
    fiche = next(j for j in js if j["id"] == M)
    ok(set(fiche) == CHAMPS_JOUEUR and fiche["type_licence"] == "loisir" and fiche["sexe"] == "F"
       and fiche["club"] == "Club Test", f"bureau : tous les champs ; club par défaut = nom du club {fiche}")
    r = get("/joueur/nom", tok("chef")).json()
    ok(r["id"] == ids[0] and r["licence"].startswith("T0"), f"admin : licence dans GET /joueur/{{nom}} {r}")
    ok(PARTI not in {j["id"] for j in js}, "licencié inactif masqué")
    ok(get("/joueur/Parti", tok("mem")).status_code == 404, "licencié inactif introuvable par nom")
    for type_ in ("autre", "traditionnelle", "promotionnelle"):
        ok(post("/joueur/ajouter", tok("bur"), json={"nom": "A", "prenom": "B", "type_licence": type_}).status_code == 422,
           f"type de licence hors vocabulaire du lot 2 : {type_}")

    # =================================================================
    # H. Rattachements : demande, validation, refus, parent de deux enfants
    # =================================================================
    r = rattacher("par", (E1, "enfant"), (E2, "enfant"))
    ok(r.status_code == 200 and set(r.json()) == CHAMPS_MOI, f"demande de rattachement {r.text}")
    lp = liens_de("par")
    ok(set(lp) == {E1, E2} and all(set(x) == CHAMPS_LIEN for x in lp.values()), f"forme Lien {lp}")
    ok(all(x["statut"] == "en_attente" and x["lien"] == "enfant" for x in lp.values()), "liens en attente")
    ok(lp[E1]["prenom"] == "Enfant1" and lp[E1]["nom"] == "Famille", "nom du licencié dans le lien")
    ok(rattacher("par", (E1, "enfant")).status_code == 409, "lien déjà demandé")
    ok(rattacher("par", (999999, "enfant")).status_code == 404, "licencié inexistant")
    ok(rattacher("par", (PARTI, "enfant")).json()["detail"] == "Licencié introuvable.", "licencié inactif")
    ok(rattacher("par", (X, "enfant"), (X, "enfant")).status_code == 409, "doublon dans la demande")
    ok(rattacher("par", (W, "enfant"), (999999, "enfant")).status_code == 404, "demande invalide")
    ok(set(liens_de("par")) == {E1, E2}, "demande refusée : rien n'est enregistré (tout ou rien)")
    ok(post("/moi/joueurs", tok("par"), json={"joueurs": []}).status_code == 422, "demande vide")
    ok(rattacher("par", (X, "frere")).status_code == 422, "type de lien inconnu")

    r = get("/admin/rattachements", tok("bur"))
    ok(r.status_code == 200, f"bureau lit les rattachements {r.text}")
    att = [x for x in r.json() if x["utilisateur_id"] == U["par"]["id"]]
    ok(len(att) == 2, f"2 demandes en attente {att}")
    ok(set(att[0]) == {"id", "utilisateur_id", "utilisateur", "email", "joueur_id", "joueur", "licence", "lien",
                       "statut", "cree_le"}, f"forme d'un rattachement {att[0]}")
    ok(att[0]["utilisateur"] == "Paul Parent" and att[0]["email"] == "par@test.fr" and att[0]["statut"] == "en_attente"
       and att[0]["joueur"].startswith("Enfant") and isinstance(att[0]["cree_le"], str), f"contenu {att[0]}")
    for x in att:
        r = valider(x["id"])
        ok(r.status_code == 200 and r.json() == {"statut": "valide"}, f"bureau valide {r.text}")
    ok(all(x["utilisateur_id"] != U["par"]["id"] for x in get("/admin/rattachements", tok("bur")).json()),
       "plus en attente après validation")
    ok(len([x for x in get("/admin/rattachements?statut=valide", tok("bur")).json()
            if x["utilisateur_id"] == U["par"]["id"]]) == 2, "filtre statut=valide")
    ok(len(get("/admin/rattachements?statut=tous", tok("chef")).json()) >= 2, "filtre statut=tous (admin)")
    ok(get("/admin/rattachements?statut=autre", tok("bur")).status_code == 422, "filtre inconnu")
    ok(valider(999999).status_code == 404, "rattachement inexistant")

    # Refus puis nouvelle demande
    rattacher("par", (X, "enfant"))
    lx = liens_de("par")[X]
    ok(valider(lx["id"], accepte=False).json() == {"statut": "refuse"}, "bureau refuse")
    ok(liens_de("par")[X]["statut"] == "refuse", "lien refusé visible dans /moi")
    ok(any(x["id"] == lx["id"] for x in get("/admin/rattachements?statut=refuse", tok("bur")).json()), "filtre statut=refuse")
    r = rattacher("par", (X, "enfant"))
    ok(r.status_code == 200 and liens_de("par")[X]["statut"] == "en_attente", "nouvelle demande après refus")
    r = req("DELETE", f"/moi/joueurs/{lx['id']}", tok("mem"))
    ok(r.status_code == 404, "impossible de retirer le lien d'un autre compte")
    r = req("DELETE", f"/moi/joueurs/{lx['id']}", tok("par"))
    ok(r.status_code == 200 and {x["joueur_id"] for x in r.json()["joueurs"]} == {E1, E2}, "lien retiré")
    ok(req("DELETE", f"/moi/joueurs/{lx['id']}", tok("par")).status_code == 404, "lien déjà retiré")

    # Plusieurs parents pour un même enfant
    rattacher("par2", (E1, "enfant"))
    ok(valider(liens_de("par2")[E1]["id"]).status_code == 200, "deuxième parent validé pour le même enfant")

    # Lien « moi » : un seul par compte, un seul compte validé par licencié
    rattacher("mem", (M, "moi"))
    ok(valider(liens_de("mem")[M]["id"]).status_code == 200, "lien « moi » validé")
    r = rattacher("autre", (M, "moi"))
    ok(r.status_code == 409 and r.json()["detail"] == "Ce licencié est déjà rattaché à un autre compte.",
       "licencié déjà rattaché à un autre compte")
    ok(rattacher("mem", (W, "moi")).status_code == 409, "un seul lien « moi » par compte")
    ok(rattacher("autre", (Z, "moi")).status_code == 200 and rattacher("par", (Z, "moi")).status_code == 200,
       "deux demandes « moi » en attente sur le même licencié")
    ok(valider(liens_de("autre")[Z]["id"]).status_code == 200, "première validation « moi »")
    r = valider(liens_de("par")[Z]["id"])
    ok(r.status_code == 409, f"deuxième « moi » validé sur le même licencié : 409 ({r.status_code})")
    ok(valider(liens_de("par")[Z]["id"], accepte=False).status_code == 200, "deuxième demande refusée")
    ok(rattacher("par", (Z, "moi")).status_code == 409, "nouvelle demande « moi » sur un licencié déjà pris")
    r = rattacher("bur", (W, "moi"))
    ok(r.status_code == 200 and liens_de("bur")[W]["statut"] == "valide", "demande du bureau validée d'office")
    D1, D2 = joueur("Double", "Un"), joueur("Double", "Deux")
    rattacher("par2", (D1, "moi"))
    ok(valider(liens_de("par2")[D1]["id"], accepte=False).status_code == 200, "lien « moi » refusé")
    rattacher("par2", (D2, "moi"))
    ok(valider(liens_de("par2")[D2]["id"]).status_code == 200, "autre lien « moi » validé ensuite")
    r = valider(liens_de("par2")[D1]["id"])
    ok(r.status_code == 409 and r.json()["detail"] == "Ce compte est déjà rattaché à son propre licencié.",
       f"lien refusé ré-accepté : deux liens « moi » validés impossibles {r.text}")
    ok([(x["joueur_id"], x["statut"]) for x in liens_de("par2").values() if x["lien"] == "moi"] == [(D1, "refuse"), (D2, "valide")],
       "un seul lien « moi » validé")
    adm = {u["id"]: u for u in get("/admin/utilisateurs", tok("chef")).json()}
    ok({x["joueur_id"] for x in adm[U["par"]["id"]]["joueurs"]} == {E1, E2, Z}, "liens dans la liste des comptes")

    # =================================================================
    # I. Inscription d'un membre à un tournoi
    # =================================================================
    def inscription(qui, **corps):
        return post("/tournois/inscription", tok(qui), json={"tournoi_id": t2, "points": 600, **corps})

    sql("UPDATE joueurs SET licence = '7900001' WHERE id = ?", (X,))
    licence_fftt("7900001", "HORSJEU", "Xavier", 1503.6, 1480)

    ok(inscription("mem", joueur_id=M, points=4999).status_code == 200, "membre s'inscrit lui-même")
    ok(inscription("mem", joueur_id=M).status_code == 409, "membre déjà inscrit")
    r = inscription("mem", joueur_id=E1)
    ok(r.status_code == 403 and r.json()["detail"] == "Tu ne peux inscrire que toi ou tes enfants rattachés.",
       "membre n'inscrit pas un licencié non rattaché")
    ok(inscription("mem", nom_invite="Copain").status_code == 403, "membre n'inscrit pas d'invité")
    ok(inscription("mem", joueur_id=M, nom_invite="Copain").status_code == 403, "invité refusé même avec son licencié")
    ok(inscription("par", joueur_id=E1).status_code == 200 and inscription("par", joueur_id=E2).status_code == 200,
       "parent inscrit ses deux enfants")
    ok(inscription("par", joueur_id=X).status_code == 403, "parent n'inscrit pas un licencié non rattaché")
    rattacher("par", (V, "enfant"))
    ok(inscription("par", joueur_id=V).status_code == 403, "lien en attente : inscription refusée")
    ok(inscription("par2", joueur_id=E1).status_code == 409, "second parent : enfant déjà inscrit")
    ok(inscription("ent", joueur_id=X, points=5000).status_code == 200, "entraîneur inscrit n'importe quel licencié")
    ok(inscription("ent", nom_invite="Invité ext", points=1234).status_code == 200, "entraîneur inscrit un invité")
    ok(inscription("ent", joueur_id=999999).status_code == 404, "licencié inexistant")
    ok(post("/tournois/inscription", tok("ent"), json={"tournoi_id": 999999, "nom_invite": "A"}).status_code == 404,
       "tournoi inexistant")
    pts = {p["nom"]: p["points"] for p in get(f"/tournois/{t2}/participants", tok("mem")).json()}
    ok(len(pts) == 5, "5 inscrits")
    ok(pts["Xavier Horsjeu"] == 1504 and pts["Lea Membre"] == 0,
       f"licencié : points de départ de la FFTT (mensuels, arrondis), jamais ceux envoyés ; sans licence : 0 {pts}")
    ok(pts["Invité ext"] == 1234, "invité : points envoyés conservés")
    jids = {p["nom"]: p["joueur_id"] for p in get(f"/tournois/{t2}/participants", tok("mem")).json()}
    ok(jids["Xavier Horsjeu"] == X and jids["Invité ext"] is None, f"joueur_id des inscrits (null pour un invité) {jids}")
    ok(get("/tournois/999999/poules", tok("mem")).status_code == 404, "poules d'un tournoi inexistant")
    ok(get("/tournois/999999/participants", tok("mem")).status_code == 404, "inscrits d'un tournoi inexistant")

    # =================================================================
    # J. Auteur imposé par le serveur ; club_id des lignes créées
    # =================================================================
    r = post("/vestiaire", tok("ent"), json={"auteur": "Usurpateur", "titre": "Séance", "contenu": "Lundi 19 h"})
    ok(r.status_code == 200, f"entraîneur publie {r.text}")
    p0 = get("/vestiaire", tok("mem")).json()[0]
    ok(p0["titre"] == "Séance" and p0["auteur"] == "Eric Coach" and p0["auteur_id"] == U["ent"]["id"],
       f"auteur de l'annonce imposé {p0}")
    ok(post("/evenements", tok("ent"), json={"titre": "Stage", "date": "2026-12-20"}).status_code == 200, "entraîneur crée un événement")
    r = post("/chat", tok("mem"), json={"auteur": "Usurpateur", "club_id": 999, "contenu": "  Salut  "})
    ok(r.status_code == 200, f"membre écrit {r.text}")
    m_ = get("/chat", tok("mem")).json()[-1]
    ok(m_["auteur"] == "Léa Membre" and m_["club_id"] == 1 and m_["contenu"] == "Salut", f"auteur du message imposé {m_}")
    ok(post("/chat", tok("mem"), json={"contenu": "   "}).status_code == 422, "message vide")
    ok(post("/chat", tok("mem"), json={"contenu": "x" * 2001}).status_code == 422, "message trop long")
    ok(sql("SELECT auteur_id FROM messages WHERE id = ?", (m_["id"],))[0][0] == mem_id, "auteur_id du message")
    ok(m_["auteur_id"] == mem_id, "auteur_id renvoyé par GET /chat")
    for table in ("joueurs", "posts", "evenements", "presences", "tournois", "matchs", "messages"):
        ok(sql(f"SELECT COUNT(*) FROM {table} WHERE club_id IS NULL OR club_id <> 1")[0][0] == 0,
           f"{table} : toutes les lignes ont club_id = 1")

    # =================================================================
    # J bis. Directs : taille bornée ; seul le compte qui tient un direct (ou l'encadrement) le modifie
    # =================================================================
    LIVE = {"match_id": "m1", "joueur1": "Léa", "joueur2": "Paul", "score1": 0, "score2": 0, "set1": 0, "set2": 0,
            "service": 1}

    def live(qui, **corps):
        return post("/lives/update", tok(qui), json={**LIVE, **corps})

    def directs():
        return {m["match_id"]: m for m in get("/lives", tok("autre")).json()["club"]}

    for corps in ({"match_id": "x" * 65}, {"match_id": ""}, {"joueur1": "j" * 81}, {"joueur2": "j" * 81}):
        ok(live("mem", **corps).status_code == 422, f"direct invalide {[(k, len(v)) for k, v in corps.items()]}")
    ok(live("mem").status_code == 200 and live("mem", score1=5).status_code == 200, "membre démarre et met à jour son direct")
    ok(directs() == {"m1": {**LIVE, "score1": 5}}, f"forme d'un direct {directs()}")
    r = live("autre", score1=0)
    ok(r.status_code == 403 and r.json()["detail"] == "Ce direct est tenu par un autre membre.",
       f"un autre membre ne modifie pas le direct {r.text}")
    ok(req("DELETE", "/lives/m1", tok("autre")).status_code == 403, "un autre membre n'arrête pas le direct")
    ok(directs()["m1"]["score1"] == 5, "direct inchangé")
    ok(live("ent", score1=6).status_code == 200 and live("mem", score1=7).status_code == 200,
       "l'encadrement corrige un direct ; son compte garde la main")
    ok(req("DELETE", "/lives/m1", tok("mem")).status_code == 200 and directs() == {}, "le membre arrête son direct")
    nb = api.lives.MAX_LIVES
    for i in range(nb + 3):
        live("mem", match_id=f"d{i}")
    d = directs()
    ok(len(d) == nb and "d0" not in d and "d2" not in d and f"d{nb + 2}" in d, "nombre de directs borné : les plus anciens retirés")
    for m in d:
        req("DELETE", f"/lives/{m}", tok("ent"))
    ok(directs() == {}, "l'encadrement arrête n'importe quel direct")

    # =================================================================
    # K. Profil
    # =================================================================
    r = patch("/moi", tok("mem"), json={"prenom": "  Léa-Marie "})
    ok(r.status_code == 200 and r.json()["prenom"] == "Léa-Marie" and r.json()["nom"] == "Membre", f"PATCH /moi {r.text}")
    ok(patch("/moi", tok("mem"), json={"nom": " "}).status_code == 422, "nom vide refusé")
    ok(patch("/moi", tok("mem"), json={}).status_code == 200, "PATCH /moi sans champ")
    r = post("/chat", tok("mem"), json={"contenu": "Nouveau nom"})
    ok(get("/chat", tok("mem")).json()[-1]["auteur"] == "Léa-Marie Membre", "nouveau nom utilisé comme auteur")

    # =================================================================
    # L. Mot de passe temporaire et changement de mot de passe
    # =================================================================
    vieux = tok("autre")
    r = post(f"/admin/utilisateurs/{U['autre']['id']}/mdp-temporaire", tok("chef"))
    ok(r.status_code == 200 and set(r.json()) == {"mdp_temporaire", "expire_le"}, f"mot de passe temporaire {r.text}")
    temp = r.json()["mdp_temporaire"]
    ok(len(temp) == 10 and temp.isalnum() and not set(temp) & set("0O1lI"), f"format du mot de passe temporaire {temp}")
    ok(any(ch.isdigit() for ch in temp) and any(ch.isalpha() for ch in temp), "lettres et chiffres")
    ok(get("/moi", vieux).status_code == 401, "ancien jeton invalidé")
    ok(connexion("autre@test.fr").status_code == 401, "ancien mot de passe refusé")
    r = connexion("autre@test.fr", temp)
    ok(r.status_code == 200 and r.json()["utilisateur"]["doit_changer_mdp"] is True, "connexion avec le mot de passe temporaire")
    t_temp = r.json()["jeton"]
    ok(get("/club", t_temp).status_code == 200, "mot de passe temporaire : GET /club reste ouvert")
    for method, path in PROTEGEES:
        if (method, path) not in securite.AVANT_MDP:
            r = req(method, path, t_temp, **({} if method == "GET" else {"json": {}}))
            ok(r.status_code == 403 and r.json()["detail"] == "Change ton mot de passe temporaire avant de continuer.",
               f"mot de passe temporaire : {method} {path} -> {r.status_code}")
    r = post("/moi/mdp", t_temp, json={"ancien": "faux-mot-de-passe", "nouveau": "nouveaumdp1"})
    ok(r.status_code == 400 and r.json()["detail"] == "Mot de passe actuel incorrect.", f"ancien mot de passe faux : 400 {r.status_code}")
    ok(get("/moi", t_temp).status_code == 200, "jeton toujours valide après une erreur")
    ok(post("/moi/mdp", t_temp, json={"ancien": temp, "nouveau": "court"}).status_code == 422, "nouveau mot de passe trop court")
    r = post("/moi/mdp", t_temp, json={"ancien": temp, "nouveau": "nouveaumdp1"})
    ok(r.status_code == 200 and set(r.json()) == {"jeton"}, f"changement de mot de passe {r.text}")
    U["autre"]["tok"] = r.json()["jeton"]
    ok(get("/moi", t_temp).status_code == 401, "autres sessions déconnectées")
    ok(get("/moi", tok("autre")).json()["doit_changer_mdp"] is False, "doit_changer_mdp effacé")
    ok(get("/joueurs", tok("autre")).status_code == 200, "nouveau mot de passe : accès rétabli")
    ok(connexion("autre@test.fr", "nouveaumdp1").status_code == 200, "connexion avec le nouveau mot de passe")
    ok(post("/admin/utilisateurs/999999/mdp-temporaire", tok("chef")).status_code == 404, "compte inexistant")
    securite.reinitialiser_limite()

    # =================================================================
    # M. Désactivation d'un compte
    # =================================================================
    iid = U["inactif"]["id"]
    r = patch(f"/admin/utilisateurs/{iid}", tok("chef"), json={"actif": False})
    ok(r.status_code == 200 and r.json()["actif"] is False and set(r.json()) == CHAMPS_ADMIN_U, f"désactivation {r.text}")
    ok(get("/moi", tok("inactif")).status_code == 401, "jeton d'un compte désactivé : 401")
    r = connexion("inactif@test.fr")
    ok(r.status_code == 403 and r.json()["detail"] == "Ce compte est désactivé.", "connexion d'un compte désactivé : 403")
    ok(connexion("inactif@test.fr", "faux-mot-de-passe").status_code == 401, "compte désactivé, mauvais mot de passe : 401")
    ok(patch(f"/admin/utilisateurs/{iid}", tok("chef"), json={"actif": True}).json()["actif"] is True, "réactivation")
    ok(get("/moi", tok("inactif")).status_code == 401, "l'ancien jeton reste invalide après réactivation")
    ok(connexion("inactif@test.fr").status_code == 200, "connexion après réactivation")
    ok(patch("/admin/utilisateurs/999999", tok("chef"), json={"actif": False}).status_code == 404, "compte inexistant")
    ok(patch(f"/admin/utilisateurs/{iid}", tok("chef"), json={"role": "chef"}).status_code == 422, "rôle inconnu")
    lst = get("/admin/utilisateurs", tok("chef")).json()
    ok(all(set(u) == CHAMPS_ADMIN_U and isinstance(u["actif"], bool) and isinstance(u["cree_le"], str) for u in lst),
       "forme de la liste des comptes")
    ok([(u["nom"].lower(), u["prenom"].lower()) for u in lst] == sorted((u["nom"].lower(), u["prenom"].lower()) for u in lst),
       "comptes triés par nom, prénom")
    ok(next(u for u in lst if u["id"] == iid)["derniere_connexion"] is not None, "dernière connexion")
    securite.reinitialiser_limite()

    # =================================================================
    # N. Il reste toujours un administrateur
    # =================================================================
    cid = U["chef"]["id"]
    for corps in ({"role": "bureau"}, {"actif": False}):
        r = patch(f"/admin/utilisateurs/{cid}", tok("chef"), json=corps)
        ok(r.status_code == 409, f"dernier admin : {corps} refusé ({r.status_code})")
    r = req("DELETE", "/moi", tok("chef"), json={"mdp": "mauvais"})
    ok(r.status_code == 400, f"suppression : mauvais mot de passe 400 ({r.status_code})")
    r = req("DELETE", "/moi", tok("chef"), json={"mdp": MDP})
    ok(r.status_code == 409 and r.json()["detail"].startswith("Tu es le seul administrateur"), "dernier admin : suppression refusée")

    # =================================================================
    # O. ADMIN_EMAIL : admin seulement si le club n'a aucun admin actif ; après suppression, le code est exigé
    # =================================================================
    nouveau_compte("adj", "Ada", "Adjointe", "admin")
    r = patch(f"/admin/utilisateurs/{cid}", tok("adj"), json={"role": "membre"})
    ok(r.status_code == 200 and r.json()["role"] == "membre", "un autre admin rétrograde ADMIN_EMAIL")
    ok(get("/admin/utilisateurs", tok("chef")).status_code == 403, "rétrogradé : plus d'accès admin")
    r = connexion(ADMIN)
    ok(r.status_code == 200 and r.json()["utilisateur"]["role"] == "membre",
       "ADMIN_EMAIL non repromu à la connexion tant qu'un admin actif existe")
    sql("UPDATE utilisateurs SET actif = 0 WHERE id = ?", (U["adj"]["id"],))
    r = connexion(ADMIN)
    ok(r.status_code == 200 and r.json()["utilisateur"]["role"] == "admin",
       "ADMIN_EMAIL repromu à la connexion quand le club n'a plus aucun admin actif")
    sql("UPDATE utilisateurs SET actif = 1 WHERE id = ?", (U["adj"]["id"],))
    r = req("DELETE", "/moi", tok("chef"), json={"mdp": MDP})
    ok(r.status_code == 200 and r.json() == {"status": "supprimé"}, f"admin supprimé (un autre admin existe) {r.text}")
    ok(get("/moi", tok("chef")).status_code == 401 and connexion(ADMIN).status_code == 401, "compte admin supprimé")
    r = inscrire(ADMIN, "Gabriel", "Chef", code="")
    ok(r.status_code == 400 and r.json()["detail"] == "Code club invalide.", "ADMIN_EMAIL : code exigé une fois le code défini")
    r = inscrire(ADMIN, "Gabriel", "Chef")
    ok(r.status_code == 200 and r.json()["utilisateur"]["role"] == "membre",
       "ADMIN_EMAIL réinscrit alors qu'un admin existe : simple membre")
    U["chef"] = {"id": r.json()["utilisateur"]["id"], "tok": r.json()["jeton"], "email": ADMIN, "nom": "Gabriel Chef"}
    r = patch(f"/admin/utilisateurs/{U['chef']['id']}", tok("adj"), json={"role": "admin"})
    ok(r.status_code == 200 and r.json()["role"] == "admin", "l'admin en place nomme le nouveau compte admin")

    # =================================================================
    # P. Changement du code club
    # =================================================================
    ok(post("/admin/club/code", tok("chef"), json={"code": " nouveau-code "}).status_code == 200, "nouveau code club")
    ok(inscrire("tardif@test.fr").json()["detail"] == "Code club invalide.", "ancien code refusé")
    ok(inscrire("tardif@test.fr", code="NOUVEAU-CODE").status_code == 200, "nouveau code accepté")
    CODE = "nouveau-code"
    securite.reinitialiser_limite()

    # =================================================================
    # Q. Suppression de compte : données anonymisées, licenciés conservés
    # =================================================================
    eid = U["eph"]["id"]
    patch(f"/admin/utilisateurs/{eid}", tok("chef"), json={"role": "entraineur"})
    post("/vestiaire", tok("eph"), json={"titre": "Annonce éphémère", "contenu": "x"})
    post("/chat", tok("eph"), json={"contenu": "message éphémère"})
    rattacher("eph", (V, "moi"))
    J_EPH = "ExponentPushToken[test-eph]"
    r = post("/moi/appareils", tok("eph"), json={"token": J_EPH, "plateforme": "android"})
    ok(r.status_code == 200, f"eph : appareil enregistré {r.text}")
    ok(req("PUT", "/moi/notifications/evenements", tok("eph"), json={"active": True}).status_code == 200,
       "eph : préférence enregistrée")
    A_EPH = sql("SELECT id FROM appareils WHERE expo_token = ?", (J_EPH,))[0][0]
    sql("INSERT INTO tickets_push (id, appareil_id, cree_le) VALUES (?, ?, ?)", ("ticket-eph", A_EPH, push.horodatage()))
    expo.appels.clear()
    r = post("/evenements", tok("eph"), json={"titre": "Événement éphémère", "date": "2099-03-01", "type": "match"})
    ok(r.status_code == 200 and expo.appels == [], f"eph crée un événement (l'auteur n'est jamais prévenu) {r.text}")
    E_EPH = r.json()["id"]
    ok(sql("SELECT auteur_id FROM evenements WHERE id = ?", (E_EPH,)) == [(eid,)], "auteur de l'événement enregistré")
    ok(req("DELETE", "/moi", tok("eph"), json={"mdp": "mauvais"}).status_code == 400, "mot de passe faux : 400")
    ok(get("/moi", tok("eph")).status_code == 200, "mot de passe faux : session conservée")
    r = req("DELETE", "/moi", tok("eph"), json={"mdp": MDP})
    ok(r.status_code == 200 and r.json() == {"status": "supprimé"}, f"suppression du compte {r.text}")
    ok(get("/moi", tok("eph")).status_code == 401, "jeton du compte supprimé : 401")
    ok(connexion("eph@test.fr").status_code == 401, "connexion impossible après suppression")
    post_ = next(x for x in get("/vestiaire", tok("mem")).json() if x["titre"] == "Annonce éphémère")
    ok(post_["auteur"] == "Ancien membre" and post_["auteur_id"] is None, f"annonce anonymisée {post_}")
    msg_ = next(x for x in get("/chat", tok("mem")).json() if x["contenu"] == "message éphémère")
    ok(msg_["auteur"] == "Ancien membre", f"message anonymisé {msg_}")
    ok(sql("SELECT COUNT(*) FROM messages WHERE auteur_id = ?", (eid,))[0][0] == 0, "auteur_id effacé")
    ok(sql("SELECT COUNT(*) FROM utilisateur_joueurs WHERE utilisateur_id = ?", (eid,))[0][0] == 0, "rattachements effacés")
    ok(sql("SELECT COUNT(*) FROM utilisateurs WHERE id = ?", (eid,))[0][0] == 0, "compte effacé")
    ok([sql(q, (p,))[0][0] for q, p in (("SELECT COUNT(*) FROM appareils WHERE utilisateur_id = ?", eid),
                                        ("SELECT COUNT(*) FROM preferences_notif WHERE utilisateur_id = ?", eid),
                                        ("SELECT COUNT(*) FROM tickets_push WHERE id = ?", "ticket-eph"))] == [0, 0, 0],
       "appareils, préférences de notification et tickets effacés avec le compte")
    ok(sql("SELECT titre, auteur_id FROM evenements WHERE id = ?", (E_EPH,)) == [("Événement éphémère", None)],
       "événement conservé, sans auteur")
    ok(V in {j["id"] for j in get("/joueurs", tok("mem")).json()}, "le licencié reste dans le club")
    ok(eid not in {u["id"] for u in get("/admin/utilisateurs", tok("chef")).json()}, "compte absent de l'administration")
    ok(inscrire("eph@test.fr", "Emma", "Ephemere", code=CODE).status_code == 200, "e-mail réutilisable après suppression")

    # =================================================================
    # R. Limitation des tentatives (15 minutes). Connexion : 10 échecs par couple (e-mail, adresse), 50 par e-mail,
    #    60 par adresse. Code club faux ou e-mail déjà inscrit : 10 par adresse. Mot de passe d'un compte connecté : 10.
    # =================================================================
    TROP = securite.TROP
    securite.reinitialiser_limite()
    ip1, ip2, ip3 = "203.0.113.7", "203.0.113.8", "203.0.113.9"
    for i in range(10):
        ok(connexion("mem@test.fr", "mauvais", ip=ip1).status_code == 401, f"échec de connexion n°{i + 1}")
    r = connexion("mem@test.fr", ip=ip1)
    ok(r.status_code == 429 and r.json()["detail"] == TROP, f"11e tentative du même couple bloquée avant vérification ({r.status_code})")
    ok(connexion("mem@test.fr", ip=ip2).status_code == 200, "le titulaire se connecte de chez lui : pas de blocage ciblé")
    ok(connexion("bur@test.fr", ip=ip1).status_code == 200, "autre compte, même adresse : non bloqué")
    ok(inscrire("libre-r@test.fr", ip=ip1).status_code == 200, "inscription non concernée par les échecs de connexion")
    for i in range(5):
        ok(connexion("mem@test.fr", ip=ip1, entetes={"X-Forwarded-For": f"10.{i}.0.1"}).status_code == 429,
           "X-Forwarded-For fourni par le client ignoré quand True-Client-IP est présent")
    ok(connexion("mem@test.fr", entetes={"CF-Connecting-IP": ip1}).status_code == 429, "CF-Connecting-IP lu")
    ok(connexion("mem@test.fr", ip=ip2, entetes={"CF-Connecting-IP": ip1}).status_code == 429,
       "CF-Connecting-IP prioritaire sur True-Client-IP (Cloudflare le réécrit)")
    ok(connexion("mem@test.fr", entetes={"X-Forwarded-For": f"{ip1}, 10.0.0.1"}).status_code == 429,
       "sans en-tête du proxy : première adresse de X-Forwarded-For")
    ok(connexion("mem@test.fr").status_code == 200, "sans aucun en-tête : adresse du client")

    securite.reinitialiser_limite()
    for i in range(60):
        connexion(f"balayage{i}@test.fr", "mauvais", ip=ip2)
    ok(connexion("mem@test.fr", ip=ip2).status_code == 429, "60 échecs d'une adresse sur 60 comptes : adresse bloquée")
    for i in range(10):
        ok(inscrire(f"x{i}@test.fr", code="faux-code", ip=ip3).status_code == 400, "mauvais code club")
    ok(inscrire("bloque@test.fr", ip=ip3).status_code == 429, "10 mauvais codes club : bloqué")
    ok(connexion("mem@test.fr", ip=ip3).status_code == 200, "la connexion reste ouverte à cette adresse")
    securite.reinitialiser_limite()
    for i in range(10):
        ok(inscrire("mem@test.fr", ip=ip3).status_code == 409, "e-mail déjà inscrit")
    ok(inscrire("nouveau-r2@test.fr", ip=ip3).status_code == 429, "10 e-mails déjà inscrits : recherche des comptes bloquée")

    # Par compte : l'adresse peut changer, l'e-mail (normalisé) reste compté
    securite.reinitialiser_limite()
    for i in range(49):
        ok(connexion("par@test.fr", "mauvais", ip=f"198.51.100.{i}").status_code == 401, "échec depuis une nouvelle adresse")
    ok(connexion("par@test.fr", ip="198.51.100.100").status_code == 200, "49 échecs sur le compte : pas encore bloqué")
    ok(connexion(" PAR@test.fr ", "mauvais", ip="198.51.100.99").status_code == 401, "50e échec (e-mail normalisé)")
    r = connexion("par@test.fr", ip="198.51.100.101")
    ok(r.status_code == 429 and r.json()["detail"] == TROP, f"compte bloqué quelle que soit l'adresse ({r.status_code})")
    ok(connexion("mem@test.fr", ip="198.51.100.101").status_code == 200, "autre compte, même adresse : non bloqué")
    ok(inscrire("nouveau-r@test.fr", code=CODE, ip="198.51.100.101").status_code == 200,
       "inscription non concernée par le blocage d'un compte")

    # IPv6 : un client dispose de tout un /64
    securite.reinitialiser_limite()
    for i in range(10):
        connexion("mem@test.fr", "mauvais", ip=f"2001:db8:1:2::{i + 1}")
    ok(connexion("mem@test.fr", ip="2001:db8:1:2:ffff::9").status_code == 429, "IPv6 : le /64 compte comme une adresse")
    ok(connexion("mem@test.fr", ip="2001:db8:1:3::1").status_code == 200, "IPv6 : autre /64 non bloqué")

    # Mot de passe exigé d'un compte connecté (jeton volé) : 10 essais, changement et suppression confondus
    securite.reinitialiser_limite()
    for i in range(10):
        ok(post("/moi/mdp", tok("mem"), json={"ancien": f"mauvais-{i}", "nouveau": "Nouveau-Volant-9"}).status_code == 400,
           "ancien mot de passe faux")
    r = post("/moi/mdp", tok("mem"), json={"ancien": MDP, "nouveau": "Nouveau-Volant-9"})
    ok(r.status_code == 429, f"11e essai du mot de passe : 429 même juste ({r.status_code})")
    ok(req("DELETE", "/moi", tok("mem"), json={"mdp": "mauvais-x1"}).status_code == 429, "suppression du compte : même plafond")
    ok(connexion("mem@test.fr", ip=ip1).status_code == 200, "la connexion n'est pas concernée")

    # Mémoire bornée : compteurs expirés retirés d'abord, puis les moins chargés (jamais celui d'un compte visé)
    securite.reinitialiser_limite()
    max_cles, securite.MAX_CLES = securite.MAX_CLES, 6
    ips = securite._echecs["ip"]
    for _ in range(3):
        connexion("vise@test.fr", "mauvais", ip="192.0.2.1")
    ips["ancienne"] = deque([time.monotonic() - securite.FENETRE - 1])
    for i in range(10):
        connexion(f"flot-{i}@test.fr", "mauvais", ip=f"192.0.2.{10 + i}")
    ok("ancienne" not in ips and "192.0.2.1" in ips and len(ips) == 6, f"au plus MAX_CLES compteurs ({len(ips)})")
    ok(len(securite._echecs["couple"]) == 6 and "vise@test.fr" in securite._echecs["email"], "par sorte de compteur")
    securite.MAX_CLES = max_cles
    securite.reinitialiser_limite()
    ok(connexion("mem@test.fr", ip=ip1).status_code == 200
       and not any(v for sorte, v in securite._echecs.items() if sorte != "source"),
       "limite réinitialisée (seul le calcul anonyme est compté, pour sa source)")

# =====================================================================
# S. Réserve de connexions PostgreSQL : connexion coupée par le serveur
# =====================================================================
if database.IS_PG:
    import psycopg2

    def couper(pid):
        """Coupe une connexion côté serveur, comme un redémarrage de Neon."""
        k = psycopg2.connect(database.DATABASE_URL)
        k.autocommit = True
        try:
            cur = k.cursor()
            cur.execute("SELECT pg_terminate_backend(%s)", (pid,))
            for _ in range(200):
                cur.execute("SELECT COUNT(*) FROM pg_stat_activity WHERE pid = %s", (pid,))
                if cur.fetchone()[0] == 0:
                    break
                time.sleep(0.01)
        finally:
            k.close()

    c1 = database.get_db_connection()
    pid = c1.conn.get_backend_pid()
    c1.close()
    couper(pid)
    c2 = database.get_db_connection()
    ok(c2.conn.get_backend_pid() == pid, "connexion coupée reprise de la réserve")
    cur = c2.cursor()
    cur.execute("SELECT 41 + ?", (1,))
    ok(cur.fetchone()[0] == 42 and c2.conn.get_backend_pid() != pid, "remplacée avant sa première requête")
    c2.close()
    c3 = database.get_db_connection()
    cur = c3.cursor()
    cur.execute("SELECT 1")
    couper(c3.conn.get_backend_pid())
    try:
        cur.execute("SELECT 2")
        ok(False, "connexion coupée en cours de transaction : erreur attendue")
    except psycopg2.OperationalError:
        ok(True, "connexion coupée en cours de transaction : erreur, jamais rejouée")
    c3.close()
    c4 = database.get_db_connection()
    pid = c4.conn.get_backend_pid()
    c4.close()
    couper(pid)
    c4 = database.get_db_connection()
    ok(c4.conn.get_backend_pid() == pid, "connexion coupée reprise de la réserve (envoi groupé)")
    c4.cursor().executemany("UPDATE club SET nom = nom WHERE id = ?", [(1,), (1,)])
    ok(c4.conn.get_backend_pid() != pid, "envoi groupé : connexion remplacée avant sa première requête")
    c4.close()
    ok(all(not conn.closed for _, conn in database._libres), "aucune connexion fermée dans la réserve")
    ok(sql("SELECT 1") == [(1,)], "base toujours utilisable")

# =====================================================================
# T. Lecture des fichiers de licenciés (sans base) et règles FFTT. Données inventées uniquement.
# =====================================================================
JOUR = date(2026, 11, 9)
CLUB = ["PRÉNOM", "NOM", "NUMÉRO", "POINTS", "SEXE", "CATÉGORIE", "TYPE"]
LIBELLES = ["Poussin", "Benjamin 1", "Benjamin 2", "Minime 1", "Minime 2", "Cadet 2", "Junior 1", "Junior 2",
            "Junior 3", "Senior", "Vétéran 40", "Vétéran 45", "Vétéran 85"]
CODES = ["P", "B1", "B2", "M1", "M2", "C2", "J1", "J2", "J3", "S", "V40", "V45", "V85"]
FICTIFS = [[f"Prénom{i:02}", f"NOMÉ{i:02}", (12340, 123400, 9123400)[i % 3] + i, 500 + 61 * i, "HF"[i % 2],
            LIBELLES[i], ("Compétition", "Loisir")[i % 4 == 3]] for i in range(len(LIBELLES))]
ATTENDU = [(str(r[2]), r[1], r[0], "MF"[i % 2], CODES[i], ("competition", "loisir")[i % 4 == 3])
           for i, r in enumerate(FICTIFS)]


def en_csv(lignes, sep=";", encodage="utf-8"):
    out = io.StringIO()
    csv.writer(out, delimiter=sep, lineterminator="\r\n").writerows(lignes)
    return out.getvalue().encode(encodage)


def en_xlsx(lignes):
    classeur = openpyxl.Workbook()
    for ligne in lignes:
        classeur.active.append(ligne)
    out = io.BytesIO()
    classeur.save(out)
    return out.getvalue()


def zip_de(elements, methode=zipfile.ZIP_DEFLATED):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", methode) as z:
        for nom, contenu in elements.items():
            z.writestr(nom, contenu)
    return out.getvalue()


def taille_mentie(contenu, nom, taille):
    """Zip dont l'élément nom déclare, dans le répertoire central, une taille décompressée fausse."""
    b, p = bytearray(contenu), 0
    while (p := b.find(b"PK\x01\x02", p) + 1) > 0:
        n = struct.unpack_from("<H", b, p - 1 + 28)[0]
        if b[p - 1 + 46:p - 1 + 46 + n] == nom.encode():
            struct.pack_into("<I", b, p - 1 + 24, taille)
    return bytes(b)


def pic_memoire(f):
    """Pic de mémoire Python (octets) pendant f()."""
    tracemalloc.start()
    try:
        f()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def lu(contenu):
    return import_licencies.lire(contenu, JOUR)


def refus(contenu):
    try:
        import_licencies.lire(contenu, JOUR)
    except import_licencies.FichierInvalide as e:
        return e
    raise AssertionError(f"[{ENGINE}] ÉCHEC : fichier accepté à tort")


def champs(lecture):
    return [(x.licence, x.nom, x.prenom, x.sexe, x.categorie, x.type_licence) for x in lecture.lignes]


# --- Fichier du club : PRÉNOM / NOM / NUMÉRO / POINTS / SEXE / CATÉGORIE / TYPE
x = lu(en_xlsx([CLUB] + FICTIFS))
ok(x.format == "xlsx" and x.ligne_entete == 1 and x.total == 13 and champs(x) == ATTENDU,
   "XLSX du club : numéros Excel en texte, libellés longs de catégorie, H/F, Compétition/Loisir")
ok(x.colonnes == {"licence": "NUMÉRO", "nom": "NOM", "prenom": "PRÉNOM", "sexe": "SEXE", "categorie": "CATÉGORIE",
                  "type_licence": "TYPE"} and x.ignorees == ["POINTS"], f"colonnes du club reconnues {x.colonnes}")
ok(not x.erreurs and x.avertissements == [{"ligne": None, "motif": import_licencies.IGNORES}]
   and [n.ligne for n in x.lignes] == list(range(2, 15)),
   "aucune erreur ; points du fichier ignorés, signalés (la FFTT seule) ; numéros de ligne d'Excel")
ok(x.licences == {str(r[2]) for r in FICTIFS} and not hasattr(x.lignes[0], "points"), "licences lues, aucun point")
ok(import_licencies.DEFUSEDXML, "defusedxml installé : lecture xlsx protégée")
for sep, enc in ((";", "utf-8"), (",", "utf-8"), (";", "utf-8-sig"), (",", "utf-8-sig"), (";", "cp1252")):
    c = lu(en_csv([CLUB] + FICTIFS, sep, enc))
    ok(c.format == "csv" and c.separateur == sep and c.encodage == enc and champs(c) == ATTENDU, f"CSV « {sep} » {enc}")
c = lu(en_csv([["Nom", "Prénom", "Licence"], ["CŒUR", "Zoé", "1234567"], ["N’DIAYE", "Anaïs", "7654321"]], encodage="cp1252"))
ok(c.encodage == "cp1252" and [(n.nom, n.prenom) for n in c.lignes] == [("CŒUR", "Zoé"), ("N’DIAYE", "Anaïs")],
   "Windows-1252 : é, œ, ’")

# --- Reconnaissance des colonnes
ok([import_licencies.cle_entete(h) for h in ("Nom", "N° de licence", "NUMÉRO", "Nº licence")]
   == ["nom", "numlicence", "num", "numlicence"], "intitulés normalisés mot par mot")
for entete in (["Prénom", "Nom", "Licence"], ["Nom", "Prénom", "Licence"]):
    c = lu(en_csv([entete, [{"Prénom": "Prénom01", "Nom": "NOM01", "Licence": "1234567"}[h] for h in entete]]))
    ok((c.lignes[0].nom, c.lignes[0].prenom) == ("NOM01", "Prénom01"), f"« Prénom » jamais pris pour « Nom » ({entete})")
c = lu(en_csv([["Nom", "Prénom", "N°", "LICENCE"], ["NOM01", "Prénom01", "0712345", "Compétition"],
               ["NOM02", "Prénom02", "0712346", "Loisir"]]))
ok(c.colonnes["licence"] == "N°" and c.colonnes["type_licence"] == "LICENCE"
   and [n.type_licence for n in c.lignes] == ["competition", "loisir"], "colonne « LICENCE » remplie de types : type de licence")
c = lu(en_csv([["Nom", "Prénom", "LICENCE", "Identifiant"], ["NOM01", "Prénom01", "Compétition", "712345"],
               ["NOM02", "Prénom02", "Loisir", "712399"]]))
ok(c.colonnes["licence"] == "Identifiant" and [n.licence for n in c.lignes] == ["712345", "712399"]
   and c.avertissements[0]["ligne"] is None and "contenu" in c.avertissements[0]["motif"],
   "numéro de licence reconnu par le contenu, signalé")
e = refus(en_csv([["Nom", "Prénom", "Code postal", "Points"]] + [[f"NOM{i}", f"P{i}", "71350", "1234"] for i in range(10)]))
ok(e.motif == import_licencies.SANS_LICENCE and e.statut == 400,
   "colonne licence absente : refusé (code postal et points jamais pris)")
e = refus(en_csv([["Nom", "Prénom", "N°"]] + [[f"NOM{i}", f"P{i}", str(i + 1)] for i in range(10)]))
ok(e.motif == import_licencies.LICENCES_ILLISIBLES, "colonne « N° » de numéros d'ordre : refusé")
c = lu(en_csv([CLUB[:3] + ["Adresse", "Téléphone", ""], ["Prénom01", "NOM01", "1234567", "1 rue X", "0600000000", "z"]]))
ok(c.ignorees == ["Adresse", "Téléphone", "Colonne F"] and set(c.colonnes) == {"licence", "nom", "prenom"},
   "colonnes non importées listées")
c = lu(en_csv([["PRÉNOM", "NOM", "NUMÉRO"]] + [r[:3] for r in FICTIFS[:3]]))
ok(all(n.categorie is None for n in c.lignes)
   and [a["motif"].split(" :")[0] for a in c.avertissements] == ["Pas de colonne de catégorie"],
   "sans colonne de points : rien à signaler sur les points")

# --- Lignes de titre, dimension fausse d'un xlsx
x = lu(en_xlsx([["Liste des licenciés"], ["Saison 2026/2027"], [], CLUB] + FICTIFS[:3]))
ok(x.ligne_entete == 4 and [n.ligne for n in x.lignes] == [5, 6, 7] and champs(x) == ATTENDU[:3], "XLSX : lignes de titre ignorées")
c = lu(b"sep=;\r\n" + "Export du 01/09/2026;;\r\n".encode() + en_csv([CLUB] + FICTIFS[:2]))
ok(c.ligne_entete == 3 and c.separateur == ";" and champs(c) == ATTENDU[:2], "CSV : lignes de titre ignorées")
e = refus(en_csv([[f"Titre {i}"] for i in range(15)] + [CLUB] + FICTIFS[:2]))
ok(e.motif == import_licencies.ENTETE, "en-tête au-delà de la 15e ligne : refusé")
src = zipfile.ZipFile(io.BytesIO(en_xlsx([CLUB] + FICTIFS)))
faux = {i.filename: src.read(i.filename) for i in src.infolist()}
feuille = "xl/worksheets/sheet1.xml"
faux[feuille], n_dim = re.subn(rb'<dimension ref="[^"]*"', b'<dimension ref="A1:C2"', faux[feuille])
ok(n_dim == 1 and champs(lu(zip_de(faux))) == ATTENDU, "XLSX à dimension déclarée fausse : lu en entier")

# --- Licences : texte, zéros de tête, doublons, lignes sans licence
c = lu(en_csv([CLUB, ["Prénom01", "NOM01", "0712345"]]))
x = lu(en_xlsx([CLUB, ["Prénom01", "NOM01", 712345], ["Prénom02", "NOM02", 812345.0]]))
ok(c.lignes[0].licence == "0712345" and [n.licence for n in x.lignes] == ["712345", "812345"]
   and c.lignes[0].cle == x.lignes[0].cle == "712345" and import_licencies.cle_licence(" 0712 345 ") == "712345",
   "zéros de tête : 0712345 (CSV) = 712345 (XLSX)")
c = lu(en_csv([CLUB, ["Prénom01", "NOM01", "1234567"], ["Prénom02", "NOM02", "01234567"], ["Prénom03", "NOM03", "", "800"],
               ["Prénom04", "NOM04", "12AB45"], ["", "NOM05", "2345678"], ["Prénom06", "NOM06", "3456789"], [],
               ["", "", "", "", "", "", ""]]))
ok(c.erreurs == [{"ligne": 3, "motif": "Licence déjà présente ligne 2."}, {"ligne": 4, "motif": "Numéro de licence manquant."},
                 {"ligne": 5, "motif": "Numéro de licence invalide."}, {"ligne": 6, "motif": "Nom ou prénom manquant."}],
   f"erreurs de ligne {c.erreurs}")
ok([n.ligne for n in c.lignes] == [2, 7] and c.total == 6, "lignes valides ; lignes vides ignorées")
ok(c.licences == {"1234567", "2345678", "3456789"}, "licences lisibles des lignes en erreur comprises (jamais désactivées)")

# --- Champs secondaires : valeur invalide = avertissement, la ligne reste importée ; aucune valeur dans les messages
MARQUE = "ZQXW"
c = lu(en_csv([CLUB, ["Prénom01", "NOM01", "1234567", MARQUE, MARQUE, f"Cat{MARQUE}", f"Dirigeant{MARQUE}"],
               ["Prénom02", "NOM02", "2345678", "50", "F", "Senior", "Loisir"],
               ["Prénom03", "NOM03", "3456789", "1 234,5", "Mme", "Vétérans 40", "T"],
               ["Prénom04", "NOM04", "4567890", "NC", "M.", "v 45", ""],
               ["Prénom05", "NOM05", "5678901", "1 234,50", "Garçon", "benjamin 2", "Promotionnelle"],
               ["Prénom06", "NOM06", "6789012", "4000,001", "S" * 101, "-", "P"]]))
ok(not c.erreurs and [n.ligne for n in c.lignes] == [2, 3, 4, 5, 6, 7], "champ secondaire invalide : ligne importée")
ok([(n.sexe, n.categorie, n.type_licence) for n in c.lignes]
   == [(None, None, None), ("F", "S", "loisir"), ("F", "V40", "competition"), ("M", "V45", None),
       ("M", "B2", "loisir"), (None, None, "loisir")], "valeurs normalisées")
ok([a["ligne"] for a in c.avertissements] == [None, 2, 2, 2, 7], f"avertissements par ligne {c.avertissements}")
ok(MARQUE not in json.dumps([c.erreurs, c.avertissements]), "aucune valeur du fichier dans les messages")
c = lu(en_csv([["Nom", "Prénom", "N° licence", "Clt"], ["NOM01", "Prénom01", "1234567", "12"],
               ["NOM02", "Prénom02", "2345678", "NC"]]))
ok(len(c.lignes) == 2 and c.ignorees == ["Clt"] and import_licencies.IGNORES in [a["motif"] for a in c.avertissements],
   "classement du fichier : ignoré, signalé (plus aucune estimation)")
x = lu(en_xlsx([["Nom", "Prénom", "Licence", "Date de naissance", "Catégorie"],
                ["NOM01", "Prénom01", 1234567, datetime(2012, 3, 4), None], ["NOM02", "Prénom02", 2345678, "04/03/1980", ""],
                ["NOM03", "Prénom03", 3456789, datetime(2012, 3, 4), "Senior"], ["NOM04", "Prénom04", 4567890, "4 mars", None]]))
ok([n.categorie for n in x.lignes] == ["C2", "V45", "S", None] and [a["ligne"] for a in x.avertissements] == [5],
   "date de naissance : catégorie déduite pour la saison (la colonne catégorie prime)")
ok("2012" not in json.dumps([vars(n) for n in x.lignes]), "date de naissance jamais conservée")

# --- Formats et limites
ok(refus(b"").motif == "Fichier vide.", "fichier vide")
e = refus(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(600))
ok(".xls" in e.motif and ".xlsx" in e.motif, "ancien .xls refusé avec un message clair")
ok(refus(zip_de({"word/document.xml": "<w/>"})).motif == import_licencies.FORMAT,
   "zip qui n'est pas un classeur : refusé")
ok(refus("NOM;PRÉNOM;LICENCE".encode("utf-16")).motif == import_licencies.FORMAT, "CSV UTF-16 : refusé")
e = refus(en_csv([CLUB]) + b"x" * import_licencies.MAX_OCTETS)
ok(e.statut == 413 and "1 Mo" in e.motif, "plus de 1 Mo : 413")
bombe = zip_de({"xl/workbook.xml": "<workbook/>", feuille: b"0" * (import_licencies.MAX_DECOMPRESSE + 1)})
ok(len(bombe) < 100_000 and "décompressé" in refus(bombe).motif, "bombe zip refusée avant lecture")
ok("décompressé" in refus(zip_de({"xl/workbook.xml": "<w/>", **{f"xl/x{i}.xml": "x" for i in range(200)}})).motif,
   "plus de 200 éléments dans le zip : refusé")
parts = {i.filename: src.read(i.filename) for i in src.infolist()}
ok(champs(lu(zip_de(parts, zipfile.ZIP_STORED))) == ATTENDU, "classeur non compressé : lu")
ment = taille_mentie(zip_de({**parts, "[Content_Types].xml": parts["[Content_Types].xml"] + b" " * 30_000_000}),
                     "[Content_Types].xml", 1000)
pic = pic_memoire(lambda: ok(refus(ment).motif == import_licencies.ILLISIBLE, "taille décompressée mentie : refusé"))
ok(len(ment) < 100_000 and pic < 5_000_000, f"taille mentie : jamais décompressé au-delà de la taille déclarée ({pic} octets)")
ok(refus(zip_de(parts, zipfile.ZIP_BZIP2)).motif == import_licencies.ILLISIBLE
   and refus(taille_mentie(zip_de(parts, zipfile.ZIP_LZMA), feuille, 10)).motif == import_licencies.ILLISIBLE,
   "BZIP2, LZMA (jamais employés par Excel) : refusés avant décompression")
lointaines = "".join(f'<row r="{n}"><c r="XFD{n}"/></row>' for n in range(15, 20_015)).encode()
t0 = time.perf_counter()
x = lu(zip_de({**parts, feuille: parts[feuille].replace(b"</sheetData>", lointaines + b"</sheetData>")}))
ok(champs(x) == ATTENDU and time.perf_counter() - t0 < 5, "20 000 lignes d'une case vide en colonne XFD : lecture bornée")
e = refus(zip_de({**parts, feuille: parts[feuille].replace(b"</sheetData>", b'<row r="1048576"><c r="A1048576"/></row>'
                                                                            b"</sheetData>")}))
ok(e.motif == import_licencies.RANGEES, "ligne 1 048 576 : refusé sans parcourir le million de lignes")
ok(refus(zip_de({"xl/workbook.xml": "pas du xml"})).motif == import_licencies.ILLISIBLE,
   "classeur corrompu : message générique")
e = refus(en_csv([CLUB] + [["P", "N", str(1000000 + i)] for i in range(import_licencies.MAX_LIGNES + 1)]))
ok(e.motif == import_licencies.TROP_LONG, "plus de 2 000 lignes : refusé")
ok(lu(en_csv([CLUB] + [["P", "N", str(1000000 + i)] for i in range(import_licencies.MAX_LIGNES)])).total == 2000,
   "2 000 lignes acceptées")
ok("colonnes" in refus(en_csv([CLUB + [f"X{i}" for i in range(54)]])).motif, "plus de 60 colonnes : refusé")
c = lu(en_csv([CLUB, ["P" * 101, "NOM01", "1234567"], ["Prénom02", "NOM02", "2345678"]]))
ok(c.erreurs == [{"ligne": 2, "motif": "Nom ou prénom trop long (100 caractères au maximum)."}],
   "cellule de plus de 100 caractères")

# --- Règles FFTT : catégories, sexe, types, mineurs, phases, classement ; réponses de l'API Smartping
ok([fftt.normaliser_categorie(v) for v in ("Poussin", "BENJAMIN 1", "minime2", "Cadet 2", "Junior 3", "Sénior", "Vétéran 40",
                                           "V 85", "Vétérans 90", "B1", "J4", "Junior 4", "Vétéran 95", "", None)]
   == ["P", "B1", "M2", "C2", "J3", "S", "V40", "V85", "V90", "B1", "J4", "J4", None, None, None], "catégories : codes et libellés")
ok([fftt.categorie_age(a) for a in (3, 8, 9, 17, 18, 19, 39, 40, 44, 45, 97)]
   == [None, "P", "B1", "J3", "J4", "S", "S", "V40", "V40", "V45", "V90"], "catégorie d'après l'âge")
ok([fftt.normaliser_sexe(v) for v in ("H", "M", "Homme", "Masculin", "G", "Garçon", "M.", "F", "Femme", "Féminin", "Fille",
                                      "Mme", "Mlle", "X")] == ["M"] * 7 + ["F"] * 6 + [None], "sexe")
ok([fftt.normaliser_type(v) for v in ("Compétition", "competition", "Traditionnelle", "T", "Loisir", "Promotionnelle", "P",
                                      "Dirigeant", "non_licencie")] == ["competition"] * 4 + ["loisir"] * 3 + [None, None],
   "type de licence : competition / loisir, rien d'autre")
ok(all(fftt.est_mineur(v) for v in ("P", "B1", "M2", "C1", "J3", "J4", "Junior 4", None, "", "Inconnue")), "mineurs (et inconnus)")
ok(not any(fftt.est_mineur(v) for v in ("S", "Senior", "V40", "Vétéran 85", "V90")), "adultes")
ok(fftt.phase_de(date(2026, 6, 30)) == (2025, 2, date(2026, 1, 1), date(2026, 6, 30)), "30/06 : phase 2 de 2025/2026")
ok(fftt.phase_de(date(2026, 7, 1)) == (2026, 1, date(2026, 7, 1), date(2026, 12, 31)), "01/07 : phase 1 de 2026/2027")
ok(fftt.phase_de("2026-12-31") == (2026, 1, date(2026, 7, 1), date(2026, 12, 31)), "31/12 : phase 1")
ok(fftt.phase_de("2027-01-01") == (2026, 2, date(2027, 1, 1), date(2027, 6, 30)), "01/01 : phase 2 de la même saison")
ok([fftt.clt(p) for p in (None, 420, 500, 999.9, 1246)] == [None, 5, 5, 9, 12], "classement : centaines de points, 5 au minimum")
ok(fftt.est_classe({"actif": 1, "type_licence": "competition", "points": 512})
   and fftt.est_classe({"actif": 1, "type_licence": None, "points": 512})
   and not any(fftt.est_classe(j) for j in ({"actif": 1, "type_licence": "loisir", "points": 512},
                                            {"actif": 1, "type_licence": "non_licencie", "points": 512},
                                            {"actif": 1, "type_licence": "competition", "points": None},
                                            {"actif": 0, "type_licence": "competition", "points": 512})),
   "classés : actifs, licence compétition, points connus")
ok(not any(hasattr(fftt, f) for f in ("progression", "points_par_phase", "BAREME_FFTT")), "calculs de points retirés")
ok([fftt.nombre(v) for v in ("704.75", "706.", "1081", "12,5", "-3.5", " 1 081", "", None, "NC")]
   == [704.75, 706.0, 1081.0, 12.5, -3.5, None, None, None, None], "nombres de l'API")
ok([fftt.date_fr(v) for v in ("15/09/2026", "31/02/2026", "2026-09-15", None)] == ["2026-09-15", None, None, None],
   "dates de l'API")
LIC_API = {"idlicence": "912", "licence": "7100001", "nom": "NOMAPI", "prenom": "Prénom", "sexe": "F", "cat": "V40",
           "type": "T", "validation": "01/09/2026", "point": "1180", "pointm": "1204.5", "initm": "1150."}
ok(fftt.licencie(LIC_API) == {"id": "912", "licence": "7100001", "nom": "NOMAPI", "prenom": "Prénom", "sexe": "F",
                              "categorie": "V40", "type_licence": "competition", "actif": True, "points": 1204.5,
                              "officiels": 1180.0, "initiaux": 1150.0, "progression": 24.5, "mois": None, "saison": 54.5,
                              "classe": True, "clt": 11},
   "licencié de l'API : points mensuels, officiels (classement), progression de la phase et de la saison")
o = fftt.licencie({**LIC_API, "pointm": ""})
ok((o["points"], o["progression"], o["mois"], o["saison"], o["clt"]) == (1180.0, None, None, 30.0, 11),
   "sans situation mensuelle : points officiels, progression inconnue")
ok(fftt.licencie({**LIC_API, "apointm": "1190.75"})["mois"] == 13.75
   and all(fftt.licencie({**LIC_API, "apointm": v, "initm": v})[k] is None for v in ("0", "0.", "") for k in ("mois", "saison")),
   "écart du mois ; 0 point avant ou au départ : licence plus récente, pas une progression")
ok([fftt.licencie({**LIC_API, "type": t})["type_licence"] for t in ("T", "P", "A", "")] == ["competition", "loisir", None, None],
   "types : T compétition, P loisir, autre inconnu")
for variante, motif in (({"type": "P"}, "loisir"), ({"validation": ""}, "licence non validée"),
                        ({"point": "", "pointm": ""}, "sans points")):
    o = fftt.licencie({**LIC_API, **variante})
    ok(not o["classe"] and o["clt"] is None, f"non classé : {motif}")
ok(fftt.licencie({**LIC_API, "validation": ""})["actif"] is False, "licence non validée : inactif")
HISTO_API = [{"saison": "Saison 2025 / 2026", "phase": "2", "point": "1150"},
             {"saison": "Saison 2025 / 2026", "phase": "1", "point": "1100"},
             {"saison": "Saison 2024 / 2025", "phase": "2", "point": "1000"},
             {"saison": "?", "phase": "1", "point": "5"}, {"saison": "Saison 2023 / 2024", "phase": "3", "point": "5"}]
ok(fftt._phases_fftt(HISTO_API) == [{"saison": 2024, "numero": 2, "points": 1000.0, "delta": None},
                                     {"saison": 2025, "numero": 1, "points": 1100.0, "delta": 100.0},
                                     {"saison": 2025, "numero": 2, "points": 1150.0, "delta": 50.0}]
   , "phases FFTT triées, écart avec la précédente, lignes illisibles écartées")
SPID_API = [{"idpartie": "1", "date": "12/10/2026", "nom": "ADV A", "classement": "12", "epreuve": "FED_Championnat",
             "victoire": "V", "forfait": "0", "coefchamp": "1"},
            {"idpartie": "2", "date": "20/10/2026", "nom": "ADV B", "classement": "9", "epreuve": "Critérium",
             "victoire": "D", "forfait": "1", "coefchamp": "1.25"}]
VALIDES_API = [{"idpartie": "1", "date": "12/10/2026", "advnompre": "ADV A", "advclaof": "12", "vd": "V",
                "pointres": "12.5", "coefchamp": "1"},
               {"idpartie": "3", "date": "01/10/2026", "advnompre": "ADV C", "advclaof": "8", "vd": "D",
                "pointres": "-1.5", "coefchamp": "1"}]
pa = fftt._parties(VALIDES_API, SPID_API, lambda jour: 11)
ok([(p["date"], p["adversaire"], p["epreuve"], p["victoire"], p["forfait"], p["points"], p["validee"]) for p in pa]
   == [("2026-10-20", "ADV B", "Critérium", False, True, None, False), ("2026-10-12", "ADV A", "Championnat", True, False, 12.5, True),
       ("2026-10-01", "ADV C", "", False, False, -1.5, True)],
   "parties : SPID complété des points validés, préfixe d'épreuve retiré, plus récentes d'abord")
fi = fftt.fiche(fftt.licencie(LIC_API), {"rangdep": "40", "rangreg": "300", "clnat": "9000"}, HISTO_API, VALIDES_API, SPID_API)
ok("licence" not in fi and fi["saison"] == 54.5 and fi["rangs"] == {"departement": 40, "region": 300, "national": 9000, "mois": None}
   and fi["bilan"] == {"victoires": 1, "defaites": 1} and len(fi["parties"]) == 3,
   "fiche FFTT : progression de la saison, rangs, bilan sans les forfaits, jamais le numéro de licence")

# =====================================================================
# U. Import des licenciés (HTTP), non-licenciés, modifications à la main. Fichiers inventés au format du club.
#    Après les autres sections : l'import désactive les licenciés absents du fichier (ceux des sections 0 et E).
# =====================================================================
rl = api.licencies
J1, J2 = date(2026, 9, 15), date(2026, 11, 9)
jour_reel, rl.aujourdhui = rl.aujourdhui, lambda: J1
SCENARIO = [
    ["Enfant1", "FAMILLE", 7100001, 640, "F", "Benjamin 2", "Compétition"],  # sans licence, rattaché à deux parents
    ["William", "LIBRE", 7100002, 1100, "H", "Senior", "Compétition"],  # rapprochement refusé
    ["Hugo", "HOMONYME", 7100003, 1000, "H", "Vétéran 45", "Loisir"],  # deux fiches sans licence de ce nom
    ["Un", "DOUBLE", 7100004, 900, "H", "Senior", "Compétition"],  # même nom deux fois dans le fichier
    ["Un", "Double", 7100005, 910, "H", "Senior", "Compétition"],
    [None, "ERREUR", 700001, 900, "H", "Senior", "Compétition"],  # ligne en erreur, licence lisible
    ["Rémi", "REVENANT", 700002, 700, "H", "Senior", "Compétition"],  # inactif : réactivé
    ["Gilles", "Garde", 700003, 850, "H", None, "Compétition"],  # catégorie vide : jamais effacée
]
NOUVEAUX_U = [[f"Prénom{i:02}", f"NOMÉU{i:02}", 7200000 + i, (612.37, None)[i] if i < 2 else 500 + 37 * i, "HF"[i % 2],
               LIBELLES[i % len(LIBELLES)], ("Compétition", "Loisir")[i % 4 == 3]] for i in range(20)]
SANS_POINTS = [["Nina", "NOUVELLE", 7400000, None, "F", "Cadet 1", "Compétition"],
               ["Noé", "NOUVEAU", 7400001, None, "H", "Senior", "Loisir"]]


def lignes_u(gar=850, extra=()):
    lignes = [list(r) for r in SCENARIO + NOUVEAUX_U] + [list(r) for r in extra]
    lignes[7][3] = gar
    return lignes


def importer(contenu, qui="bur", simulation=True, empreinte=None, refuser=()):
    params = {"simulation": str(simulation).lower(), "refuser": list(refuser), **({"empreinte": empreinte} if empreinte else {})}
    return post("/admin/licencies/import", tok(qui) if qui else None, params=params,
                files={"fichier": ("import_licencies.xlsx", contenu, "application/octet-stream")})


def etat():
    return (sql("SELECT id, club_id, licence, nom, prenom, points, sexe, categorie, type_licence, actif, maj_le "
                "FROM joueurs ORDER BY id"),
            sql("SELECT joueur_id, date, points, source FROM points_historique ORDER BY id"),
            sql("SELECT COUNT(*) FROM imports"))


def fiche_db(jid):
    k = ("licence", "nom", "prenom", "points", "sexe", "categorie", "type_licence", "actif", "maj_le")
    return dict(zip(k, sql(f"SELECT {', '.join(k)} FROM joueurs WHERE id = ?", (jid,))[0]))


def par_licence(licence):
    return sql("SELECT id FROM joueurs WHERE licence = ?", (licence,))[0][0]


def calme(resume):
    """Compteurs de changements (erreurs et inchangés exclus)."""
    return {k: v for k, v in resume.items() if k not in ("erreurs", "inchanges")}


ZERO = dict.fromkeys(("nouveaux", "modifies", "rapproches", "reactives", "absents"), 0)

# --- Licence saisie avant l'import, qui n'est pas un numéro FFTT : rapprochement par le nom ; homonymes jamais désactivés
c = lu(en_csv([CLUB[:3], ["Prénom01", "NOMÉ01", "1234567"], ["Prénom02", "NOMÉ02", "2345678"]]))
anciens = [{"id": i, "licence": f"T{i}2345678901", "nom": nom, "prenom": prenom, "sexe": None,
            "categorie": None, "type_licence": None, "actif": 1}
           for i, nom, prenom in ((1, "Nomé01", "prénom01"), (2, "NOMÉ02", "Prénom02"), (3, "NOMÉ02", "Prénom02"))]
p = import_licencies.planifier(c, anciens)
ok([(m.id, m.changements()["licence"]) for m in p.rapproches] == [(1, ["T12345678901", "1234567"])] and not p.nouveaux
   and p.absents == [] and [x["motif"] for x in p.erreurs] == [import_licencies.HOMONYME],
   "ancienne licence : rapprochée par le nom, numéro FFTT reçu, pas absente ; homonymes en erreur, jamais désactivés")
p = import_licencies.planifier(c, anciens, refuser=[1])
ok([n.licence for n in p.nouveaux] == ["1234567"] and [j["id"] for j in p.absents] == [1],
   "ancienne licence, rapprochement refusé : nouveau joueur, l'ancienne fiche devient absente")

with TestClient(api.app) as anon:
    # --- Non-licenciés ajoutés à la main : sans points, homonyme seulement confirmé, catégorie et sexe validés
    NL = {"nom": "Homonyme", "prenom": "Hugo"}
    r = post("/admin/licencies", tok("bur"), json={**NL, "sexe": "Masculin", "categorie": "Vétéran 45"})
    nl = r.json()
    ok(r.status_code == 200 and set(nl) == CHAMPS_LICENCIE, f"bureau ajoute un non-licencié {r.text}")
    ok((nl["licence"], nl["points"], nl["type_licence"], nl["actif"], nl["sexe"], nl["categorie"], nl["maj_le"])
       == (None, None, "non_licencie", True, "M", "V45", J1.isoformat()), f"non-licencié : sans licence ni points {nl}")
    H1 = nl["id"]
    r = post("/admin/licencies", tok("bur"), json={"nom": "  HOMONYME ", "prenom": "hugo"})
    ok(r.status_code == 409 and r.json()["detail"] == rl.MEME_NOM, f"homonyme : confirmation demandée {r.text}")
    r = post("/admin/licencies", tok("bur"), json={**NL, "forcer": True})
    ok(r.status_code == 200 and r.json()["id"] != H1, f"homonyme confirmé {r.text}")
    H2 = r.json()["id"]
    for corps, statut in (({"categorie": "Martienne"}, 400), ({"sexe": "X"}, 400), ({"nom": " "}, 422),
                          ({"prenom": "p" * 101}, 422)):
        ok(post("/admin/licencies", tok("bur"), json={**NL, "forcer": True, **corps}).status_code == statut,
           f"non-licencié invalide {list(corps)}")
    r = post("/admin/licencies", tok("chef"), json={"nom": "Parentale", "prenom": "Paula", "categorie": "S", "sexe": ""})
    ok(r.status_code == 200 and r.json()["sexe"] is None and r.json()["categorie"] == "S", f"admin ajoute un non-licencié {r.text}")

    # --- Licenciés existants du scénario
    def licencie(nom, prenom, licence, **extra):
        rr = post("/joueur/ajouter", tok("bur"), json={"nom": nom, "prenom": prenom, "licence": licence, **extra})
        ok(rr.status_code == 200, f"ajout {prenom} {nom} {rr.text}")
        return rr.json()["id"]

    ERR = licencie("Erreur", "Ligne", "0700001")
    REV = licencie("Revenant", "Rémi", "0700002")
    GAR = licencie("Garde", "Gilles", "0700003", sexe="M", categorie="S", type_licence="competition")
    ok(post("/joueur/ajouter", tok("bur"), json={"nom": "Vide", "prenom": "Licence", "licence": "  "}).status_code == 200
       and sql("SELECT licence FROM joueurs WHERE nom = ?", ("Vide",)) == [(None,)], "licence vide enregistrée comme absente")
    sql("UPDATE joueurs SET actif = 0 WHERE id = ?", (REV,))
    ABSENTS = {r[0] for r in sql("SELECT id FROM joueurs WHERE club_id = 1 AND actif = 1 AND licence IS NOT NULL "
                                 "AND (type_licence IS NULL OR type_licence <> 'non_licencie')")} - {ERR, GAR}
    ok(len(ABSENTS) >= 14, f"licenciés des sections précédentes absents du fichier ({len(ABSENTS)})")
    F1 = en_xlsx([CLUB] + lignes_u())

    # --- Droits ; fichier refusé
    for qui in ("mem", "ent"):
        r = importer(F1, qui)
        ok(r.status_code == 403 and r.json()["detail"] == "Action réservée : bureau.", f"{qui} : import refusé")
    ok(importer(F1, None).status_code == 401, "import sans connexion : 401")
    ok(importer(F1, "chef").status_code == 200, "admin : aperçu autorisé")
    r = importer(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(600))
    ok(r.status_code == 400 and r.json()["detail"] == import_licencies.XLS,
       f"ancien .xls : 400 et message clair {r.text}")
    r = importer(en_csv([CLUB]))
    ok(r.status_code == 400 and r.json()["detail"] == import_licencies.SANS_LICENCE,
       "fichier sans aucune ligne : refusé")

    # --- Aperçu : rien n'est écrit
    avant = etat()
    r = importer(F1)
    a = r.json()
    ok(r.status_code == 200 and set(a) == {"simulation", "date", "empreinte", "fichier", "resume", "nouveaux", "modifies",
                                           "rapproches", "absents", "erreurs", "avertissements"}, f"aperçu {r.text[:300]}")
    ok(etat() == avant, "aperçu : aucune écriture (joueurs, historique, journal)")
    ok(a["simulation"] is True and a["date"] == J1.isoformat() and re.fullmatch(r"[0-9a-f]{32}", a["empreinte"]),
       "aperçu : date et empreinte")
    ok(a["resume"] == {"nouveaux": 20, "modifies": 1, "rapproches": 2, "reactives": 1, "absents": len(ABSENTS),
                       "inchanges": 1, "erreurs": 4}, f"résumé {a['resume']}")
    ok(a["fichier"] == {"format": "xlsx", "encodage": None, "separateur": None, "ligne_entete": 1, "lignes": 28,
                        "colonnes": {"licence": "NUMÉRO", "nom": "NOM", "prenom": "PRÉNOM", "sexe": "SEXE",
                                     "categorie": "CATÉGORIE", "type_licence": "TYPE"},
                        "ignorees": ["POINTS"]}, f"fichier du club reconnu, points ignorés {a['fichier']}")
    ok(a["nouveaux"][:2] == [
        {"ligne": 10, "licence": "7200000", "nom": "NOMÉU00", "prenom": "Prénom00", "sexe": "M", "categorie": "P",
         "type_licence": "competition"},
        {"ligne": 11, "licence": "7200001", "nom": "NOMÉU01", "prenom": "Prénom01", "sexe": "F", "categorie": "B1",
         "type_licence": "competition"}], f"nouveaux, sans points {a['nouveaux'][:2]}")
    rap = {x["id"]: x for x in a["rapproches"]}
    ok(set(rap) == {E1, W} and rap[E1]["ligne"] == 2 and (rap[E1]["nom"], rap[E1]["prenom"]) == ("FAMILLE", "Enfant1"),
       f"rapprochés par le nom {rap}")
    ok(rap[E1]["changements"] == {"licence": [None, "7100001"], "nom": ["Famille", "FAMILLE"], "sexe": [None, "F"],
                                  "categorie": [None, "B2"], "type_licence": [None, "competition"]},
       f"rapprochement : avant -> après {rap[E1]['changements']}")
    ok({x["id"]: x["changements"] for x in a["modifies"]} == {
        REV: {"nom": ["Revenant", "REVENANT"], "sexe": [None, "M"], "categorie": [None, "S"],
              "type_licence": [None, "competition"], "actif": [False, True]}},
       f"modifiés : réactivation ; case vide et points du fichier sans effet {a['modifies']}")
    ok({x["id"] for x in a["absents"]} == ABSENTS and all(set(x) == {"id", "nom", "prenom", "licence"} for x in a["absents"]),
       "absents : licenciés actifs hors du fichier (ni la ligne en erreur, ni les non-licenciés)")
    ok([(x["ligne"], x["motif"]) for x in a["erreurs"]]
       == [(n, import_licencies.HOMONYME) for n in (4, 5, 6)] + [(7, "Nom ou prénom manquant.")],
       f"erreurs : homonymes (base et fichier), nom manquant {a['erreurs']}")
    ok(len(a["avertissements"]) == 2 and a["avertissements"][0]["ligne"] is None
       and a["avertissements"][0]["motif"].startswith(f"{len(ABSENTS)} licenciés passeraient inactifs (")
       and a["avertissements"][1] == {"ligne": None, "motif": import_licencies.IGNORES},
       f"plus de 30 % de désactivations : avertissement ; points ignorés {a['avertissements']}")

    # --- Empreinte : ni la date ni les refus n'y entrent ; périmée ou absente : rien n'est écrit
    rl.aujourdhui = lambda: J2
    r = importer(F1, refuser=[W])
    ok(r.json()["empreinte"] == a["empreinte"] and r.json()["date"] == J2.isoformat()
       and (r.json()["resume"]["rapproches"], r.json()["resume"]["nouveaux"]) == (1, 21),
       "empreinte indépendante de la date et des rapprochements refusés")
    rl.aujourdhui = lambda: J1
    r = importer(F1, simulation=False, empreinte="0" * 32)
    ok(r.status_code == 409 and r.json()["detail"] == rl.PERIME and etat() == avant, "empreinte périmée : 409, rien d'écrit")
    r = importer(F1, simulation=False)
    ok(r.status_code == 400 and "Empreinte" in r.json()["detail"] and etat() == avant, "application sans empreinte : 400")
    ok(importer(en_csv([CLUB] + lignes_u()), simulation=False, empreinte=a["empreinte"]).status_code == 409,
       "autre fichier que celui de l'aperçu : 409")

    def panne(*_a, **_k):
        raise RuntimeError("panne simulée")

    vrai_insert, rl.insert = rl.insert, panne
    r = importer(F1, simulation=False, empreinte=a["empreinte"])
    rl.insert = vrai_insert
    ok(r.status_code == 500 and r.json()["detail"] == "Import interrompu : rien n'a été modifié." and etat() == avant,
       "panne en fin d'import : tout est annulé (une seule transaction)")

    # --- Application, rapprochement de W refusé
    r = importer(F1, simulation=False, empreinte=a["empreinte"], refuser=[W])
    b = r.json()
    ok(r.status_code == 200 and b["simulation"] is False and isinstance(b["import_id"], int)
       and b["empreinte"] == a["empreinte"], f"application {r.text[:300]}")
    ok(b["resume"] == {**a["resume"], "nouveaux": 21, "rapproches": 1}, f"résumé réel {b['resume']}")
    ok(fiche_db(E1) == {"licence": "7100001", "nom": "FAMILLE", "prenom": "Enfant1", "points": None, "sexe": "F",
                        "categorie": "B2", "type_licence": "competition", "actif": 1, "maj_le": J1.isoformat()},
       f"rapproché : même id, licence reçue {fiche_db(E1)}")
    for parent in ("par", "par2"):
        lien = liens_de(parent)[E1]
        ok(lien["statut"] == "valide" and lien["nom"] == "FAMILLE", f"rattachement de {parent} conservé {lien}")
    ok(fiche_db(W)["licence"] is None and fiche_db(W)["nom"] == "Libre" and W in liens_de("bur"),
       "rapprochement refusé : fiche sans licence intacte")
    LIBRE = par_licence("7100002")
    ok(LIBRE != W and fiche_db(LIBRE)["nom"] == "LIBRE", "rapprochement refusé : nouveau joueur")
    ok(all(fiche_db(j)["actif"] == 0 and fiche_db(j)["maj_le"] == J1.isoformat() for j in ABSENTS),
       "absents inactifs (jamais supprimés)")
    ok(fiche_db(ERR)["actif"] == 1 and fiche_db(ERR)["licence"] == "0700001", "ligne en erreur : son joueur reste actif")
    ok(fiche_db(REV)["actif"] == 1 and fiche_db(REV)["licence"] == "0700002", "réactivé ; licence 0700002 = 700002, inchangée")
    ok(fiche_db(GAR)["categorie"] == "S", "case vide : catégorie conservée")
    ok(all(fiche_db(j)["actif"] == 1 and fiche_db(j)["licence"] is None for j in (H1, H2, D1, M)),
       "homonymes et non-licenciés jamais touchés")
    ok(sql("SELECT COUNT(*) FROM joueurs WHERE points IS NOT NULL") == [(0,)], "aucun point du fichier enregistré")
    ok(sql("SELECT DISTINCT club_id, club, actif, maj_le FROM joueurs WHERE licence LIKE ?", ("72000%",))
       == [(1, "Club Test", 1, J1.isoformat())], "nouveaux joueurs du club")
    ok(sql("SELECT COUNT(*) FROM points_historique") == [(0,)], "aucun historique de points (la FFTT le tient)")
    ok(sql("SELECT utilisateur_id, date, lignes, nouveaux, modifies, rapproches, reactives, desactives, erreurs "
           "FROM imports WHERE id = ?", (b["import_id"],))
       == [(U["bur"]["id"], J1.isoformat(), 28, 21, 1, 1, 1, len(ABSENTS), 4)], "journal de l'import (chiffres seulement)")

    # --- Liste du bureau
    sql("INSERT INTO joueurs (club_id, licence, nom, prenom) VALUES (2, '7300000', 'AUTRECLUB', 'Zed')")
    AUTRE = sql("SELECT id FROM joueurs WHERE club_id = 2")[0][0]
    r = get("/admin/licencies", tok("bur"))
    liste = r.json()
    ok(r.status_code == 200 and set(liste) == {"dernier_import", "sans_categorie", "licencies", "par_fftt"}
       and liste["par_fftt"] is False, f"liste (registre tenu par le fichier tant que FFTT_REGISTRE est absent) {r.text[:200]}")
    ok(liste["dernier_import"] == {"id": b["import_id"], "date": J1.isoformat(), "lignes": 28, "nouveaux": 21, "modifies": 1,
                                   "rapproches": 1, "reactives": 1, "desactives": len(ABSENTS), "erreurs": 4,
                                   "par": "Bea Bureau"}, f"dernier import {liste['dernier_import']}")
    ok({j["id"] for j in liste["licencies"]} == {r_[0] for r_ in sql("SELECT id FROM joueurs WHERE club_id = 1")}
       and all(set(j) == CHAMPS_LICENCIE and isinstance(j["actif"], bool) for j in liste["licencies"]),
       "liste : tous les joueurs du club, inactifs compris, pas ceux d'un autre club")
    ok(liste["sans_categorie"] == sql("SELECT COUNT(*) FROM joueurs WHERE club_id = 1 AND actif = 1 AND "
                                      "(categorie IS NULL OR categorie = '')")[0][0] > 0, "nombre d'actifs sans catégorie")

    # --- Ré-import du même fichier : aucun changement ; compte supprimé ensuite
    nouveau_compte("imp", "Ivan", "Import", "bureau")
    c_ = importer(F1, "imp").json()
    ok(calme(c_["resume"]) == ZERO and c_["resume"]["inchanges"] == 24 and c_["resume"]["erreurs"] == 4
       and c_["modifies"] == [] and c_["avertissements"] == [{"ligne": None, "motif": import_licencies.IGNORES}],
       f"ré-import : rien à changer {c_['resume']}")
    avant = etat()
    r = importer(F1, "imp", simulation=False, empreinte=c_["empreinte"])
    ok(r.status_code == 200 and etat()[:2] == avant[:2] and etat()[2] == [(avant[2][0][0] + 1,)],
       "ré-import appliqué : joueurs identiques, import journalisé")
    imp_id = r.json()["import_id"]
    ok(req("DELETE", "/moi", tok("imp"), json={"mdp": MDP}).status_code == 200, "suppression du compte qui a importé")
    ok(sql("SELECT utilisateur_id FROM imports WHERE id = ?", (imp_id,)) == [(None,)]
       and get("/admin/licencies", tok("bur")).json()["dernier_import"]["par"] is None, "journal : auteur effacé (RGPD)")

    # --- Points du fichier changés : rien à modifier, ils viennent de la FFTT
    rl.aujourdhui = lambda: J2
    F3 = en_xlsx([CLUB] + lignes_u(gar=870))
    e = importer(F3).json()
    ok(calme(e["resume"]) == ZERO and e["modifies"] == [], f"points du fichier changés : rien à modifier {e['resume']}")

    # --- Modifications à la main (date J2)
    r = patch(f"/admin/licencies/{E1}", tok("bur"), json={"nom": "Autre"})
    ok(r.status_code == 409 and r.json()["detail"] == rl.TENU, f"nom d'un licencié : tenu par l'import {r.text}")
    r = patch(f"/admin/licencies/{E1}", tok("bur"), json={"nom": "FAMILLE", "actif": True})
    ok(r.status_code == 200 and r.json()["maj_le"] == J1.isoformat(), "rien de changé : rien d'écrit")
    r = patch(f"/admin/licencies/{GAR}", tok("bur"), json={"categorie": "vétéran 40", "sexe": "Masculin"})
    ok(r.status_code == 200 and (r.json()["categorie"], r.json()["sexe"], r.json()["maj_le"]) == ("V40", "M", J2.isoformat()),
       f"catégorie d'un licencié modifiable {r.text}")
    for corps in ({"categorie": "Martienne"}, {"sexe": "X"}):
        ok(patch(f"/admin/licencies/{GAR}", tok("bur"), json=corps).status_code == 400, f"valeur refusée {corps}")
    ok(patch(f"/admin/licencies/{AUTRE}", tok("bur"), json={"actif": False}).status_code == 404, "joueur d'un autre club : 404")
    ok(patch("/admin/licencies/999999", tok("bur"), json={"actif": False}).status_code == 404, "joueur inexistant : 404")
    r = patch(f"/admin/licencies/{ERR}", tok("chef"), json={"actif": False})
    ok(r.status_code == 200 and r.json()["actif"] is False and fiche_db(ERR)["actif"] == 0, "désactivation à la main")
    ok(patch(f"/admin/licencies/{ERR}", tok("bur"), json={"actif": True}).json()["actif"] is True, "réactivation à la main")
    r = patch(f"/admin/licencies/{H1}", tok("bur"), json={"nom": "  Homonyme   Bis ", "categorie": None})
    ok(r.status_code == 200 and (r.json()["nom"], r.json()["categorie"]) == ("Homonyme Bis", None),
       f"non-licencié : nom modifiable, catégorie effacée {r.text}")
    e = importer(F3).json()
    ok(calme(e["resume"]) == {**ZERO, "rapproches": 1} and [x["id"] for x in e["rapproches"]] == [H2],
       f"homonyme renommé : l'autre fiche est rapprochée ; catégorie saisie à la main conservée {e['resume']}")
    patch(f"/admin/licencies/{D2}", tok("bur"), json={"categorie": "S"})
    avant = etat()
    r = importer(F3, simulation=False, empreinte=e["empreinte"])
    ok(r.status_code == 409 and r.json()["detail"] == rl.PERIME and etat() == avant,
       "liste modifiée depuis l'aperçu : 409, rien d'écrit")
    e = importer(F3).json()
    ok(importer(F3, simulation=False, empreinte=e["empreinte"]).status_code == 200
       and (fiche_db(H2)["licence"], fiche_db(H2)["type_licence"]) == ("7100003", "loisir"), "nouvel aperçu, puis application")
    ok(fiche_db(GAR)["categorie"] == "V40", "catégorie saisie à la main jamais effacée par une case vide")

    # --- Fichier sans colonne de points (CSV) : importé de même, sans avertissement sur les points
    sans = en_csv([CLUB[:3] + CLUB[4:]] + [r[:3] + r[4:] for r in lignes_u(gar=870, extra=SANS_POINTS)])
    e = importer(sans).json()
    ok(calme(e["resume"]) == {**ZERO, "nouveaux": 2}
       and import_licencies.IGNORES not in [x["motif"] for x in e["avertissements"]], f"sans points {e['resume']}")
    ok(importer(sans, simulation=False, empreinte=e["empreinte"]).status_code == 200
       and sql("SELECT points FROM joueurs WHERE licence IN (?, ?)", ("7400000", "7400001")) == [(None,), (None,)],
       "fichier sans points : importé, jamais de points inventés")

    # --- Numéro déjà utilisé ailleurs : erreur d'intégrité, tout est annulé
    conflit = en_xlsx([CLUB] + lignes_u(gar=870, extra=SANS_POINTS + [["Zed", "AUTRECLUB", 7300000, 800, "H", "S", "T"]]))
    e = importer(conflit).json()
    ok(e["resume"]["nouveaux"] == 1, "numéro d'un autre club : prévu comme nouveau")
    avant = etat()
    r = importer(conflit, simulation=False, empreinte=e["empreinte"])
    ok(r.status_code == 409 and r.json()["detail"] == rl.CONFLIT and etat() == avant, f"conflit d'intégrité : 409, rien d'écrit {r.text}")
    sql("DELETE FROM joueurs WHERE id = ?", (AUTRE,))
    ok(sql("SELECT 1") == [(1,)], "base utilisable après l'annulation")

    # --- Taille de l'envoi : refus avant lecture (et avant la vérification du compte)
    r = importer(b"x" * (rl.MAX_ENVOI + 1))
    ok(r.status_code == 413 and r.json()["detail"] == import_licencies.TROP_GROS,
       f"plus de 1 Mio envoyé : 413 {r.status_code}")
    ok(importer(b"x" * (rl.MAX_ENVOI + 1), None).status_code == 413, "413 même sans connexion")
    r = importer(b"x" * (import_licencies.MAX_OCTETS + 1))
    ok(r.status_code == 413 and "1 Mo" in r.json()["detail"], "fichier de plus de 1 Mo : 413")
    r = anon.post("/admin/licencies/import", headers={"Authorization": f"Bearer {tok('bur')}"}, content=iter([b"abc"]))
    ok(r.status_code == 411, f"taille inconnue (envoi par morceaux) : 411 ({r.status_code})")

    def brut(entetes, morceaux):
        """Envoi ASGI direct à l'API : (statuts renvoyés, octets lus par l'API)."""
        file = deque({"type": "http.request", "body": m, "more_body": i < len(morceaux) - 1} for i, m in enumerate(morceaux))
        lus, statuts = [0], []

        async def recevoir():
            m = file.popleft() if file else {"type": "http.disconnect"}
            lus[0] += len(m.get("body", b""))
            return m

        async def envoyer(m):
            if m["type"] == "http.response.start":
                statuts.append(m["status"])

        scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST", "scheme": "http",
                 "path": rl.CHEMIN_IMPORT, "raw_path": rl.CHEMIN_IMPORT.encode(), "root_path": "", "query_string": b"",
                 "headers": [(b"host", b"test"), (b"content-type", b"multipart/form-data; boundary=XyZ"), *entetes],
                 "client": ("127.0.0.1", 1), "server": ("test", 80)}
        asyncio.run(api.app(scope, recevoir, envoyer))
        return statuts, lus[0]

    debut = b'--XyZ\r\nContent-Disposition: form-data; name="fichier"; filename="a.csv"\r\nContent-Type: text/csv\r\n\r\n'
    gros = [debut] + [b"A" * 65536] * 48 + [b"\r\n--XyZ--\r\n"]
    ok(brut([(b"content-length", b"100"), (b"transfer-encoding", b"chunked")], gros) == ([411], 0),
       "Content-Length et Transfer-Encoding ensemble : 411, corps jamais lu")
    auth = (b"authorization", f"Bearer {tok('bur')}".encode())
    statuts, lus = brut([(b"content-length", b"100"), auth], gros)
    ok(statuts == [413] and lus <= rl.MAX_ENVOI + 65536, f"Content-Length mensonger : 413 dès 1 Mio reçu ({statuts}, {lus})")
    petit = [debut, b"abc", b"\r\n--XyZ--\r\n"]
    ok(brut([(b"content-length", b"100")], petit) == ([401], 0), "sans jeton : 401 avant toute lecture du corps")
    ok(brut([(b"content-length", b"100"), (b"authorization", b"Bearer forge")], petit) == ([401], 0), "jeton forgé : 401 aussi")
    statuts, lus = brut([(b"content-length", b"100"), auth], petit)
    ok(statuts and statuts[0] not in (401, 411, 413, 415) and lus > 0, f"petit envoi avec jeton : transmis à l'API ({statuts})")

    # --- 60 lignes appliquées en moins de 10 s
    EN_PLUS = [[f"Prénom{i:02}", f"NOMÉV{i:02}", 7500000 + i, 600 + 11 * i, "HF"[i % 2], "Senior", "Compétition"]
               for i in range(30)]
    F60 = en_xlsx([CLUB] + lignes_u(gar=870, extra=SANS_POINTS + EN_PLUS))
    e = importer(F60).json()
    t0 = time.perf_counter()
    r = importer(F60, simulation=False, empreinte=e["empreinte"])
    duree = time.perf_counter() - t0
    ok(r.status_code == 200 and r.json()["fichier"]["lignes"] == 60 and r.json()["resume"]["nouveaux"] == 30
       and r.json()["resume"]["absents"] == 0 and duree < 10, f"60 lignes appliquées en {duree:.2f} s")
    print(f"[{ENGINE}] Import de 60 lignes appliqué en {duree:.2f} s")

    # --- Licence saisie avant l'import (pas un numéro FFTT) : rapprochée par le nom, jamais désactivée
    ANC = licencie("Format", "Ancien", "T12345678901")
    F61 = en_xlsx([CLUB] + lignes_u(gar=870, extra=SANS_POINTS + EN_PLUS + [["Ancien", "FORMAT", 7700000, 640, "H",
                                                                            "Senior", "Compétition"]]))
    e = importer(F61).json()
    ok(calme(e["resume"]) == {**ZERO, "rapproches": 1} and [x["id"] for x in e["rapproches"]] == [ANC]
       and e["rapproches"][0]["changements"]["licence"] == ["T12345678901", "7700000"] and e["absents"] == [],
       f"ancienne licence : rapprochée par le nom, pas absente {e['resume']}")
    ok(importer(F61, simulation=False, empreinte=e["empreinte"]).status_code == 200
       and (fiche_db(ANC)["licence"], fiche_db(ANC)["actif"]) == ("7700000", 1),
       "ancienne licence remplacée par le numéro FFTT, fiche active (même id)")
rl.aujourdhui = jour_reel

# =====================================================================
# V. Classement, fiche joueur et visibilité (licences, assiduité des mineurs, inactifs). Joueurs « VUE » inventés,
#    créés ici : la section U a désactivé les licenciés des sections précédentes.
# =====================================================================
FEVRIER, DECEMBRE = date(2027, 2, 10), date(2026, 12, 31)
rl.aujourdhui = lambda: FEVRIER
heure_ent = entrainements.maintenant
entrainements.maintenant = lambda: datetime(2027, 2, 10, 12, 0, tzinfo=entrainements.PARIS)
SPORTIF = {"clt", "rang", "classe", "progression", "mois", "saison", "phase", "maj", "fftt_id", "tournois", "equipes"}
LIGNE_CLASSEMENT = {"id", "nom", "prenom", "points", "clt", "categorie", "sexe", "classe", "progression", "mois",
                    "saison", "fftt_id"}
RECU = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")


def joueur_v(prenom, licence, points, categorie, type_, sexe="M", officiels=None, pointages=()):
    """Joueur du registre ; points (mensuels) et officiels (de la phase) à la fausse FFTT, d'après sa licence."""
    sql("INSERT INTO joueurs (club_id, club, licence, nom, prenom, points, sexe, categorie, type_licence, actif) "
        "VALUES (1, 'Club Test', ?, 'VUE', ?, NULL, ?, ?, ?, 1)", (licence, prenom, sexe, categorie, type_))
    jid = sql("SELECT id FROM joueurs WHERE nom = 'VUE' AND prenom = ?", (prenom,))[0][0]
    if licence:
        licence_fftt(licence, "VUE", prenom, points, officiels, type_={"competition": "T", "loisir": "P"}[type_],
                     sexe=sexe, cat=categorie)
    for jour, statut in pointages:
        if not sql("SELECT id FROM seances WHERE date = ? AND groupe_id IS NULL", (jour,)):
            sql("INSERT INTO seances (club_id, titre, date, heure_debut) VALUES (1, 'Séance VUE', ?, '18:00')", (jour,))
        sid = sql("SELECT id FROM seances WHERE date = ? AND groupe_id IS NULL", (jour,))[0][0]
        sql("INSERT INTO presences (club_id, seance_id, joueur_id, date, statut) VALUES (1, ?, ?, ?, ?)",
            (sid, jid, jour, statut))
    return jid


VA = joueur_v("Ana", "7600001", 3000.0, "S", "competition", "F", officiels=2950,
              pointages=[("2027-01-05", "present"), ("2027-01-12", "present"), ("2027-01-19", "absent")])
VL = joueur_v("Luc", "7600004", 3100.0, "S", "loisir")
VB = joueur_v("Bruno", "7600002", 980.5, "V45", "competition", officiels=950)
VB2 = joueur_v("Basile", "7600009", 980.5, "S", "competition")
VC = joueur_v("Chloé", "7600003", 712.37, "M1", "competition", "F",
              pointages=[("2027-01-05", "present"), ("2027-01-12", "absent")])
VE = joueur_v("Eve", None, None, "S", "non_licencie", "F")
VF = joueur_v("Fanny", "7600006", None, "J2", "competition", "F", pointages=[("2027-01-05", "present")])
VH = joueur_v("Hugo", "7600008", 1000.0, "V50", "competition", officiels=960)
VI = joueur_v("Ian", "7600007", 1600.0, "C2", "competition", pointages=[("2027-01-05", "present")])
sql("INSERT INTO joueurs (club_id, licence, nom, prenom, points, actif) VALUES (2, '7600099', 'VUE', 'Zoé', NULL, 1)")
VZ = sql("SELECT id FROM joueurs WHERE club_id = 2 AND prenom = 'Zoé'")[0][0]


def classement(qui):
    r = get("/classement", tok(qui))
    ok(r.status_code == 200, f"{qui} : GET /classement {r.text[:200]}")
    return r.json()


def ligne(cl, jid):
    return next(x for x in cl["joueurs"] if x["id"] == jid)


def fiche_v(qui, jid, statut=200):
    r = get(f"/joueurs/{jid}", tok(qui))
    ok(r.status_code == statut, f"{qui} : fiche {jid} -> {r.status_code} {r.text[:200]}")
    return r.json()


with TestClient(api.app) as anon:
    rattacher("par", (VC, "enfant"), (VI, "enfant"))
    for jid in (VC, VI):
        ok(valider(liens_de("par")[jid]["id"]).status_code == 200, f"parent rattaché à {jid}")
    sql("UPDATE joueurs SET actif = 0 WHERE id = ?", (VI,))
    PROCHES = {qui: {r_[0] for r_ in sql(
        "SELECT uj.joueur_id FROM utilisateur_joueurs uj JOIN joueurs j ON j.id = uj.joueur_id "
        "WHERE uj.utilisateur_id = ? AND uj.statut = 'valide' AND j.actif = 1", (U[qui]["id"],))} for qui in U}
    ok(PROCHES["mem"] == {M} and {VC, E1, E2} <= PROCHES["par"] and V not in PROCHES["par"],
       f"rattachements validés (un lien en attente ne compte pas) {PROCHES['par']}")
    t_v = post("/tournois", tok("ent"), json={"nom": "Open VUE"}).json()["id"]
    ok(post("/tournois/inscription", tok("ent"), json={"tournoi_id": t_v, "joueur_id": VA}).status_code == 200,
       "inscription de VA à un tournoi")
    TYPES = dict(sql("SELECT id, type_licence FROM joueurs WHERE club_id = 1"))
    ACTIFS = {r_[0] for r_ in sql("SELECT id FROM joueurs WHERE club_id = 1 AND actif = 1")}

    # --- Classement : forme, phase, réception des données FFTT, ordre (sans points en dernier), joueurs classés
    cl = classement("mem")
    ok(set(cl) == {"phase", "maj", "joueurs"}
       and cl["phase"] == {"saison": 2026, "numero": 2, "debut": "2027-01-01", "fin": "2027-06-30"}, f"phase {cl['phase']}")
    ok(RECU.fullmatch(cl["maj"] or ""), f"maj : réception des données FFTT {cl['maj']}")
    ids_cl = [x["id"] for x in cl["joueurs"]]
    ok(len(ids_cl) == len(set(ids_cl)) and set(ids_cl) == ACTIFS and VI not in ids_cl and VZ not in ids_cl,
       "classement : tous les actifs du club, ni inactif ni autre club")
    pts = [x["points"] for x in cl["joueurs"]]
    avec = [p for p in pts if p is not None]
    ok(pts == avec + [None] * (len(pts) - len(avec)) and avec == sorted(avec, reverse=True) and len(avec) < len(pts),
       "classement trié par points, joueurs sans points en dernier")
    ok(all(x["classe"] == (TYPES[x["id"]] not in ("loisir", "non_licencie") and x["points"] is not None)
           and (x["clt"] is not None) == x["classe"] for x in cl["joueurs"]),
       "classés : ni loisir ni non-licencié, points connus ; clt seulement pour eux")
    ok(ligne(cl, VA) == {"id": VA, "nom": "VUE", "prenom": "Ana", "points": 3000.0, "clt": 29, "categorie": "S",
                         "sexe": "F", "classe": True, "progression": 50.0, "mois": None, "saison": None, "fftt_id": "97600001",
                         "assiduite": {"total": 3, "present": 2, "pourcentage": 67}},
       f"ligne VA : points mensuels, classement des points officiels, progression de la phase (FFTT) {ligne(cl, VA)}")
    ok(ligne(cl, VB)["progression"] == 30.5 and ligne(cl, VB)["assiduite"] is None and ligne(cl, VB2)["progression"] == 0,
       "progression : mensuels moins officiels ; adulte jamais pointé : assiduité vide")
    ok(ligne(cl, VH)["progression"] == 40.0 and ligne(cl, VH)["clt"] == 9, "progression et classement de la FFTT")
    ok(ids_cl.index(VL) < ids_cl.index(VA) and (ligne(cl, VL)["classe"], ligne(cl, VL)["clt"], ligne(cl, VL)["progression"])
       == (False, None, None), "licence loisir : dans la liste, hors classement et sans progression")
    ok(ligne(cl, VC)["points"] == 712.37 and ligne(cl, VC)["clt"] == 7, "points décimaux de la FFTT")
    ok((ligne(cl, VE)["points"], ligne(cl, VE)["classe"], ligne(cl, VE)["fftt_id"]) == (None, False, None)
       and ids_cl.index(VE) > ids_cl.index(VC), "non-licencié : sans points ni fiche FFTT, en fin de liste, non classé")
    ok(ligne(cl, VF)["classe"] is False and ligne(cl, VF)["progression"] is None and ligne(cl, VF)["fftt_id"] == "97600006",
       "licencié sans points : non classé, fiche FFTT tout de même")

    # --- Visibilité : licence jamais dans le classement ; assiduité d'un mineur ou inconnu : soi, parent, encadrement
    for qui in ("mem", "par", "ent", "bur", "chef"):
        cl_ = classement(qui)
        voit_tout = qui in ("ent", "bur", "chef")
        ok(all(set(x) - {"assiduite"} == LIGNE_CLASSEMENT for x in cl_["joueurs"]), f"{qui} : aucune licence au classement")
        ok(all(("assiduite" in x) == (voit_tout or x["id"] in PROCHES[qui] or not fftt.est_mineur(x["categorie"]))
               for x in cl_["joueurs"]), f"{qui} : assiduité des mineurs selon le rôle et les rattachements")
    ok("assiduite" not in ligne(classement("mem"), VC) and ligne(classement("par"), VC)["assiduite"]
       == {"total": 2, "present": 1, "pourcentage": 50} and "assiduite" not in ligne(classement("par"), VF)
       and "assiduite" in ligne(classement("ent"), VF), "mineure : assiduité masquée au membre, visible du parent et de l'entraîneur")
    sans_cat = next(x["id"] for x in classement("mem")["joueurs"] if x["categorie"] is None and x["id"] not in PROCHES["mem"])
    ok("assiduite" not in ligne(classement("mem"), sans_cat), "catégorie inconnue : assiduité masquée (prudence)")

    for qui, attendus, exclus in (("mem", {VA}, {VC, VF, VI}), ("par", {VA, VC, VI}, {VF}), ("ent", {VA, VC, VF}, {VI}),
                                  ("bur", {VA, VC, VF, VI}, set())):
        st = {x["joueur_id"]: x for x in get("/stats/assiduite", tok(qui)).json()}
        ok(attendus <= set(st) and not exclus & set(st), f"{qui} : GET /stats/assiduite {sorted(set(st) & {VA, VC, VF, VI})}")
    st = get("/stats/assiduite", tok("mem")).json()
    ok(next(x for x in st if x["joueur_id"] == VA) == {"joueur_id": VA, "nom": "Ana VUE", "total": 3, "present": 2,
                                                       "pourcentage": 67}, "forme de GET /stats/assiduite")
    ok([x["present"] for x in st] == sorted((x["present"] for x in st), reverse=True), "assiduité triée par présences")

    for qui in ("mem", "par", "bur"):
        js = get("/joueurs", tok(qui)).json()
        pj = [j["points"] for j in js]
        ok(pj == sorted((p for p in pj if p is not None), reverse=True) + [None] * pj.count(None),
           f"{qui} : GET /joueurs trié par points, sans points en dernier")
        ok({j["id"] for j in js if "licence" in j} == ({j["id"] for j in js} if qui == "bur" else PROCHES[qui]),
           f"{qui} : n° de licence seulement pour le bureau, soi et ses enfants")
    ok("licence" not in get("/joueur/vue", tok("par")).json() and get("/joueur/vue", tok("bur")).json()["licence"] == "7600001",
       "GET /joueur/{nom} : licence d'un joueur non rattaché masquée")

    # --- Fiche
    fa = fiche_v("mem", VA)
    ok(set(fa) == CHAMPS_PUBLICS | SPORTIF | {"assiduite"}, f"forme de la fiche (membre) {sorted(fa)}")
    ok((fa["points"], fa["clt"], fa["rang"], fa["classe"], fa["progression"], fa["fftt_id"]) == (3000.0, 29, 1, True, 50.0, "97600001")
       and fa["phase"] == cl["phase"] and fa["equipes"] == [] and RECU.fullmatch(fa["maj"]), f"fiche VA {fa}")
    ok(fa["assiduite"] == {"total": 3, "present": 2, "pourcentage": 67}, "assiduité d'un adulte visible de tous")
    ok(len(fa["tournois"]) == 1 and {k: v for k, v in fa["tournois"][0].items() if k != "date"}
       == {"id": t_v, "nom": "Open VUE", "status": "inscription", "place": None}
       and isinstance(fa["tournois"][0]["date"], str),
       f"tournois joués {fa['tournois']}")
    plus_haut = sum(1 for x in cl["joueurs"] if x["classe"] and x["points"] > 980.5)
    fb, fb2 = fiche_v("mem", VB), fiche_v("mem", VB2)
    ok(fb["rang"] == fb2["rang"] == plus_haut + 1 and fb["tournois"] == [] and fb["assiduite"] is None,
       f"rang parmi les classés, ex aequo au même rang ({fb['rang']}, {fb2['rang']})")
    fl = fiche_v("mem", VL)
    ok((fl["rang"], fl["clt"], fl["classe"], fl["progression"], fl["points"]) == (None, None, False, None, 3100.0),
       "licence loisir : points FFTT, ni rang ni classement")
    fe = fiche_v("mem", VE)
    ok((fe["points"], fe["rang"], fe["fftt_id"], fe["tournois"]) == (None, None, None, []),
       "non-licencié : fiche sans points ni fiche FFTT")

    fc = {qui: fiche_v(qui, VC) for qui in ("mem", "par", "ent", "bur", "chef")}
    ok(not {"licence", "type_licence", "assiduite", "presences"} & set(fc["mem"]), "mineure, membre : ni licence ni assiduité")
    ok((fc["par"]["licence"], fc["par"]["type_licence"], fc["par"]["assiduite"]) == ("7600003", "competition",
       {"total": 2, "present": 1, "pourcentage": 50}), "parent : licence et assiduité de son enfant")
    ok({"assiduite", "presences"} <= set(fc["ent"]) and "licence" not in fc["ent"], "entraîneur : assiduité, pas de licence")
    ok(all(set(fc[q]) == CHAMPS_JOUEUR | SPORTIF | {"assiduite", "presences"} for q in ("bur", "chef")), "bureau et admin : tout")
    fm = fiche_v("mem", M)
    ok(fm["type_licence"] == "loisir" and "licence" in fm, "membre : sa propre fiche avec son type de licence")

    for qui, statut in (("mem", 404), ("ent", 404), ("autre", 404), ("bur", 200), ("chef", 200), ("par", 200)):
        f_ = fiche_v(qui, VI, statut)
        if statut == 404:
            ok(f_["detail"] == "Joueur introuvable", "inactif : même réponse qu'un joueur inexistant")
        else:
            ok(f_["actif"] is False and (f_["rang"], f_["clt"]) == (None, None), f"{qui} : fiche d'un inactif, hors classement")
    ok(fiche_v("par", VI)["licence"] == "7600007" and "licence" not in get(f"/joueurs/{VA}", tok("par")).json(),
       "parent : licence de son enfant inactif, pas celle des autres")
    for jid in (999999, VZ):
        fiche_v("bur", jid, 404)
    ok(get("/joueurs/abc", tok("mem")).status_code == 422, "identifiant non numérique : 422")

    # --- Autre date : phase 1, référence avant le 01/07
    rl.aujourdhui = lambda: DECEMBRE
    cl = classement("mem")
    ok(cl["phase"] == {"saison": 2026, "numero": 1, "debut": "2026-07-01", "fin": "2026-12-31"}
       and ligne(cl, VA)["progression"] == fiche_v("mem", VA)["progression"] == 50.0,
       "31/12 : phase 1 ; progression celle de la FFTT, quelle que soit la date")

    # --- Match libre retiré au lot 7 : les points restent ceux de la FFTT
    r = post("/match", tok("ent"), json={"nom_gagnant": "VUE", "prenom_gagnant": "Bruno", "nom_perdant": "vue", "prenom_perdant": "ana"})
    ok(r.status_code == 410 and (ligne(classement("mem"), VB)["points"], fiche_v("mem", VA)["points"]) == (980.5, 3000.0),
       f"match libre refusé (410), points de la FFTT intacts {r.text}")
    sql("DELETE FROM joueurs WHERE id = ?", (VZ,))
rl.aujourdhui = jour_reel
entrainements.maintenant = heure_ent

# =====================================================================
# Lot 3 (sections W à AA) : outils communs. Faux poster (expo), horloge réglable, appareils insérés directement.
#    Comptes, jetons et contenus inventés.
# =====================================================================
heure_reelle = push.maintenant
DEBUT = datetime(2026, 11, 14, 9, 0, tzinfo=timezone.utc)  # un samedi
HORLOGE = [DEBUT]
push.maintenant = lambda: HORLOGE[0]
DNR ={"status": "error", "message": "\"ExponentPushToken[test-b1]\" is not a registered push notification recipient",
       "details": {"error": "DeviceNotRegistered", "expoPushToken": "ExponentPushToken[test-b1]"}}
CREDENTIALS = {"status": "error", "message": "Unable to retrieve the FCM server key for ExponentPushToken[test-c1]",
               "details": {"error": "InvalidCredentials"}}


def nouvelle_section():
    """Horloge au samedi 14/11/2026 à 9 h UTC ; compteurs, faux Expo et pauses vidés."""
    HORLOGE[0] = DEBUT
    push.reinitialiser()
    expo.vider()
    pauses.clear()


def avancer(**duree):
    HORLOGE[0] += timedelta(**duree)


def sql_many(query, seq):
    conn = database.get_db_connection()
    try:
        conn.cursor().executemany(query, seq)
        conn.commit()
    finally:
        conn.close()


def appareil(qui, nom, version=None, actif=1, age=timedelta(0)):
    """Appareil inséré directement, à la version de session du compte (sauf version donnée)."""
    uid = U[qui]["id"] if isinstance(qui, str) else qui
    if version is None:
        version = sql("SELECT jeton_version FROM utilisateurs WHERE id = ?", (uid,))[0][0]
    jeton, t = f"ExponentPushToken[test-{nom}]", push.horodatage(push.maintenant() - age)
    sql("INSERT INTO appareils (utilisateur_id, expo_token, plateforme, version, actif, cree_le, maj_le) "
        "VALUES (?, ?, 'android', ?, ?, ?, ?)", (uid, jeton, version, actif, t, t))
    return sql("SELECT id FROM appareils WHERE expo_token = ?", (jeton,))[0][0], jeton


def reenregistrer(*jetons):
    for jeton in jetons:
        sql("UPDATE appareils SET actif = 1, maj_le = ?, version = "
            "(SELECT jeton_version FROM utilisateurs WHERE id = appareils.utilisateur_id) WHERE expo_token = ?",
            (push.horodatage(), jeton))


def pref(qui, categorie, active):
    sql("INSERT INTO preferences_notif (utilisateur_id, categorie, active) VALUES (?, ?, ?) "
        "ON CONFLICT (utilisateur_id, categorie) DO UPDATE SET active = excluded.active", (U[qui]["id"], categorie, active))


def actif(appareil_id):
    return sql("SELECT actif FROM appareils WHERE id = ?", (appareil_id,))[0][0]


def tickets_x():
    return {r_[0] for r_ in sql("SELECT id FROM tickets_push")}


def journal_de(fonction, *args, **kw):
    sortie = io.StringIO()
    with contextlib.redirect_stdout(sortie):
        resultat = fonction(*args, **kw)
    return resultat, sortie.getvalue()


def fond(fonction, *args):
    """Exécute les tâches de fond planifiées, comme après la réponse d'une route."""
    taches = BackgroundTasks()
    fonction(taches, *args)
    asyncio.run(taches())


def nb(table, condition="1 = 1", params=()):
    return sql(f"SELECT COUNT(*) FROM {table} WHERE {condition}", params)[0][0]


# =====================================================================
# W. Appareils (enregistrement, retrait sans session), préférences, notification d'essai : les routes
# =====================================================================
nouvelle_section()


def jeton_w(nom):
    return f"ExponentPushToken[test-{nom}]"


def enregistrer(qui, token, plateforme="android", session=None):
    return post("/moi/appareils", session or tok(qui), json={"token": token, "plateforme": plateforme})


def retirer(token, ip=None, session=None):
    return post("/appareils/retrait", session, ip=ip, json={"token": token})


def brut(path, texte, session=None):
    """Corps JSON écrit à la main : httpx ne sait pas encoder un demi-caractère UTF-16 isolé (\\ud800)."""
    return post(path, session, entetes={"content-type": "application/json"}, content=texte.encode())


# Échappements JSON : NUL, autre caractère de contrôle, DEL, demi-caractère UTF-16 isolé, lettre accentuée
HORS_ASCII = ("\\u0000", "\\u001f", "\\u007f", "\\ud800", "\\u00e9")


def ligne_w(token):
    """(compte, plateforme, version, actif, cree_le, maj_le) de l'appareil de ce jeton, ou None."""
    r_ = sql("SELECT utilisateur_id, plateforme, version, actif, cree_le, maj_le FROM appareils WHERE expo_token = ?",
             (token,))
    return r_[0] if r_ else None


def choisir(qui, categorie, corps):
    return req("PUT", f"/moi/notifications/{categorie}", tok(qui), json=corps)


with TestClient(api.app) as anon:
    for cle, prenom, nom in (("wa", "Wanda", "Alpha"), ("wb", "Walter", "Beta"), ("wc", "Wes", "Compteur"),
                             ("wn", "Wendy", "Neant"), ("wt", "Wilma", "Temp")):
        nouveau_compte(cle, prenom, nom)
    WA, WB, WC, WN, WT = (U[k]["id"] for k in ("wa", "wb", "wc", "wn", "wt"))
    reponses = []  # W8 : aucune réponse de ces routes ne contient de jeton

    # --- W1. Enregistrement : réponse sans le jeton ; formats et plateformes refusés (422)
    J_WA, J_COURT, J_LONG = jeton_w("wa-1"), "ExpoPushToken[test-wa-court]", "ExponentPushToken[" + "x" * 200 + "]"
    T0 = push.horodatage()
    r = enregistrer("wa", J_WA)
    reponses.append(r)
    ok(r.status_code == 200 and r.json() == {"status": "enregistré"}, f"appareil enregistré {r.text}")
    ok(ligne_w(J_WA) == (WA, "android", 0, 1, T0, T0), f"compte, plateforme, version, actif, dates {ligne_w(J_WA)}")
    ok(enregistrer("wa", J_COURT).status_code == 200 and enregistrer("wa", J_LONG).status_code == 200,
       "préfixe ExpoPushToken accepté ; 200 caractères entre crochets acceptés")
    for token in ("abc", "ExponentPushToken[test-sans-crochet", "ExponentPushToken[test espace]", "ExponentPushToken[]",
                  "ExponentPushToken[" + "x" * 201 + "]", "ExponentPushToken[" + "x" * 237 + "]", "AutrePushToken[test-w]",
                  "ExponentPushToken[test-w]\n", " ExponentPushToken[test-w]", "ExponentPushToken[test]w]",
                  "ExponentPushToken[test-w]]", "ExponentPushToken[test\tw]"):
        r = enregistrer("wa", token)
        reponses.append(r)
        ok(r.status_code == 422 and r.json() == {"detail": "Jeton de notification invalide."},
           f"jeton refusé {token[:40]!r} ({len(token)} caractères) -> {r.status_code}")
    for corps in ({"token": jeton_w("wa-ios"), "plateforme": "ios"}, {"token": jeton_w("wa-sans-plateforme")},
                  {"plateforme": "android"}, {"token": None, "plateforme": "android"}, {"token": 12, "plateforme": "android"}):
        r = post("/moi/appareils", tok("wa"), json=corps)
        reponses.append(r)
        ok(r.status_code == 422, f"corps refusé {list(corps)} -> {r.status_code} {r.text}")
    for echappe in HORS_ASCII:
        r = brut("/moi/appareils", f'{{"token": "ExponentPushToken[test-{echappe}w]", "plateforme": "android"}}', tok("wa"))
        reponses.append(r)
        ok(r.status_code == 422 and r.json() == {"detail": "Jeton de notification invalide."},
           f"jeton avec {echappe} : 422, jamais 500 -> {r.status_code}")
    ok(nb("appareils") == 3, "seuls les jetons valides sont enregistrés")

    # --- W2. Même jeton enregistré de nouveau : une seule ligne, maj_le avancée, cree_le inchangée
    avancer(minutes=5)
    T1 = push.horodatage()
    ok(enregistrer("wa", J_WA).status_code == 200 and nb("appareils", "expo_token = ?", (J_WA,)) == 1
       and ligne_w(J_WA)[4:] == (T0, T1), f"une seule ligne, maj_le avancée, cree_le inchangée {ligne_w(J_WA)}")

    # --- W3. Jeton repris par un autre compte (autre compte connecté sur le même téléphone)
    r = post("/moi/mdp", tok("wb"), json={"ancien": MDP, "nouveau": "nouveaumdpW1"})
    U["wb"]["tok"] = r.json()["jeton"]
    ok(enregistrer("wb", J_WA).status_code == 200 and ligne_w(J_WA) == (WB, "android", 1, 1, T0, T1),
       f"jeton réattribué au nouveau compte, avec la version de sa session {ligne_w(J_WA)}")
    for compte, attendus in ((WA, {J_COURT, J_LONG}), (WB, {J_WA})):
        expo.appels.clear()
        push.diffuser(1, "annonces", "Titre W", "Corps W", "/", comptes=(compte,))
        ok({m["to"] for m in expo.messages()} == attendus, f"compte {compte} : seuls ses appareils actuels sont visés")

    # --- W4. 10 appareils au plus par compte : les plus anciens (maj_le) effacés avec leurs tickets
    for i in range(11):
        avancer(seconds=1)
        ok(enregistrer("wc", jeton_w(f"wc-{i:02}")).status_code == 200, f"appareil n°{i + 1} de wc")
        if i == 0:
            sql("INSERT INTO tickets_push (id, appareil_id, cree_le) VALUES (?, ?, ?)",
                ("ticket-wc-00", sql("SELECT id FROM appareils WHERE expo_token = ?", (jeton_w("wc-00"),))[0][0],
                 push.horodatage()))
    ok(nb("appareils", "utilisateur_id = ?", (WC,)) == 10 and ligne_w(jeton_w("wc-00")) is None
       and ligne_w(jeton_w("wc-01")) is not None and nb("tickets_push", "id = ?", ("ticket-wc-00",)) == 0,
       "11 appareils : 10 lignes, le plus ancien effacé avec ses tickets")
    avancer(seconds=1)
    enregistrer("wc", jeton_w("wc-01"))
    enregistrer("wc", jeton_w("wc-11"))
    ok(nb("appareils", "utilisateur_id = ?", (WC,)) == 10 and ligne_w(jeton_w("wc-01")) is not None
       and ligne_w(jeton_w("wc-02")) is None, "appareil rafraîchi : gardé ; le plus ancien suivant effacé")

    # --- W5. Après un changement de mot de passe, le réenregistrement met version à jour ; désinscrit -> actif de nouveau
    r = post("/moi/mdp", tok("wa"), json={"ancien": MDP, "nouveau": "nouveaumdpW2"})
    U["wa"]["tok"] = r.json()["jeton"]
    sql("UPDATE appareils SET actif = 0 WHERE expo_token = ?", (J_COURT,))  # comme après DeviceNotRegistered
    ok(ligne_w(J_COURT)[2:4] == (0, 0), "avant : version de l'ancienne session, désinscrit")
    ok(enregistrer("wa", J_COURT).status_code == 200 and ligne_w(J_COURT)[2:4] == (1, 1),
       "réenregistré : version de la nouvelle session, actif de nouveau")
    enregistrer("wa", J_LONG)

    # --- W6. Retrait sans session, par possession du jeton : réponse toujours identique
    J_RET = jeton_w("wb-retrait")
    enregistrer("wb", J_RET)
    sql("INSERT INTO tickets_push (id, appareil_id, cree_le) VALUES (?, ?, ?)",
        ("ticket-ret", sql("SELECT id FROM appareils WHERE expo_token = ?", (J_RET,))[0][0], push.horodatage()))
    avant = (nb("appareils"), nb("tickets_push"))
    for token in (jeton_w("inconnu"), "ExponentPushToken[test inconnu]", "mal formé", "", "x" * 255):
        r = retirer(token)
        reponses.append(r)
        ok(r.status_code == 200 and r.json() == {"status": "retiré"},
           f"jeton inconnu ou mal formé {token[:30]!r} : même réponse")
    for echappe in HORS_ASCII:
        r = brut("/appareils/retrait", f'{{"token": "ExponentPushToken[test-{echappe}w]"}}')
        reponses.append(r)
        ok(r.status_code == 200 and r.json() == {"status": "retiré"}, f"jeton avec {echappe} : même réponse -> {r.status_code}")
    ok((nb("appareils"), nb("tickets_push")) == avant, "jeton inconnu ou mal formé : rien d'effacé")
    r = retirer(J_RET)
    reponses.append(r)
    ok(r.status_code == 200 and r.json() == {"status": "retiré"} and ligne_w(J_RET) is None
       and nb("tickets_push", "id = ?", ("ticket-ret",)) == 0 and nb("appareils") == avant[0] - 1,
       "jeton connu, sans session : l'appareil et ses tickets effacés, rien d'autre")
    ok(retirer(J_RET).json() == {"status": "retiré"}, "déjà retiré : même réponse")
    for corps in ({}, {"jeton": J_WA}, {"token": None}, {"token": "x" * 1025}, {"token": J_WA + "x" * 1000}):
        r = post("/appareils/retrait", json=corps)
        reponses.append(r)
        ok(r.status_code == 422, f"retrait : corps refusé {[(k, len(str(v))) for k, v in corps.items()]} -> {r.status_code}")
    ok(ligne_w(J_WA) is not None, "corps refusé : rien d'effacé")
    r = post(f"/admin/utilisateurs/{WT}/mdp-temporaire", tok("chef"))
    t_temp_w = connexion(U["wt"]["email"], r.json()["mdp_temporaire"]).json()["jeton"]
    _, J_WT = appareil("wt", "wt-1")
    r = enregistrer("wt", jeton_w("wt-2"), session=t_temp_w)
    ok(r.status_code == 403 and r.json()["detail"] == "Change ton mot de passe temporaire avant de continuer."
       and ligne_w(jeton_w("wt-2")) is None, "W7. mot de passe temporaire : enregistrement refusé (403)")
    ok(retirer(J_WT, session=t_temp_w).json() == {"status": "retiré"} and ligne_w(J_WT) is None,
       "mot de passe temporaire : retrait permis")
    _, J_WT = appareil("wt", "wt-3")
    ok(retirer(J_WT, session="abc.def.ghi").status_code == 200 and ligne_w(J_WT) is None, "session invalide : ignorée")
    securite.reinitialiser_limite()

    push.reinitialiser()
    for i in range(30):
        ok(retirer(jeton_w("inconnu"), ip="198.51.100.77").status_code == 200, f"retrait n°{i + 1} de la même adresse")
    r = retirer(J_WA, ip="198.51.100.77")
    ok(r.status_code == 429 and r.json()["detail"] == "Trop de demandes. Réessaie plus tard." and ligne_w(J_WA) is not None,
       "31e retrait de la même adresse dans l'heure : 429, rien d'effacé")
    ok(retirer(jeton_w("inconnu"), ip="198.51.100.78").status_code == 200, "autre adresse : 200")
    avancer(minutes=59, seconds=59)
    ok(retirer(jeton_w("inconnu"), ip="198.51.100.77").status_code == 429, "59 min 59 s plus tard : encore 429")
    avancer(seconds=1)
    ok(retirer(jeton_w("inconnu"), ip="198.51.100.77").status_code == 200, "une heure plus tard (horloge) : 200")

    # --- W9. Préférences : événements (nouveaux) et mentions coupés par défaut ; messages des canaux suivis actifs (lot 7)
    DEFAUT = [{"categorie": code, "libelle": libelle, "detail": push.PAR_CODE[code].detail, "active": active}
              for code, libelle, active in (("annonces", "Annonces importantes", True), ("entrainements", "Entraînements", True),
                                            ("championnat", "Championnat et critérium", True), ("tournois", "Tournois internes", True),
                                            ("agenda", "Mes inscriptions à l'agenda", True), ("sondages", "Sondages", True),
                                            ("evenements", "Événements", False), ("mentions", "Mentions", False),
                                            ("messages", "Canaux suivis", True), ("prives", "Messages privés et groupes", True))]
    r = get("/moi/notifications", tok("wb"))
    reponses.append(r)
    ok(r.status_code == 200 and r.json() == DEFAUT, f"valeurs par défaut, libellés et ordre {r.text}")
    r = choisir("wb", "evenements", {"active": True})
    ok(r.status_code == 200 and r.json() == {**DEFAUT[6], "active": True},
       f"réponse : la catégorie modifiée {r.text}")
    ok(get("/moi/notifications", tok("wb")).json() == [*DEFAUT[:6], {**DEFAUT[6], "active": True}, *DEFAUT[7:]],
       "seule cette catégorie change")
    ok(choisir("wb", "evenements", {"active": True}).status_code == 200
       and nb("preferences_notif", "utilisateur_id = ?", (WB,)) == 1, "même valeur deux fois : une seule ligne")
    ok(choisir("wb", "annonces", {"active": False}).json()["active"] is False
       and get("/moi/notifications", tok("wb")).json()[0]["active"] is False, "annonces importantes coupées")
    ok(get("/moi/notifications", tok("wa")).json() == DEFAUT, "les choix d'un compte ne touchent pas les autres")
    for categorie in ("inconnue", "general", "ANNONCES"):
        r = choisir("wb", categorie, {"active": True})
        ok(r.status_code == 404 and r.json()["detail"] == "Catégorie inconnue.", f"catégorie {categorie} : 404")
    for corps in ({"active": "oui"}, {"active": 1}, {"active": "true"}, {"active": None}, {}):
        ok(choisir("wb", "mentions", corps).status_code == 422, f"valeur non booléenne {corps} : 422")
    ok(nb("preferences_notif", "utilisateur_id = ? AND categorie IN ('general', 'mentions')", (WB,)) == 0,
       "refus : rien d'enregistré")

    # --- W10. Notification d'essai : ses seuls appareils, même toutes catégories coupées ; reçus relus 5 s après
    choisir("wa", "annonces", {"active": False})
    sql("DELETE FROM tickets_push")
    expo.appels.clear()
    pauses.clear()
    expo.reponses.extend([None, lambda corps: (200, {"data": {corps["ids"][0]: CREDENTIALS}})])
    r = post("/moi/notifications/essai", tok("wa"))
    reponses.append(r)
    ok(r.status_code == 200 and r.json() == {"appareils": 2, "acceptes": 2, "ecartes": 0, "erreurs": {"InvalidCredentials": 1}},
       f"essai : InvalidCredentials remonte dans la réponse {r.text}")
    ok(len(expo.envois()) == 1 and {m["to"] for m in expo.messages()} == {J_COURT, J_LONG},
       "un seul envoi, vers ses seuls appareils (toutes catégories coupées)")
    m = expo.messages()[0]
    ok((m["title"], m["channelId"], m["data"], m["priority"]) == (
        "PingMaster", "general", {"lien": "/notifications", "categorie": "general"}, "high"), f"essai : contenu {m}")
    ok(pauses == [5] and [a["url"] for a in expo.appels] == [push.URL_ENVOI, push.URL_RECUS], "reçus relus 5 s après l'envoi")
    expo.appels.clear()
    r = post("/moi/notifications/essai", tok("wa"))
    ok(r.status_code == 429 and r.json()["detail"] == "Une notification d'essai par minute au plus." and expo.appels == [],
       "deuxième essai dans la minute : 429, aucun envoi")
    avancer(seconds=59)
    ok(post("/moi/notifications/essai", tok("wa")).status_code == 429, "59 s plus tard : encore 429")
    avancer(seconds=2)
    r = post("/moi/notifications/essai", tok("wa"))
    reponses.append(r)
    ok(r.status_code == 200 and r.json() == {"appareils": 2, "acceptes": 2, "ecartes": 0, "erreurs": {}},
       f"61 s plus tard : 200 (reçus pas encore prêts) {r.text}")
    avancer(seconds=61)
    os.environ["PUSH_POUR"] = "aucun"
    expo.appels.clear()
    r = post("/moi/notifications/essai", tok("wa"))
    ok(r.json() == {"appareils": 0, "acceptes": 0, "ecartes": 2, "erreurs": {}} and expo.appels == [],
       f"PUSH_POUR = aucun : l'essai n'envoie rien, ses appareils sont comptés écartés {r.text}")
    del os.environ["PUSH_POUR"]
    expo.appels.clear()
    r = post("/moi/notifications/essai", tok("wn"))
    ok(r.status_code == 200 and r.json() == {"appareils": 0, "acceptes": 0, "ecartes": 0, "erreurs": {}} and expo.appels == [],
       "sans appareil : appareils 0, aucun appel")

    # --- W8. Aucune réponse de ces routes ne contient de jeton
    ok(all("PushToken" not in r_.text and "test-" not in r_.text for r_ in reponses),
       f"aucune réponse ne contient de jeton ({len(reponses)} réponses)")
    for table in ("tickets_push", "appareils", "preferences_notif"):
        sql(f"DELETE FROM {table}")

# =====================================================================
# X. Service d'envoi (push.py), sans réseau : destinataires, PUSH_POUR, lots, nouveaux essais, tickets et reçus,
#    journal (X1 à X11 du plan), puis le moteur de la discussion, de l'essai et de la tâche quotidienne (X12 à X16 ;
#    leurs routes sont testées en W, Y et AA).
# =====================================================================
nouvelle_section()
TITRE_X, CORPS_X = "Titre secret X", "Corps secret X"


def annonce(sauf="xa", categorie="annonces", **kw):
    """Envoi direct (corps de la tâche de fond) ; renvoie les jetons visés."""
    expo.appels.clear()
    pauses.clear()
    push.diffuser(1, categorie, TITRE_X, CORPS_X, "/?tab=feed&post=1", sauf=(U[sauf]["id"],) if sauf else (), **kw)
    return set(m["to"] for m in expo.messages())


ABONNES_X = []  # comptes qui suivent le canal de test n° 99


def chat_x(auteur="xa", mentions=()):
    """Message du canal de test : {jeton: (canal Android, corps)} des notifications parties."""
    expo.appels.clear()
    fond(push.discussion, 1, 99, "Canal X", U[auteur]["id"], push.nom_court(*U[auteur]["nom"].split()), mentions,
         [a for a in ABONNES_X if a != U[auteur]["id"]])
    return {m["to"]: (m["channelId"], m["body"]) for m in expo.messages()}


mini = FastAPI()


@mini.post("/annonce")
def annonce_mini(taches: BackgroundTasks):
    push.notifier(taches, 1, "annonces", TITRE_X, CORPS_X, "/?tab=feed&post=1", sauf=(U["xa"]["id"],))
    return {"status": "publié"}


with TestClient(api.app) as anon:
    for cle, prenom, nom in (("xa", "Xavier", "Auteur"), ("xb", "Bérénice", "Bleu"), ("xc", "Céleste", "Cyan"),
                             ("xd", "Dorian", "Doré"), ("xl", "Lot", "Nombreux")):
        nouveau_compte(cle, prenom, nom)
    XA, XB, XC, XD, XL = (U[k]["id"] for k in ("xa", "xb", "xc", "xd", "xl"))

    # --- Catégories : seules les annonces importantes sont actives par défaut ; « general » sans interrupteur
    ok([(c.code, c.libelle, c.defaut, c.priorite, c.ttl) for c in push.CATEGORIES] == [
        ("annonces", "Annonces importantes", True, "high", 259200), ("entrainements", "Entraînements", True, "high", 86400),
        ("championnat", "Championnat et critérium", True, "high", 172800), ("tournois", "Tournois internes", True, "high", 3600),
        ("agenda", "Mes inscriptions à l'agenda", True, "high", 86400), ("sondages", "Sondages", True, "normal", 259200),
        ("evenements", "Événements", False, "high", 259200),
        ("mentions", "Mentions", False, "high", 86400),
        ("messages", "Canaux suivis", True, "high", 86400), ("prives", "Messages privés et groupes", True, "high", 86400),
        ("organisation", "Organisation des équipes", True, "high", 86400),
        ("affiliations", "Licences et rattachements", True, "high", 259200), ("materiel", "Matériel signalé", True, "normal", 259200),
        ("securite", "Alertes de sécurité", True, "high", 86400)],
       "catégories : libellés, défauts, priorité, durée")
    ok({c.code: c.qualites for c in push.CATEGORIES if set(c.qualites) & {"capitaine", "bureau", "admin"}}
       == {"organisation": ("capitaine", "bureau"), "affiliations": ("bureau",), "materiel": ("entraineur", "bureau"), "securite": ("admin",)}
       and all(q in qualites.PAR_CODE for c in push.CATEGORIES for q in c.qualites), "catégories réservées à un rôle")
    ok({c.canal for c in push.CATEGORIES if c.canal} == {"messages", "general"} and all(c.canal for c in push.CATEGORIES if c.code in (
        "prives", "organisation", "affiliations", "materiel")), "catégories du lot 16 : canaux Android que les versions précédentes ont déjà")
    ok((push.GENERAL.code, push.GENERAL.priorite, push.GENERAL.ttl) == ("general", "high", 3600), "notification d'essai")
    ok(push.nom_court(" Jean  Paul ", " de la Tour") == "Jean Paul D." and push.nom_court("Ana", " ") == "Ana",
       "« Prénom N. »")
    ok(push.horodatage() == "2026-11-14T09:00:00Z", "dates en texte ISO UTC à la seconde")

    # --- X1. Aucun appareil : aucun appel
    ok(annonce() == set() and expo.appels == [], "aucun appareil visé : aucun appel à poster")

    A1, JA1 = appareil("xa", "a1")
    B1, JB1 = appareil("xb", "b1")
    B2, JB2 = appareil("xb", "b2")
    C1, JC1 = appareil("xc", "c1")
    D1, JD1 = appareil("xd", "d1")
    TOUS = {JB1, JB2, JC1, JD1}
    try:
        appareil("xc", "b1")
        doublon = False
    except database.INTEGRITY_ERRORS:
        doublon = True
    ok(doublon, "un jeton n'appartient qu'à un appareil (unicité)")

    # --- X2. Destinataires
    ok(annonce() == TOUS, "annonce : tous les appareils actifs du club, sauf ceux de l'auteur")
    ok(annonce(sauf=None) == TOUS | {JA1} and annonce(comptes=(XA,)) == set(), "l'auteur, exclu, n'est jamais visé")
    m = expo.messages()[0] if annonce() else {}
    ok(m == {"to": m.get("to"), "title": TITRE_X, "body": CORPS_X,
             "data": {"lien": "/?tab=feed&post=1", "categorie": "annonces"}, "channelId": "annonces",
             "sound": "default", "priority": "high", "ttl": 259200}, f"forme d'un message Expo {m}")
    e = expo.envois()[0]
    ok(e["url"] == "https://exp.host/--/api/v2/push/send" and e["delai"] == (5, 15)
       and e["entetes"] == {"accept": "application/json", "accept-encoding": "gzip, deflate",
                            "content-type": "application/json"}, "adresse, délais et en-têtes de l'envoi")
    pref("xb", "annonces", 0)
    ok(annonce() == {JC1, JD1}, "catégorie coupée : absent")
    pref("xb", "annonces", 1)
    pref("xb", "annonces", 1)
    ok(annonce() == TOUS and sql("SELECT COUNT(*) FROM preferences_notif WHERE utilisateur_id = ?", (XB,)) == [(1,)],
       "catégorie réactivée : présent ; un seul choix enregistré par catégorie")
    for code in ("evenements", "mentions"):
        ok(annonce(categorie=code) == set() and expo.appels == [], f"{code} : coupée par défaut, aucun appel")
    for code in ("agenda", "sondages", "messages"):
        ok(annonce(categorie=code) == TOUS, f"{code} : active par défaut (lot 7)")
    pref("xc", "evenements", 1)
    ok(annonce(categorie="evenements") == {JC1}, "événements : seulement qui les a activés")
    ok(expo.messages()[0]["channelId"] == "evenements" and expo.messages()[0]["data"]["categorie"] == "evenements",
       "canal Android = catégorie")
    ok(patch(f"/admin/utilisateurs/{XD}", tok("chef"), json={"actif": False}).status_code == 200, "xd désactivé")
    ok(annonce() == {JB1, JB2, JC1}, "compte désactivé : absent")
    ok(patch(f"/admin/utilisateurs/{XD}", tok("chef"), json={"actif": True}).status_code == 200, "xd réactivé")
    ok(annonce() == {JB1, JB2, JC1}, "réactivé sans réenregistrement : toujours absent (session coupée)")
    reenregistrer(JD1)
    ok(annonce() == TOUS, "réenregistré : présent")
    r = post("/moi/mdp", tok("xc"), json={"ancien": MDP, "nouveau": "nouveaumdpX1"})
    ok(r.status_code == 200, f"xc change son mot de passe {r.text}")
    U["xc"]["tok"] = r.json()["jeton"]
    ok(annonce() == {JB1, JB2, JD1}, "mot de passe changé : ancien appareil absent")
    reenregistrer(JC1)
    r = post(f"/admin/utilisateurs/{XB}/mdp-temporaire", tok("chef"))
    ok(r.status_code == 200, "mot de passe de xb réinitialisé par l'admin")
    ok(annonce() == {JC1, JD1}, "mot de passe réinitialisé par l'admin : anciens appareils absents")
    r = post("/moi/mdp", connexion(U["xb"]["email"], r.json()["mdp_temporaire"]).json()["jeton"],
             json={"ancien": r.json()["mdp_temporaire"], "nouveau": MDP})
    U["xb"]["tok"] = r.json()["jeton"]
    reenregistrer(JB1, JB2)
    ok(annonce() == TOUS, "réenregistrés après le nouveau mot de passe : présents")
    sql("UPDATE appareils SET actif = 0 WHERE id = ?", (B2,))
    ok(annonce() == {JB1, JC1, JD1}, "appareil désinscrit (actif = 0) : absent")
    reenregistrer(JB2)
    ok(actif(B2) == 1 and annonce() == TOUS, "réenregistré : actif de nouveau")
    sql("INSERT INTO club (nom) VALUES (?)", ("Club X ailleurs",))
    CLUB_X2 = sql("SELECT id FROM club WHERE nom = ?", ("Club X ailleurs",))[0][0]
    sql("INSERT INTO utilisateurs (club_id, email, mdp_hash, prenom, nom) VALUES (?, ?, 'x', 'Zoltan', 'Ailleurs')",
        (CLUB_X2, "zed@test.fr"))
    XZ = sql("SELECT id FROM utilisateurs WHERE email = ?", ("zed@test.fr",))[0][0]
    Z1, JZ1 = appareil(XZ, "z1")
    ok(annonce() == TOUS and annonce(comptes=(XZ, XB)) == {JB1, JB2}, "compte d'un autre club : jamais visé")

    # --- X3. PUSH_POUR : tout le monde, personne, ou seulement certains comptes ; relue à chaque envoi
    for valeur in ("", "  "):
        os.environ["PUSH_POUR"] = valeur
        ok(annonce() == TOUS, f"PUSH_POUR {valeur!r} : tout le monde")
    os.environ["PUSH_POUR"] = f" {XB} , {XC}"
    vises, journal = journal_de(annonce)
    ok(vises == {JB1, JB2, JC1} and "3 appareils, 3 acceptés, 1 écarté (PUSH_POUR)" in journal,
       f"PUSH_POUR = deux comptes : seulement eux, les autres comptés écartés {journal}")
    for valeur in ("aucun", "AUCUN", "tous", f"{XB};{XC}", f"{XB},", "-1", "1_0", "²"):
        os.environ["PUSH_POUR"] = valeur
        vises, journal = journal_de(annonce)
        ok(vises == set() and expo.appels == [] and "0 appareil, 0 accepté, 4 écartés (PUSH_POUR)" in journal,
           f"PUSH_POUR {valeur!r} : aucun envoi {journal}")
    os.environ["PUSH_POUR"] = "aucun"
    ok(push.essai(1, XB) == {"appareils": 0, "acceptes": 0, "ecartes": 2, "erreurs": {}} and expo.appels == [],
       "PUSH_POUR = aucun : pas même la notification d'essai")
    del os.environ["PUSH_POUR"]
    ok(annonce() == TOUS, "PUSH_POUR retirée : prise en compte sans redémarrage")

    # --- X4. Lots de 100, messages courts
    t_lot = push.horodatage()
    sql_many("INSERT INTO appareils (utilisateur_id, expo_token, plateforme, version, actif, cree_le, maj_le) "
             "VALUES (?, ?, 'android', 0, 1, ?, ?)", [(XL, f"ExponentPushToken[test-lot-{i:03}]", t_lot, t_lot)
                                                      for i in range(230)])
    expo.appels.clear()
    push.diffuser(1, "annonces", "Titre 🏓 très\nlong " * 20, "Corps é😀\r\n" * 100, "/?tab=feed&post=12", comptes=(XL,))
    ok([len(a["corps"]) for a in expo.appels] == [100, 100, 30], "230 appareils : 3 envois (100, 100, 30)")
    msgs = expo.messages()
    ok(len({m["to"] for m in msgs}) == 230 and all(len(json.dumps(m, ensure_ascii=False).encode()) < 4096 for m in msgs),
       "un message par appareil, chacun sous 4 096 octets")
    m = msgs[0]
    ok(len(m["title"]) == 100 and m["title"].endswith("…") and len(m["body"]) <= 240 and m["body"].endswith("…")
       and not {"\n", "\r"} & set(m["title"] + m["body"]), f"titre (100) et corps (240) coupés avec « … » {m['title']!r}")
    ok(sql("SELECT COUNT(*) FROM tickets_push t JOIN appareils a ON a.id = t.appareil_id WHERE a.utilisateur_id = ?",
           (XL,)) == [(230,)], "230 tickets enregistrés")
    sql("DELETE FROM tickets_push WHERE appareil_id IN (SELECT id FROM appareils WHERE utilisateur_id = ?)", (XL,))
    sql("DELETE FROM appareils WHERE utilisateur_id = ?", (XL,))
    pire = push.message_expo("ExponentPushToken[" + "😀" * 236 + "]", push.PAR_CODE["evenements"], "😀" * 300,
                             "😀" * 300, "/?tab=agenda&evt=123456789", "evt-123456789")
    ok(len(json.dumps(pire, ensure_ascii=False).encode()) < 4096 and pire["tag"] == "evt-123456789",
       "pire cas (jeton de 255 caractères, titre et corps en émojis) : sous 4 096 octets")

    # --- Le vrai poster, sans réseau : JSON en UTF-8, délais, réponse sans JSON
    class ReponseX:
        def __init__(self, contenu):
            self.status_code, self.contenu = 200, contenu

        def json(self):
            if self.contenu is None:
                raise ValueError("pas du JSON")
            return self.contenu

    capture = {}

    def post_capture(url, data=None, headers=None, timeout=None):
        capture.update(url=url, data=data, headers=headers, timeout=timeout)
        return ReponseX(capture.get("rep"))

    vrai_post, push.requests.post = push.requests.post, post_capture
    try:
        capture["rep"] = {"data": []}
        r = poster_reel(push.URL_ENVOI, [pire], push.entetes())
        ok(r == (200, {"data": []}) and capture["timeout"] == (5, 15) and json.loads(capture["data"]) == [pire]
           and len(capture["data"]) < 4096 and "😀".encode() in capture["data"],
           "poster : JSON en UTF-8 (accents et émojis non échappés), délais 5 s + 15 s")
        capture["rep"] = None
        ok(poster_reel(push.URL_RECUS, {"ids": []}, {}, push.DELAI_COURT) == (200, None) and capture["timeout"] == (5, 10),
           "poster : réponse illisible -> None ; délai court")
    finally:
        push.requests.post = vrai_post

    # --- X5 et X10. Tickets : « ok » enregistré, DeviceNotRegistered désactivé, autre erreur sans effet ; journal sans donnée
    sql("DELETE FROM tickets_push")
    expo.tickets.update({JB1: DNR, JC1: CREDENTIALS})
    _, journal = journal_de(annonce)
    expo.tickets.clear()
    ok({(r_[1], r_[2]) for r_ in sql("SELECT id, appareil_id, cree_le FROM tickets_push")}
       == {(B2, "2026-11-14T09:00:00Z"), (D1, "2026-11-14T09:00:00Z")}, "tickets « ok » enregistrés (appareil, date)")
    ok((actif(B1), actif(C1)) == (0, 1), "DeviceNotRegistered : appareil désactivé ; InvalidCredentials : rien de changé")
    ok("[notif] annonces : 4 appareils, 2 acceptés, 0 écarté (PUSH_POUR), erreurs {DeviceNotRegistered: 1, "
       "InvalidCredentials: 1}" in journal and "configuration FCM" in journal, f"journal : compteurs {journal}")
    ok(not any(x in journal for x in ("PushToken", "test-", TITRE_X, CORPS_X, "Bérénice", "Bleu", "@test.fr",
                                      "registered", "FCM server key", "/?tab")),
       "journal : ni jeton, ni titre, ni texte, ni nom, ni e-mail, ni message d'Expo")
    reenregistrer(JB1)
    # Un ticket de moins (ou de plus) que de messages : impossible de savoir quel ticket va avec quel appareil
    for ecart in (-1, 1):
        sql("DELETE FROM tickets_push")
        expo.reponses.append(lambda corps, n=len(TOUS) + ecart: (
            200, {"data": [DNR] + [{"status": "ok", "id": f"tk-ecart-{i}"} for i in range(n - 1)]}))
        _, journal = journal_de(annonce)
        ok(f"erreurs {{tickets manquants: {len(TOUS)}}}" in journal and tickets_x() == set()
           and all(actif(x) == 1 for x in (B1, B2, C1, D1)),
           f"{len(TOUS) + ecart} tickets pour {len(TOUS)} messages : journal seulement, aucun ticket, aucun appareil désactivé")

    # --- X6. Réseau : 3 essais (erreur réseau, 429, 5xx), pauses de 2 puis 4 s ; autre 4xx : un seul essai
    def essais_x(*reponses):
        expo.reponses.extend(reponses)
        _, journal_ = journal_de(annonce)
        expo.reponses.clear()
        return len(expo.envois()), list(pauses), journal_

    erreur_reseau = push.requests.ConnectionError("ExponentPushToken[test-b1] injoignable")
    ok(essais_x(erreur_reseau)[:2] == (2, [2]), "erreur réseau puis succès : 2 essais")
    ok(essais_x((500, None))[:2] == (2, [2]), "500 puis 200 : 2 essais")
    ok(essais_x((502, None), (503, None))[:2] == (3, [2, 4]), "502, 503 puis 200 : 3 essais")
    ok(essais_x((429, {"errors": [{"code": "TOO_MANY_REQUESTS"}]}))[:2] == (2, [2]), "429 : nouvel essai")
    n, p, journal = essais_x((500, None), (500, None), (500, None))
    ok((n, p) == (3, [2, 4]) and "erreurs {HTTP 500: 4}" in journal, f"500 trois fois : abandon après 3 essais {journal}")
    n, p, journal = essais_x(erreur_reseau, erreur_reseau, erreur_reseau)
    ok((n, p) == (3, [2, 4]) and "erreurs {réseau: 4}" in journal and "injoignable" not in journal,
       f"réseau injoignable : abandon après 3 essais {journal}")
    n, p, journal = essais_x((400, {"errors": [{"code": "VALIDATION_ERROR", "message": "ExponentPushToken[test-b1]"}]}))
    ok((n, p) == (1, []) and "erreurs {VALIDATION_ERROR: 4}" in journal and "PushToken" not in journal,
       f"400 : un seul essai {journal}")

    # --- X7. PUSH_TOO_MANY_EXPERIENCE_IDS : jetons d'un autre projet désactivés, le reste renvoyé une seule fois
    F1, JF1 = appareil("xd", "autre-app")

    def projets(groupes):
        return 400, {"errors": [{"code": "PUSH_TOO_MANY_EXPERIENCE_IDS", "isTransient": False, "details": groupes,
                                 "message": "All push notification messages in the same request must be for the same project"}]}

    expo.reponses.append(projets({"@nimro59/pingmaster": sorted(TOUS), "@quelquun/autre-app": [JF1]}))
    _, journal = journal_de(annonce)
    envois = expo.envois()
    ok(len(envois) == 2 and {x["to"] for x in envois[0]["corps"]} == TOUS | {JF1}
       and {x["to"] for x in envois[1]["corps"]} == TOUS, "jetons de plusieurs projets : un seul renvoi, sans l'étranger")
    ok(actif(F1) == 0 and all(actif(x) == 1 for x in (B1, B2, C1, D1)), "jeton étranger désactivé, les autres non")
    ok("autre projet : 1" in journal and "autre-app" not in journal and "4 acceptés" in journal,
       f"journal : nombre de jetons écartés seulement {journal}")
    reenregistrer(JF1)
    expo.reponses.extend([projets({"@nimro59/pingmaster": sorted(TOUS), "@x/y": [JF1]})] * 2)
    annonce()
    expo.reponses.clear()
    ok(len(expo.envois()) == 2 and actif(F1) == 0, "même erreur au renvoi : pas de troisième envoi")
    reenregistrer(JF1)
    expo.reponses.append(projets({"@a/x": [JF1], "@b/y": sorted(TOUS)}))
    ok(annonce() == TOUS | {JF1} and len(expo.envois()) == 2 and actif(F1) == 0 and actif(B1) == 1,
       "projet de l'app absent des détails : le groupe le plus nombreux est gardé")
    reenregistrer(JF1)
    expo.reponses.append((400, {"errors": [{"code": "PUSH_TOO_MANY_EXPERIENCE_IDS"}]}))
    annonce()
    ok(len(expo.envois()) == 1 and actif(F1) == 1, "détails illisibles : rien de désactivé, pas de renvoi")
    sql("DELETE FROM tickets_push WHERE appareil_id = ?", (F1,))
    sql("DELETE FROM appareils WHERE id = ?", (F1,))

    # --- X8. Reçus lus après l'envoi : un seul essai, délai court, tickets de plus de 15 minutes
    sql("DELETE FROM tickets_push")
    t = push.maintenant()
    for id_, age in (("vieux-1", 20), ("jeune-1", 5)):
        sql("INSERT INTO tickets_push (id, appareil_id, cree_le) VALUES (?, ?, ?)",
            (id_, B1, push.horodatage(t - timedelta(minutes=age))))
    expo.recus["vieux-1"] = {"status": "ok"}
    _, journal = journal_de(annonce)
    ok([a["url"] for a in expo.appels] == [push.URL_ENVOI, push.URL_RECUS] and expo.appels[1]["corps"] == {"ids": ["vieux-1"]}
       and expo.appels[1]["delai"] == (5, 10), "l'envoi d'abord, puis les reçus de plus de 15 minutes (délai court)")
    ok("vieux-1" not in tickets_x() and "jeune-1" in tickets_x() and "[notif] reçus : {ok: 1}" in journal,
       f"reçu lu : ticket effacé ; ticket récent gardé {journal}")
    sql("INSERT INTO tickets_push (id, appareil_id, cree_le) VALUES (?, ?, ?)",
        ("vieux-2", B1, push.horodatage(t - timedelta(minutes=20))))
    expo.reponses.extend([None, (500, None)])
    avant = len(tickets_x())
    annonce()
    ok([a["url"] for a in expo.appels] == [push.URL_ENVOI, push.URL_RECUS] and pauses == []
       and "vieux-2" in tickets_x() and len(tickets_x()) == avant + 4, "500 à la lecture : pas de nouvel essai, envoi fait")

    # --- X9. Tâche de fond : une erreur imprévue n'atteint ni l'auteur ni le journal (classe seulement)
    with TestClient(mini) as client_mini:
        expo.appels.clear()
        expo.reponses.append(ValueError("ExponentPushToken[test-secret] refusé"))
        sortie = io.StringIO()
        with contextlib.redirect_stdout(sortie):
            r = client_mini.post("/annonce")
        ok(r.status_code == 200 and r.json() == {"status": "publié"} and len(expo.appels) == 1,
           "exception imprévue dans la tâche de fond : la route répond 200")
        ok("[notif] échec : ValueError" in sortie.getvalue() and "secret" not in sortie.getvalue(),
           f"journal : la classe de l'erreur, jamais son message {sortie.getvalue()}")
        expo.reponses.extend([erreur_reseau] * 3)
        pauses.clear()
        expo.appels.clear()
        r = client_mini.post("/annonce")
        ok(r.status_code == 200 and len(expo.appels) == 3 and pauses == [2, 4], "réseau injoignable : la route répond 200")
        ok("vieux-2" in tickets_x() and all(a["url"] == push.URL_ENVOI for a in expo.appels),
           "aucun envoi accepté : pas de lecture des reçus (ticket de plus de 15 minutes en attente)")
    try:
        push.notifier(BackgroundTasks(), 1, "inconnue", "t", "c", "/")
        inconnue = False
    except ValueError:
        inconnue = True
    ok(inconnue, "catégorie inconnue : refusée dès l'appel")

    # --- X11. EXPO_ACCESS_TOKEN : en-tête seulement si la variable existe
    os.environ["EXPO_ACCESS_TOKEN"] = " jeton-expo-invente "
    annonce()
    ok(expo.envois()[0]["entetes"].get("authorization") == "Bearer jeton-expo-invente", "EXPO_ACCESS_TOKEN : en-tête Bearer")
    del os.environ["EXPO_ACCESS_TOKEN"]
    annonce()
    ok("authorization" not in expo.envois()[0]["entetes"], "sans EXPO_ACCESS_TOKEN : pas d'en-tête Authorization")

    # --- X12. Canal : ses abonnés (« Canaux suivis et messages privés »), une notification toutes les 10 minutes par personne
    push.reinitialiser()
    ok(chat_x() == {} and expo.appels == [], "personne ne suit le canal : aucun appel")
    ABONNES_X.append(XB)
    ok(chat_x() == {JB1: ("messages", "Nouveau message de Xavier A."), JB2: ("messages", "Nouveau message de Xavier A.")},
       "abonné (catégorie active par défaut) : « Nouveau message de Prénom N. »")
    m = expo.messages()[0]
    ok((m["title"], m["data"], m["priority"], m["ttl"], m["tag"]) == (
        "Canal X", {"lien": "/canal/99", "categorie": "messages"}, "high", 86400, "canal-99"),
       f"message : titre = nom du canal, lien /canal/99, priorité haute (elle arrive même écran éteint), 1 jour, tag canal-99 {m}")
    avancer(minutes=9, seconds=59)
    r, journal = journal_de(chat_x)
    ok(r == {} and expo.envois() == [] and "2 retenus (limites)" in journal, f"deuxième message dans les 10 minutes : rien {journal}")
    avancer(seconds=1)
    ok(set(chat_x()) == {JB1, JB2}, "10 minutes plus tard : envoyé")

    # --- X13. Mentions (identifiants envoyés par l'app) : une seule notification par personne
    push.reinitialiser()
    pref("xc", "mentions", 1)
    ok(chat_x(mentions=(XC,)) == {JC1: ("mentions", "Xavier A. t'a mentionné"), JB1: ("messages", "Nouveau message de Xavier A."),
                                  JB2: ("messages", "Nouveau message de Xavier A.")}, "mention : « Prénom N. t'a mentionné »")
    m = next(x for x in expo.messages() if x["to"] == JC1)
    ok((m["priority"], m["data"]["lien"], "tag" in m) == ("high", "/canal/99", False), "mention : priorité haute, sans tag")
    ok([a["corps"][0]["channelId"] for a in expo.envois()] == ["mentions", "messages"], "mentions d'abord, puis abonnés")
    push.reinitialiser()
    pref("xb", "mentions", 1)
    ok(chat_x(mentions=(XB,)) == {JB1: ("mentions", "Xavier A. t'a mentionné"), JB2: ("mentions", "Xavier A. t'a mentionné")},
       "mentionné et abonné : une seule notification")
    push.reinitialiser()
    pref("xb", "mentions", 0)
    ok(chat_x(mentions=(XB,)) == {JB1: ("messages", "Nouveau message de Xavier A."),
                                  JB2: ("messages", "Nouveau message de Xavier A.")},
       "« Mentions » coupée mais abonné : « Nouveau message de … »")
    push.reinitialiser()
    pref("xd", "mentions", 1)
    sql("UPDATE utilisateurs SET actif = 0 WHERE id = ?", (XD,))
    pref("xa", "mentions", 1)
    ok(set(chat_x(mentions=(XA, XZ, XD, 999999))) == {JB1, JB2} and len(push.MENTION_AUTEUR) == 0,
       "mention de soi, d'un autre club, d'un compte inactif ou inexistant : aucune notification, rien de compté")
    sql("UPDATE utilisateurs SET actif = 1 WHERE id = ?", (XD,))

    # --- X14. Limites des mentions : 1 par couple auteur-destinataire / 2 min ; 30 par auteur / heure
    push.reinitialiser()
    pref("xb", "messages", 0)
    pref("xb", "mentions", 1)
    ok(set(chat_x(mentions=(XB,))) == {JB1, JB2}, "première mention : envoyée")
    avancer(minutes=1, seconds=59)
    r, journal = journal_de(chat_x, mentions=(XB,))
    ok(r == {} and "[notif] mentions : 0 appareil, 0 accepté, 0 écarté (PUSH_POUR), 2 retenus (limites)" in journal,
       f"même auteur, même destinataire dans les 2 minutes : rien {journal}")
    avancer(seconds=1)
    ok(set(chat_x(mentions=(XB,))) == {JB1, JB2}, "2 minutes plus tard : envoyée")
    push.reinitialiser()
    for i in range(10):
        ok(set(chat_x(mentions=(XB, XC, XD))) == TOUS, f"mention de 3 comptes n°{i + 1} : 3 notifications")
        avancer(minutes=2)
    ok(chat_x(mentions=(XB, XC, XD)) == {}, "31e notification de mention du même auteur dans l'heure : non envoyée")
    avancer(minutes=40)
    ok(set(chat_x(mentions=(XB, XC, XD))) == TOUS, "une heure après les premières : de nouveau envoyées")
    push.reinitialiser()
    ok(chat_x(mentions=(XL,)) == {} and len(push.MENTION_AUTEUR) == 0, "mentionné sans appareil : rien de compté")
    borne = push.Compteur(1, timedelta(minutes=1), max_cles=3)
    for cle in range(10):
        borne.noter(cle)
    ok(len(borne) == 3 and not borne.libre(9) and borne.libre(0), "compteurs : mémoire bornée")
    avancer(minutes=1)
    ok(borne.prendre(9) and not borne.prendre(9), "compteurs : fenêtre glissante réglée sur l'horloge remplaçable")
    for code in ("mentions", "messages", "evenements"):
        sql("DELETE FROM preferences_notif WHERE categorie = ?", (code,))
    ABONNES_X.clear()

    # --- X15. Notification d'essai : à soi seul, même catégories coupées ; reçus relus 5 s après
    pref("xb", "annonces", 0)
    sql("DELETE FROM tickets_push")
    expo.appels.clear()
    pauses.clear()
    expo.reponses.extend([None, lambda corps: (200, {"data": {corps["ids"][0]: CREDENTIALS}})])
    r, journal = journal_de(push.essai, 1, XB)
    ok(r == {"appareils": 2, "acceptes": 2, "ecartes": 0, "erreurs": {"InvalidCredentials": 1}},
       f"essai : InvalidCredentials remonte tout de suite {r}")
    ok({m["to"] for m in expo.messages()} == {JB1, JB2} and len(expo.envois()) == 1, "essai : ses seuls appareils")
    m = expo.messages()[0]
    ok((m["title"], m["body"], m["data"], m["channelId"], m["priority"], m["ttl"]) == (
        "PingMaster", "Notification d'essai : tout fonctionne.", {"lien": "/notifications", "categorie": "general"},
        "general", "high", 3600), f"essai : contenu {m}")
    ok(pauses == [5] and expo.appels[1]["url"] == push.URL_RECUS and len(expo.appels[1]["corps"]["ids"]) == 2
       and expo.appels[1]["delai"] == (5, 10), "essai : reçus relus après 5 s, un seul essai, délai court")
    ok(len(tickets_x()) == 1 and "configuration FCM" in journal and "PushToken" not in journal,
       "essai : reçu pas encore prêt gardé ; alerte FCM au journal")
    expo.appels.clear()
    ok(push.essai(1, XL) == {"appareils": 0, "acceptes": 0, "ecartes": 0, "erreurs": {}} and expo.appels == [],
       "essai sans appareil : aucun appel")
    expo.reponses.append(ValueError("ExponentPushToken[test-b1]"))
    r, journal = journal_de(push.essai, 1, XB)
    ok(r["erreurs"] == {"échec": 1} and "[notif] échec : ValueError" in journal and "PushToken" not in journal,
       f"essai : erreur imprévue, classe seulement {journal}")
    pref("xb", "annonces", 1)

    # --- X16. Tâche quotidienne : reçus de 15 minutes à 24 h, par 1 000 ; ménage des tickets et des appareils
    sql("DELETE FROM tickets_push")
    t = push.maintenant()
    sql("UPDATE appareils SET maj_le = ? WHERE id = ?", (push.horodatage(t - timedelta(minutes=5)), D1))
    sql_many("INSERT INTO tickets_push (id, appareil_id, cree_le) VALUES (?, ?, ?)",
             [(id_, app_, push.horodatage(t - age)) for id_, app_, age in (
                 ("r-jeune", B1, timedelta(minutes=10)), ("r-ok", B1, timedelta(minutes=20)),
                 ("r-dnr", C1, timedelta(minutes=30)), ("r-dnr-revenu", D1, timedelta(minutes=30)),
                 ("r-cred", B2, timedelta(minutes=40)), ("r-pas-pret", B2, timedelta(minutes=50)),
                 ("r-ancien", B1, timedelta(hours=25)))])
    expo.recus.update({"r-ok": {"status": "ok"}, "r-dnr": DNR, "r-dnr-revenu": DNR, "r-cred": CREDENTIALS})
    expo.appels.clear()
    conn = database.get_db_connection()
    try:
        (recus, lus), journal = journal_de(push.lire_recus, conn)
    finally:
        conn.close()
    ok(len(expo.appels) == 1 and set(expo.appels[0]["corps"]["ids"]) == {"r-ok", "r-dnr", "r-dnr-revenu", "r-cred", "r-pas-pret"}
       and expo.appels[0]["delai"] == (5, 15), "lecture : tickets de 15 minutes à 24 h seulement")
    ok(dict(recus) == {"ok": 1, "DeviceNotRegistered": 2, "InvalidCredentials": 1} and lus == 4
       and tickets_x() == {"r-jeune", "r-pas-pret", "r-ancien"}, f"reçus lus : tickets effacés, pas prêt gardé {recus}")
    ok((actif(C1), actif(D1), actif(B2)) == (0, 1, 1),
       "DeviceNotRegistered : désactivé, sauf réenregistré depuis le ticket ; InvalidCredentials : actif")
    expo.recus.clear()
    V1, _ = appareil("xb", "vieux-mdp", version=-1)
    C181, _ = appareil("xc", "c181", age=timedelta(days=181))
    C179, _ = appareil("xc", "c179", age=timedelta(days=179))
    sql("INSERT INTO tickets_push (id, appareil_id, cree_le) VALUES (?, ?, ?)", ("r-c181", C181, push.horodatage(t)))
    expo.appels.clear()
    r, journal = journal_de(push.quotidien)
    ok(r == {"recus": {}, "tickets_effaces": 2, "appareils_effaces": 3}, f"tâche quotidienne : compteurs {r}")
    restants = {r_[0] for r_ in sql("SELECT id FROM appareils")}
    ok(not {C1, V1, C181} & restants and {C179, B1, B2, D1, Z1} <= restants,
       "effacés : désinscrit, session coupée, 181 jours ; gardé : 179 jours")
    ok(tickets_x() == {"r-jeune", "r-pas-pret"}, "tickets de plus de 24 h et tickets des appareils effacés : effacés")
    ok("[notif] tâche quotidienne" in journal and "PushToken" not in journal and "r-" not in journal,
       f"tâche quotidienne : compteurs seuls au journal {journal}")
    ok(push.quotidien() == {"recus": {}, "tickets_effaces": 0, "appareils_effaces": 0}, "deuxième appel : rien de plus")
    sql("DELETE FROM tickets_push")
    sql_many("INSERT INTO tickets_push (id, appareil_id, cree_le) VALUES (?, ?, ?)",
             [(f"r-{i:04}", B1, push.horodatage(t - timedelta(minutes=20))) for i in range(1001)])
    expo.appels.clear()
    push.quotidien()
    ok([len(a["corps"]["ids"]) for a in expo.appels] == [1000, 1], "1 001 tickets : 2 lectures")
    annonce()
    ok([a["url"] for a in expo.appels] == [push.URL_ENVOI, push.URL_RECUS] and len(expo.appels[1]["corps"]["ids"]) == 1000,
       "après un envoi : 1 000 reçus au plus")
    expo.reponses.extend([(500, None)] * 3)
    pauses.clear()
    r = push.quotidien()
    ok(r["recus"] == {"HTTP 500": 1} and pauses == [2, 4] and len(tickets_x()) == 1001 + 4,
       f"tâche quotidienne, Expo en panne : 3 essais, tickets gardés {r}")

    # Bornes : ticket de 15 minutes tout juste lu, de 14 min 59 s non ; de 24 h tout juste effacé sans lecture ;
    # appareil rafraîchi il y a 180 jours tout juste effacé, une seconde de moins gardé
    sql("DELETE FROM tickets_push")
    t = push.maintenant()
    sql_many("INSERT INTO tickets_push (id, appareil_id, cree_le) VALUES (?, ?, ?)",
             [(id_, B1, push.horodatage(t - age)) for id_, age in (
                 ("b-15min", timedelta(minutes=15)), ("b-14min59", timedelta(minutes=14, seconds=59)),
                 ("b-24h", timedelta(hours=24)), ("b-24h-1s", timedelta(hours=24, seconds=-1)))])
    C180, _ = appareil("xc", "c180", age=timedelta(days=180))
    C180M, _ = appareil("xc", "c180-moins", age=timedelta(days=180, seconds=-1))
    expo.appels.clear()
    r = push.quotidien()
    ok([set(a["corps"]["ids"]) for a in expo.appels] == [{"b-15min", "b-24h-1s"}],
       "reçus : 15 minutes tout juste lu ; 14 min 59 s et 24 h tout juste non lus")
    ok(tickets_x() == {"b-15min", "b-14min59", "b-24h-1s"} and r["tickets_effaces"] == 1,
       f"ticket de 24 h tout juste : effacé ; reçus pas prêts : gardés {r}")
    restants = {r_[0] for r_ in sql("SELECT id FROM appareils")}
    ok(C180 not in restants and C180M in restants and r["appareils_effaces"] == 1,
       "appareil de 180 jours tout juste : effacé ; une seconde de moins : gardé")

    # --- X17. Aucune transaction ouverte pendant un appel à Expo (jusqu'à 51 s avec les essais) : sous PostgreSQL,
    #     même une lecture en ouvre une, dont les verrous feraient attendre une migration, puis toutes les routes.
    #     Sous SQLite, une lecture n'en ouvre pas : le contrôle porte sur PostgreSQL.
    ouvertes, etats = [], []
    connexion_reelle = push.get_db_connection

    def suivie():
        conn_ = connexion_reelle()
        ouvertes.append(conn_)
        return conn_

    def en_transaction(conn_):
        if database.IS_PG:
            return conn_.conn is not None and (
                conn_.conn.get_transaction_status() != database.psycopg2.extensions.TRANSACTION_STATUS_IDLE)
        try:
            return conn_.in_transaction
        except database.sqlite3.ProgrammingError:  # connexion fermée
            return False

    def poster_suivi(url, corps, entetes, delai=push.DELAI):
        etats.append((url, any(en_transaction(c_) for c_ in ouvertes)))
        return expo(url, corps, entetes, delai)

    sql_many("INSERT INTO appareils (utilisateur_id, expo_token, plateforme, version, actif, cree_le, maj_le) "
             "VALUES (?, ?, 'android', 0, 1, ?, ?)", [(XL, f"ExponentPushToken[test-tx-{i:03}]", push.horodatage(),
                                                      push.horodatage()) for i in range(150)])
    push.reinitialiser()
    pref("xb", "mentions", 1)
    ABONNES_X.append(XC)
    push.get_db_connection, push.poster = suivie, poster_suivi
    try:
        annonce()  # plus de 100 appareils : 2 lots, puis les reçus (tickets de plus de 15 minutes, pas encore prêts)
        chat_x(mentions=(XB,))  # mentions puis abonnés : 2 envois, puis les reçus
        push.essai(1, XB)  # 1 envoi, puis ses reçus
        push.quotidien()  # les reçus
    finally:
        push.get_db_connection, push.poster = connexion_reelle, expo
    urls = [u_ for u_, _ in etats]
    ok((urls.count(push.URL_ENVOI), urls.count(push.URL_RECUS)) == (5, 4) and not any(tx for _, tx in etats),
       f"aucune transaction ouverte pendant les {len(etats)} appels à Expo {etats}")
    for table in ("tickets_push", "appareils", "preferences_notif"):
        sql(f"DELETE FROM {table}")

# =====================================================================
# Y. Annonces importantes et discussion (mentions) : les routes et leurs notifications
# =====================================================================
nouvelle_section()


def chat_y(qui, contenu="Message Y", mentions=None):
    """POST /chat : {jeton: (canal, corps)} des notifications parties."""
    expo.appels.clear()
    r_ = post("/chat", tok(qui), json={"contenu": contenu, **({} if mentions is None else {"mentions": mentions})})
    ok(r_.status_code == 200 and r_.json() == {"status": "envoyé"}, f"message de {qui} {r_.text}")
    return {m_["to"]: (m_["channelId"], m_["body"]) for m_ in expo.messages()}


def dernier_message():
    """Dernier message lu par GET /chat, et ses mentions telles qu'enregistrées en base."""
    m_ = get("/chat", tok("xa")).json()[-1]
    return m_, sql("SELECT mentions FROM messages WHERE id = ?", (m_["id"],))[0][0]


with TestClient(api.app) as anon:
    ENT, BUR = U["ent"]["id"], U["bur"]["id"]
    nouveau_compte("ent2", "Erwan", "Second", "entraineur")
    _, JYB = appareil("xb", "y-b")
    _, JYC = appareil("xc", "y-c")
    _, JYD = appareil("xd", "y-d")
    _, JYBUR = appareil("bur", "y-bur")
    _, JYENT = appareil("ent", "y-ent")
    CLUB_Y = {JYB, JYC, JYD, JYBUR, JYENT}

    # --- Y1. Annonces : normale sans envoi ; importante (bureau, admin) vers tout le club, sauf l'auteur
    r = post("/vestiaire", tok("bur"), json={"titre": "Annonce normale Y", "contenu": "Rien d'urgent"})
    ok(r.status_code == 200 and set(r.json()) == {"message", "id"} and expo.appels == [],
       f"annonce normale : aucun envoi {r.text}")
    TEXTE_Y = "Assemblée générale vendredi à 19 h, salle du club.\n" * 12
    r = post("/vestiaire", tok("bur"), json={"titre": "AG du club", "contenu": TEXTE_Y, "important": True})
    ok(r.status_code == 200, f"annonce importante du bureau {r.text}")
    P_IMP = r.json()["id"]
    msgs = expo.messages()
    ok({m["to"] for m in msgs} == CLUB_Y - {JYBUR} and len(msgs) == 4, "tout le club, sauf l'auteur")
    m = msgs[0]
    ok((m["title"], m["data"], m["channelId"], m["priority"], m["ttl"], "tag" in m) == (
        "Important : AG du club", {"lien": f"/?tab=feed&post={P_IMP}", "categorie": "annonces"}, "annonces", "high",
        259200, False), f"annonce importante : titre, lien, canal, priorité haute, 3 jours, sans tag {m}")
    ok(len(m["body"]) <= 240 and m["body"].endswith("…") and "\n" not in m["body"]
       and m["body"].startswith("Assemblée générale vendredi à 19 h, salle du club. Assemblée"),
       f"corps : début du texte, coupé {m['body'][:60]!r}")
    expo.appels.clear()
    r = post("/vestiaire", tok("chef"), json={"titre": "Info de l'admin", "contenu": "x", "important": True})
    ok(r.status_code == 200 and {m_["to"] for m_ in expo.messages()} == CLUB_Y, "annonce importante de l'admin")
    for valeur, attendus in ((str(XB), {JYB}), ("aucun", set())):
        os.environ["PUSH_POUR"] = valeur
        expo.appels.clear()
        r = post("/vestiaire", tok("bur"), json={"titre": "Essai PUSH_POUR", "contenu": "x", "important": True})
        ok(r.status_code == 200 and {m_["to"] for m_ in expo.messages()} == attendus,
           f"PUSH_POUR {valeur!r} : annonce publiée, envoyée seulement à {attendus or 'personne'}")
    del os.environ["PUSH_POUR"]
    expo.appels.clear()
    expo.reponses.append(ValueError("ExponentPushToken[test-y-secret] refusé"))
    r, journal = journal_de(post, "/vestiaire", tok("bur"), json={"titre": "Panne Y", "contenu": "x", "important": True})
    ok(r.status_code == 200 and len(expo.envois()) == 1 and nb("posts", "titre = ?", ("Panne Y",)) == 1,
       "exception imprévue pendant l'envoi : l'annonce est publiée, la route répond 200")
    ok("[notif] échec : ValueError" in journal and "secret" not in journal, f"journal : la classe seulement {journal}")
    expo.appels.clear()
    n_posts = nb("posts")
    r = post("/vestiaire", tok("ent"), json={"titre": "Importante d'un entraîneur", "contenu": "x", "important": True})
    ok(r.status_code == 403 and r.json()["detail"] == "Action réservée : bureau." and nb("posts") == n_posts
       and expo.appels == [], "entraîneur : « Importante » refusée (403), rien d'enregistré, aucun envoi")
    r = post("/vestiaire", tok("ent"), json={"titre": "Séance Y", "contenu": "x", "important": False})
    ok(r.status_code == 200 and expo.appels == [], "entraîneur : annonce normale publiée, aucun envoi")
    vs = {p["id"]: p for p in get("/vestiaire", tok("mem")).json()}
    ok(all(isinstance(p["important"], bool) for p in vs.values()) and vs[P_IMP]["important"] is True
       and vs[r.json()["id"]]["important"] is False, "GET /vestiaire : important en booléen")
    for corps in ({"titre": "x" * 121, "contenu": "x"}, {"titre": "T", "contenu": "x" * 5001}, {"titre": "", "contenu": "x"},
                  {"titre": "T", "contenu": ""}):
        ok(post("/vestiaire", tok("bur"), json=corps).status_code == 422,
           f"annonce vide ou trop longue : 422 {[len(v) for v in corps.values()]}")
    ok(post("/vestiaire", tok("bur"), json={"titre": "x" * 120, "contenu": "x" * 5000}).status_code == 200,
       "titre de 120 et texte de 5 000 caractères : acceptés")

    # --- Y2. Suppression d'une annonce : son auteur, le bureau, l'admin ; personne n'est prévenu
    def annonce_y(qui="ent"):
        return post("/vestiaire", tok(qui), json={"titre": "À supprimer", "contenu": "x"}).json()["id"]

    def supprimer(qui, pid):
        return req("DELETE", f"/vestiaire/{pid}", tok(qui))

    expo.appels.clear()
    p1 = annonce_y()
    r = supprimer("ent", p1)
    ok(r.status_code == 200 and r.json() == {"status": "supprimé"} and nb("posts", "id = ?", (p1,)) == 0,
       "l'auteur supprime son annonce")
    p2 = annonce_y()
    r = supprimer("ent2", p2)
    ok(r.status_code == 403 and r.json()["detail"] == "Action réservée : auteur, bureau ou admin."
       and nb("posts", "id = ?", (p2,)) == 1, "un autre entraîneur : 403")
    ok(supprimer("bur", p2).status_code == 200 and nb("posts", "id = ?", (p2,)) == 0, "le bureau supprime")
    p3 = annonce_y("bur")
    ok(supprimer("chef", p3).status_code == 200 and nb("posts", "id = ?", (p3,)) == 0, "l'admin supprime")
    ok(supprimer("ent", 1).status_code == 403, "annonce ancienne, sans auteur : refusée à un entraîneur")
    sql("INSERT INTO posts (club_id, auteur, titre, contenu) VALUES (?, ?, ?, ?)", (CLUB_X2, "Ailleurs", "Annonce ailleurs", "x"))
    P_AILLEURS = sql("SELECT id FROM posts WHERE titre = ?", ("Annonce ailleurs",))[0][0]
    for pid in (999999, P_AILLEURS, p1):
        r = supprimer("chef", pid)
        ok(r.status_code == 404 and r.json()["detail"] == "Annonce introuvable.",
           f"annonce {pid} inconnue, d'un autre club ou déjà supprimée : 404")
    ok(nb("posts", "id = ?", (P_AILLEURS,)) == 1 and expo.appels == [], "rien d'autre supprimé ; personne n'est prévenu")

    # --- Y3. Discussion (/chat = canal Général) : Général non suivi par défaut ; jamais le texte du message
    GEN = sql("SELECT id FROM canaux WHERE club_id = 1 AND code = 'general'")[0][0]
    SECRET_Y = "Texte confidentiel Y3"
    ok(chat_y("xa", SECRET_Y) == {} and expo.appels == [], "Général non suivi par défaut : aucun appel")
    ok(req("PUT", f"/canaux/{GEN}/suivi", tok("xb"), json={"suivi": True}).json() == {"suivi": True}, "xb suit Général")
    ok(chat_y("xa", SECRET_Y) == {JYB: ("messages", "Nouveau message de Xavier A.")},
       "abonné : « Nouveau message de Prénom N. »")
    m = expo.messages()[0]
    ok((m["title"], m["data"]["lien"], m["tag"], m["priority"]) == ("Général", f"/canal/{GEN}", f"canal-{GEN}", "high"),
       f"message : titre = nom du canal, lien /canal/N, tag canal-N, priorité haute {m}")
    ok(SECRET_Y not in json.dumps(expo.appels, ensure_ascii=False), "le texte du message ne part jamais chez Expo")
    avancer(minutes=9, seconds=59)
    ok(chat_y("xa") == {} and expo.envois() == [], "deuxième message dans les 10 minutes : rien")
    avancer(seconds=1)
    ok(chat_y("xa") == {JYB: ("messages", "Nouveau message de Xavier A.")}, "10 minutes plus tard : envoyé")

    # --- Y4. Mentions : identifiants de comptes, enregistrés ; une seule notification par personne
    push.reinitialiser()
    pref("xc", "mentions", 1)
    ok(chat_y("xa", "Salut @Céleste Cyan et @Bérénice Bleu", [XC, XB, XC]) == {
        JYC: ("mentions", "Xavier A. t'a mentionné"), JYB: ("messages", "Nouveau message de Xavier A.")},
       "« Mentions » activée : « t'a mentionné » ; « Mentions » coupée mais abonné : « Nouveau message de … »")
    m = next(x for x in expo.messages() if x["to"] == JYC)
    ok((m["title"], m["priority"], m["data"]["lien"], "tag" in m) == ("Général", "high", f"/canal/{GEN}", False),
       f"mention : priorité haute, lien du canal, sans tag {m}")
    m_, brut = dernier_message()
    ok(m_["mentions"] == [XC, XB] and brut == f"{XC},{XB}",
       f"mentions enregistrées, doublons retirés {m_['mentions']} {brut!r}")
    push.reinitialiser()
    pref("xb", "mentions", 1)
    ok(chat_y("xa", "Re", [XB]) == {JYB: ("mentions", "Xavier A. t'a mentionné")},
       "mentionné et abonné : une seule notification")
    push.reinitialiser()
    sql("UPDATE utilisateurs SET actif = 0 WHERE id = ?", (XD,))
    pref("xd", "mentions", 1)
    pref("xa", "mentions", 1)
    ok(chat_y("xa", "Personne", [XA, XD, XZ, 999999]) == {JYB: ("messages", "Nouveau message de Xavier A.")},
       "mention de soi, d'un compte inactif, d'un autre club ou inexistant : aucune notification de mention")
    m_, brut = dernier_message()
    ok(m_["mentions"] == [] and brut is None, "… ni enregistrée")
    sql("UPDATE utilisateurs SET actif = 1 WHERE id = ?", (XD,))
    chat_y("xa", "Mélange", [XZ, XC, XA])
    ok(dernier_message()[0]["mentions"] == [XC], "seuls les comptes actifs du club, sans l'auteur, sont gardés")
    for corps in ({"mentions": list(range(1, 12))}, {"mentions": [XB] * 11}, {"mentions": [0]}, {"mentions": ["abc"]},
                  {"mentions": [2**31]}, {"mentions": XB}):
        r = post("/chat", tok("xa"), json={"contenu": "Mentions refusées", **corps})
        ok(r.status_code == 422, f"mentions refusées {str(corps)[:60]} -> {r.status_code}")
    ok(nb("messages", "contenu = ?", ("Mentions refusées",)) == 0, "message refusé : rien d'enregistré")

    # --- Y5. Limites des mentions : 1 par couple auteur-destinataire toutes les 2 minutes ; 30 par auteur et par heure
    push.reinitialiser()
    pref("xb", "messages", 0)
    ok(set(chat_y("xa", "M1", [XB])) == {JYB}, "première mention : envoyée")
    avancer(minutes=1, seconds=59)
    ok(chat_y("xa", "M2", [XB]) == {} and dernier_message()[0]["mentions"] == [XB],
       "même auteur, même destinataire dans les 2 minutes : rien envoyé, mention enregistrée")
    avancer(seconds=1)
    ok(set(chat_y("xa", "M3", [XB])) == {JYB}, "2 minutes plus tard : envoyée")
    push.reinitialiser()
    for i in range(10):
        ok(set(chat_y("xa", f"Rafale {i + 1}", [XB, XC, XD])) == {JYB, JYC, JYD}, f"mention de 3 comptes n°{i + 1}")
        avancer(minutes=2)
    ok(chat_y("xa", "Rafale 11", [XB, XC, XD]) == {} and dernier_message()[0]["mentions"] == [XB, XC, XD],
       "31e notification de mention du même auteur dans l'heure : non envoyée, mention enregistrée")
    avancer(minutes=40)
    ok(set(chat_y("xa", "Rafale 12", [XB, XC, XD])) == {JYB, JYC, JYD}, "une heure après les premières : envoyée")

    # --- Y6. Membres proposés pour les mentions : comptes actifs du club, prénom et nom seulement
    r = get("/chat/membres", tok("xa"))
    membres = r.json()
    actifs = {r_[0] for r_ in sql("SELECT id FROM utilisateurs WHERE club_id = 1 AND actif = 1")}
    ok(r.status_code == 200 and all(set(x) == {"id", "prenom", "nom"} for x in membres)
       and [x["id"] for x in membres if x["id"] in actifs] == [x["id"] for x in membres] and len(membres) == len(actifs),
       f"GET /chat/membres : tous les comptes actifs du club, champs exacts {len(membres)} / {len(actifs)}")
    ok({"id": XB, "prenom": "Bérénice", "nom": "Bleu"} in membres and XZ not in {x["id"] for x in membres}
       and "@test.fr" not in r.text and "role" not in r.text, "ni compte d'un autre club, ni e-mail, ni rôle")
    sql("UPDATE utilisateurs SET actif = 0 WHERE id = ?", (XD,))
    ok(XD not in {x["id"] for x in get("/chat/membres", tok("xa")).json()}, "compte désactivé : absent")
    sql("UPDATE utilisateurs SET actif = 1 WHERE id = ?", (XD,))
    ok(all(isinstance(x["mentions"], list) for x in get("/chat", tok("mem")).json()), "GET /chat : mentions en liste")

# =====================================================================
# Z. Événements : création, modification, annulation, suppression, notifications « evenements »
#    (horloge : samedi 14/11/2026 à 9 h UTC). Prévenus : ceux qui ont activé « Événements », sauf qui agit.
# =====================================================================
nouvelle_section()


def evt_z(qui, **corps):
    """POST /evenements (match du jour à 14 h par défaut) : (réponse, messages partis chez Expo)."""
    expo.appels.clear()
    r_ = post("/evenements", tok(qui), json={"titre": "Match Z", "date": "2026-11-14", "heure": "14:00", "type": "match",
                                            "lieu": "Salle du club", **corps})
    return r_, expo.messages()


def action_z(qui, method, path, corps=None):
    expo.appels.clear()
    r_ = req(method, path, tok(qui), json=corps)
    return r_, expo.messages()


def modifier_z(qui, eid, **corps):
    return action_z(qui, "PATCH", f"/evenements/{eid}", corps)


def annuler_z(qui, eid, **corps):
    return action_z(qui, "POST", f"/evenements/{eid}/annulation", corps)


def textes(msgs):
    """{(titre, corps)} des messages partis (identiques pour tous les destinataires)."""
    return {(m_["title"], m_["body"]) for m_ in msgs}


def evenement(eid):
    return next((e_ for e_ in get("/evenements", tok("mem")).json() if e_["id"] == eid), None)


def operations(eid):
    return (("PATCH", f"/evenements/{eid}", {"heure": "18:00"}), ("POST", f"/evenements/{eid}/annulation", {}),
            ("DELETE", f"/evenements/{eid}", None))


with TestClient(api.app) as anon:
    for qui in ("xb", "xc", "ent", "bur"):
        pref(qui, "evenements", 1)
    SUIVENT = {JYB, JYC, JYENT, JYBUR}

    # --- Z1. Création : à venir et « Prévenir les membres » (défaut : faux pour un entraînement, vrai sinon)
    r, msgs = evt_z("ent")
    ok(r.status_code == 200 and set(r.json()) == {"message", "id"}, f"événement créé {r.text}")
    E1 = r.json()["id"]
    ok({m["to"] for m in msgs} == SUIVENT - {JYENT}, "match du jour sans « prevenir » : ceux qui suivent, sauf l'auteur")
    m = msgs[0]
    ok((m["title"], m["body"], m["tag"], m["data"], m["channelId"], m["priority"], m["ttl"]) == (
        "Nouvel événement : Match Z", "Sam. 14/11 à 14:00, Salle du club", f"evt-{E1}",
        {"lien": f"/?tab=agenda&evt={E1}", "categorie": "evenements"}, "evenements", "high", 259200),
       f"création : titre, jour en français, tag, lien, canal, priorité, 3 jours {m}")
    e = evenement(E1)
    ok({k: e[k] for k in ("statut", "motif_annulation", "auteur_id", "maj_le", "lieu")} == {
        "statut": "prevu", "motif_annulation": None, "auteur_id": ENT, "maj_le": None, "lieu": "Salle du club"},
       f"GET /evenements : statut, motif, auteur, maj_le {e}")
    for corps, attendu, libelle in (
            ({"type": "entrainement"}, None, "entraînement sans « prevenir » : rien"),
            ({"type": "entrainement", "prevenir": True}, "Sam. 14/11 à 14:00, Salle du club",
             "entraînement avec « prevenir »"),
            ({"prevenir": False}, None, "match avec « prevenir: false » : rien"),
            ({"date": "2026-11-13"}, None, "date passée : rien"),
            ({"date": "21-11-2026"}, "Sam. 21/11 à 14:00, Salle du club", "date à venir au format JJ-MM-AAAA"),
            ({"date": "samedi prochain"}, None, "date illisible : rien"),
            ({"date": "2026-02-30"}, None, "date impossible : rien"),
            ({"heure": ""}, "Sam. 14/11, Salle du club", "sans heure"),
            ({"lieu": "  "}, "Sam. 14/11 à 14:00", "sans lieu"),
            ({"date": "2026-11-16", "heure": " ", "lieu": ""}, "Lun. 16/11", "lundi, sans heure ni lieu")):
        r, msgs = evt_z("ent", **corps)
        ok(r.status_code == 200 and {m_["body"] for m_ in msgs} == ({attendu} if attendu else set()),
           f"{libelle} {[m_['body'] for m_ in msgs]}")
    ok(nb("evenements", "date = ? AND auteur_id = ?", ("samedi prochain", ENT)) == 1, "date illisible : enregistré quand même")
    ok([push.quand(date(2026, 11, 16) + timedelta(days=i)) for i in range(7)] == [
        "lun. 16/11", "mar. 17/11", "mer. 18/11", "jeu. 19/11", "ven. 20/11", "sam. 21/11", "dim. 22/11"],
       "jours en français, écrits en dur")
    for corps in ({"titre": "x" * 121}, {"lieu": "x" * 121}, {"description": "x" * 2001}, {"titre": ""},
                  {"date": "x" * 21}, {"heure": "x" * 21}, {"type": "x" * 31}):
        ok(evt_z("ent", **corps)[0].status_code == 422, f"événement sans titre ou trop long : 422 {list(corps)}")
    r, _ = evt_z("ent", titre="x" * 120, lieu="y" * 120, description="z" * 2000, date="d" * 20, heure="h" * 20,
                 type="t" * 30, prevenir=False)
    ok(r.status_code == 200, "titre et lieu de 120, description de 2 000, date et heure de 20, type de 30 caractères : acceptés")
    r, msgs = evt_z("ent", heure=" 14:00  ", lieu="  Salle   du club ")
    ok(textes(msgs) == {("Nouvel événement : Match Z", "Sam. 14/11 à 14:00, Salle du club")}
       and (evenement(r.json()["id"])["heure"], evenement(r.json()["id"])["lieu"]) == ("14:00", "Salle du club"),
       "heure et lieu enregistrés sans espaces en trop")

    # --- Z2. Modification : seul un changement de date, d'heure ou de lieu prévient
    avancer(minutes=1)
    r, msgs = modifier_z("ent", E1, heure="15:00")
    ok(r.status_code == 200
       and (r.json()["heure"], r.json()["titre"], r.json()["maj_le"]) == ("15:00", "Match Z", push.horodatage()),
       f"heure modifiée, maj_le écrite {r.text}")
    ok({m_["to"] for m_ in msgs} == SUIVENT - {JYENT} and {(m_["title"], m_["body"], m_["tag"]) for m_ in msgs} == {
        ("Événement modifié : Match Z", "Désormais sam. 14/11 à 15:00, Salle du club", f"evt-{E1}")},
       "heure changée : « Événement modifié », même tag que la création")
    r, msgs = modifier_z("ent", E1, lieu="Gymnase")
    ok(textes(msgs) == {("Événement modifié : Match Z", "Désormais sam. 14/11 à 15:00, Gymnase")}, "lieu changé : envoi")
    r, msgs = modifier_z("ent", E1, titre="Match Z (coupe)", description="Venez nombreux")
    ok(r.status_code == 200 and msgs == [] and (evenement(E1)["titre"], evenement(E1)["description"]) == (
        "Match Z (coupe)", "Venez nombreux"), "titre et description seuls : enregistrés, personne n'est prévenu")
    r, msgs = modifier_z("ent", E1, date="2026-11-21", prevenir=False)
    ok(r.status_code == 200 and msgs == [] and evenement(E1)["date"] == "2026-11-21", "« prevenir: false » : rien")
    r, msgs = modifier_z("ent", E1, date="21-11-2026", heure="15:00", lieu="Gymnase")
    ok(r.status_code == 200 and msgs == [], "mêmes date (autre format), heure et lieu : rien")
    r, msgs = modifier_z("ent", E1, heure=" 15:00  ", lieu="  Gymnase ")
    ok(r.status_code == 200 and msgs == [] and (r.json()["heure"], r.json()["lieu"]) == ("15:00", "Gymnase")
       and (evenement(E1)["heure"], evenement(E1)["lieu"]) == ("15:00", "Gymnase"),
       "heure et lieu qui ne diffèrent que par des espaces : enregistrés sans espaces, rien")
    r, msgs = modifier_z("ent", E1, date="2026-11-28")
    ok(textes(msgs) == {("Événement modifié : Match Z (coupe)", "Désormais sam. 28/11 à 15:00, Gymnase")},
       "date changée : envoi, avec le nouveau titre")
    r, msgs = modifier_z("ent", E1, type="entrainement", heure="16:00")
    ok(r.status_code == 200 and msgs == [], "devenu entraînement, sans « prevenir » : rien")
    r, msgs = modifier_z("ent", E1, type="match", date="2026-11-13")
    ok(r.status_code == 200 and msgs == [], "nouvelle date passée : rien")
    r, msgs = modifier_z("ent", E1, date="2026-11-28", heure="15:00", titre=None, lieu=None)
    ok(r.status_code == 200 and (r.json()["titre"], r.json()["lieu"]) == ("Match Z (coupe)", "Gymnase") and len(msgs) == 3,
       "champs nuls : inchangés")
    for corps in ({"titre": ""}, {"titre": "x" * 121}, {"lieu": "x" * 121}, {"description": "x" * 2001},
                  {"prevenir": "peut-être"}, {"date": "x" * 21}, {"heure": "x" * 21}, {"type": "x" * 31}):
        ok(modifier_z("ent", E1, **corps)[0].status_code == 422, f"modification invalide : 422 {list(corps)}")
    ok((evenement(E1)["date"], evenement(E1)["heure"], evenement(E1)["type"]) == ("2026-11-28", "15:00", "match"),
       "modification refusée : rien de changé")

    # --- Z3. Annulation : le motif reste dans l'agenda, jamais dans la notification
    avancer(minutes=1)
    r, msgs = annuler_z("ent", E1, motif="  Salle indisponible  ")
    ok(r.status_code == 200 and (r.json()["statut"], r.json()["motif_annulation"], r.json()["maj_le"]) == (
        "annule", "Salle indisponible", push.horodatage()), f"annulation {r.text}")
    ok({m_["to"] for m_ in msgs} == SUIVENT - {JYENT} and {(m_["title"], m_["body"], m_["tag"]) for m_ in msgs} == {
        ("Événement annulé : Match Z (coupe)", "Prévu sam. 28/11 à 15:00. Motif dans l'app.", f"evt-{E1}")},
       "« Événement annulé », « Motif dans l'app. » avec un motif, même tag")
    ok("indisponible" not in json.dumps(expo.appels, ensure_ascii=False), "le motif ne part jamais chez Expo")
    e = evenement(E1)
    ok((e["statut"], e["motif_annulation"], e["maj_le"]) == ("annule", "Salle indisponible", push.horodatage()),
       "GET /evenements : statut et motif d'annulation")
    r, msgs = annuler_z("ent", E1, motif="Autre motif")
    ok(r.status_code == 409 and r.json()["detail"] == "Événement déjà annulé." and msgs == []
       and evenement(E1)["motif_annulation"] == "Salle indisponible", "deuxième annulation : 409, rien de changé")
    r, msgs = modifier_z("ent", E1, heure="18:00")
    ok(r.status_code == 409 and msgs == [] and evenement(E1)["heure"] == "15:00", "modification d'un événement annulé : 409")
    E2 = evt_z("ent", prevenir=False)[0].json()["id"]
    r, msgs = annuler_z("ent", E2, motif="   ")
    ok(r.json()["motif_annulation"] is None
       and textes(msgs) == {("Événement annulé : Match Z", "Prévu sam. 14/11 à 14:00.")},
       "sans motif : pas de « Motif dans l'app. »")
    E3 = evt_z("ent", type="entrainement")[0].json()["id"]
    ok(annuler_z("ent", E3)[1] == [], "entraînement annulé, sans « prevenir » : rien")
    E4 = evt_z("ent", type="entrainement")[0].json()["id"]
    ok(textes(annuler_z("ent", E4, prevenir=True)[1]) == {("Événement annulé : Match Z", "Prévu sam. 14/11 à 14:00.")},
       "entraînement annulé avec « prevenir » : envoi")
    E5 = evt_z("ent", prevenir=False)[0].json()["id"]
    ok(annuler_z("ent", E5, prevenir=False)[1] == [], "« prevenir: false » : rien")
    E6 = evt_z("ent", date="2026-11-13")[0].json()["id"]
    r, msgs = annuler_z("ent", E6, motif="x")
    ok(r.status_code == 200 and msgs == [], "événement passé annulé : rien")
    E7 = evt_z("ent", prevenir=False)[0].json()["id"]
    ok(annuler_z("ent", E7, motif="x" * 201)[0].status_code == 422 and evenement(E7)["statut"] == "prevu",
       "motif de plus de 200 caractères : 422")
    expo.appels.clear()
    r = post(f"/evenements/{E7}/annulation", tok("ent"))  # comme l'app sans motif : aucun corps, aucun Content-Type
    ok(r.status_code == 200 and (r.json()["statut"], r.json()["motif_annulation"]) == ("annule", None)
       and textes(expo.messages()) == {("Événement annulé : Match Z", "Prévu sam. 14/11 à 14:00.")},
       f"annulation sans corps : 200, « prevenir » selon le type {r.text}")

    # --- Z4. Droits : auteur, bureau, admin ; événement ancien sans auteur : bureau et admin ; autre club : 404
    ER = evt_z("ent", prevenir=False)[0].json()["id"]
    for method, path, corps in operations(ER):
        for qui, detail in (("ent2", "Action réservée : auteur, bureau ou admin."),
                            ("mem", "Action réservée : entraîneur.")):
            r = req(method, path, tok(qui), json=corps)
            ok(r.status_code == 403 and r.json()["detail"] == detail, f"{qui} : {method} {path} -> {r.status_code}")
    ok((evenement(ER)["statut"], evenement(ER)["heure"]) == ("prevu", "14:00"), "refus : rien de changé")
    r, msgs = modifier_z("bur", ER, heure="18:00")
    ok(r.status_code == 200 and {m_["to"] for m_ in msgs} == SUIVENT - {JYBUR},
       "le bureau modifie l'événement d'un entraîneur : prévenus, sauf qui agit")
    r, msgs = modifier_z("chef", ER, lieu="Dojo")
    ok(r.status_code == 200 and {m_["to"] for m_ in msgs} == SUIVENT, "l'admin modifie")
    sql("INSERT INTO evenements (club_id, titre, date, heure, type, lieu) VALUES (1, ?, ?, ?, ?, ?)",
        ("Ancien sans auteur", "2026-12-05", " 10:00 ", "match", "Salle  du Club "))
    ANCIEN = sql("SELECT id FROM evenements WHERE titre = ?", ("Ancien sans auteur",))[0][0]
    for method, path, corps in operations(ANCIEN):
        r = req(method, path, tok("ent"), json=corps)
        ok(r.status_code == 403, f"événement ancien sans auteur, entraîneur : {method} -> {r.status_code}")
    r, msgs = modifier_z("bur", ANCIEN, heure="10:00", lieu="Salle du Club")
    ok(r.status_code == 200 and msgs == [] and (r.json()["heure"], r.json()["lieu"]) == ("10:00", "Salle du Club"),
       "événement ancien (heure et lieu avec espaces en trop) : mêmes heure et lieu affichés, rien")
    r, msgs = modifier_z("bur", ANCIEN, heure="11:00")
    ok(r.status_code == 200 and textes(msgs) == {
        ("Événement modifié : Ancien sans auteur", "Désormais sam. 05/12 à 11:00, Salle du Club")},
       "événement ancien sans auteur : le bureau modifie")
    sql("INSERT INTO evenements (club_id, titre, date, heure, auteur_id) VALUES (?, ?, ?, ?, ?)",
        (CLUB_X2, "Événement ailleurs", "2026-12-05", "10:00", ENT))
    AILLEURS = sql("SELECT id FROM evenements WHERE titre = ?", ("Événement ailleurs",))[0][0]
    for eid in (999999, AILLEURS):
        for qui in ("ent", "bur", "chef"):
            for method, path, corps in operations(eid):
                r = req(method, path, tok(qui), json=corps)
                ok(r.status_code == 404 and r.json()["detail"] == "Événement introuvable.",
                   f"{qui} : événement inconnu ou d'un autre club, {method} -> {r.status_code}")
    ok(sql("SELECT statut, heure FROM evenements WHERE id = ?", (AILLEURS,)) == [("prevu", "10:00")],
       "événement d'un autre club : intact")
    r, msgs = annuler_z("bur", ER)
    ok(r.status_code == 200 and {m_["to"] for m_ in msgs} == SUIVENT - {JYBUR}, "le bureau annule")

    # --- Z5. Suppression : l'événement disparaît, personne n'est prévenu (pour prévenir, on annule)
    r, msgs = action_z("ent", "DELETE", f"/evenements/{E1}")
    ok(r.status_code == 200 and r.json() == {"status": "supprimé"} and msgs == [] and evenement(E1) is None,
       "l'auteur supprime son événement (annulé) : aucun envoi")
    ok(action_z("ent", "DELETE", f"/evenements/{E1}")[0].status_code == 404, "déjà supprimé : 404")
    for qui, eid in (("chef", ER), ("bur", ANCIEN), ("ent", E2)):
        r, msgs = action_z(qui, "DELETE", f"/evenements/{eid}")
        ok(r.status_code == 200 and msgs == [] and evenement(eid) is None, f"{qui} supprime l'événement {eid}")

# =====================================================================
# AA. Tâche quotidienne (POST /taches/quotidiennes) : en-tête X-Tasks-Token, reçus, ménage, idempotence
# =====================================================================
nouvelle_section()
securite.reinitialiser_limite()
for table in ("tickets_push", "appareils", "preferences_notif"):
    sql(f"DELETE FROM {table}")
VIDE = {"seances_creees": 0, "rappels_dispos": 0, "rappels_equipes": 0, "rappels_veille": 0, "rappels_agenda": 0, "rappels_entraide": 0, "anonymises": 0,
        "messages_effaces": 0, "perimes_effaces": 0, "recus": {}, "tickets_effaces": 0, "appareils_effaces": 0, "fftt_purges": 0,
        "fftt_championnat": {"equipes": 0, "rencontres": 0, "prevenus": 0, "feuilles": 0},
        "fftt_criterium": {"divisions": 0, "evenements": 0, "notifications": 0}, "fftt_points": 0, "fftt_licences": 0}


def tache(entete=None, ip=None):
    return post("/taches/quotidiennes", ip=ip, entetes=None if entete is None else {"X-Tasks-Token": entete})


with TestClient(api.app) as anon:
    # --- AA1. En-tête absent, faux ou non ASCII : 401, jamais 500 ; bon : 200, compteurs seulement ; .strip()
    for entete in (None, "", "mauvais", TASKS[:-1], TASKS + "x", TASKS.upper(), ("é" + TASKS[1:]).encode(),
                   "é".encode("latin-1")):
        r = tache(entete)
        ok(r.status_code == 401 and r.json() == {"detail": "Jeton de tâche invalide."},
           f"en-tête {entete!r} -> {r.status_code}")
    securite.reinitialiser_limite()
    r = tache(TASKS)
    ok(r.status_code == 200 and r.json() == VIDE, f"bon en-tête : compteurs aux clés exactes {r.text}")
    ok(tache(f"  {TASKS}\t").status_code == 200, "en-tête entouré d'espaces : accepté")
    os.environ["TASKS_TOKEN"] = f"  {TASKS} \n"
    ok(tache(TASKS).status_code == 200, "variable entourée d'espaces : acceptée")

    # --- AA2. Variable absente, vide ou trop courte : 503, même avec un en-tête vide
    for valeur in (None, "", " " * 40, "x" * 31):
        if valeur is None:
            os.environ.pop("TASKS_TOKEN", None)
        else:
            os.environ["TASKS_TOKEN"] = valeur
        for entete in (None, "", valeur):
            r = tache(entete)
            ok(r.status_code == 503 and r.json()["detail"] == "Tâches indisponibles : TASKS_TOKEN absente ou trop courte.",
               f"TASKS_TOKEN {valeur!r}, en-tête {entete!r} -> {r.status_code}")
    os.environ["TASKS_TOKEN"] = "x" * 32
    ok(tache("x" * 32).status_code == 200, "variable de 32 caractères : acceptée")
    os.environ["TASKS_TOKEN"] = TASKS
    ok(tache(TASKS).status_code == 200, "variable rétablie : 200")

    # --- AA3. Anti-force-brute de la connexion : 10 mauvais en-têtes depuis une adresse, puis 429
    securite.reinitialiser_limite()
    for i in range(10):
        ok(tache("faux", ip="203.0.113.60").status_code == 401, f"mauvais en-tête n°{i + 1}")
    r = tache(TASKS, ip="203.0.113.60")
    ok(r.status_code == 429 and r.json()["detail"] == "Trop de tentatives. Réessaie dans quelques minutes.",
       "11e appel de la même adresse : 429, même avec le bon en-tête")
    ok(tache(TASKS, ip="203.0.113.61").status_code == 200, "autre adresse : 200")
    securite.reinitialiser_limite()

    # --- AA4. Reçus des tickets de 15 minutes à 24 h ; tickets de plus de 24 h effacés sans lecture
    t = push.maintenant()
    AB, _ = appareil("xb", "aa-b", age=timedelta(hours=1))
    AB2, _ = appareil("xb", "aa-b2", age=timedelta(hours=1))
    AC, _ = appareil("xc", "aa-c", age=timedelta(hours=1))
    AD, _ = appareil("xd", "aa-d", age=timedelta(minutes=5))  # réenregistré après l'envoi
    sql_many("INSERT INTO tickets_push (id, appareil_id, cree_le) VALUES (?, ?, ?)",
             [(id_, app_, push.horodatage(t - age)) for id_, app_, age in (
                 ("aa-jeune", AB, timedelta(minutes=10)), ("aa-ok", AB, timedelta(minutes=20)),
                 ("aa-dnr", AC, timedelta(minutes=30)), ("aa-dnr-revenu", AD, timedelta(minutes=30)),
                 ("aa-cred", AB2, timedelta(minutes=40)), ("aa-pas-pret", AB2, timedelta(minutes=50)),
                 ("aa-ancien", AB, timedelta(hours=25)))])
    expo.recus.update({"aa-ok": {"status": "ok"}, "aa-dnr": DNR, "aa-dnr-revenu": DNR, "aa-cred": CREDENTIALS})
    expo.appels.clear()
    r, journal = journal_de(tache, TASKS)
    ok(r.status_code == 200 and r.json() == {**VIDE, "recus": {"ok": 1, "DeviceNotRegistered": 2, "InvalidCredentials": 1},
                                             "tickets_effaces": 5, "appareils_effaces": 1}, f"tâche quotidienne {r.text}")
    ok(len(expo.appels) == 1 and expo.appels[0]["url"] == push.URL_RECUS and expo.appels[0]["delai"] == (5, 15)
       and set(expo.appels[0]["corps"]["ids"]) == {"aa-ok", "aa-dnr", "aa-dnr-revenu", "aa-cred", "aa-pas-pret"},
       "une lecture : tickets de 15 minutes à 24 h seulement")
    ok(tickets_x() == {"aa-jeune", "aa-pas-pret"},
       "reçus lus : effacés ; récent et pas prêt : gardés ; plus de 24 h : effacé")
    ok(nb("appareils", "id = ?", (AC,)) == 0 and (actif(AD), actif(AB2)) == (1, 1),
       "DeviceNotRegistered : désactivé puis effacé ; réenregistré depuis : gardé ; InvalidCredentials : gardé actif")
    ok("configuration FCM" in journal and not any(x in journal + r.text for x in ("PushToken", "aa-", "registered")),
       f"journal et réponse : compteurs seuls {journal}")

    # --- AA5. Appareils inutiles : désinscrit, session coupée (mot de passe, compte désactivé), 181 jours ; 179 jours gardé
    nouveau_compte("aw", "Agathe", "Desactivee")
    A_OFF, _ = appareil("xb", "aa-off", actif=0)
    A_MDP, _ = appareil("xc", "aa-mdp", version=-1)
    A_DES, _ = appareil("aw", "aa-desactive")
    ok(patch(f"/admin/utilisateurs/{U['aw']['id']}", tok("chef"), json={"actif": False}).status_code == 200, "aw désactivé")
    A181, _ = appareil("xc", "aa-181", age=timedelta(days=181))
    A179, _ = appareil("xc", "aa-179", age=timedelta(days=179))
    sql_many("INSERT INTO tickets_push (id, appareil_id, cree_le) VALUES (?, ?, ?)",
             [(f"aa-t-{i}", a_, push.horodatage()) for i, a_ in enumerate((A_OFF, A_MDP, A_DES, A181, A179))])
    r = tache(TASKS)
    ok(r.json() == {**VIDE, "tickets_effaces": 4, "appareils_effaces": 4}, f"ménage des appareils {r.text}")
    restants = {r_[0] for r_ in sql("SELECT id FROM appareils")}
    ok(not {A_OFF, A_MDP, A_DES, A181} & restants and {A179, AB, AB2, AD} <= restants,
       "effacés : désinscrit, session coupée, compte désactivé, 181 jours ; gardé : 179 jours")
    ok(tickets_x() == {"aa-jeune", "aa-pas-pret", "aa-t-4"}, "leurs tickets : effacés")

    # --- AA6. Idempotente : un deuxième appel aussitôt ne change rien de plus
    ok(tache(TASKS).json() == VIDE, "deuxième appel aussitôt : compteurs à zéro")
    sql("DELETE FROM tickets_push")
    sql_many("INSERT INTO tickets_push (id, appareil_id, cree_le) VALUES (?, ?, ?)",
             [(f"aa-lot-{i:04}", AB, push.horodatage(t - timedelta(minutes=20))) for i in range(1001)])
    expo.appels.clear()
    r = tache(TASKS)
    ok(r.status_code == 200 and [len(a["corps"]["ids"]) for a in expo.appels] == [1000, 1] and r.json() == VIDE,
       "1 001 tickets : 2 lectures ; reçus pas prêts, tickets gardés")

    # --- Erreur imprévue : 500, la classe seulement au journal
    expo.reponses.append(ValueError("ExponentPushToken[test-secret-aa] refusé"))
    r, journal = journal_de(tache, TASKS)
    ok(r.status_code == 500 and r.json() == {"detail": "Échec de la tâche quotidienne."}, f"erreur imprévue : 500 {r.text}")
    ok("[notif] échec de la tâche quotidienne : ValueError" in journal and "secret" not in journal + r.text,
       f"journal : la classe de l'erreur, jamais son message {journal}")
    ok(tache(TASKS).status_code == 200 and nb("tickets_push") == 1001, "appel suivant : 200, rien de perdu")

# --- AA7. Fin du lot 3 : horloge, variables, compteurs et tables rétablis
for table in ("tickets_push", "appareils", "preferences_notif"):
    sql(f"DELETE FROM {table}")
os.environ["TASKS_TOKEN"] = TASKS
securite.reinitialiser_limite()

push.maintenant = heure_reelle
push.reinitialiser()
expo.vider()

# =====================================================================
# AB. Lot 4 : entraînements et présences. Heure de Paris réglable (lundi 16/11/2026 à 10 h) ; comptes, joueurs,
#     groupes et créneaux inventés. Les séances des sections précédentes sont effacées.
# =====================================================================
import routers.seances as rseances  # noqa: E402

PARIS = entrainements.PARIS
H4 = [datetime(2026, 11, 16, 10, 0, tzinfo=PARIS)]
heure_ent = entrainements.maintenant
entrainements.maintenant = lambda: H4[0]
entrainements._genere.clear()
for table in ("presences", "seances", "tickets_push", "appareils", "preferences_notif"):
    sql(f"DELETE FROM {table}")
push.reinitialiser()
expo.vider()
securite.reinitialiser_limite()
FENETRE = "Le pointage ouvre 30 min avant la séance et ferme 2 h après son début."


def horloge(jour, h=10, mi=0):
    H4[0] = datetime.combine(date.fromisoformat(jour), datetime.min.time()).replace(hour=h, minute=mi, tzinfo=PARIS)


def joueur_s(prenom, nom="SEANCE", categorie="S", actif=1):
    conn_ = database.get_db_connection()
    try:
        jid = database.insert(conn_.cursor(), "INSERT INTO joueurs (club_id, nom, prenom, points, categorie, "
                              "type_licence, actif) VALUES (1, ?, ?, 500, ?, 'competition', ?)", (nom, prenom, categorie, actif))
        conn_.commit()
    finally:
        conn_.close()
    return jid


def lier(qui, jid, lien):
    sql("INSERT INTO utilisateur_joueurs (utilisateur_id, joueur_id, lien, statut) VALUES (?, ?, ?, 'valide')",
        (U[qui]["id"], jid, lien))


def seance_de(creneau_id, jour):
    return sql("SELECT id FROM seances WHERE creneau_id = ? AND date = ?", (creneau_id, jour))[0][0]


def pointer4(qui, sid, jid, statut="present", **kw):
    return post(f"/seances/{sid}/presences", tok(qui), json={"joueur_id": jid, "statut": statut, **kw})


def envoi4(qui, method, path, corps=None):
    expo.appels.clear()
    r_ = req(method, path, tok(qui), json=corps)
    return r_, expo.messages()


def statut4(sid, jid):
    r_ = sql("SELECT statut, motif, motif_texte, par_encadrement FROM presences WHERE seance_id = ? AND joueur_id = ?",
             (sid, jid))
    return r_[0] if r_ else None


def tache4():
    return post("/taches/quotidiennes", entetes={"X-Tasks-Token": TASKS})


J1, J2 = joueur_s("Jade", "PETIT", "M1"), joueur_s("Jules", "PETIT", "B2")
A1, A2, A3 = joueur_s("Adam"), joueur_s("Alice", "DUPONT"), joueur_s("Alice", "SIMON")
A4, OFF = joueur_s("Arthur"), joueur_s("Inactif", actif=0)

with TestClient(api.app) as anon:
    for cle, prenom in (("pa4", "Pascal"), ("ad4", "Adam"), ("au4", "Aurore")):
        nouveau_compte(cle, prenom, "Quatre")
    nouveau_compte("co4", "Coralie", "Coach", "entraineur")
    lier("pa4", J1, "enfant")
    lier("pa4", J2, "enfant")
    lier("ad4", A1, "moi")

    # --- AB1. Groupes : bureau seulement, nom unique, joueurs actifs du club
    for qui in ("mem", "ent"):
        r = post("/groupes", tok(qui), json={"nom": "Pirates"})
        ok(r.status_code == 403 and r.json()["detail"].startswith("Action réservée"), f"{qui} : groupe refusé {r.status_code}")
    r = post("/groupes", tok("bur"), json={"nom": "  Jeunes "})
    ok(r.status_code == 200 and r.json()["nom"] == "Jeunes", f"bureau crée un groupe {r.text}")
    GJ = r.json()["id"]
    GA = post("/groupes", tok("bur"), json={"nom": "Adultes"}).json()["id"]
    ok(post("/groupes", tok("chef"), json={"nom": "JEUNES"}).status_code == 409, "nom déjà pris (casse ignorée)")
    ok(post("/groupes", tok("bur"), json={"nom": ""}).status_code == 422, "nom vide")
    ok(patch(f"/groupes/{GA}", tok("bur"), json={"nom": "jeunes"}).status_code == 409, "renommage vers un nom pris")
    ok(patch(f"/groupes/{GA}", tok("bur"), json={"nom": "Adultes compétition"}).json()["nom"] == "Adultes compétition",
       "groupe renommé")
    ok(patch("/groupes/999999", tok("bur"), json={"nom": "X"}).status_code == 404, "groupe introuvable")
    r = req("PUT", f"/groupes/{GJ}/joueurs", tok("bur"), json={"joueur_ids": [J1, J2, OFF]})
    ok(r.status_code == 404 and r.json()["detail"] == "Licencié introuvable.", "joueur inactif refusé")
    ok(req("PUT", f"/groupes/{GJ}/joueurs", tok("bur"), json={"joueur_ids": [J1, 999999]}).status_code == 404,
       "joueur inconnu refusé")
    ok(sql("SELECT COUNT(*) FROM joueur_groupes") == [(0,)], "refus : rien d'enregistré")
    ok(req("PUT", f"/groupes/{GJ}/joueurs", tok("ent"), json={"joueur_ids": [J1]}).status_code == 403,
       "entraîneur : composition des groupes refusée")
    r = req("PUT", f"/groupes/{GJ}/joueurs", tok("bur"), json={"joueur_ids": [J2, J1, J1]})
    ok(r.status_code == 200 and r.json() == {"id": GJ, "joueurs": sorted([J1, J2])}, f"joueurs du groupe {r.text}")
    ok(req("PUT", f"/groupes/{GA}/joueurs", tok("bur"), json={"joueur_ids": [A1, A2, A3]}).status_code == 200,
       "groupe adultes")
    ok(sql("SELECT DISTINCT depuis FROM joueur_groupes") == [("2026-11-16",)], "entrée dans le groupe : aujourd'hui (Paris)")

    # --- AB2. Créneaux : bureau, horaires valides, entraîneur de l'encadrement ; séances des 8 semaines suivantes
    r = get("/entraineurs", tok("bur"))
    ok(r.status_code == 200 and {U[q]["id"] for q in ("ent", "bur", "chef", "co4")} <= {x["id"] for x in r.json()}
       and U["mem"]["id"] not in {x["id"] for x in r.json()} and set(r.json()[0]) == {"id", "prenom", "nom", "role"},
       "liste des entraîneurs possibles")
    ok(get("/entraineurs", tok("ent")).status_code == 403, "liste des entraîneurs : bureau")
    CR = {"groupe_id": GJ, "jour_semaine": 1, "heure_debut": "18:00", "heure_fin": "19:30", "lieu": " Salle  G ",
          "entraineur_id": U["co4"]["id"]}
    for corps, code in (({"heure_debut": "25:00"}, 422), ({"heure_fin": "8:00"}, 422), ({"jour_semaine": 7}, 422),
                        ({"heure_fin": "18:00"}, 400), ({"entraineur_id": U["mem"]["id"]}, 400),
                        ({"groupe_id": 999999}, 404), ({"saison": "2026"}, 422)):
        ok(post("/creneaux", tok("bur"), json={**CR, **corps}).status_code == code, f"créneau invalide {corps} -> {code}")
    ok(post("/creneaux", tok("ent"), json=CR).status_code == 403, "créneau : bureau")
    r = post("/creneaux", tok("bur"), json=CR)
    ok(r.status_code == 200 and r.json()["seances_creees"] == 8 and r.json()["saison"] == "2026-2027"
       and r.json()["lieu"] == "Salle G", f"créneau du mardi : 8 séances, saison en cours, lieu nettoyé {r.text}")
    CJ = r.json()["id"]
    CA = post("/creneaux", tok("bur"), json={**CR, "groupe_id": GA, "heure_debut": "20:00", "heure_fin": "22:00",
                                             "entraineur_id": None}).json()["id"]
    r = post("/creneaux", tok("bur"), json={**CR, "groupe_id": GA, "jour_semaine": 4, "heure_debut": "20:00",
                                            "heure_fin": "22:00"})
    CV = r.json()["id"]
    ok(r.json()["seances_creees"] == 8, "créneau du vendredi : 8 séances")
    ok([d for (d,) in sql("SELECT date FROM seances WHERE creneau_id = ? ORDER BY date", (CJ,))]
       == ["2026-11-17", "2026-11-24", "2026-12-01", "2026-12-08", "2026-12-15", "2026-12-22", "2026-12-29", "2027-01-05"],
       "mardis du 17/11 au 05/01 (8 semaines)")
    ok(sql("SELECT groupe_id, heure_debut, heure_fin, lieu, statut, maj_le FROM seances WHERE creneau_id = ? AND "
           "date = '2026-11-17'", (CJ,)) == [(GJ, "18:00", "19:30", "Salle G", "prevue", None)], "séance générée : copie du créneau")
    r = post("/creneaux", tok("bur"), json={**CR, "saison": "2025-2026"})
    ok(r.status_code == 200 and r.json()["seances_creees"] == 0, "créneau d'une saison finie : aucune séance")
    ok(req("DELETE", f"/creneaux/{r.json()['id']}", tok("bur")).status_code == 200
       and sql("SELECT COUNT(*) FROM creneaux WHERE id = ?", (r.json()["id"],)) == [(0,)], "créneau sans séance : effacé")
    conn = database.get_db_connection()
    ok(entrainements.generer(conn.cursor(), 1) == 0, "génération rejouée : rien de plus")
    conn.close()
    ok(tache4().json()["seances_creees"] == 0, "tâche quotidienne : aucune séance manquante")

    g = {x["id"]: x for x in get("/groupes", tok("pa4")).json()}
    ok("joueurs" not in g[GJ] and g[GJ]["mien"] and not g[GA]["mien"] and g[GJ]["nb_joueurs"] == 2,
       f"GET /groupes (parent) : sans la liste des joueurs, « mien » {g[GJ]}")
    ok(g[GJ]["creneaux"] == [{"id": CJ, "jour_semaine": 1, "heure_debut": "18:00", "heure_fin": "19:30", "lieu": "Salle G",
                              "entraineur_id": U["co4"]["id"], "saison": "2026-2027", "entraineur": "Coralie C."}],
       f"créneau affiché avec l'entraîneur « Prénom N. » {g[GJ]['creneaux']}")
    ok({x["id"]: x["joueurs"] for x in get("/groupes", tok("ent")).json()}[GJ] == sorted([J1, J2]),
       "encadrement : liste des joueurs")

    # --- AB3. Listes : le membre voit les séances de ses joueurs, l'encadrement toutes
    S1, S2 = seance_de(CJ, "2026-11-17"), seance_de(CJ, "2026-11-24")
    SA1 = seance_de(CA, "2026-11-17")
    r = get("/seances", tok("pa4")).json()
    ok(r["inscrit"] and [s["date"] for s in r["seances"]] == ["2026-11-17", "2026-11-24", "2026-12-01", "2026-12-08"],
       f"parent : mardis des Jeunes sur 4 semaines {[s['date'] for s in r['seances']]}")
    s = r["seances"][0]
    ok(set(s) == {"id", "date", "heure_debut", "heure_fin", "lieu", "titre", "groupe_id", "groupe", "creneau_id", "statut",
                  "motif_annulation", "ouvre", "ferme", "mes", "nb_presents", "viennent", "programme"},
       f"forme d'une séance (membre) {sorted(s)}")
    ok((s["ouvre"], s["ferme"], s["groupe"]) == ("2026-11-17T17:30:00+01:00", "2026-11-17T20:00:00+01:00", "Jeunes"),
       "fenêtre de pointage : 30 min avant, 2 h après, heure de Paris")
    ok([(m["prenom"], m["statut"]) for m in s["mes"]] == [("Jade", None), ("Jules", None)], "ses deux enfants, sans réponse")
    ok(len(get("/seances", tok("ad4")).json()["seances"]) == 8, "adulte : mardis et vendredis")
    ok(get("/seances", tok("au4")).json() == {"seances": [], "inscrit": False}, "compte sans joueur : rien")
    r = get("/seances", tok("ent")).json()
    ok(len(r["seances"]) == 12 and r["seances"][0]["nb_attendus"] in (2, 3) and "nb_prevenus" in r["seances"][0],
       "encadrement : toutes les séances, compteurs")
    ok(len(get("/seances?du=2026-12-01&au=2026-12-01", tok("ent")).json()["seances"]) == 2, "filtre du / au")
    for q in ("du=2026-12-02&au=2026-12-01", "du=2026-01-01&au=2026-12-31"):
        ok(get(f"/seances?{q}", tok("ent")).status_code == 400, f"période invalide {q}")

    # --- AB4. Absence prévenue avant la séance ; « Je suis là » de 30 min avant à 2 h après le début
    r = pointer4("pa4", S1, J1)
    ok(r.status_code == 403 and r.json()["detail"] == FENETRE, "lundi : présence refusée (hors fenêtre)")
    r = pointer4("pa4", S1, J1, "absent_prevenu")
    ok(r.status_code == 400 and r.json()["detail"] == "Indique le motif de l'absence.", "absence sans motif")
    ok(pointer4("pa4", S1, J1, "absent_prevenu", motif="autre", motif_texte="  ").status_code == 400, "« autre » sans précision")
    for corps in ({"statut": "excuse"}, {"statut": "absent_prevenu", "motif": "vacances"},
                  {"statut": "absent_prevenu", "motif": "autre", "motif_texte": "x" * 201}):
        ok(post(f"/seances/{S1}/presences", tok("pa4"), json={"joueur_id": J1, **corps}).status_code == 422, f"invalide {corps}")
    r = pointer4("pa4", S1, J1, "absent_prevenu", motif="malade", motif_texte="ignoré")
    ok(r.status_code == 200 and r.json() == {"seance_id": S1, "joueur_id": J1, "statut": "absent_prevenu", "motif": "malade",
                                             "motif_texte": None, "par_encadrement": False}, f"absence prévenue {r.text}")
    r = pointer4("pa4", S1, J2, "absent_prevenu", motif="blessure")
    ok(r.json()["statut"] == "blesse" and statut4(S1, J2) == ("blesse", "blessure", None, 0), "motif blessure : statut « blessé »")
    ok(pointer4("pa4", S2, J1, "absent_prevenu", motif="autre", motif_texte=" Sortie  scolaire ").json()["motif_texte"]
       == "Sortie scolaire", "motif « autre » précisé")
    for qui, jid in (("ad4", J1), ("pa4", A1), ("au4", J1)):
        r = pointer4(qui, S1, jid, "absent_prevenu", motif="malade")
        ok(r.status_code == 403 and r.json()["detail"] == "Tu ne peux pointer que pour toi ou tes enfants rattachés.",
           f"{qui} pour {jid} : refusé")
    r = pointer4("pa4", SA1, J1, "absent_prevenu", motif="malade")
    ok(r.status_code == 403 and r.json()["detail"] == "Cette séance n'est pas celle de son groupe.", "autre groupe : refusé")
    ok(pointer4("pa4", 999999, J1).status_code == 404, "séance introuvable")
    r = pointer4("pa4", S1, J1, "absent")
    ok(r.status_code == 403 and r.json()["detail"] == "Seul l'encadrement note une absence non prévenue.", "membre : « absent »")

    horloge("2026-11-17", 17, 29)
    ok(pointer4("pa4", S1, J1).json()["detail"] == FENETRE, "17 h 29 : trop tôt")
    horloge("2026-11-17", 17, 30)
    r = pointer4("pa4", S1, J1)
    ok(r.status_code == 200 and statut4(S1, J1) == ("present", None, None, 0), "17 h 30 : présent (remplace son absence)")
    horloge("2026-11-17", 18, 0)
    ok(pointer4("pa4", S2, J2, "absent_prevenu", motif="malade").status_code == 200, "absence pour la semaine suivante")
    r = pointer4("pa4", S1, J2, "absent_prevenu", motif="malade")
    ok(r.status_code == 403 and r.json()["detail"] == "Une absence se signale avant le début de la séance.",
       "18 h : absence trop tard")
    r = pointer4("ent", S1, J2, "absent")
    ok(r.status_code == 200 and r.json()["par_encadrement"] is True, "entraîneur corrige : absent")
    r = pointer4("pa4", S1, J2)
    ok(r.status_code == 409 and r.json()["detail"] == "Ce pointage a déjà été corrigé par l'encadrement.",
       "membre : correction de l'encadrement non écrasée")
    ok(req("DELETE", f"/seances/{S1}/presences/{J2}", tok("pa4")).status_code == 409, "membre : ne l'efface pas non plus")
    ok(statut4(S1, J2)[0] == "absent", "correction conservée")
    ok(req("DELETE", f"/seances/{S1}/presences/{J1}", tok("pa4")).status_code == 200 and statut4(S1, J1) is None,
       "membre : annule son pointage pendant la fenêtre")
    horloge("2026-11-17", 20, 0)
    ok(pointer4("pa4", S1, J1).status_code == 200, "20 h : dernier moment (2 h après le début)")
    horloge("2026-11-17", 20, 1)
    ok(pointer4("pa4", S1, J1).json()["detail"] == FENETRE, "20 h 01 : fermé")
    r = req("DELETE", f"/seances/{S1}/presences/{J1}", tok("pa4"))
    ok(r.status_code == 403 and r.json()["detail"] == "Le pointage de cette séance est fermé.", "effacement fermé")
    ok(pointer4("ent", S1, A2).status_code == 200, "entraîneur : joueur d'un autre groupe (venu en plus)")
    ok(pointer4("ent", S1, OFF).status_code == 404 and pointer4("ent", S1, 999999).status_code == 404,
       "joueur inactif ou inconnu : 404")
    for jid in (A1, A2, A3):
        ok(pointer4("ent", SA1, jid).status_code == 200, "adultes : présents")

    # --- AB5. Détail : prénoms des présents pour les membres, effectif complet pour l'encadrement
    r = get(f"/seances/{S1}", tok("pa4")).json()
    ok(r["presents"] == ["Alice", "Jade"] and "effectif" not in r and "notes" not in r,
       f"parent : prénoms des présents, ni absences ni notes {r}")
    ok([(m["prenom"], m["statut"], m["par_encadrement"]) for m in r["mes"]] == [("Jade", "present", False),
                                                                                 ("Jules", "absent", True)],
       "parent : ses enfants, statut et correction")
    ok(get(f"/seances/{SA1}", tok("ad4")).json()["presents"] == ["Adam", "Alice D.", "Alice S."],
       "deux prénoms identiques : initiale du nom")
    for qui in ("ad4", "au4"):
        ok(get(f"/seances/{S1}", tok(qui)).status_code == 404, f"{qui} : séance d'un autre groupe introuvable")
    r = get(f"/seances/{S1}", tok("ent")).json()
    eff = {x["joueur_id"]: x for x in r["effectif"]}
    ok(set(eff) == {J1, J2, A2} and eff[A2]["attendu"] is False and eff[J1]["attendu"] is True and r["notes"] is None,
       "encadrement : joueurs du groupe et joueur venu en plus")
    ok(set(eff[J2]) == {"joueur_id", "prenom", "nom", "categorie", "attendu", "statut", "motif", "motif_texte",
                        "par_encadrement", "vient"}, f"forme de l'effectif {sorted(eff[J2])}")
    r = get(f"/seances/{S2}", tok("ent")).json()
    ok({x["joueur_id"]: (x["statut"], x["motif"], x["motif_texte"]) for x in r["effectif"]}
       == {J1: ("absent_prevenu", "autre", "Sortie scolaire"), J2: ("absent_prevenu", "malade", None)},
       "encadrement : motifs des absences prévenues")
    ok(patch(f"/seances/{S1}", tok("pa4"), json={"notes": "x"}).status_code == 403, "notes : encadrement")
    r = patch(f"/seances/{S1}", tok("ent"), json={"notes": "  Service court, remise  "})
    ok(r.status_code == 200 and r.json()["notes"] == "Service court, remise", f"notes de séance {r.text}")
    ok(sql("SELECT COUNT(*) FROM seances WHERE id = ? AND maj_le IS NOT NULL", (S1,)) == [(1,)], "séance retouchée (maj_le)")
    ok(patch(f"/seances/{S1}", tok("ent"), json={"heure_fin": "17:00"}).status_code == 400, "fin avant le début")
    ok("notes" not in get(f"/seances/{S1}", tok("pa4")).json(), "notes invisibles des membres")

    # --- AB6. Annulation et rétablissement : seuls les comptes du groupe sont prévenus, sauf qui agit
    _, DPA = appareil("pa4", "s-pa4")
    _, DAD = appareil("ad4", "s-ad4")
    appareil("au4", "s-au4")
    _, DCO = appareil("co4", "s-co4")
    ok(post(f"/seances/{S2}/annulation", tok("pa4"), json={}).status_code == 403, "annulation : encadrement")
    r, msgs = envoi4("co4", "POST", f"/seances/{S2}/annulation", {"motif": " Salle prise "})
    ok(r.status_code == 200 and r.json()["statut"] == "annulee" and r.json()["motif_annulation"] == "Salle prise",
       f"séance annulée {r.text}")
    ok([m["to"] for m in msgs] == [DPA], f"prévenu : le parent du groupe seulement {[m['to'] for m in msgs]}")
    m = msgs[0]
    ok((m["title"], m["body"], m["tag"], m["data"], m["channelId"]) == (
        "Entraînement annulé : Jeunes", "Prévu mar. 24/11 à 18:00. Motif dans l'app.", f"seance-{S2}",
        {"lien": f"/seance/{S2}", "categorie": "entrainements"}, "entrainements"), f"notification d'annulation {m}")
    ok(envoi4("co4", "POST", f"/seances/{S2}/annulation", {})[0].status_code == 409, "déjà annulée")
    r = pointer4("pa4", S2, J1, "absent_prevenu", motif="malade")
    ok(r.status_code == 409 and r.json()["detail"] == "Séance annulée.", "pointage d'une séance annulée")
    pref("pa4", "entrainements", 0)
    r, msgs = envoi4("co4", "POST", f"/seances/{S2}/retablissement", {})
    ok(r.status_code == 200 and r.json()["statut"] == "prevue" and msgs == [], "catégorie coupée : aucun envoi")
    pref("pa4", "entrainements", 1)
    ok(envoi4("co4", "POST", f"/seances/{S2}/retablissement")[0].status_code == 409, "pas annulée : 409")
    envoi4("co4", "POST", f"/seances/{S2}/annulation", {"prevenir": False})
    r, msgs = envoi4("co4", "POST", f"/seances/{S2}/retablissement")
    ok([(m["to"], m["title"], m["body"]) for m in msgs] == [(DPA, "Entraînement maintenu : Jeunes", "Mar. 24/11 à 18:00, Salle G")],
       f"rétablie : prévenu {msgs}")
    r, msgs = envoi4("ent", "POST", f"/seances/{S1}/annulation", {})
    ok(r.status_code == 200 and msgs == [], "séance passée annulée : personne n'est prévenu")
    envoi4("ent", "POST", f"/seances/{S1}/retablissement", {"prevenir": False})
    ok(get(f"/seances/{S1}", tok("ent")).json()["statut"] == "prevue", "séance passée rétablie")

    # --- AB7. Séance ponctuelle (ouverte à tout le club sans groupe) ; heure d'été
    ok(post("/seances", tok("pa4"), json={"date": "2026-11-21", "heure_debut": "10:00"}).status_code == 403,
       "séance ponctuelle : encadrement")
    r = post("/seances", tok("ent"), json={"date": "2026-11-21", "heure_debut": "10:00", "heure_fin": "16:00",
                                           "titre": "Stage", "lieu": "Salle G"})
    ok(r.status_code == 200 and r.json()["groupe_id"] is None and r.json()["titre"] == "Stage", f"stage {r.text}")
    ST = r.json()["id"]
    ok(ST in {s["id"] for s in get("/seances", tok("pa4")).json()["seances"]}
       and ST in {s["id"] for s in get("/seances", tok("ad4")).json()["seances"]}
       and get("/seances", tok("au4")).json()["seances"] == [], "séance sans groupe : visible de tous ceux qui ont un joueur")
    horloge("2026-11-21", 9, 45)
    ok(pointer4("pa4", ST, J1).status_code == 200 and pointer4("ad4", ST, A1).status_code == 200,
       "séance sans groupe : chacun pointe ses joueurs")
    ok(get(f"/seances/{ST}", tok("ad4")).json()["presents"] == ["Adam", "Jade"], "présents du stage")
    r = post("/seances", tok("ent"), json={"date": "2027-04-06", "heure_debut": "18:00", "groupe_id": GJ})
    ok(r.json()["ouvre"] == "2027-04-06T17:30:00+02:00", "heure d'été : décalage +02:00")
    ok(req("DELETE", f"/seances/{S1}", tok("ent")).status_code == 409, "séance d'un créneau : on l'annule")
    ok(req("DELETE", f"/seances/{r.json()['id']}", tok("pa4")).status_code == 403, "suppression : encadrement")
    ok(req("DELETE", f"/seances/{r.json()['id']}", tok("ent")).status_code == 200, "séance ponctuelle supprimée")
    ok(post("/seances", tok("ent"), json={"date": "2026-11-21", "heure_debut": "10:00", "groupe_id": 999999}).status_code
       == 404, "groupe inconnu")
    req("PUT", f"/groupes/{GA}/joueurs", tok("bur"), json={"joueur_ids": [A1, A2, A3, A4]})
    ok(sql("SELECT depuis FROM joueur_groupes WHERE joueur_id = ?", (A4,)) == [("2026-11-21",)], "arrivée le 21/11")
    avant = sql("SELECT COUNT(*) FROM seances")[0][0]
    r = tache4()
    ok(r.json()["seances_creees"] == sql("SELECT COUNT(*) FROM seances")[0][0] - avant > 0
       and sql("SELECT MAX(date) FROM seances WHERE creneau_id IS NOT NULL") == [("2027-01-15",)],
       f"tâche quotidienne : séances jusqu'à 8 semaines {r.text}")

    # --- AB8. Fermetures : bureau ; séances des créneaux annulées (pas les ponctuelles), prévenus les groupes
    FV = {"du": "2026-12-19", "au": "2027-01-03", "motif": "Vacances de Noël"}
    ok(post("/fermetures", tok("ent"), json=FV).status_code == 403, "fermeture : bureau")
    for corps, code in (({"au": "2026-12-18"}, 400), ({"au": "2028-01-01"}, 400), ({"motif": " "}, 422),
                        ({"groupe_id": 999999}, 404), ({"du": "19/12/2026"}, 422)):
        ok(post("/fermetures", tok("bur"), json={**FV, **corps}).status_code == code, f"fermeture invalide {corps}")
    STAGE = post("/seances", tok("ent"), json={"date": "2026-12-28", "heure_debut": "10:00", "titre": "Stage"}).json()["id"]
    r, msgs = envoi4("bur", "POST", "/fermetures", FV)
    ok(r.status_code == 200 and r.json()["seances_annulees"] == 6, f"6 séances annulées {r.text}")
    FN = r.json()["id"]
    ok(sorted(m["to"] for m in msgs) == sorted([DPA, DAD, DCO]), "prévenus : les comptes des joueurs des groupes et l'entraîneur du créneau")
    ok((msgs[0]["title"], msgs[0]["body"], msgs[0]["data"]["lien"]) == (
        "Pas d'entraînement : Vacances de Noël", "Du sam. 19/12 au dim. 03/01", "/seances"), f"texte {msgs[0]}")
    ok(sql("SELECT statut FROM seances WHERE id = ?", (STAGE,)) == [("prevue",)], "stage pendant les vacances : maintenu")
    ok(sql("SELECT statut, motif_annulation FROM seances WHERE creneau_id = ? AND date = '2026-12-22'", (CJ,))
       == [("annulee", "Vacances de Noël")], "séance du 22/12 annulée avec le motif")
    r, msgs = envoi4("bur", "POST", "/fermetures", {"du": "2026-12-29", "au": "2027-01-19", "groupe_id": GJ,
                                                    "motif": "Salle indisponible"})
    FJ = r.json()["id"]
    ok(r.json()["groupe"] == "Jeunes" and sorted(m["to"] for m in msgs) == sorted([DPA, DCO]) and msgs[0]["body"].endswith(", Jeunes"),
       f"fermeture d'un groupe : ses comptes et son entraîneur seulement {msgs}")
    ok([f["id"] for f in get("/fermetures", tok("mem")).json()] == [FN, FJ], "GET /fermetures (membre)")
    horloge("2026-11-24", 10)
    ok(tache4().status_code == 200, "tâche du 24/11")
    ok(sql("SELECT statut, motif_annulation FROM seances WHERE creneau_id = ? AND date = '2027-01-19'", (CJ,))
       == [("annulee", "Salle indisponible")], "séance générée dans une fermeture : née annulée")
    ok(req("DELETE", f"/fermetures/{FN}", tok("bur")).status_code == 200, "fermeture supprimée")
    ok(sql("SELECT date, statut FROM seances WHERE creneau_id = ? AND date IN ('2026-12-22', '2026-12-29') ORDER BY date",
           (CJ,)) == [("2026-12-22", "prevue"), ("2026-12-29", "annulee")],
       "séances rouvertes, sauf celle couverte par une autre fermeture")
    ok(req("DELETE", f"/fermetures/{FN}", tok("bur")).status_code == 404, "fermeture déjà supprimée")

    # --- AB9. Modification d'un créneau : séances à venir jamais retouchées seulement
    S3, S4 = seance_de(CJ, "2026-12-01"), seance_de(CJ, "2026-12-08")
    patch(f"/seances/{S3}", tok("ent"), json={"notes": "Préparer le tournoi"})
    pointer4("pa4", S4, J1, "absent_prevenu", motif="malade")
    r = patch(f"/creneaux/{CJ}", tok("bur"), json={"heure_debut": "18:15", "lieu": None})
    ok(r.status_code == 200 and r.json()["heure_debut"] == "18:15" and r.json()["lieu"] is None, f"créneau modifié {r.text}")
    ok(sql("SELECT date, heure_debut, lieu FROM seances WHERE creneau_id = ? AND date IN ('2026-11-24', '2026-12-01', "
           "'2026-12-08') ORDER BY date", (CJ,))
       == [("2026-11-24", "18:00", "Salle G"), ("2026-12-01", "18:00", "Salle G"), ("2026-12-08", "18:15", None)],
       "même jour : aujourd'hui et la séance retouchée inchangées, les suivantes mises à jour")
    ok(statut4(S4, J1)[0] == "absent_prevenu", "absence prévenue gardée")
    ok(patch(f"/creneaux/{CJ}", tok("bur"), json={"heure_fin": "18:00"}).status_code == 400, "fin avant le début")
    ok(patch(f"/creneaux/{CJ}", tok("bur"), json={"groupe_id": None}).status_code == 400, "groupe obligatoire")
    ok(patch(f"/creneaux/{CJ}", tok("ent"), json={"lieu": "X"}).status_code == 403, "modification : bureau")
    ok(patch(f"/creneaux/{CJ}", tok("bur"), json={"jour_semaine": 2}).status_code == 200, "créneau déplacé au mercredi")
    jours = [d for (d,) in sql("SELECT date FROM seances WHERE creneau_id = ? AND date > '2026-11-24' ORDER BY date", (CJ,))]
    ok(jours[:3] == ["2026-11-25", "2026-12-01", "2026-12-02"] and "2026-12-08" not in jours,
       f"mardis effacés (sauf la séance retouchée), mercredis créés {jours[:4]}")
    ok(sql("SELECT COUNT(*) FROM presences WHERE seance_id = ?", (S4,)) == [(0,)], "absences des séances effacées : effacées")
    ok(req("DELETE", f"/creneaux/{CJ}", tok("bur")).status_code == 200, "créneau supprimé")
    ok(sql("SELECT actif FROM creneaux WHERE id = ?", (CJ,)) == [(0,)]
       and sql("SELECT COUNT(*) FROM seances WHERE creneau_id = ? AND date > '2026-11-24' AND maj_le IS NULL", (CJ,))
       == [(0,)] and sql("SELECT COUNT(*) FROM seances WHERE id IN (?, ?, ?)", (S1, S2, S3)) == [(3,)],
       "créneau gardé désactivé (il a des séances) ; séances à venir effacées ; passées et retouchées gardées")
    ok(all(c["id"] != CJ for x in get("/groupes", tok("mem")).json() for c in x["creneaux"]), "créneau désactivé : plus affiché")

    # --- AB10. Statistiques : séances commencées de ses groupes, appel fait, blessé hors du taux
    horloge("2026-11-28", 12)
    SV1, SV2, SA2 = seance_de(CV, "2026-11-20"), seance_de(CV, "2026-11-27"), seance_de(CA, "2026-11-24")
    for sid, jid, statut, motif in ((SA1, A3, "absent", None), (SV1, A1, "present", None),
                                    (SV1, A2, "absent_prevenu", "malade"), (SA2, A1, "blesse", None),
                                    (SA2, A2, "present", None), (SA2, A3, "present", None), (SA2, A4, "present", None),
                                    (SA2, J1, "present", None), (SV2, A3, "absent_prevenu", "indisponible")):
        ok(pointer4("ent", sid, jid, statut, **({"motif": motif} if motif else {})).status_code == 200, f"pointage {sid} {jid}")
    r = get(f"/stats/presences?groupe_id={GA}", tok("ent"))
    ok(r.status_code == 200, f"stats {r.text}")
    b = r.json()
    st = {x["joueur_id"]: x for x in b["joueurs"]}
    ok((b["du"], b["au"], b["seances"], b["pourcentage"]) == ("2026-07-01", "2026-11-28", 3, 67),
       f"saison : 3 séances comptées (le 27/11 sans appel exclu), 6 présences sur 9 {b['seances']} {b['pourcentage']}")
    ok({j: (x["seances"], x["present"], x["blesse"], x["sans_reponse"], x["pourcentage"]) for j, x in st.items()} == {
        A1: (3, 2, 1, 0, 100), A2: (3, 2, 0, 0, 67), A3: (3, 1, 0, 1, 33), A4: (1, 1, 0, 0, 100)},
       f"par joueur : blessé hors du taux, sans réponse compté, arrivée en cours de route {st}")
    ok(set(st[A1]) == {"joueur_id", "nom", "prenom", "categorie", "groupes", "seances", "present", "absent_prevenu", "absent",
                       "blesse", "sans_reponse", "pourcentage", "pourcentage_30j"} and st[A1]["groupes"] == ["Adultes compétition"],
       "forme d'une ligne")
    ok([x["joueur_id"] for x in b["joueurs"]] == [A1, A4, A2, A3], "tri : meilleur taux d'abord")
    ok(b["mois"] == [{"mois": "2026-11", "seances": 3, "pourcentage": 67}]
       and b["groupes"] == [{"groupe_id": GA, "nom": "Adultes compétition", "seances": 3, "pourcentage": 67}]
       and b["motifs"] == {"malade": 1, "blessure": 1}, f"par mois, par groupe, motifs {b['mois']} {b['motifs']}")
    ok(J1 not in st, "venu à une séance d'un autre groupe : pas compté dans ce groupe")
    tout = get("/stats/presences", tok("ent")).json()
    ok({x["joueur_id"] for x in tout["joueurs"]} >= {J1, J2, A1} and {g_["groupe_id"] for g_ in tout["groupes"]} == {GJ, GA},
       "tous les groupes")
    ok(get("/stats/presences?periode=30j", tok("ent")).json()["du"] == "2026-10-29", "période 30 jours")
    ok(get("/stats/presences?periode=annee", tok("ent")).status_code == 422, "période inconnue")
    ok(get("/stats/presences?groupe_id=999999", tok("ent")).status_code == 404, "groupe inconnu")
    ok(get("/stats/presences", tok("pa4")).status_code == 403, "stats détaillées : encadrement")
    fa = get(f"/joueurs/{A2}", tok("au4")).json()
    ok(fa["assiduite"] == {"total": 3, "present": 2, "pourcentage": 67}, f"fiche : assiduité de la saison {fa['assiduite']}")
    ok(get(f"/joueurs/{A1}", tok("au4")).json()["assiduite"] == {"total": 3, "present": 3, "pourcentage": 100},
       "fiche : blessé hors du taux, stage ouvert à tous compté")
    ok("assiduite" not in get(f"/joueurs/{J1}", tok("au4")).json()
       and get(f"/joueurs/{J1}", tok("pa4")).json()["assiduite"]["present"] >= 1, "mineure : assiduité pour ses proches")

    # --- AB11. Export CSV : bureau, séparateur « ; », BOM, pas de formule
    ok(get("/stats/presences.csv", tok("ent")).status_code == 403, "export : bureau")
    r = get(f"/stats/presences.csv?groupe_id={GA}", tok("bur"))
    lignes_csv = r.content.decode("utf-8").splitlines()
    ok(r.status_code == 200 and r.headers["content-type"].startswith("text/csv") and lignes_csv[0].startswith("﻿Nom;Prénom")
       and 'filename="presences-2026-07-01-2026-11-28.csv"' in r.headers["content-disposition"], f"export {lignes_csv[:1]}")
    # Blessure (donnée de santé) comptée avec les absences prévenues, taux compris : Adam (blessé) = Alice (prévenue)
    ok(lignes_csv[1:] == ["SEANCE;Arthur;S;Adultes compétition;1;1;0;0;0;100;100",
                          "DUPONT;Alice;S;Adultes compétition;3;2;1;0;0;67;67",
                          "SEANCE;Adam;S;Adultes compétition;3;2;1;0;0;67;67",
                          "SIMON;Alice;S;Adultes compétition;3;1;0;1;1;33;33"] and "Blessé" not in lignes_csv[0],
       f"lignes de l'export {lignes_csv[1:]}")
    ok(rseances._cellule("=1+1") == "'=1+1" and rseances._cellule("@x") == "'@x" and rseances._cellule("Ana") == "Ana",
       "cellule commençant par = ou @ neutralisée")

    # --- AB12. Suppressions : groupe avec présences refusé, groupe vide effacé ; compte supprimé (RGPD)
    ok(req("DELETE", f"/groupes/{GA}", tok("bur")).status_code == 409, "groupe avec présences : gardé")
    GL = post("/groupes", tok("bur"), json={"nom": "Loisirs"}).json()["id"]
    CL = post("/creneaux", tok("bur"), json={**CR, "groupe_id": GL, "jour_semaine": 3}).json()["id"]
    post("/fermetures", tok("bur"), json={"du": "2026-12-01", "au": "2026-12-31", "groupe_id": GL, "motif": "Pause",
                                          "prevenir": False})
    r = req("DELETE", f"/groupes/{GL}", tok("bur"))
    ok(r.status_code == 200 and sql("SELECT COUNT(*) FROM seances WHERE creneau_id = ?", (CL,)) == [(0,)]
       and sql("SELECT COUNT(*) FROM creneaux WHERE groupe_id = ?", (GL,)) == [(0,)]
       and sql("SELECT COUNT(*) FROM fermetures WHERE groupe_id = ?", (GL,)) == [(0,)], "groupe sans présence : tout effacé")
    post("/creneaux", tok("bur"), json={**CR, "groupe_id": GA, "jour_semaine": 5, "entraineur_id": U["co4"]["id"]})
    for qui in ("ad4", "co4"):
        ok(req("DELETE", "/moi", tok(qui), json={"mdp": MDP}).status_code == 200, f"{qui} supprime son compte")
    ok(sql("SELECT COUNT(*) FROM presences WHERE pointe_par IN (?, ?)", (U["ad4"]["id"], U["co4"]["id"])) == [(0,)]
       and sql("SELECT COUNT(*) FROM creneaux WHERE entraineur_id = ?", (U["co4"]["id"],)) == [(0,)]
       and statut4(ST, A1)[0] == "present", "compte supprimé : plus de trace de qui a pointé, pointages gardés")

entrainements.maintenant = heure_ent
entrainements._genere.clear()
push.reinitialiser()
expo.vider()

# =====================================================================
# AC. Lot 5 : championnat par équipes. Heure de Paris réglable (lundi 16/11/2026, phase 1 de 2026-2027) ; règles sur
#     des cas types (sans base), puis le parcours complet avec des comptes, joueurs, équipes et rencontres inventés.
# =====================================================================
from collections import defaultdict  # noqa: E402

S5 = "2026-2027"
H5 = [datetime(2026, 11, 16, 10, 0, tzinfo=PARIS)]
heure_ent5 = entrainements.maintenant
entrainements.maintenant = lambda: H5[0]
for table in ("tickets_push", "appareils", "preferences_notif"):
    sql(f"DELETE FROM {table}")
push.reinitialiser()
expo.vider()
securite.reinitialiser_limite()

E5 = {1: (1, "masculin", "R3", "A", 4), 2: (2, "masculin", "D1", "B", 4), 3: (3, "masculin", "D4", "C", 4),
      4: (4, "masculin", "D4", "C", 4), 5: (1, "feminin", "R2", "F", 3), 6: (5, "masculin", "D2", "Z", 6)}
DATES5 = {1: "2026-09-26", 2: "2026-10-10", 3: "2026-10-24", 4: "2026-11-07"}
FJ = {i: {"prenom": f"J{i}", "nom": "Moteur", "points": 800, "type_licence": "competition", "actif": 1, "etranger": 0,
          "mute_saison": None, "mutation_exceptionnelle": 0, "club_quitte": None} for i in range(1, 31)}
SANS_DISPO = championnat.Regles([("dispo", "", 0)])
JOUR5 = date(2026, 11, 16)


def r5(e, k, statut="jouee", issue=None, pub=True, adv="Adversaire 1", jour=None):
    """Rencontre inventée : id = 10 × équipe + journée."""
    return e * 10 + k, (e, k, jour or DATES5[k], statut, issue, pub, adv)


def ctx5(*rencontres, compos=None, membres=None):
    """Contexte d'une phase sans base ; compos : {rencontre: [joueurs]}, un numéro négatif = convocation déclinée."""
    c = object.__new__(championnat.Contexte)
    c.saison, c.phase = S5, 1
    c.equipes = {i: {"id": i, "numero": n, "championnat": ch, "division": d, "poule": p, "nb_joueurs": nb,
                     "nom": f"Équipe {n}{' F' if ch == 'feminin' else ''}"} for i, (n, ch, d, p, nb) in E5.items()}
    c.rencontres = {i: {"id": i, "equipe_id": e, "journee": k, "date": d, "statut": st, "issue": iss,
                        "compo_publiee_le": "2026-09-01T00:00:00Z" if pub else None, "adversaire": adv}
                    for i, (e, k, d, st, iss, pub, adv) in rencontres}
    c.compos = defaultdict(list)
    for rid, joueurs_ in (compos or {}).items():
        c.compos[rid] = [{"joueur_id": abs(j), "statut": "decline" if j < 0 else "convoque"} for j in joueurs_]
    c.membres = defaultdict(dict, membres or {})
    c.par_journee = {(r_["equipe_id"], r_["journee"]): r_ for r_ in c.rencontres.values()}
    return c


def alertes5(c, rid, alignes, vals=SANS_DISPO, dispos=None, jour=JOUR5):
    return championnat.controler(c, c.rencontres[rid], alignes, FJ, vals, dispos or {}, jour)


def codes5(*args, **kw):
    return {(a["code"], a["joueur_id"]) for a in alertes5(*args, **kw)}


def regles5(*lignes):
    return championnat.Regles([("dispo", "", 0), *lignes])


# --- AC1. Moteur des contrôles : cas types de chaque règle (validées par Gabriel, JA1, le 12/11/2026)
ok(championnat.brule_en([1, 3], 2) == 3 and championnat.brule_en([3, 1, 2], 2) == 2 and championnat.brule_en([2], 2) is None
   and championnat.brule_en([1, 1], None) is None, "brûlé en : 2e plus petit numéro d'équipe joué")
c5 = ctx5(r5(1, 1), r5(2, 2), r5(3, 2), r5(2, 3, "prevue", pub=False), r5(3, 3, "prevue", pub=False),
          r5(4, 3, "prevue", pub=False), compos={11: [1, 2], 22: [1], 32: [2]})
ok(("brulage", 1) in codes5(c5, 33, [1]) and ("brulage", 1) not in codes5(c5, 23, [1]),
   "R1 : J1 en équipe 1, J2 en équipe 2 : brûlé en 2, plus en 3")
ok([a["message"] for a in alertes5(c5, 33, [1]) if a["code"] == "brulage"]
   == ["J1 M. est brûlé en équipe 2 (J1 en 1, J2 en 2) : il ne peut plus jouer en équipe 3."], "R1 : message")
ok(("brulage", 2) in codes5(c5, 43, [2]) and not {("brulage", 2)} & (codes5(c5, 33, [2]) | codes5(c5, 23, [2])),
   "R1 : J1 en 1, J2 en 3 : brûlé en 3 (en 2 et en 3 oui, en 4 non)")
c5 = ctx5(r5(2, 1), r5(2, 3, "prevue", pub=False), r5(3, 3, "prevue", pub=False), compos={21: [3]}, membres={3: {3: 1}})
ok([a["niveau"] for a in alertes5(c5, 23, [3]) if a["code"] == "brulage"] == ["info"]
   and ("brulage", 3) not in codes5(c5, 33, [3]),
   "R1 : une 2e rencontre en équipe 2 brûlerait ce joueur de l'équipe 3 (information) ; dans son équipe : rien")
c5 = ctx5(r5(1, 1), r5(1, 2, "reportee"), r5(2, 2, "prevue"), r5(3, 2), r5(3, 3, "prevue", pub=False),
          compos={11: [4, 5, 6], 12: [4], 22: [5], 32: [-6]})
ok(("brulage", 4) not in codes5(c5, 33, [4]) and ("brulage", 5) in codes5(c5, 33, [5])
   and ("brulage", 6) not in codes5(c5, 33, [6]),
   "R1 : rencontre reportée et convocation déclinée non comptées ; composition publiée à venir comptée")
c5 = ctx5(r5(1, 1), r5(1, 3), r5(2, 2, "prevue", pub=False, jour="2026-11-20"), compos={11: [7], 13: [7]})
ok(("brulage", 7) not in codes5(c5, 22, [7]), "R1 : rencontre reportée jouée plus tard : seules les journées précédentes")
c5 = ctx5(r5(1, 1, "prevue"), r5(2, 1, "prevue", pub=False), r5(1, 2, "prevue", pub=False),
          r5(2, 3, "prevue", pub=False, jour=DATES5[2]), compos={11: [8], 12: [9]})
ok(("journee", 8) in codes5(c5, 21, [8]), "R2 : déjà aligné la même journée dans une autre équipe")
ok([a["message"] for a in alertes5(c5, 23, [9]) if a["code"] == "meme_jour"]
   == ["J9 M. joue déjà ce jour-là en Équipe 1 (brouillon)."], "R2 : le même jour, dans un brouillon")
ok(not {x for x in codes5(c5, 21, [8], regles5(("une_par_journee", "", 0))) if x[0] in ("journee", "meme_jour")},
   "R2 coupée dans la table des règles : plus d'avertissement")
c5 = ctx5(r5(1, 1), r5(2, 1), r5(2, 2, "prevue", pub=False), r5(6, 2, "prevue", pub=False),
          compos={11: [1, 2, 3], 21: [4]})
ok(("j2", None) in codes5(c5, 22, [1, 2, 10, 11]) and ("j2", None) not in codes5(c5, 22, [1, 10, 11, 12]),
   "R3 : en J2, un seul joueur venu d'une équipe de numéro inférieur (équipe de 4)")
ok(("j2", None) in codes5(c5, 62, [1, 2, 4, 10, 11, 12]) and ("j2", None) not in codes5(c5, 62, [1, 2, 10, 11, 12, 13]),
   "R3 : deux au plus pour une équipe de 6")
c5 = ctx5(r5(3, 1), r5(2, 1), r5(4, 2, "prevue", pub=False), compos={31: [14], 21: [15]})
ok(("meme_poule", 14) in codes5(c5, 42, [14]) and ("meme_poule", 15) not in codes5(c5, 42, [15]),
   "R4 : deux équipes du club dans la même poule")
c5 = ctx5(r5(1, 1), r5(2, 1, issue="forfait_contre"), r5(2, 2, "prevue", pub=False), r5(1, 2),
          r5(1, 3, issue="forfait_contre"), r5(2, 3, "prevue", pub=False), compos={11: [16], 12: [17]})
ok(("forfait", 16) in codes5(c5, 22, [16]), "R5 : forfait de l'équipe en J1 : en J2, personne qui a joué la J1 ailleurs")
ok(("forfait", 17) in codes5(c5, 23, [17]), "R5 : forfait à une autre journée : ses joueurs de la journée précédente ne descendent pas")
c5 = ctx5(r5(3, 1, "prevue", issue="exempt", pub=False), r5(3, 2), r5(4, 3, "prevue", pub=False), compos={31: [18], 32: [18]})
ok(("brulage", 18) in codes5(c5, 43, [18]), "R5 : la feuille d'une équipe exempte compte pour le brûlage")
c5 = ctx5(r5(3, 1), r5(3, 2, "prevue", issue="exempt", pub=False), r5(4, 3, "prevue", pub=False), compos={31: [19]})
ok(("brulage", 19) in codes5(c5, 43, [19]) and ("brulage", 19) not in codes5(c5, 43, [19], jour=date(2026, 10, 15)),
   "R5 : exempt sans feuille au bout de 8 jours : les joueurs de la journée précédente comptent")
FJ[20]["etranger"] = FJ[21]["etranger"] = 1
c5 = ctx5(r5(1, 3, "prevue", pub=False), r5(1, 4, "prevue", pub=False, adv="TT CHALON 2"), r5(6, 3, "prevue", pub=False))
ok(("etrangers", None) in codes5(c5, 13, [20, 21, 1, 2]) and ("etrangers", None) not in codes5(c5, 13, [20, 1, 2, 3])
   and ("etrangers", None) not in codes5(c5, 63, [20, 21, 1, 2, 3, 4]),
   "R6 : un étranger par rencontre (équipe de 4 ou moins), deux au-delà")
for i in (22, 23, 24):
    FJ[i]["mute_saison"] = S5
FJ[25].update(mute_saison=S5, mutation_exceptionnelle=1, club_quitte="TT Chalon")
ok(("mutes", None) not in codes5(c5, 13, [22, 23, 24, 1])
   and ("mutes", None) in codes5(c5, 13, [22, 23, 24, 1], regles5(("mutes_max", "", 2))),
   "R7 : mutés sans limite par défaut (RG II.610), limite fixée par le club")
ok(("mutation", 25) in codes5(c5, 13, [25]) and ("mutation", 25) not in codes5(c5, 13, [25], regles5(("mutation_exceptionnelle", "", 0))),
   "R7 : mutation exceptionnelle, club quitté dans la poule")
FJ[25]["mute_saison"] = "2025-2026"
ok(("mutation", 25) not in codes5(c5, 13, [25]), "R7 : mutation d'une autre saison : rien")
FJ[26]["type_licence"], FJ[27]["type_licence"], FJ[28]["actif"] = "loisir", "non_licencie", 0
ok({("licence", 26), ("licence", 27), ("licence", 28)} <= codes5(c5, 13, [26, 27, 28, 1])
   and ("licence", 1) not in codes5(c5, 13, [26, 27, 28, 1]), "R8 : licence Loisir, sans licence, fiche inactive")
ok([a["message"] for a in alertes5(c5, 13, [26]) if a["code"] == "licence"]
   == ["J26 M. a une licence Loisir : à requalifier en Compétition avant la rencontre."], "R8 : message Loisir")
ok(("incomplete", None) in codes5(c5, 13, [1, 2, 3]) and ("incomplete", None) not in codes5(c5, 13, [1, 2, 3, 4])
   and ("incomplete", None) not in codes5(c5, 13, [1, 2, 3], regles5(("incomplete", "", 0))), "R9 : équipe incomplète")
FJ[29]["points"], FJ[30]["points"] = 600, 550
c5 = ctx5(r5(3, 3, "prevue", pub=False), r5(2, 3, "prevue", pub=False), r5(1, 3, "prevue", pub=False))
v5 = regles5(("points_max", "d 4", 550), ("points_min", "R3", 1000))
ok(("points", 29) in codes5(c5, 33, [29], v5) and ("points", 30) not in codes5(c5, 33, [30], v5)
   and ("points", 29) not in codes5(c5, 23, [29], v5) and ("points", 1) in codes5(c5, 13, [1], v5),
   "R10 : 550 points au plus en D4 (division sans casse ni espace), minimum en R3, rien ailleurs")
a5 = alertes5(c5, 13, [1, 2, 3, 4], championnat.Regles([]), {(1, 3): {"statut": "indispo"}, (2, 3): {"statut": "incertain"},
                                                             (4, 3): {"statut": "dispo"}})
ok([(a["code"], a["niveau"], a["joueur_id"]) for a in a5 if a["code"] == "dispo"]
   == [("dispo", "alerte", 1), ("dispo", "info", 2), ("dispo", "info", 3)],
   "R11 : indisponible (alerte), incertain et sans réponse (informations)")
ok([a["niveau"] for a in a5] == sorted(a["niveau"] for a in a5), "alertes d'abord, puis informations")
c5 = ctx5(r5(1, 3, "prevue"), r5(5, 3, "prevue", pub=False), r5(5, 1), r5(5, 2), r5(4, 3, "prevue", pub=False),
          compos={13: [2], 51: [3], 52: [3]})
deroge5 = regles5(("feminines_derogation", "", 1))
ok(("feminines", 2) in codes5(c5, 53, [2]) and ("feminines", 2) in codes5(c5, 53, [2], deroge5),
   "R12 : la même journée dans les deux championnats, à la même date : alerte même avec dérogation")
ok(("brulage", 3) not in codes5(c5, 43, [3]), "R12 : pas de correspondance du brûlage entre les deux championnats")
c5 = ctx5(r5(1, 3, "prevue"), r5(5, 3, "prevue", pub=False, jour="2026-10-25"), compos={13: [2]})
ok(("feminines", 2) in codes5(c5, 53, [2]) and ("feminines", 2) not in codes5(c5, 53, [2], deroge5),
   "R12 : dérogation et dates différentes : permis")
ok(championnat.bilan([{"statut": "jouee", "issue": None, "score_pour": 8, "score_contre": 6},
                      {"statut": "jouee", "issue": None, "score_pour": 7, "score_contre": 7},
                      {"statut": "jouee", "issue": None, "score_pour": 5, "score_contre": 9},
                      {"statut": "jouee", "issue": "forfait_contre", "score_pour": None, "score_contre": None},
                      {"statut": "jouee", "issue": "penalite", "score_pour": None, "score_contre": None},
                      {"statut": "jouee", "issue": "exempt", "score_pour": None, "score_contre": None},
                      {"statut": "prevue", "issue": None, "score_pour": None, "score_contre": None}])
   == {"joues": 5, "points": 6, "victoires": 1, "nuls": 1, "defaites": 3},
   "points-rencontre : victoire 3, nul 2, défaite 1, forfait et pénalité 0, exempt et à venir hors bilan")
print(f"[{ENGINE}] Lot 5 : moteur des contrôles OK")


def jour5(jour, h=10):
    H5[0] = datetime.combine(date.fromisoformat(jour), datetime.min.time()).replace(hour=h, tzinfo=PARIS)


def joueur5(prenom, points, type_licence="competition", sexe="M", categorie="S", actif=1):
    """Licencié du registre ; ses points à la fausse FFTT (sans points : sans licence)."""
    licence = f"78{len(faux_fftt.licences):05}" if points is not None else None
    conn_ = database.get_db_connection()
    try:
        jid = database.insert(conn_.cursor(), "INSERT INTO joueurs (club_id, licence, nom, prenom, points, sexe, "
                              "categorie, type_licence, actif) VALUES (1, ?, 'CINQ', ?, NULL, ?, ?, ?, ?)",
                              (licence, prenom, sexe, categorie, type_licence, actif))
        conn_.commit()
    finally:
        conn_.close()
    if licence:
        licence_fftt(licence, "CINQ", prenom, points, type_={"loisir": "P"}.get(type_licence, "T"), sexe=sexe,
                     cat=categorie)
    return jid


def calendrier(contenu, simulation=True, nom="calendrier.csv", qui="bur", **params):
    return post("/championnat/import", tok(qui), params={"simulation": str(simulation).lower(), **params},
                files={"fichier": (nom, contenu, "application/octet-stream")})


def compo5(qui, rid, joueurs_, publier=False):
    return envoi4(qui, "PUT", f"/rencontres/{rid}/composition", {"joueurs": joueurs_, "publier": publier})


def resultat5(qui, rid, **corps):
    return req("PUT", f"/rencontres/{rid}/resultat", tok(qui), json=corps)


def dispo5(qui, jid, journee, statut, **kw):
    return req("PUT", "/dispos", tok(qui), json={"saison": S5, "phase": 1, "joueur_id": jid, "journee": journee,
                                                 "statut": statut, **kw})


def a_qui(msgs):
    return sorted(TOK5[m["to"]] for m in msgs)


def codes_api(r_):
    return {(a["code"], a["joueur_id"]) for a in r_.json()["alertes"]}


A = [joueur5(f"Adulte{i}", 1500 - 100 * i) for i in range(1, 9)]  # 1400 à 700 points
K1, K2 = joueur5("Kenzo", 700, categorie="M1"), joueur5("Kim", 500, sexe="F", categorie="B2")
F1, L1 = joueur5("Flora", 900, sexe="F"), joueur5("Loïc", 600, "loisir")
N1, X1 = joueur5("Nadia", None, "non_licencie", "F"), joueur5("Ancien", 800, actif=0)

with TestClient(api.app) as anon:
    for cle5, prenom5 in (("ca5", "Camille"), ("cb5", "Basile"), ("pa5", "Pauline"), ("jo5", "Joël")):
        nouveau_compte(cle5, prenom5, "Cinq")
    lier("ca5", A[0], "moi")
    lier("jo5", A[1], "moi")
    lier("pa5", K1, "enfant")
    lier("pa5", K2, "enfant")
    TOK5 = {appareil(q, f"c-{q}")[1]: q for q in ("ca5", "cb5", "pa5", "jo5", "mem")}
    club5 = get("/club", tok("mem")).json()["nom"]

    # --- AC2. Équipes de la phase : bureau seulement ; numéro unique par phase et championnat
    EQ = {"numero": 1, "division": "R3", "poule": "A", "capitaine_id": U["ca5"]["id"]}
    for qui in ("mem", "ent", "ca5"):
        ok(post("/equipes", tok(qui), json=EQ).status_code == 403, f"{qui} : création d'équipe refusée")
    r = post("/equipes", tok("bur"), json=EQ)
    ok(r.status_code == 200 and (r.json()["saison"], r.json()["phase"], r.json()["nom"], r.json()["nb_joueurs"])
       == (S5, 1, f"{club5} 1", 4) and r.json()["capitaine"] == {"id": U["ca5"]["id"], "nom": "Camille C."},
       f"équipe 1 : phase en cours, nom du club par défaut, formule à 4, capitaine {r.text}")
    E1 = r.json()["id"]
    ok(post("/equipes", tok("bur"), json=EQ).status_code == 409, "même numéro dans la même phase")
    ok(post("/equipes", tok("bur"), json={**EQ, "numero": 8, "capitaine_id": 999999}).status_code == 400, "capitaine inconnu")
    ok(post("/equipes", tok("bur"), json={**EQ, "numero": 8, "nb_joueurs": 7}).status_code == 422, "formule de 2 à 6 joueurs")
    ok(post("/equipes", tok("bur"), json={**EQ, "numero": 8, "saison": "2026-2028"}).status_code == 400, "saison invalide")
    E2 = post("/equipes", tok("bur"), json={"numero": 2, "nom": "Ouroux 2", "division": "D1", "poule": "B",
                                           "capitaine_id": U["cb5"]["id"]}).json()["id"]
    E3 = post("/equipes", tok("bur"), json={"numero": 3, "nom": "Ouroux 3", "division": "D4", "poule": "C"}).json()["id"]
    r = post("/equipes", tok("bur"), json={"numero": 1, "championnat": "feminin", "nom": "Ouroux F", "division": "R2",
                                           "nb_joueurs": 3})
    ok(r.status_code == 200, f"équipe 1 du championnat féminin : même numéro permis {r.text}")
    EF = r.json()["id"]
    r = patch(f"/equipes/{E1}", tok("bur"), json={"nom": " Ouroux  1 "})
    ok(r.status_code == 200 and r.json()["nom"] == "Ouroux 1", f"équipe renommée {r.text}")
    ok(patch(f"/equipes/{E1}", tok("ca5"), json={"nom": "X"}).status_code == 403, "capitaine : pas la gestion de l'équipe")
    ok(patch(f"/equipes/{E2}", tok("bur"), json={"numero": 1}).status_code == 409, "numéro déjà pris")
    r = get("/championnat/comptes", tok("bur"))
    ok(r.status_code == 200 and {U["ca5"]["id"], U["mem"]["id"]} <= {x["id"] for x in r.json()}
       and set(r.json()[0]) == {"id", "prenom", "nom"} and get("/championnat/comptes", tok("ca5")).status_code == 403,
       "comptes à désigner comme capitaines : bureau, sans e-mail")

    # --- AC3. Effectifs : un joueur ajouté quitte son ancienne équipe de la phase (même championnat)
    def effectif5(e, ids, remplacants=()):
        return req("PUT", f"/equipes/{e}/joueurs", tok("bur"),
                   json={"joueurs": [{"joueur_id": j, "titulaire": j not in remplacants} for j in ids]})

    ok(effectif5(E1, [X1]).status_code == 404, "joueur inactif refusé")
    ok(req("PUT", f"/equipes/{E1}/joueurs", tok("ca5"), json={"joueurs": []}).status_code == 403, "effectif : bureau")
    ok(effectif5(E1, A[:5], [A[4]]).status_code == 200, "effectif de l'équipe 1")
    ok(effectif5(E2, A[4:]).status_code == 200 and sql("SELECT equipe_id, titulaire FROM equipe_joueurs WHERE joueur_id = ?",
                                                        (A[4],)) == [(E2, 1)], "le joueur ajouté à l'équipe 2 quitte l'équipe 1")
    effectif5(E3, [K1, K2, L1])
    effectif5(EF, [F1, K2])
    ok(sorted(sql("SELECT equipe_id FROM equipe_joueurs WHERE joueur_id = ?", (K2,))) == sorted([(E3,), (EF,)]),
       "deux championnats : une équipe dans chacun")

    # --- AC4. Calendrier : formulaire (bureau), puis fichier CSV ou Excel avec aperçu
    RC = {"equipe_id": E1, "journee": 1, "date": "2026-09-26", "heure": "17:00", "domicile": True,
          "adversaire": " TT  Mâcon 2 ", "lieu": "Salle G. Dangin", "adresse": "25 rue Gaillard, Ouroux"}
    ok(post("/rencontres", tok("ca5"), json=RC).status_code == 403, "calendrier : bureau")
    r = post("/rencontres", tok("bur"), json=RC)
    ok(r.status_code == 200 and (r.json()["adversaire"], r.json()["statut"], r.json()["domicile"], r.json()["compo"])
       == ("TT Mâcon 2", "prevue", True, []) and r.json()["equipe"]["nom"] == "Ouroux 1", f"rencontre créée {r.text}")
    R11 = r.json()["id"]
    ok(post("/rencontres", tok("bur"), json=RC).status_code == 409, "même journée pour la même équipe")
    ok(post("/rencontres", tok("bur"), json={**RC, "journee": 9, "heure": "25:00"}).status_code == 422, "heure invalide")
    R12 = post("/rencontres", tok("bur"), json={**RC, "journee": 2, "date": "2026-10-10", "domicile": False,
                                               "adversaire": "Chalon TT 1", "lieu": None, "adresse": None}).json()["id"]
    R13 = post("/rencontres", tok("bur"), json={**RC, "journee": 3, "date": "2026-11-21", "adversaire": "TT Le Creusot 1",
                                               "lieu": None, "adresse": None}).json()["id"]
    R14 = post("/rencontres", tok("bur"), json={**RC, "journee": 4, "date": "2026-11-28", "domicile": False,
                                               "adversaire": "TT Chalon 3", "lieu": None, "adresse": None}).json()["id"]
    CAL = [["Équipe", "Journée", "Date", "Heure", "Dom/Ext", "Adversaire", "Salle", "Adresse"],
           ["Ouroux 2", "J1", "26/09/2026", "20h", "E", "Tournus 1", "", ""],
           ["2", "2", "10/10/2026", "20:00", "D", "Mâcon 3", "Salle G. Dangin", ""],
           ["2", "3", "21/11/2026", "20h30", "D", "Louhans 2", "", ""],
           ["3", "1", "2026-09-25", "", "Domicile", "Exempt", "", ""],
           ["3", "2", "09/10/26", "19h", "ext", "Cuisery 1", "", ""],
           ["3", "3", "20/11/2026", "19h", "E", "Sennecey 2", "", "1 place de la Mairie"],
           ["9", "1", "26/09/2026", "", "D", "Inconnue", "", ""],
           ["2", "5", "31/02/2026", "", "D", "Date fausse", "", ""],
           ["2", "6", "05/12/2026", "", "?", "Lieu flou", "", ""],
           ["1", "5", "12/12/2026", "", "D", "Ambiguë", "", ""]]
    ok(calendrier(en_csv(CAL), qui="ca5").status_code == 403, "import du calendrier : bureau")
    r = calendrier(en_csv(CAL))
    b = r.json()
    ok(r.status_code == 200 and b["simulation"] and len(b["nouvelles"]) == 6 and b["modifiees"] == [] and b["inchangees"] == 0,
       f"aperçu : 6 rencontres nouvelles {r.text[:300]}")
    ok(b["erreurs"] == [{"ligne": 8, "motif": "équipe inconnue pour cette phase"}, {"ligne": 9, "motif": "date illisible"},
                        {"ligne": 10, "motif": "domicile ou extérieur ?"},
                        {"ligne": 11, "motif": "deux championnats : ajoute la colonne championnat"}],
       f"lignes en erreur : numéro et motif seulement {b['erreurs']}")
    ok(b["nouvelles"][0] == {"ligne": 2, "equipe": "Ouroux 2", "journee": 1, "date": "2026-09-26", "heure": "20:00",
                             "domicile": False, "adversaire": "Tournus 1", "lieu": None, "adresse": None, "issue": None}
       and b["nouvelles"][3]["issue"] == "exempt" and b["nouvelles"][4]["date"] == "2026-10-09"
       and b["nouvelles"][2]["heure"] == "20:30", f"lignes lues (J1, 20h, E, exempt, année à 2 chiffres) {b['nouvelles']}")
    ok(sql("SELECT COUNT(*) FROM rencontres WHERE equipe_id IN (?, ?)", (E2, E3)) == [(0,)], "aperçu : rien d'écrit")
    r = calendrier(en_csv(CAL), simulation=False)
    ok(r.status_code == 200 and len(r.json()["nouvelles"]) == 6
       and sql("SELECT COUNT(*) FROM rencontres WHERE equipe_id IN (?, ?)", (E2, E3)) == [(6,)], "calendrier importé")
    ok(calendrier(en_csv(CAL)).json()["inchangees"] == 6 and calendrier(en_xlsx(CAL), nom="cal.xlsx").json()["inchangees"] == 6,
       "même fichier, en CSV puis en Excel : rien à changer")
    CAL2 = [ligne[:] for ligne in CAL]
    CAL2[3][3] = "20h45"
    b = calendrier(en_csv(CAL2, sep=",")).json()
    ok(len(b["modifiees"]) == 1 and b["modifiees"][0]["heure"] == "20:45" and b["inchangees"] == 5,
       "séparateur « , » et heure changée : une rencontre modifiée")
    ok(calendrier(en_csv([["Nom", "Date"], ["x", "1/1/2027"]])).status_code == 400, "colonnes obligatoires absentes")
    ok(calendrier(b"").status_code == 400, "fichier vide")
    r = calendrier(en_csv([["Équipe", "Championnat", "Journée", "Date", "Domicile", "Adversaire"],
                           ["1", "Dames", "3", "21/11/2026", "D", "Mâcon F"]]), simulation=False)
    ok(r.status_code == 200 and [x["equipe"] for x in r.json()["nouvelles"]] == ["Ouroux F"], "colonne championnat : équipe féminine")
    RID = {(e, k): rid for rid, e, k in sql("SELECT id, equipe_id, journee FROM rencontres WHERE equipe_id IN (?, ?, ?, ?)",
                                             (E1, E2, E3, EF))}
    R21, R22, R23, R31, R33, RF3 = RID[(E2, 1)], RID[(E2, 2)], RID[(E2, 3)], RID[(E3, 1)], RID[(E3, 3)], RID[(EF, 3)]

    # --- AC5. Disponibilités par journée : soi et ses enfants ; capitaine et bureau pour tous
    r = get("/dispos", tok("pa5")).json()
    ok([(j["joueur_id"], j["equipe"]) for j in r["joueurs"]] == [(K1, "Ouroux 3"), (K2, "Ouroux 3")]
       and [(k["journee"], k["date"], k["passee"]) for k in r["journees"]]
       == [(1, "2026-09-26", True), (2, "2026-10-09", True), (3, "2026-11-20", False), (4, "2026-11-28", False)],
       f"parent : ses deux enfants ; journées (première date, exempts exclus) {r}")
    ok([(c["code"], c["heure"], c["equipes"]) for c in r["journees"][2]["creneaux"]]
       == [("ven-so", "19:00", ["Ouroux 3"]), ("sam-ap", None, ["Ouroux F"]), ("sam-so", "17:00", ["Ouroux 1", "Ouroux 2"])],
       f"moments où le club joue pendant la journée {r['journees'][2]}")
    ok(dispo5("pa5", K1, 3, "dispo").status_code == 200, "parent : dispo de son enfant")
    ok(dispo5("pa5", A[0], 3, "dispo").status_code == 403, "pas pour le joueur d'un autre compte")
    ok(dispo5("pa5", K1, 1, "dispo").status_code == 409, "journée passée")
    ok(dispo5("cb5", K1, 1, "indispo").status_code == 200, "capitaine de la phase : tout joueur, même après la date")
    r = dispo5("jo5", A[1], 3, "incertain", commentaire="  Travail  le samedi ")
    ok(r.status_code == 200 and r.json()["commentaire"] == "Travail le samedi", f"commentaire nettoyé {r.text}")
    ok(dispo5("jo5", A[1], 4, "dispo").status_code == 200 and dispo5("jo5", A[1], 4, None).status_code == 200
       and sql("SELECT COUNT(*) FROM disponibilites WHERE joueur_id = ? AND journee = 4", (A[1],)) == [(0,)],
       "statut vide : retour à « pas de réponse »")
    ok(dispo5("jo5", A[1], 31, "dispo").status_code == 422 and dispo5("jo5", X1, 3, "dispo").status_code == 403,
       "journée hors limites ; joueur d'un autre compte")
    ok(sql("SELECT maj_par FROM disponibilites WHERE joueur_id = ? AND journee = 1", (K1,)) == [(U["cb5"]["id"],)],
       "auteur de la réponse gardé")
    r = get("/championnat", tok("pa5")).json()
    eq5 = {e["id"]: e for e in r["equipes"]}
    ok([e["id"] for e in r["equipes"]] == [E1, E2, E3, EF] and r["courante"] == {"saison": S5, "phase": 1, "en_cours": True}
       and (r["saison"], r["phase"], r["capitaine"]) == (S5, 1, False), "vue d'ensemble : masculin puis féminin, par numéro")
    ok(eq5[E3]["mienne"] and not eq5[E1]["mienne"] and eq5[E3]["prochaine"]["journee"] == 3 and eq5[E3]["derniere"] is None
       and eq5[E1]["capitaine"]["nom"] == "Camille C.", "mes équipes, prochaine rencontre")
    ok(r["dispos_a_donner"] == 3, f"dispos à donner : Kenzo J4, Kim J3 et J4 {r['dispos_a_donner']}")
    ok(get("/championnat", tok("ca5")).json()["capitaine"], "capitaine d'une équipe de la phase")
    ok(get("/moi", tok("pa5")).json()["equipes"] == [{"id": E3, "nom": "Ouroux 3", "numero": 3, "capitaine": False},
                                                    {"id": EF, "nom": "Ouroux F", "numero": 1, "capitaine": False}]
       and get("/moi", tok("ca5")).json()["equipes"] == [{"id": E1, "nom": "Ouroux 1", "numero": 1, "capitaine": True}],
       "GET /moi : équipes de la phase en cours")

    # --- AC6. Compositions des journées passées, résultats ; contrôles nourris par la base
    ok(compo5("mem", R11, A[:3])[0].status_code == 403 and compo5("cb5", R11, A[:3])[0].status_code == 403,
       "composition : capitaine de l'équipe ou bureau")
    ok(compo5("ca5", R11, [A[0], A[0]])[0].status_code == 400 and compo5("ca5", R11, A[:5])[0].status_code == 400
       and compo5("ca5", R11, [A[0], X1])[0].status_code == 404, "doublon, plus de 4 joueurs, joueur inactif : refusés")
    r, msgs = compo5("ca5", R11, [A[0], A[1], A[2], A[4]], True)
    ok(r.status_code == 200 and r.json()["publiee"] and msgs == [] and [c["joueur_id"] for c in r.json()["compo"]]
       == [A[0], A[1], A[2], A[4]], "journée passée : publiée sans convocation envoyée")
    ok(resultat5("ca5", R11, score_pour=8, score_contre=6).json()["resultat"] == "victoire", "J1 : victoire 8-6")
    r, _ = compo5("cb5", R21, A[5:], True)
    ok(("incomplete", None) in codes_api(r), "équipe 2 à trois joueurs : incomplète")
    resultat5("cb5", R21, score_pour=5, score_contre=9)
    compo5("ca5", R12, [A[0], A[1], A[2], A[4]], True)
    ok(resultat5("ca5", R12, score_pour=7, score_contre=7).json()["resultat"] == "nul", "J2 : nul")
    r, _ = compo5("cb5", R22, A[4:])
    ok(("journee", A[4]) in codes_api(r) and r.json()["publiee"] is False, "J2 : déjà aligné en équipe 1 (brouillon gardé)")
    r = get(f"/rencontres/{R23}/candidats", tok("cb5"))
    cand = {x["joueur_id"]: x for x in r.json()["joueurs"]}
    ok(r.status_code == 200 and cand[A[4]]["brule_en"] == 1 and [(m["journee"], m["numero"]) for m in cand[A[4]]["matchs"]] == [(1, 1), (2, 1)]
       and [(x["numero"], x["motif"]) for x in cand[A[4]]["equipes"]] == [(1, None), (2, "brulage"), (3, "brulage")]
       and cand[A[4]]["equipe"]["id"] == E2, f"candidats : brûlé en 1 après J1 et J2 en équipe 1, seule équipe encore ouverte {cand[A[4]]}")
    ok(N1 not in cand and X1 not in cand and L1 in cand and cand[K1]["dispo"] == "dispo" and cand[K2]["dispo"] is None
       and cand[A[1]]["dispo"] == "incertain"
       and cand[A[1]]["commentaire"] == "Travail le samedi", "candidats : licenciés actifs, dispos et commentaires")
    ok([x["joueur_id"] for x in r.json()["joueurs"][:4]] == A[4:], "joueurs de l'équipe d'abord, par points")
    ok(set(cand[A[4]]) >= {"etranger", "mute", "mutation_exceptionnelle", "club_quitte", "deja", "titulaire"},
       "statuts pour le capitaine")
    r, _ = compo5("cb5", R23, A[4:])
    ok(("brulage", A[4]) in codes_api(r), "J3 : brûlé en équipe 1, plus en équipe 2")
    ok(get(f"/rencontres/{R23}/candidats", tok("mem")).status_code == 403
       and get(f"/rencontres/{R23}/candidats", tok("ca5")).status_code == 403
       and get(f"/rencontres/{R23}/candidats", tok("bur")).status_code == 200, "candidats : capitaine de l'équipe ou bureau")

    # --- AC7. Publication : convocations, retraits, réponses ; refus signalé au capitaine
    r, msgs = compo5("ca5", R13, [A[0], A[1], A[2], K1])
    ok(r.status_code == 200 and msgs == [] and not r.json()["publiee"], "brouillon : personne n'est prévenu")
    r = get(f"/rencontres/{R13}", tok("jo5")).json()
    ok(r["compo"] == [] and r["mes"] == [] and not r["gere"], "brouillon invisible des membres")
    r, msgs = compo5("ca5", R13, [A[0], A[1], A[2], K1], True)
    ok(r.json()["publiee"] and a_qui(msgs) == ["jo5", "pa5"], f"publication : convoqués et parents, sauf l'auteur {a_qui(msgs)}")
    ok({(m["title"], m["body"], m["data"]["lien"], m["channelId"]) for m in msgs}
       == {("Convocation : Ouroux 1", "J3 contre TT Le Creusot 1 (domicile), sam. 21/11 à 17:00. Confirme dans l'app.",
            f"/rencontre/{R13}", "championnat")}, f"texte de la convocation {msgs[0]}")
    r, msgs = compo5("ca5", R13, [A[0], A[1], A[2], A[3]])
    ok(a_qui(msgs) == ["pa5"] and msgs[0]["title"] == "Composition modifiée : Ouroux 1"
       and msgs[0]["body"] == "J3 contre TT Le Creusot 1 : plus dans la composition.",
       "joueur retiré prévenu ; joueur ajouté sans compte : rien")
    r, msgs = envoi4("jo5", "POST", f"/rencontres/{R13}/reponse", {"joueur_id": A[1], "statut": "decline"})
    ok(r.status_code == 200 and a_qui(msgs) == ["ca5"] and msgs[0]["title"] == "Refus : Ouroux 1"
       and msgs[0]["body"] == "Adulte2 C. ne pourra pas jouer la J3 contre TT Le Creusot 1.", f"refus : capitaine prévenu {msgs}")
    r, msgs = envoi4("jo5", "POST", f"/rencontres/{R13}/reponse", {"joueur_id": A[1], "statut": "confirme"})
    ok(r.json()["statut"] == "confirme" and msgs == [], "confirmation : personne n'est prévenu")
    ok(post(f"/rencontres/{R13}/reponse", tok("jo5"), json={"joueur_id": A[0], "statut": "confirme"}).status_code == 403
       and post(f"/rencontres/{R13}/reponse", tok("pa5"), json={"joueur_id": K1, "statut": "confirme"}).status_code == 404,
       "réponse : pour soi ou ses enfants convoqués")
    ok(post(f"/rencontres/{R14}/reponse", tok("jo5"), json={"joueur_id": A[1], "statut": "confirme"}).status_code == 409,
       "pas de convocation publiée")
    r = get(f"/rencontres/{R13}", tok("jo5")).json()
    ok(r["mes"] == [{"joueur_id": A[1], "prenom": "Adulte2", "statut": "confirme"}]
       and [("statut" in c) for c in r["compo"]] == [False, True, False, False], "membre : statut de ses joueurs seulement")
    r = post(f"/rencontres/{R13}/controle", tok("ca5"), json={"joueurs": [A[0], A[1], A[2], A[4]]})
    ok(("journee", A[4]) in codes_api(r) and any("(brouillon)" in a["message"] for a in r.json()["alertes"])
       and [c[0] for c in sql("SELECT joueur_id FROM compositions WHERE rencontre_id = ? ORDER BY position", (R13,))]
       == A[:4], "contrôle sans enregistrer : aligné dans le brouillon de l'équipe 2")

    # --- AC8. Résultats : après la date ; annonce « Résultats du week-end » quand la journée est complète
    ok(resultat5("ca5", R13, score_pour=9, score_contre=5).status_code == 400, "rencontre pas encore jouée")
    jour5("2026-11-22")
    ok(resultat5("cb5", R13, score_pour=9, score_contre=5).status_code == 403, "résultat : capitaine de l'équipe ou bureau")
    ok(resultat5("ca5", R13, score_pour=9).status_code == 400, "score incomplet")
    ok(resultat5("ca5", R31, issue="penalite").status_code == 403 and resultat5("bur", R31, issue="penalite").status_code == 409,
       "équipe exempte : pas de résultat")
    r = resultat5("ca5", R13, score_pour=9, score_contre=5, compte_rendu=" Belle victoire ")
    ok(r.status_code == 200 and (r.json()["statut"], r.json()["resultat"], r.json()["compte_rendu"])
       == ("jouee", "victoire", "Belle victoire"), f"J3 : victoire {r.text[:200]}")
    ok(resultat5("cb5", R23, issue="forfait_pour").json()["resultat"] == "forfait_pour", "victoire par forfait")
    ok(resultat5("bur", R33, score_pour=4, score_contre=10).status_code == 200, "le bureau saisit l'équipe sans capitaine")
    ok(sql("SELECT COUNT(*) FROM posts WHERE cle = ?", (f"resultats:1:{S5}:1:3",)) == [(0,)]
       and sql("SELECT titre FROM posts WHERE cle = ?", (f"resultats:1:{S5}:1:1",)) == [("Résultats du week-end, J1",)]
       and sql("SELECT COUNT(*) FROM posts WHERE cle = ?", (f"resultats:1:{S5}:1:2",)) == [(0,)],
       "J3 incomplète : pas encore d'annonce ; J1 complète (exempt exclu) : annoncée ; J2 en attente")
    resultat5("bur", RF3, score_pour=2, score_contre=8)
    ANNONCE5 = ("Ouroux 1 (R3) – TT Le Creusot 1 : 9-5, victoire\nOuroux 2 (D1) – Louhans 2 : victoire par forfait\n"
                "Ouroux 3 (D4) – Sennecey 2 : 4-10, défaite\nOuroux F (R2) – Mâcon F : 2-8, défaite\n\nOuroux 1 : Belle victoire")
    p5 = sql("SELECT id, titre, contenu, auteur, type, important FROM posts WHERE cle = ?", (f"resultats:1:{S5}:1:3",))
    ok(len(p5) == 1 and p5[0][1:] == ("Résultats du week-end, J3", ANNONCE5, club5, "resultats", 0),
       f"annonce automatique, sans notification {p5}")
    resultat5("ca5", R13, score_pour=8, score_contre=6)
    p6 = sql("SELECT id, contenu FROM posts WHERE cle = ?", (f"resultats:1:{S5}:1:3",))
    ok(p6 == [(p5[0][0], ANNONCE5.replace("9-5", "8-6").replace("\n\nOuroux 1 : Belle victoire", ""))],
       f"score corrigé : la même annonce mise à jour {p6}")
    ok(any(x["id"] == p5[0][0] and x["auteur"] == club5 for x in get("/vestiaire", tok("mem")).json()), "annonce dans le fil")
    ok(req("DELETE", f"/rencontres/{R13}/resultat", tok("ca5")).json()["statut"] == "prevue"
       and req("DELETE", f"/rencontres/{R13}/resultat", tok("ca5")).status_code == 409, "résultat effacé (erreur de saisie)")
    resultat5("ca5", R13, score_pour=8, score_contre=6, compte_rendu="Belle victoire")
    ok(req("PUT", f"/equipes/{E1}/rang", tok("ca5"), json={"rang": 2}).status_code == 200
       and req("PUT", f"/equipes/{E1}/rang", tok("cb5"), json={"rang": 1}).status_code == 403, "rang : capitaine ou bureau")
    r = get(f"/equipes/{E1}", tok("mem")).json()
    ok(r["bilan"] == {"joues": 3, "points": 8, "victoires": 2, "nuls": 1, "defaites": 0} and r["rang"] == 2 and not r["gere"],
       f"bilan de l'équipe 1 : V, N, V {r['bilan']}")
    ok([(j["joueur_id"], j["rencontres"]) for j in r["joueurs"]] == [(A[0], 3), (A[1], 3), (A[2], 3), (A[3], 1)]
       and "etranger" not in r["joueurs"][0], "effectif : rencontres jouées dans l'équipe ; statuts cachés des membres")

    # --- AC9. Covoiturage : convoqués, parents, capitaine ; places comptées ; une voiture par joueur
    r, msgs = compo5("ca5", R14, [A[0], A[1], A[3], K1], True)
    ok(a_qui(msgs) == ["jo5", "pa5"], "J4 publiée")
    CV = {"places": 2, "depart_lieu": " Parking  de la salle ", "depart_heure": "13:30"}
    ok(post(f"/rencontres/{R14}/covoiturages", tok("mem"), json=CV).status_code == 403, "covoiturage : membre non concerné")
    r = post(f"/rencontres/{R14}/covoiturages", tok("pa5"), json=CV)
    cv5 = r.json()["covoiturages"]
    ok(r.status_code == 200 and len(cv5) == 1 and (cv5[0]["conducteur"], cv5[0]["moi"], cv5[0]["libres"], cv5[0]["depart_lieu"])
       == ("Pauline C.", True, 2, "Parking de la salle"), f"parent d'un convoqué : propose sa voiture {cv5}")
    CV1 = cv5[0]["id"]
    ok(post(f"/rencontres/{R14}/covoiturages", tok("pa5"), json=CV).status_code == 409, "une voiture par conducteur")
    ok(post(f"/covoiturages/{CV1}/passagers", tok("jo5"), json={"joueur_id": A[1]}).json()["covoiturages"][0]["libres"] == 1,
       "convoqué inscrit")
    ok(post(f"/covoiturages/{CV1}/passagers", tok("pa5"), json={"joueur_id": K1}).json()["covoiturages"][0]["libres"] == 0,
       "le conducteur inscrit son enfant")
    ok(post(f"/covoiturages/{CV1}/passagers", tok("ca5"), json={"joueur_id": A[3]}).status_code == 409, "plus de place")
    ok(post(f"/covoiturages/{CV1}/passagers", tok("jo5"), json={"joueur_id": A[0]}).status_code == 403,
       "passager : soi ou ses enfants")
    r = get(f"/rencontres/{R14}", tok("jo5")).json()
    ok(r["covoiturage"] and r["covoiturages"][0]["passagers"] == [{"joueur_id": A[1], "nom": "Adulte2 C.", "mien": True},
                                                                  {"joueur_id": K1, "nom": "Kenzo C.", "mien": False}],
       f"passagers : « Prénom N. » {r['covoiturages']}")
    r = get(f"/rencontres/{R14}", tok("mem")).json()
    ok(not r["covoiturage"] and r["covoiturages"] == [] and len(r["compo"]) == 4, "membre non concerné : compo, pas de covoiturage")
    ok(req("DELETE", f"/covoiturages/{CV1}/passagers/{A[1]}", tok("jo5")).status_code == 200
       and req("DELETE", f"/covoiturages/{CV1}", tok("jo5")).status_code == 403, "passager retiré ; voiture : conducteur")
    ok(patch(f"/covoiturages/{CV1}", tok("pa5"), json={"places": 1}).status_code == 200
       and patch(f"/covoiturages/{CV1}", tok("jo5"), json={"places": 3}).status_code == 403, "places : conducteur")
    ok(post(f"/rencontres/{R13}/covoiturages", tok("ca5"), json=CV).status_code == 409, "rencontre jouée : plus de covoiturage")

    # --- AC10. Officiels du club ; juge-arbitre désigné par le bureau
    ok(post("/officiels", tok("mem"), json={"joueur_id": A[2], "grade": "JA1"}).status_code == 403, "officiels : bureau")
    r = post("/officiels", tok("bur"), json={"joueur_id": A[2], "grade": " ja1 "})
    ok(r.status_code == 200 and r.json()["grade"] == "JA1", f"grade en majuscules {r.text}")
    O5 = r.json()["id"]
    ok(post("/officiels", tok("bur"), json={"joueur_id": A[2], "grade": "JA1"}).status_code == 409, "même grade deux fois")
    post("/officiels", tok("bur"), json={"joueur_id": A[3], "grade": "AR"})
    ok([(o["joueur_id"], o["grade"]) for o in get("/officiels", tok("bur")).json()] == [(A[3], "AR"), (A[2], "JA1")]
       and all(get("/officiels", tok(c)).status_code == 403 for c in ("mem", "ca5")), "liste des officiels : bureau")
    ok(patch(f"/rencontres/{R14}", tok("bur"), json={"juge_arbitre_id": A[3]}).status_code == 400, "désignation : un JA")
    ok(patch(f"/rencontres/{R14}", tok("ca5"), json={"juge_arbitre_id": A[2]}).status_code == 403, "désignation : bureau")
    r = patch(f"/rencontres/{R14}", tok("bur"), json={"juge_arbitre_id": A[2], "prevenir": False})
    ok(r.json()["juge_arbitre"] == {"joueur_id": A[2], "nom": "Adulte3 CINQ"}, f"JA désigné {r.json()['juge_arbitre']}")
    ok(req("DELETE", f"/officiels/{O5}", tok("bur")).status_code == 200
       and sql("SELECT juge_arbitre_id FROM rencontres WHERE id = ?", (R14,)) == [(None,)], "plus JA : désignation retirée")

    # --- AC11. Changement de date, d'heure, report : convoqués prévenus (sauf qui agit)
    r, msgs = envoi4("ca5", "PATCH", f"/rencontres/{R14}", {"heure": "16:00"})
    ok(r.status_code == 200 and a_qui(msgs) == ["jo5", "pa5"]
       and (msgs[0]["title"], msgs[0]["body"]) == ("Rencontre modifiée : Ouroux 1", "J4 contre TT Chalon 3, sam. 28/11 à 16:00."),
       f"heure changée {msgs}")
    ok(envoi4("ca5", "PATCH", f"/rencontres/{R14}", {"heure": "16:30", "prevenir": False})[1] == []
       and envoi4("ca5", "PATCH", f"/rencontres/{R14}", {"heure": "16:30"})[1] == [], "sans prévenir ; sans changement")
    ok(patch(f"/rencontres/{R14}", tok("ca5"), json={"adversaire": "X"}).status_code == 403, "capitaine : pas l'adversaire")
    r, msgs = envoi4("ca5", "PATCH", f"/rencontres/{R14}", {"statut": "reportee"})
    ok(r.json()["statut"] == "reportee" and msgs[0]["title"] == "Rencontre reportée : Ouroux 1"
       and msgs[0]["body"] == "J4 contre TT Chalon 3 : nouvelle date à venir.", "report")
    r, msgs = envoi4("ca5", "PATCH", f"/rencontres/{R14}", {"statut": "prevue", "date": "2026-12-12"})
    ok(r.json()["date"] == "2026-12-12" and "sam. 12/12" in msgs[0]["body"], "nouvelle date")
    ok(patch(f"/rencontres/{R13}", tok("ca5"), json={"heure": "18:00"}).status_code == 409, "rencontre jouée : date figée")

    # --- AC12. Règles du club et statuts des joueurs (étranger, muté) : bureau
    regles_ = {x["code"]: x for x in get("/championnat/regles", tok("mem")).json()}
    ok(len(regles_) == len(championnat.REGLES) and regles_["brulage"]["valeur"] == 2 and regles_["mutes_max"]["valeur"] is None
       and regles_["points_max"]["divisions"] == [] and regles_["brulage"]["article"] == "RS II.112.1",
       "règles : valeurs FFTT")
    PM = {"code": "points_max", "division": "D4", "valeur": 550}
    ok(req("PUT", "/championnat/regles", tok("ca5"), json=PM).status_code == 403, "règles : bureau")
    ok(req("PUT", "/championnat/regles", tok("bur"), json=PM).status_code == 200, "CD71 : 550 points au plus en D4")
    ok(req("PUT", "/championnat/regles", tok("bur"), json={**PM, "code": "inconnue"}).status_code == 404
       and req("PUT", "/championnat/regles", tok("bur"), json={**PM, "division": None}).status_code == 400
       and req("PUT", "/championnat/regles", tok("bur"), json={"code": "meme_poule", "valeur": 5}).status_code == 400,
       "règle inconnue, division manquante, interrupteur à 0 ou 1")
    r = post(f"/rencontres/{R33}/controle", tok("bur"), json={"joueurs": [A[3]]})
    ok([a["message"] for a in r.json()["alertes"] if a["code"] == "points"] == ["Adulte4 C. a 1100 points : 550 au plus en D4."],
       "contrôle : points maximum de la division")
    ok(req("PUT", "/championnat/regles", tok("bur"), json={**PM, "division": "d4", "valeur": 600}).status_code == 200
       and {x["code"]: x for x in get("/championnat/regles", tok("bur")).json()}["points_max"]["divisions"]
       == [{"division": "d4", "valeur": 600}], "même division (casse) : remplacée")
    ok(req("DELETE", "/championnat/regles?code=points_max&division=D4", tok("bur")).status_code == 200
       and sql("SELECT COUNT(*) FROM regles WHERE code = 'points_max'") == [(0,)], "ligne de division retirée")
    ok(req("PUT", "/championnat/regles", tok("bur"), json={"code": "mutes_max", "valeur": 1}).status_code == 200
       and req("DELETE", "/championnat/regles?code=mutes_max", tok("bur")).status_code == 200
       and {x["code"]: x for x in get("/championnat/regles", tok("bur")).json()}["mutes_max"]["valeur"] is None,
       "règle générale effacée : valeur FFTT")
    ok(patch(f"/championnat/joueurs/{A[5]}", tok("ca5"), json={"etranger": True}).status_code == 403, "statuts : bureau")
    patch(f"/championnat/joueurs/{A[5]}", tok("bur"), json={"etranger": True})
    r = patch(f"/championnat/joueurs/{A[6]}", tok("bur"), json={"mute": True, "mutation_exceptionnelle": True,
                                                                "club_quitte": " Louhans "})
    ok(r.json() == {"joueur_id": A[6], "etranger": False, "mute": True, "mutation_exceptionnelle": True, "club_quitte": "Louhans"}
       and sql("SELECT mute_saison FROM joueurs WHERE id = ?", (A[6],)) == [(S5,)], f"muté pour la saison en cours {r.text}")
    ok({x["joueur_id"]: x["etranger"] for x in get("/championnat/joueurs", tok("bur")).json()}[A[5]] is True
       and get("/championnat/joueurs", tok("cb5")).status_code == 403, "liste des statuts : bureau")
    ok("etranger" in get(f"/equipes/{E2}", tok("cb5")).json()["joueurs"][0]
       and "etranger" not in get(f"/equipes/{E2}", tok("jo5")).json()["joueurs"][0], "statuts : capitaines et bureau")
    r = post(f"/rencontres/{R23}/controle", tok("cb5"), json={"joueurs": [A[6], A[5]]})
    ok(("mutation", A[6]) in codes_api(r), "mutation exceptionnelle : club quitté dans la poule (Louhans 2)")

    # --- AC13. Tâche quotidienne : dispos à J-7 puis J-3 (sans réponse), rappel la veille ; jamais deux fois
    R15 = post("/rencontres", tok("bur"), json={**RC, "journee": 5, "date": "2026-12-05", "adversaire": "Gueugnon 1",
                                               "lieu": None, "adresse": None}).json()["id"]
    post("/rencontres", tok("bur"), json={**RC, "equipe_id": E2, "journee": 5, "date": "2026-12-05", "adversaire": "Digoin 1"})
    jour5("2026-11-28")
    dispo5("jo5", A[1], 5, "dispo")
    expo.appels.clear()
    r = tache4().json()
    msgs = expo.messages()
    ok((r["rappels_dispos"], r["rappels_veille"]) == (1, 0) and a_qui(msgs) == ["ca5", "pa5"]
       and (msgs[0]["title"], msgs[0]["body"], msgs[0]["data"]["lien"])
       == ("Disponibilités", "Donne tes dispos pour la J5 (sam. 05/12).", "/dispos"),
       f"J-7 : joueurs des équipes sans réponse (pas Joël, qui a répondu) {r} {a_qui(msgs)}")
    ok(tache4().json()["rappels_dispos"] == 0, "relancée le même jour : rien")
    jour5("2026-12-02")
    ok(tache4().json()["rappels_dispos"] == 1, "J-3 : nouveau rappel")
    compo5("ca5", R15, A[:4], True)
    jour5("2026-12-04")
    expo.appels.clear()
    r = tache4().json()
    msgs = expo.messages()
    veille = [m for m in msgs if m["title"].startswith("Demain")]
    ok((r["rappels_dispos"], r["rappels_veille"]) == (0, 1) and a_qui(veille) == ["ca5", "jo5"]
       and veille[0]["title"] == "Demain : Ouroux 1" and veille[0]["body"] == "Contre Gueugnon 1, sam. 05/12 à 17:00.",
       f"veille : convoqués et capitaine {r} {a_qui(msgs)}")
    reste = [m for m in msgs if m not in veille]
    ok(r["rappels_equipes"] == 1 and a_qui(reste) == ["cb5"] and (reste[0]["title"], reste[0]["body"], reste[0]["channelId"])
       == ("À compléter : Ouroux 2", "J5 contre Digoin 1, sam. 05/12 à 17:00 : composition à publier.", "general"),
       f"équipe pas prête : son capitaine le sait {reste}")
    encore = tache4().json()
    ok((encore["rappels_veille"], encore["rappels_equipes"]) == (0, 0), "veille, équipes à compléter : une seule fois")

    # --- AC14. Phase 2 : équipes recopiées ; fiche joueur ; suppressions
    ok(post("/championnat/copie", tok("ca5"), json={"saison": S5, "phase": 2}).status_code == 403, "copie : bureau")
    r = post("/championnat/copie", tok("bur"), json={"saison": S5, "phase": 2})
    ok(r.status_code == 200 and r.json()["equipes"] == 4, f"phase 2 : 4 équipes recopiées {r.text}")
    ok(post("/championnat/copie", tok("bur"), json={"saison": S5, "phase": 2}).status_code == 409, "phase déjà remplie")
    p2 = get(f"/championnat?saison={S5}&phase=2", tok("mem")).json()
    E1B = next(e["id"] for e in p2["equipes"] if e["nom"] == "Ouroux 1")
    ok([e["nom"] for e in p2["equipes"]] == ["Ouroux 1", "Ouroux 2", "Ouroux 3", "Ouroux F"]
       and [j["joueur_id"] for j in get(f"/equipes/{E1B}", tok("mem")).json()["joueurs"]] == A[:4],
       "noms, capitaines et effectifs recopiés")
    f5 = get(f"/joueurs/{A[4]}", tok("mem")).json()["equipes"]
    ok([(e["id"], e["phase"], e["titulaire"], e["rencontres"]) for e in f5][:2] == [(E1, 1, None, 2), (E2, 1, True, 1)]
       and len(f5) == 3, f"fiche : équipes de la saison, remplacement compris {f5}")
    ok(req("DELETE", f"/equipes/{E1}", tok("bur")).status_code == 409
       and req("DELETE", f"/rencontres/{R11}", tok("bur")).status_code == 409, "rencontres jouées : gardées (brûlage)")
    ok(req("DELETE", f"/equipes/{E1B}", tok("bur")).status_code == 200
       and sql("SELECT COUNT(*) FROM equipe_joueurs WHERE equipe_id = ?", (E1B,)) == [(0,)], "équipe sans rencontre jouée : effacée")
    ok(req("DELETE", f"/rencontres/{R15}", tok("ca5")).status_code == 403 and req("DELETE", f"/rencontres/{R15}", tok("bur")).status_code == 200
       and sql("SELECT COUNT(*) FROM compositions WHERE rencontre_id = ?", (R15,)) == [(0,)], "rencontre prévue effacée (bureau)")

    # --- AC15. Comptes supprimés (RGPD) : covoiturages du conducteur, capitaine, auteur des dispos
    for qui in ("pa5", "ca5", "jo5"):
        ok(req("DELETE", "/moi", tok(qui), json={"mdp": MDP}).status_code == 200, f"{qui} supprime son compte")
    ok(sql("SELECT COUNT(*) FROM covoiturages WHERE conducteur_id = ?", (U["pa5"]["id"],)) == [(0,)]
       and sql("SELECT COUNT(*) FROM passagers WHERE covoiturage_id = ?", (CV1,)) == [(0,)]
       and sql("SELECT capitaine_id FROM equipes WHERE id = ?", (E1,)) == [(None,)]
       and sql("SELECT maj_par, statut FROM disponibilites WHERE joueur_id = ? AND journee = 3", (A[1],)) == [(None, "incertain")],
       "plus de trace des comptes ; dispos et équipes gardées")

entrainements.maintenant = heure_ent5
push.reinitialiser()
expo.vider()

# =====================================================================
# AD. Lot 6 : tournoi interne complet. Joueurs « TOURNOI » et invités inventés ; heure de Paris réglable (clôture des
#     inscriptions) ; scores aléatoires à graine fixe.
# =====================================================================
H6 = [datetime(2026, 12, 5, 14, 0, tzinfo=PARIS)]
heure_ent6 = entrainements.maintenant
entrainements.maintenant = lambda: H6[0]
for table in ("tickets_push", "appareils", "preferences_notif"):
    sql(f"DELETE FROM {table}")
push.reinitialiser()
expo.vider()
securite.reinitialiser_limite()
TRN = api.tournois


def joueur6(prenom, points, actif=1):
    """Licencié du registre ; ses points à la fausse FFTT."""
    licence = f"79{len(faux_fftt.licences):05}"
    conn_ = database.get_db_connection()
    try:
        jid = database.insert(conn_.cursor(), "INSERT INTO joueurs (club_id, licence, nom, prenom, points, categorie, "
                              "type_licence, actif) VALUES (1, ?, 'TOURNOI', ?, NULL, 'S', 'competition', ?)",
                              (licence, prenom, actif))
        conn_.commit()
    finally:
        conn_.close()
    licence_fftt(licence, "TOURNOI", prenom, points)
    return jid


def tournoi6(**corps):
    r_ = post("/tournois", tok("ent"), json={"nom": "Open 6", **corps})
    ok(r_.status_code == 200, f"tournoi créé {r_.text}")
    return r_.json()["id"]


def vue6(tid, qui="ent"):
    return get(f"/tournois/{tid}", tok(qui)).json()


def score6(mid, s1=0, s2=0, qui="ent", **kw):
    return post("/tournois/match", tok(qui), json={"match_id": mid, "score1": s1, "score2": s2, **kw})


def inscrire6(tid, qui="ent", **corps):
    return post("/tournois/inscription", tok(qui), json={"tournoi_id": tid, **corps})


def placer6(mid, table, qui="ent"):
    return post(f"/tournois/matchs/{mid}/table", tok(qui), json={"table": table})


def invites6(tid, n, rnd):
    for i in range(n):
        ok(inscrire6(tid, nom_invite=f"Inv{i:02}", points=rnd.randint(500, 2000)).status_code == 200, "invité inscrit")


def jouer6(tid, rnd, n=3):
    """Joue les matchs de la phase en cours (scores aléatoires) jusqu'à ce qu'il n'en reste aucun."""
    for _ in range(40):
        d = vue6(tid)
        if d["tournoi"]["status"] == "poules":
            todo = [m for p in d["poules"] for m in p["matchs"] if not m["termine"]]
        else:
            todo = [m for tb in d["tableaux"] for m in tb["matchs"] if not m["termine"]]
        if not todo:
            return d
        for m in todo:
            perdant = rnd.randint(0, n - 1)
            r_ = score6(m["id"], *((n, perdant) if rnd.random() < 0.5 else (perdant, n)))
            ok(r_.status_code == 200, f"score {r_.text}")
    raise AssertionError("tournoi sans fin")


def lancer6(tid, rnd):
    ok(post(f"/tournois/{tid}/generation", tok("ent")).status_code == 200, "poules générées")
    jouer6(tid, rnd)
    r_ = post(f"/tournois/{tid}/cloture-poules", tok("ent"))
    ok(r_.status_code == 200, f"tableaux générés {r_.text}")
    return r_.json()


def match6(d, a, b):
    return next(m for m in [*(x for p in d["poules"] for x in p["matchs"]), *(x for tb in d["tableaux"] for x in tb["matchs"])]
                if {m["j1"], m["j2"]} == {a, b})


def annonce6(tid):
    r_ = sql("SELECT titre, contenu, type, important FROM posts WHERE cle = ?", (f"tournoi:1:{tid}",))
    return r_[0] if r_ else None


with TestClient(api.app) as anon:
    for cle6, prenom6 in (("m6a", "Marius"), ("m6p", "Pia"), ("m6b", "Basile")):
        nouveau_compte(cle6, prenom6, "Six")
    P = [joueur6(f"Tp{i}", 1600 - 100 * i) for i in range(8)]  # 1600 à 900 points
    lier("m6a", P[0], "moi")
    lier("m6p", P[1], "enfant")
    lier("m6b", P[2], "moi")
    TOK6 = {appareil(q, f"t6-{q}")[1]: q for q in ("m6a", "m6p", "m6b")}
    NP = [f"Tp{i} TOURNOI" for i in range(8)]

    def a_qui6():
        return sorted((TOK6[m["to"]], m["title"], m["body"]) for m in expo.messages())

    # --- AD1. Création et réglages : organisateur (entraîneur et plus) ; valeurs par défaut ; modification, suppression
    ok(post("/tournois", tok("mem"), json={"nom": "X"}).status_code == 403, "membre : pas de création")
    for corps in ({"manches": 5}, {"manches": 1}, {"arbitrage": "tirage"}, {"cloture": "2026-12-05 20:00"},
                  {"jour": "05/12/2026"}, {"heure": "25:00"}, {"nb_tables": 0}, {"handicap_pas": 5}):
        ok(post("/tournois", tok("ent"), json={"nom": "X", **corps}).status_code == 422, f"réglage invalide {corps}")
    T1 = tournoi6(jour="2026-12-12", heure="14:00", cloture="2026-12-10T20:00", description=" Lots aux 3 premiers ")
    d = vue6(T1, "mem")
    CLES = ("jour", "heure", "cloture", "description", "double", "manches", "places", "consolante", "detail",
            "handicap_pas", "handicap_max", "arbitrage", "nb_tables", "status", "ouvert", "nb_inscrits")
    ok({k: d["tournoi"][k] for k in CLES} == {
        "jour": "2026-12-12", "heure": "14:00", "cloture": "2026-12-10T20:00", "description": "Lots aux 3 premiers",
        "double": False, "manches": 3, "places": False, "consolante": False, "detail": False, "handicap_pas": None,
        "handicap_max": None, "arbitrage": "aucun", "nb_tables": 4, "status": "inscription", "ouvert": True,
        "nb_inscrits": 0}, f"par défaut : 3 manches gagnantes, simple, aucun arbitre proposé {d['tournoi']}")
    ok((d["inscrits"], d["poules"], d["tableaux"], d["file"], d["attente"], d["classement"]) == ([], [], [], [], 0, [])
       and [(x["num"], x["match"]) for x in d["tables"]] == [(1, None), (2, None), (3, None), (4, None)],
       "tournoi vide : 4 tables libres")
    ok(patch(f"/tournois/{T1}", tok("mem"), json={"nb_tables": 2}).status_code == 403, "membre : pas de réglage")
    ok(patch(f"/tournois/{T1}", tok("ent"), json={"nom": None}).status_code == 400
       and patch(f"/tournois/{T1}", tok("ent"), json={"nom": "  "}).status_code == 400, "nom obligatoire")
    r = patch(f"/tournois/{T1}", tok("ent"), json={"handicap_pas": 100, "cloture": None, "nb_tables": 6})
    t_ = vue6(T1)["tournoi"]
    ok(r.status_code == 200 and (t_["handicap_pas"], t_["handicap_max"], t_["cloture"], t_["nb_tables"]) == (100, 7, None, 6),
       f"handicap : 7 points au plus par défaut ; clôture retirée ; 6 tables {r.text} {t_}")
    ok(req("DELETE", f"/tournois/{T1}", tok("mem")).status_code == 403, "membre : pas de suppression")
    ok(req("DELETE", f"/tournois/{T1}", tok("ent")).status_code == 200 and get(f"/tournois/{T1}", tok("ent")).status_code == 404,
       "tournoi effacé")

    # --- AD2. Inscriptions des membres jusqu'à la clôture (heure de Paris), désinscription ; l'organisateur jusqu'au lancement
    T2 = tournoi6(cloture="2026-12-06T12:00")
    ok(inscrire6(T2, "m6a", joueur_id=P[0]).status_code == 200 and inscrire6(T2, "m6p", joueur_id=P[1]).status_code == 200,
       "membre et parent inscrivent leurs licenciés avant la clôture")
    ok(inscrire6(T2, "m6a", joueur_id=P[1]).status_code == 403 and inscrire6(T2, "m6p", joueur_id=P[1]).status_code == 409,
       "licencié d'un autre compte : refusé ; déjà inscrit : 409")
    r = inscrire6(T2, "m6a", joueur_id=P[3], partenaire_id=P[0])
    ok(r.status_code == 400 and r.json()["detail"] == "Tournoi en simple : pas de partenaire.", f"simple : sans partenaire {r.text}")
    l6 = {t["id"]: t for t in get("/tournois", tok("m6a")).json()}[T2]
    ok((l6["nb_inscrits"], l6["inscrit"], l6["ouvert"], l6["podium"], l6["double"]) == (2, True, True, [], False),
       f"liste : nombre d'inscrits, inscrit, ouvert {l6}")
    ok({t["id"]: t for t in get("/tournois", tok("m6b")).json()}[T2]["inscrit"] is False, "liste : pas inscrit")
    pid = {p["nom"]: p["id"] for p in vue6(T2)["inscrits"]}
    ok([(p["nom"], p["moi"]) for p in vue6(T2, "m6p")["inscrits"]] == [(NP[0], False), (NP[1], True)],
       "« moi » : les inscrits du compte")
    ok(req("DELETE", f"/tournois/{T2}/participants/{pid[NP[1]]}", tok("m6a")).status_code == 403, "un membre ne retire pas un autre")
    ok(req("DELETE", f"/tournois/{T2}/participants/{pid[NP[0]]}", tok("m6a")).status_code == 200
       and inscrire6(T2, "m6a", joueur_id=P[0]).status_code == 200, "un membre se retire, puis se réinscrit")
    pid = {p["nom"]: p["id"] for p in vue6(T2)["inscrits"]}
    H6[0] = datetime(2026, 12, 6, 12, 0, tzinfo=PARIS)
    r = inscrire6(T2, "m6b", joueur_id=P[2])
    ok(r.status_code == 409 and r.json()["detail"] == "Les inscriptions de ce tournoi sont closes.", f"clôture passée {r.text}")
    r = req("DELETE", f"/tournois/{T2}/participants/{pid[NP[0]]}", tok("m6a"))
    ok(r.status_code == 409 and r.json()["detail"] == "Inscriptions closes : demande à l'organisateur.", f"désinscription close {r.text}")
    ok({t["id"]: t for t in get("/tournois", tok("m6a")).json()}[T2]["ouvert"] is False, "liste : inscriptions closes")
    ok(inscrire6(T2, joueur_id=P[2]).status_code == 200 and inscrire6(T2, nom_invite="Invité", points=1200).status_code == 200,
       "l'organisateur inscrit encore après la clôture")
    ok(inscrire6(T2, nom_invite="Trop fort", points=6000).status_code == 400, "points d'un invité : 5000 au plus")
    ok(req("DELETE", f"/tournois/{T2}/participants/{pid[NP[1]]}", tok("ent")).status_code == 200, "l'organisateur retire un inscrit")
    ok(post(f"/tournois/{T2}/generation", tok("ent")).status_code == 200, "poules lancées")
    ok(req("DELETE", f"/tournois/{T2}/participants/{pid[NP[0]]}", tok("ent")).status_code == 409, "poules lancées : plus de retrait")
    ok(patch(f"/tournois/{T2}", tok("ent"), json={"manches": 2}).status_code == 409
       and patch(f"/tournois/{T2}", tok("ent"), json={"consolante": True}).status_code == 200, "après le lancement : plus le format, "
       "mais encore la consolante")
    H6[0] = datetime(2026, 12, 5, 14, 0, tzinfo=PARIS)

    # --- AD3. Double : paires de deux joueurs (le membre en fait partie), partenaire invité par l'organisateur seul
    T3 = tournoi6(double=True)
    for corps, statut, quoi in (({"joueur_id": P[0]}, 400, "partenaire obligatoire"),
                                ({"joueur_id": P[0], "partenaire_id": P[0]}, 400, "deux joueurs différents"),
                                ({"joueur_id": P[0], "nom_invite2": "Copain"}, 403, "membre : pas de partenaire invité"),
                                ({"joueur_id": P[3], "partenaire_id": P[4]}, 403, "membre : la paire doit le compter")):
        ok(inscrire6(T3, "m6a", **corps).status_code == statut, f"double : {quoi}")
    ok(inscrire6(T3, "m6a", joueur_id=P[5], partenaire_id=P[0]).status_code == 200, "membre : paire avec un partenaire du club")
    ok(inscrire6(T3, "m6p", joueur_id=P[1], partenaire_id=P[5]).status_code == 409, "partenaire déjà inscrit dans une paire")
    ok(inscrire6(T3, nom_invite="Ext A", points=900, nom_invite2="Ext B", points2=700).status_code == 200
       and inscrire6(T3, joueur_id=P[6], nom_invite2="Ext C", points2=1000).status_code == 200, "organisateur : paires avec invités")
    pts3 = {p["nom"]: p["points"] for p in get(f"/tournois/{T3}/participants", tok("mem")).json()}
    ok(pts3 == {f"{NP[5]} / {NP[0]}": 2700, f"{NP[6]} / Ext C": 2000, "Ext A / Ext B": 1600},
       f"paires : « A / B », points additionnés {pts3}")
    ok(patch(f"/tournois/{T3}", tok("ent"), json={"double": False}).status_code == 409, "inscrits : simple ou double figé")
    ok(TRN.handicap({"handicap_pas": 100, "handicap_max": 7, "double": 1}, 2700, 2000) == {"joueur": 2, "points": 3},
       "handicap en double : écart des moyennes (350 points : 3)")
    ok([TRN._court({"prenom1": "Léa", "nom1": "Martin", "nom_invite": None, "prenom2": None, "nom2": None,
                    "nom_invite2": "Jean  de la Tour"}), TRN._court({"prenom1": None, "nom1": None, "nom_invite": "Gus",
                                                                    "prenom2": None, "nom2": None, "nom_invite2": None})]
       == ["Léa M. / Jean D.", "Gus"], "notifications : « Prénom N. », invités compris")

    # --- AD4. Saisie : manches gagnantes, détail des manches (11 points, 2 d'écart), forfait ; organisateur seul
    T5 = tournoi6(manches=2)
    for j in P[:3]:
        inscrire6(T5, joueur_id=j)
    post(f"/tournois/{T5}/generation", tok("ent"))
    m1, m2, _ = [m for p in vue6(T5)["poules"] for m in p["matchs"]]
    r = score6(m1["id"], 3, 1)
    ok(r.status_code == 400 and r.json()["detail"] == "Score impossible : la partie se joue en 2 manches gagnantes."
       and score6(m1["id"], 1, 1).status_code == 400, f"2 manches gagnantes : 3-1 et 1-1 refusés {r.text}")
    ok(score6(m1["id"], 2, 1).status_code == 200, "2-1 accepté")
    ok(score6(m2["id"], 2, 0, qui="mem").status_code == 403, "membre : pas de saisie de score")
    ok(score6(m2["id"], forfait=1).status_code == 200, "forfait du joueur 1")
    mm = next(m for p in vue6(T5)["poules"] for m in p["matchs"] if m["id"] == m2["id"])
    ok((mm["s1"], mm["s2"], mm["forfait"], mm["termine"], mm["manches"]) == (0, 2, 1, True, None), f"forfait : 0-2 {mm}")
    T6 = tournoi6(detail=True)
    for j in P[:3]:
        inscrire6(T6, joueur_id=j)
    post(f"/tournois/{T6}/generation", tok("ent"))
    q1, q2, _ = [m for p in vue6(T6)["poules"] for m in p["matchs"]]
    r = score6(q1["id"], 3, 0)
    ok(r.status_code == 400 and r.json()["detail"] == "Ce tournoi demande le détail des manches (ex. 11-8).", "détail demandé")
    for manches, attendu in (([[11, 10], [11, 5], [11, 5]], "Manche 1 impossible : 11-10."),
                             ([[11, 5], [13, 10], [11, 5]], "Manche 2 impossible : 13-10."),
                             ([[9, 7], [11, 5], [11, 5]], "Manche 1 impossible : 9-7."),
                             ([[11, 5]] * 4, "Manche en trop : la partie était déjà gagnée."),
                             ([[11, 5], [11, 5]], "Partie inachevée : elle se joue en 3 manches gagnantes."),
                             ([[11, 5, 3]], "Une manche s'écrit avec deux scores (ex. 11-8).")):
        r = score6(q1["id"], manches=manches)
        ok(r.status_code == 400 and r.json()["detail"] == attendu, f"détail refusé {manches} {r.text}")
    ok(score6(q1["id"], manches=[[11, 8], [9, 11], [12, 10], [14, 12]]).status_code == 200, "détail valide (12-10, 14-12)")
    ok(score6(q2["id"], forfait=2).status_code == 200, "forfait : sans détail")
    mm = {m["id"]: m for p in vue6(T6)["poules"] for m in p["matchs"]}
    ok((mm[q1["id"]]["s1"], mm[q1["id"]]["s2"], mm[q1["id"]]["manches"]) == (3, 1, [[11, 8], [9, 11], [12, 10], [14, 12]])
       and (mm[q2["id"]]["s1"], mm[q2["id"]]["s2"]) == (3, 0), "score en manches tiré du détail ; forfait 3-0")

    # --- AD5. Classement d'une poule (FFTT) : points-parties 2-1-0, égalités départagées entre les seuls joueurs concernés
    T7 = tournoi6()
    for j in P[3:6]:
        inscrire6(T7, joueur_id=j)
    post(f"/tournois/{T7}/generation", tok("ent"))
    d = vue6(T7)
    for a, b in ((NP[3], NP[4]), (NP[4], NP[5])):
        m = match6(d, a, b)
        score6(m["id"], *((3, 0) if m["j1"] == a else (0, 3)))
    m = match6(d, NP[5], NP[3])
    score6(m["id"], forfait=1 if m["j1"] == NP[3] else 2)
    ok([(j["nom"], j["pp"], j["victoires"], j["joues"]) for j in vue6(T7)["poules"][0]["joueurs"]]
       == [(NP[4], 3, 1, 2), (NP[5], 3, 1, 2), (NP[3], 2, 1, 2)],
       "forfait : 0 point-partie ; les deux suivants départagés par leur partie (sans forfait : 3 ex aequo)")
    cp = TRN.classer_poule
    ok(cp([1, 2, 3, 4], {1: 500, 2: 2000, 3: 500, 4: 2000}, [(1, 2, 3, 2), (1, 3, 3, 0), (2, 3, 3, 0), (2, 4, 3, 0),
                                                            (3, 4, 3, 1), (4, 1, 3, 0)]) == [1, 2, 3, 4],
       "égalités à deux : la partie qui les a opposés, avant les points de départ")
    ok(cp([1, 2, 3, 4], {1: 500, 2: 900, 3: 800, 4: 2000}, [(1, 2, 3, 0), (2, 3, 3, 1), (3, 1, 3, 2), (1, 4, 3, 0),
                                                           (2, 4, 3, 0), (3, 4, 3, 0)]) == [1, 3, 2, 4],
       "égalité à trois : quotient des manches entre eux (5/3, 4/5, 3/4)")
    egal = [(1, 2, 3, 1, 0, 44, 30), (2, 3, 3, 1, 0, 40, 38), (3, 1, 3, 1, 0, 45, 41)]
    ok(cp([1, 2, 3], {1: 500, 2: 900, 3: 800}, egal) == [1, 3, 2], "même quotient de manches : quotient des points de jeu")
    ok(cp([1, 2, 3], {1: 500, 2: 900, 3: 800}, [m_[:4] for m_ in egal]) == [2, 3, 1], "sans détail des manches : points de départ")

    # --- AD6. « Tous classés » : de 3 à 40 joueurs, avec et sans exempts ; chacun obtient une place, toutes distinctes
    rnd = random.Random(6)
    vus = set()
    for n in range(3, 41):
        t = tournoi6(nom=f"TC{n}", places=True)
        invites6(t, n, rnd)
        info = lancer6(t, rnd)
        q = info["qualifies"]
        tbx = {tb["cle"]: tb for tb in vue6(t)["tableaux"]}
        ok((tbx["Tableau"]["debut"], tbx["Tableau"]["fin"]) == (1, q)
           and (tbx["Consolante"]["debut"], tbx["Consolante"]["fin"]) == (q + 1, n),
           f"n={n} : tableau des places 1 à {q}, puis {q + 1} à {n} {[(k, v['debut'], v['fin']) for k, v in tbx.items()]}")
        vus.add((info["exempts"] > 0, tbx["Consolante"]["taille"] > n - q))
        d = jouer6(t, rnd)
        ok(d["tournoi"]["status"] == "termine", f"n={n} : terminé")
        ok(sorted(c["place"] for c in d["classement"]) == list(range(1, n + 1))
           and sorted(c["id"] for c in d["classement"]) == sorted(p["id"] for p in d["inscrits"]),
           f"n={n} : {n} places distinctes {[c['place'] for c in d['classement']]}")
        ok(sorted(sql("SELECT place FROM participants_tournoi WHERE tournoi_id = ?", (t,))) == [(i,) for i in range(1, n + 1)],
           f"n={n} : places enregistrées")
        if n == 14:
            a6 = annonce6(t)
            ok(a6[0] == "Résultats : TC14" and a6[1].split("\n") == [f"{c['place']}. {c['nom']}" for c in d["classement"]]
               and a6[2:] == ("tournoi", 0), f"14 joueurs : 14 places distinctes, annonce du classement complet {a6}")
    ok(vus == {(True, True), (True, False), (False, True), (False, False)}, f"exempts : tableau et consolante, avec et sans {vus}")

    # --- AD7. Sans « tous classés » : ex aequo (demi-finalistes 3es...) ; consolante pour les non-qualifiés
    T8 = tournoi6(consolante=True)
    invites6(T8, 14, rnd)
    lancer6(T8, rnd)
    d = jouer6(T8, rnd)
    ok(d["tournoi"]["status"] == "termine" and sorted(c["place"] for c in d["classement"])
       == [1, 2, 3, 3, 5, 5, 5, 5, 9, 10, 11, 11, 13, 13], f"places ex aequo {[c['place'] for c in d['classement']]}")
    a6 = annonce6(T8)
    ok(a6[0] == "Résultats : Open 6" and a6[1].startswith("1. ") and "\n\nConsolante\n9. " in a6[1]
       and any(", " in ligne and ligne.startswith("5. ") for ligne in a6[1].split("\n")), f"annonce : tableau, puis consolante {a6}")
    p8 = get(f"/tournois/{T8}/poules", tok("mem")).json()
    ok({"Tableau", "Consolante"} <= set(p8) and all(m["termine"] for m in p8["Consolante"]["matchs"]),
       "ancienne route : clés Tableau et Consolante")

    # --- AD8. Corrections en « tous classés » : vainqueur et perdant remplacés ; refus si un match suivant est joué
    T9 = tournoi6(places=True)
    invites6(T9, 6, rnd)
    lancer6(T9, rnd)
    demi = [m for m in vue6(T9)["tableaux"][0]["matchs"] if m["taille"] == 4]
    for m in demi:
        score6(m["id"], 3, 0)
    tab = {(m["place"], m["taille"]): m for m in vue6(T9)["tableaux"][0]["matchs"]}
    ok((tab[(1, 2)]["tour"], tab[(3, 2)]["tour"]) == ("Finale", "Places 3-4")
       and (tab[(1, 2)]["j1"], tab[(1, 2)]["j2"], tab[(3, 2)]["j1"], tab[(3, 2)]["j2"])
       == (demi[0]["j1"], demi[1]["j1"], demi[0]["j2"], demi[1]["j2"]), "vainqueurs en finale, perdants pour la 3e place")
    ok(score6(demi[0]["id"], 1, 3).status_code == 200, "correction d'une demi-finale")
    tab = {(m["place"], m["taille"]): m for m in vue6(T9)["tableaux"][0]["matchs"]}
    ok((tab[(1, 2)]["j1"], tab[(3, 2)]["j1"]) == (demi[0]["j2"], demi[0]["j1"]), "finale et 3e place : joueurs échangés")
    ok(score6(tab[(3, 2)]["id"], 3, 2).status_code == 200, "3e place jouée")
    r = score6(demi[0]["id"], 3, 1)
    ok(r.status_code == 409 and r.json()["detail"] == "Le match suivant a déjà été joué : correction impossible.",
       f"vainqueur changé alors que la 3e place est jouée : refusé {r.text}")
    ok(score6(demi[0]["id"], 2, 3).status_code == 200, "même vainqueur, autre score : accepté")

    # --- AD9. Tables : file des matchs prêts (deux joueurs libres), appel automatique, arbitre proposé (perdant), notifications
    T10 = tournoi6(nb_tables=2, arbitrage="perdant")
    for j in P[:3]:
        inscrire6(T10, joueur_id=j)
    for nom6, pts6 in (("Gaston", 1350), ("Gilles", 1250), ("Gina", 1150), ("Gus", 1050)):
        inscrire6(T10, nom_invite=nom6, points=pts6)
    expo.appels.clear()
    post(f"/tournois/{T10}/generation", tok("ent"))
    d = vue6(T10, "m6p")
    ok([p["lettre"] for p in d["poules"]] == ["A", "B"]
       and [j["nom"] for j in d["poules"][0]["joueurs"]] == [NP[0], "Gaston", "Gilles"], "poules A (3) et B (4)")
    ok([(x["num"], x["match"]["j1"], x["match"]["j2"], x["match"]["arbitre"], x["match"]["moi"]) for x in d["tables"]]
       == [(1, "Gaston", "Gilles", NP[0], False), (2, NP[1], "Gus", None, True)],
       f"premier tour : poule A puis poule B ; table neuve : arbitre libre de la poule, sauf s'il a un match prêt ; "
       f"« moi » pour le parent {d['tables']}")
    ok([(m["j1"], m["j2"]) for m in d["file"]] == [(NP[2], "Gina")] and d["attente"] == 6,
       f"file : le seul match aux deux joueurs libres ; 6 en attente d'un joueur {d['file']} {d['attente']}")
    ok(a_qui6() == [("m6a", "Table 1 : arbitrage", "Gaston contre Gilles (poule A)."),
                    ("m6p", "Table 2 : Tp1 T.", "Contre Gus (poule B).")], f"appel notifié au parent, à l'arbitre {a_qui6()}")
    ok(expo.messages()[0]["data"] == {"lien": f"/tournoi/{T10}", "categorie": "tournois"}
       and expo.messages()[0]["channelId"] == "tournois" and expo.messages()[0]["tag"] == f"tournoi-{T10}",
       "catégorie Tournois, lien vers le tournoi")
    expo.appels.clear()
    avancer(minutes=1)
    score6(d["tables"][0]["match"]["id"], 3, 1)
    d = vue6(T10)
    ok((d["tables"][0]["match"]["j1"], d["tables"][0]["match"]["j2"], d["tables"][0]["match"]["arbitre"])
       == (NP[2], "Gina", "Gilles"), f"table 1 libérée : match suivant, arbitré par le perdant {d['tables'][0]}")
    ok(a_qui6() == [("m6b", "Table 1 : Tp2 T.", "Contre Gina (poule B).")], f"appel notifié {a_qui6()}")
    ok(all(m["j2"] != "Gilles" and m["j1"] != "Gilles" for m in d["file"]), "l'arbitre ne joue pas pendant son arbitrage")
    r = placer6(d["file"][0]["id"], 1)
    ok(r.status_code == 409 and r.json()["detail"] == "La table 1 est occupée.", f"table occupée {r.text}")
    ok(placer6(d["tables"][0]["match"]["id"], 3).status_code == 400, "table au-delà du nombre de tables")
    ok(placer6(d["tables"][0]["match"]["id"], None, qui="mem").status_code == 403, "membre : pas d'appel")
    expo.appels.clear()
    ok(placer6(d["tables"][0]["match"]["id"], None).status_code == 200, "match remis en attente")
    d = vue6(T10)
    ok((d["tables"][0]["match"]["j1"], d["tables"][0]["match"]["j2"], d["tables"][0]["match"]["arbitre"])
       == (NP[0], "Gilles", "Gaston") and (d["file"][0]["j1"], d["file"][0]["j2"]) == (NP[2], "Gina"),
       f"la table prend le match suivant (arbitre : un joueur libre de la poule) ; le match remis passe en tête {d['tables']}")
    ok(a_qui6() == [("m6a", "Table 1 : Tp0 T.", "Contre Gilles (poule A).")], f"appel notifié {a_qui6()}")
    occupe = next(m for p in d["poules"] for m in p["matchs"] if {m["j1"], m["j2"]} == {NP[1], "Gina"})
    pref("m6b", "tournois", 0)
    expo.appels.clear()
    ok(patch(f"/tournois/{T10}", tok("ent"), json={"nb_tables": 3}).status_code == 200, "une table de plus")
    d = vue6(T10)
    ok((d["tables"][2]["match"]["j1"], d["tables"][2]["match"]["j2"]) == (NP[2], "Gina") and expo.messages() == [],
       "table 3 : appel aussitôt ; notification désactivée par le compte")
    t3 = d["tables"][2]["match"]["id"]
    ok(placer6(t3, None).status_code == 200 and vue6(T10)["tables"][2]["match"] is None,
       "remis en attente : aucun autre match prêt, la table 3 reste libre")
    r = placer6(occupe["id"], 3)
    ok(r.status_code == 409 and r.json()["detail"] == "Un des joueurs est en train de jouer sur une autre table.",
       f"appel manuel : un joueur déjà en jeu {r.text}")
    ok(placer6(t3, 3).status_code == 200 and vue6(T10)["tables"][2]["match"]["id"] == t3, "appel manuel sur une table libre")

    # --- AD10. Handicap : 1 point d'avance par 100 points d'écart, 7 au plus, au moins bien classé
    T11 = tournoi6(handicap_pas=100)
    inscrire6(T11, joueur_id=P[0])
    inscrire6(T11, nom_invite="Faible", points=1180)
    inscrire6(T11, nom_invite="Débutant", points=500)
    post(f"/tournois/{T11}/generation", tok("ent"))
    d = vue6(T11)
    hs = {}
    for m in d["poules"][0]["matchs"]:
        h = m["handicap"]
        hs[frozenset((m["j1"], m["j2"]))] = (m["j1"] if h["joueur"] == 1 else m["j2"], h["points"])
    ok(hs == {frozenset((NP[0], "Faible")): ("Faible", 4), frozenset((NP[0], "Débutant")): ("Débutant", 7),
              frozenset(("Faible", "Débutant")): ("Débutant", 6)}, f"handicaps (420, 1100 plafonné, 680) {hs}")

    # --- AD11. Fin : places, annonce, palmarès (licenciés encore au club), fiche joueur ; correction ; suppression
    T12 = tournoi6(nom="Coupe 6")
    for j in P[:4]:
        inscrire6(T12, joueur_id=j)
    post(f"/tournois/{T12}/generation", tok("ent"))
    d = vue6(T12)
    for m in d["poules"][0]["matchs"]:
        score6(m["id"], *((3, 1) if NP.index(m["j1"]) < NP.index(m["j2"]) else (1, 3)))
    post(f"/tournois/{T12}/cloture-poules", tok("ent"))
    finale = vue6(T12)["tableaux"][0]["matchs"][0]
    ok((finale["j1"], finale["j2"], finale["tour"]) == (NP[0], NP[1], "Finale"), "poule unique : finale des deux premiers")
    score6(finale["id"], 3, 2)
    d = vue6(T12, "m6a")
    ok(d["tournoi"]["status"] == "termine" and [(c["place"], c["nom"], c["moi"]) for c in d["classement"]]
       == [(1, NP[0], True), (2, NP[1], False)], f"classement : finalistes seulement (ni consolante ni places) {d['classement']}")
    ok(annonce6(T12)[:2] == ("Résultats : Coupe 6", f"1. {NP[0]}\n2. {NP[1]}"), "annonce publiée")
    l6 = {t["id"]: t for t in get("/tournois", tok("mem")).json()}[T12]
    ok(l6["podium"] == [{"place": 1, "nom": NP[0]}, {"place": 2, "nom": NP[1]}], f"podium dans la liste {l6['podium']}")
    pal = get("/tournois/palmares", tok("mem")).json()
    ok(pal["tournois"][0]["id"] == T12 and pal["tournois"][0]["podium"] == l6["podium"]
       and {j["nom"]: (j["titres"], j["finales"], j["podiums"]) for j in pal["joueurs"]} == {NP[0]: (1, 0, 1), NP[1]: (0, 1, 1)},
       f"palmarès : titres, finales, podiums des licenciés {pal['joueurs']}")
    ok([(x["id"], x["place"]) for x in get(f"/joueurs/{P[0]}", tok("mem")).json()["tournois"] if x["id"] in (T12, T3)]
       == [(T12, 1), (T3, None)], "fiche joueur : place et tournois en double")
    ok(score6(finale["id"], 2, 3).status_code == 200, "finale corrigée après la fin")
    ok(annonce6(T12)[1] == f"1. {NP[1]}\n2. {NP[0]}" and [(c["place"], c["nom"]) for c in vue6(T12)["classement"]]
       == [(1, NP[1]), (2, NP[0])], "places et annonce mises à jour")
    sql("UPDATE joueurs SET actif = 0 WHERE id = ?", (P[1],))
    pal = get("/tournois/palmares", tok("mem")).json()
    ok(NP[1] not in {j["nom"] for j in pal["joueurs"]} and pal["tournois"][0]["podium"][0]["nom"] == NP[1],
       "licencié parti : hors du palmarès des joueurs, son nom reste dans le podium")
    sql("UPDATE joueurs SET actif = 1 WHERE id = ?", (P[1],))
    r = req("DELETE", f"/tournois/{T12}", tok("ent"))
    ok(r.status_code == 403 and r.json()["detail"] == "Tournoi terminé : suppression réservée au bureau.", "terminé : bureau")
    ok(req("DELETE", f"/tournois/{T12}", tok("bur")).status_code == 200 and annonce6(T12) is None
       and sql("SELECT COUNT(*) FROM matchs_tournoi WHERE tournoi_id = ?", (T12,)) == [(0,)], "bureau : tournoi et annonce effacés")
    ok(patch(f"/tournois/{T8}", tok("ent"), json={"nb_tables": 2}).status_code == 409
       and patch(f"/tournois/{T8}", tok("ent"), json={"nom": "Open 6 bis"}).status_code == 200, "terminé : seul le nom change")

entrainements.maintenant = heure_ent6
push.reinitialiser()
expo.vider()

# =====================================================================
# AE. Lot 7 : vie du club. Heure de Paris réglable (vendredi 17/09/2027, phase 1 de 2027-2028 : une seule équipe,
#     « Ouroux 7 ») ; comptes, joueurs « SEPT » et contenus inventés.
# =====================================================================
import vie  # noqa: E402

H7 = [datetime(2027, 9, 17, 10, 0, tzinfo=PARIS)]
heure_ent7, heure_push7 = entrainements.maintenant, push.maintenant
entrainements.maintenant = lambda: H7[0]
push.maintenant = lambda: H7[0].astimezone(timezone.utc)
for table in ("tickets_push", "appareils", "preferences_notif"):
    sql(f"DELETE FROM {table}")
push.reinitialiser()
expo.vider()
securite.reinitialiser_limite()


def joueur7(prenom, categorie="S", actif=1, licence=None, type_licence="competition"):
    conn_ = database.get_db_connection()
    try:
        jid = database.insert(conn_.cursor(), "INSERT INTO joueurs (club_id, nom, prenom, points, sexe, categorie, "
                              "type_licence, actif, licence) VALUES (1, 'SEPT', ?, 900, 'M', ?, ?, ?, ?)",
                              (prenom, categorie, type_licence, actif, licence))
        conn_.commit()
    finally:
        conn_.close()
    return jid


def envoyes7():
    """{compte: [(canal Android, titre, corps)]} des notifications parties depuis le dernier vidage."""
    par = defaultdict(list)
    for m_ in expo.messages():
        par[TOK7[m_["to"]]].append((m_["channelId"], m_["title"], m_["body"]))
    expo.appels.clear()
    return dict(par)


def canaux7(qui):
    return {c_["code"]: c_ for c_ in get("/canaux", tok(qui)).json()}


def ecrire7(qui, canal, contenu="Message 7", mentions=()):
    r_ = post(f"/canaux/{canal}/messages", tok(qui), json={"contenu": contenu, "mentions": list(mentions)})
    ok(r_.status_code == 200 and set(r_.json()) == {"status", "id"}, f"message de {qui} {r_.text}")
    return r_.json()["id"]


def lire7(qui, canal, **params):
    return get(f"/canaux/{canal}/messages", tok(qui), params=params)


def accueil7(qui):
    return get("/accueil", tok(qui)).json()


with TestClient(api.app) as anon:
    for cle, prenom, role in (("a7", "Adam", None), ("p7", "Paula", None), ("c7", "Carl", None), ("e7", "Elsa", "entraineur"),
                              ("b7", "Boris", "bureau"), ("n7", "Nina", None)):
        nouveau_compte(cle, prenom, "Sept", role)
    A7, P7, C7, E7_, B7, N7 = (U[k]["id"] for k in ("a7", "p7", "c7", "e7", "b7", "n7"))
    TOK7 = {appareil(k, f"{k}-1")[1]: k for k in ("a7", "p7", "c7", "e7", "b7", "n7")}
    JA, JM, JC, JX = joueur7("Adam"), joueur7("Mia", "B2"), joueur7("Carl"), joueur7("Xena")
    JN = joueur7("Noé", type_licence="non_licencie")
    lier("a7", JA, "moi")
    lier("p7", JM, "enfant")
    lier("c7", JC, "moi")
    r = post("/equipes", tok("bur"), json={"numero": 7, "nom": "Ouroux 7", "division": "D3", "nb_joueurs": 3,
                                          "capitaine_id": C7})
    ok(r.status_code == 200, f"équipe de la phase 1 de 2027-2028 {r.text}")
    EQ7 = r.json()["id"]
    ok(req("PUT", f"/equipes/{EQ7}/joueurs", tok("bur"),
           json={"joueurs": [{"joueur_id": j} for j in (JA, JM, JC)]}).status_code == 200, "effectif d'Ouroux 7")
    r = post("/rencontres", tok("bur"), json={"equipe_id": EQ7, "journee": 1, "date": "2027-09-25", "heure": "15:00",
                                              "adversaire": "Chalon 2", "lieu": "Salle du club"})
    ok(r.status_code == 200, f"rencontre de la J1 {r.text}")
    R7 = r.json()["id"]
    CODE_EQ = "equipe:masculin:7"

    # --- AE1. Canaux visibles : Général pour tous ; l'équipe pour ses joueurs, leurs parents, le capitaine et le bureau
    VUS = {k: list(canaux7(k)) for k in ("a7", "p7", "c7", "e7", "b7", "n7")}
    ok(VUS == {"a7": ["general", CODE_EQ], "p7": ["general", CODE_EQ, "parents"], "c7": ["general", CODE_EQ],
               "e7": ["general", "parents", "entraineurs"], "b7": ["general", CODE_EQ, "parents", "entraineurs", "bureau"],
               "n7": ["general"]}, f"canaux de chacun, dans l'ordre (équipes des phases passées absentes) {VUS}")
    cb = canaux7("b7")
    CAN = {code: c_["id"] for code, c_ in cb.items()}
    ok(all(set(c_) == {"id", "code", "type", "nom", "non_lus", "suivi", "epingler", "dernier"} for c_ in cb.values())
       and (cb[CODE_EQ]["nom"], cb[CODE_EQ]["type"]) == ("Ouroux 7", "equipe"), f"forme d'un canal {cb[CODE_EQ]}")
    ok({code: c_["suivi"] for code, c_ in cb.items()} == {"general": False, CODE_EQ: False, "parents": False,
                                                          "entraineurs": False, "bureau": True}
       and [{code: c_["suivi"] for code, c_ in canaux7(k).items()} for k in ("a7", "p7", "c7", "e7")]
       == [{"general": False, CODE_EQ: True}, {"general": False, CODE_EQ: True, "parents": True}, {"general": False, CODE_EQ: True},
           {"general": False, "parents": True, "entraineurs": True}],
       "suivi par défaut : les canaux qui concernent chacun ; le bureau lit les autres sans être notifié")
    ok([c_["epingler"] for c_ in canaux7("a7").values()] == [False, False]
       and [c_["epingler"] for c_ in canaux7("c7").values()] == [False, True]
       and all(c_["epingler"] for c_ in canaux7("e7").values()), "épingler : encadrement ; capitaine dans son équipe")
    ok(patch(f"/equipes/{EQ7}", tok("bur"), json={"nom": "Ouroux Sept"}).status_code == 200
       and canaux7("a7")[CODE_EQ]["nom"] == "Ouroux Sept" and canaux7("a7")[CODE_EQ]["id"] == CAN[CODE_EQ],
       "équipe renommée : même canal, nouveau nom")
    for qui, code in (("a7", "bureau"), ("n7", CODE_EQ), ("e7", CODE_EQ), ("a7", "parents")):
        r = lire7(qui, CAN[code])
        ok(r.status_code == 404 and r.json()["detail"] == "Canal introuvable."
           and post(f"/canaux/{CAN[code]}/messages", tok(qui), json={"contenu": "x"}).status_code == 404,
           f"{qui} ne voit pas {code} : 404")
    ok(lire7("a7", 999999).status_code == 404, "canal inexistant : 404")
    membres7 = get(f"/canaux/{CAN[CODE_EQ]}/membres", tok("a7")).json()
    ids7 = {m_["id"] for m_ in membres7}
    ok({A7, P7, C7, B7, U["chef"]["id"]} <= ids7 and not {N7, E7_} & ids7
       and all(set(m_) == {"id", "prenom", "nom"} for m_ in membres7), "membres du canal d'équipe : prénom et nom")

    # --- AE2. Messages : mentions limitées aux membres, notifications aux abonnés du canal (titre = nom du canal)
    pref("c7", "mentions", 1)
    expo.appels.clear()
    m1 = ecrire7("a7", CAN[CODE_EQ], "RDV 13 h 30 au club", [C7, N7, E7_, A7])
    ok(sql("SELECT mentions, canal_id FROM messages WHERE id = ?", (m1,)) == [(str(C7), CAN[CODE_EQ])],
       "mentions : seulement les membres du canal, sans l'auteur")
    ok(envoyes7() == {"c7": [("mentions", "Ouroux Sept", "Adam S. t'a mentionné")],
                      "p7": [("messages", "Ouroux Sept", "Nouveau message de Adam S.")]},
       "mention d'abord ; puis les abonnés du canal (parent, pas le bureau), jamais le texte")
    ok(req("PUT", f"/canaux/{CAN[CODE_EQ]}/suivi", tok("b7"), json={"suivi": True}).status_code == 200, "le bureau peut suivre une équipe")
    ok(req("PUT", f"/canaux/{CAN['general']}/suivi", tok("p7"), json={"suivi": True}).json() == {"suivi": True}
       and req("PUT", f"/canaux/{CAN['general']}/suivi", tok("p7"), json={"suivi": "oui"}).status_code == 422,
       "p7 suit Général (booléen strict)")
    ecrire7("a7", CAN[CODE_EQ], "Deuxième")
    ok(envoyes7() == {"c7": [("messages", "Ouroux Sept", "Nouveau message de Adam S.")],
                      "b7": [("messages", "Ouroux Sept", "Nouveau message de Adam S.")]},
       "dans les 10 minutes : rien pour qui a déjà reçu un message du canal (la mention ne compte pas)")
    ecrire7("a7", CAN["general"], "Dans Général")
    ok(envoyes7() == {"p7": [("messages", "Général", "Nouveau message de Adam S.")]},
       "autre canal dans les 10 minutes : envoyé (limite par canal)")
    req("PUT", f"/canaux/{CAN[CODE_EQ]}/suivi", tok("p7"), json={"suivi": False})
    H7[0] += timedelta(minutes=11)
    ecrire7("a7", CAN[CODE_EQ], "Troisième")
    ok(envoyes7() == {"c7": [("messages", "Ouroux Sept", "Nouveau message de Adam S.")],
                      "b7": [("messages", "Ouroux Sept", "Nouveau message de Adam S.")]},
       "10 minutes plus tard : de nouveau ; canal coupé : plus rien pour p7")
    ok(canaux7("p7")[CODE_EQ]["suivi"] is False, "suivi enregistré")

    # --- AE3. Non-lus, pages, lecture
    c_p = canaux7("p7")
    ok((c_p[CODE_EQ]["non_lus"], c_p["general"]["non_lus"]) == (3, 1)
       and canaux7("a7")[CODE_EQ]["non_lus"] == 0, "non-lus : messages des autres seulement")
    ok(c_p[CODE_EQ]["dernier"]["auteur"] == "Adam Sept" and c_p[CODE_EQ]["dernier"]["contenu"] == "Troisième",
       "dernier message (extrait)")
    r = lire7("p7", CAN[CODE_EQ])
    d = r.json()
    ok(r.status_code == 200 and set(d) == {"canal", "messages", "epingles", "plus", "vu", "version", "ecrivent"}
       and [m_["contenu"] for m_ in d["messages"]] == ["RDV 13 h 30 au club", "Deuxième", "Troisième"]
       and set(d["messages"][0]) == {"id", "canal_id", "auteur", "auteur_id", "contenu", "date", "mentions", "epingle"}
       and d["messages"][0]["mentions"] == [C7] and d["plus"] is False, f"lecture d'un canal {d}")
    ok(d["canal"] == {"id": CAN[CODE_EQ], "code": CODE_EQ, "type": "equipe", "nom": "Ouroux Sept", "suivi": False,
                      "epingler": False, "moderer": False, "photos": False}, f"en-tête du canal {d['canal']}")
    ok(canaux7("p7")[CODE_EQ]["non_lus"] == 0, "canal lu après la dernière page")
    for i in range(55):
        sql("INSERT INTO messages (club_id, canal_id, auteur, auteur_id, contenu) VALUES (1, ?, 'Elsa Sept', ?, ?)",
            (CAN["parents"], E7_, f"p{i}"))
    ok(canaux7("p7")["parents"]["non_lus"] == 55, "55 messages non lus")
    d = lire7("p7", CAN["parents"]).json()
    ok(len(d["messages"]) == 50 and d["messages"][0]["contenu"] == "p5" and d["plus"] is True, "page de 50, la plus récente")
    d2 = lire7("p7", CAN["parents"], avant=d["messages"][0]["id"]).json()
    ok([m_["contenu"] for m_ in d2["messages"]] == [f"p{i}" for i in range(5)] and d2["plus"] is False, "page précédente")
    ok(canaux7("p7")["parents"]["non_lus"] == 0, "relire une page ancienne ne rend rien « non lu »")

    # --- AE4. Épingler (encadrement ; capitaine dans son équipe), supprimer (auteur ; bureau et admin)
    r = post(f"/messages/{m1}/epingle", tok("a7"), json={"epingle": True})
    ok(r.status_code == 403 and r.json()["detail"] == "Action réservée : encadrement, ou capitaine de l'équipe.",
       "un joueur n'épingle pas")
    ok(post(f"/messages/{m1}/epingle", tok("c7"), json={"epingle": True}).json() == {"epingle": True}, "le capitaine épingle")
    d = lire7("a7", CAN[CODE_EQ]).json()
    ok([m_["id"] for m_ in d["epingles"]] == [m1] and d["messages"][0]["epingle"] is True, "message épinglé")
    gen = lire7("c7", CAN["general"]).json()["messages"][-1]["id"]
    ok(post(f"/messages/{gen}/epingle", tok("c7"), json={"epingle": True}).status_code == 403,
       "le capitaine n'épingle pas dans Général")
    ok(post(f"/messages/{gen}/epingle", tok("e7"), json={"epingle": True}).status_code == 200
       and post(f"/messages/{gen}/epingle", tok("e7"), json={"epingle": False}).status_code == 200
       and lire7("e7", CAN["general"]).json()["epingles"] == [], "l'entraîneur épingle puis retire")
    ok(post(f"/messages/{m1}/epingle", tok("n7"), json={"epingle": True}).status_code == 404,
       "message d'un canal invisible : 404")
    m2 = ecrire7("p7", CAN[CODE_EQ], "Message de Paula")
    r = req("DELETE", f"/messages/{m2}", tok("a7"))
    ok(r.status_code == 403 and r.json()["detail"] == "Action réservée : auteur du message, bureau ou admin.",
       "un autre membre ne supprime pas")
    ok(req("DELETE", f"/messages/{m2}", tok("n7")).status_code == 404, "canal invisible : 404")
    ok(req("DELETE", f"/messages/{m2}", tok("p7")).status_code == 200 and nb("messages", "id = ?", (m2,)) == 0,
       "l'auteur supprime son message")
    ok(req("DELETE", f"/messages/{m1}", tok("b7")).status_code == 200 and nb("messages", "id = ?", (m1,)) == 0
       and lire7("b7", CAN[CODE_EQ]).json()["canal"]["moderer"] is True, "le bureau supprime (modération)")
    ok(req("DELETE", f"/messages/{m1}", tok("b7")).status_code == 404, "déjà supprimé : 404")

    # --- AE5. Annonces : catégories, épinglage, non lues
    r = post("/vestiaire", tok("e7"), json={"titre": "Réunion bureau", "contenu": "x", "type": "bureau"})
    ok(r.status_code == 403 and r.json()["detail"] == "Action réservée : bureau.", "catégorie Bureau : bureau seulement")
    ok(post("/vestiaire", tok("e7"), json={"titre": "T", "contenu": "x", "type": "autre"}).status_code == 422,
       "catégorie inconnue : 422")
    PB = post("/vestiaire", tok("b7"), json={"titre": "AG le 3 octobre", "contenu": "x", "type": "bureau"}).json()["id"]
    PJ = post("/vestiaire", tok("e7"), json={"titre": "Stage jeunes", "contenu": "x", "type": "jeunes"}).json()["id"]
    r = post(f"/vestiaire/{PB}/epingle", tok("e7"), json={"epingle": True})
    ok(r.status_code == 403 and r.json()["detail"] == "Action réservée : auteur, bureau ou admin.",
       "un entraîneur n'épingle pas l'annonce d'un autre")
    ok(post(f"/vestiaire/{PJ}/epingle", tok("e7"), json={"epingle": True}).status_code == 200, "l'auteur épingle")
    H7[0] += timedelta(seconds=1)
    ok(post(f"/vestiaire/{PB}/epingle", tok("b7"), json={"epingle": True}).status_code == 200, "le bureau épingle")
    fil = get("/vestiaire", tok("n7")).json()
    ok([p_["id"] for p_ in fil[:2]] == [PB, PJ] and all(not p_["epingle"] for p_ in fil[2:])
       and {p_["id"]: p_["type"] for p_ in fil[:2]} == {PB: "bureau", PJ: "jeunes"},
       "épinglées en tête (la plus récemment épinglée d'abord), avec leur catégorie")
    ok(not {"cle", "epingle_le"} & set(fil[0]) and {"epingle", "nouveau"} <= set(fil[0]), "champs d'une annonce")
    ok(fil[0]["nouveau"] and fil[1]["nouveau"] and accueil7("n7")["non_lus"]["annonces"] >= 2,
       "annonces publiées depuis la création du compte : nouvelles")
    ok(not next(p_ for p_ in get("/vestiaire", tok("b7")).json() if p_["id"] == PB)["nouveau"], "sa propre annonce : pas nouvelle")
    ok(post("/vestiaire/lu", tok("n7"), json={"id": max(PB, PJ)}).json() == {"status": "ok"}
       and accueil7("n7")["non_lus"]["annonces"] == 0 and not any(p_["nouveau"] for p_ in get("/vestiaire", tok("n7")).json()),
       "lues jusqu'à la plus récente")
    post("/vestiaire/lu", tok("n7"), json={"id": 1})
    ok(sql("SELECT annonces_lues FROM utilisateurs WHERE id = ?", (N7,)) == [(max(PB, PJ),)], "jamais en arrière")
    ok(post(f"/vestiaire/{PB}/epingle", tok("b7"), json={"epingle": False}).status_code == 200
       and not next(p_ for p_ in get("/vestiaire", tok("n7")).json() if p_["id"] == PB)["epingle"], "désépinglée")

    # --- AE6. Agenda : « je viens » (accompagnants), notifications « agenda », rappel la veille
    r = post("/evenements", tok("e7"), json={"titre": "Galette des rois", "date": "2027-09-24", "heure": "19:00",
                                            "type": "fete", "lieu": "Salle du club", "reponse": True, "prevenir": False})
    ok(r.status_code == 200, f"événement avec réponse demandée {r.text}")
    EV = r.json()["id"]
    EV0 = post("/evenements", tok("e7"), json={"titre": "Sans réponse", "date": "2027-09-24", "type": "reunion",
                                             "prevenir": False}).json()["id"]

    def evt7(qui, eid=EV):
        return next(e_ for e_ in get("/evenements", tok(qui)).json() if e_["id"] == eid)

    e_ = evt7("n7")
    ok((e_["reponse"], e_["ma_reponse"], e_["attendus"], e_["venants"]) == (True, None, 0, []) and "reponses" not in e_,
       f"événement à réponse, vu d'un membre {e_}")
    ok(evt7("n7", EV0)["reponse"] is False and "attendus" not in evt7("n7", EV0), "événement sans réponse demandée")
    ok(accueil7("n7")["a_faire"]["agenda"] == 1, "accueil : une réponse attendue")
    r = req("PUT", f"/evenements/{EV}/reponse", tok("n7"), json={"statut": "oui", "accompagnants": 2})
    ok(r.status_code == 200 and (r.json()["ma_reponse"], r.json()["attendus"], r.json()["venants"])
       == ({"statut": "oui", "accompagnants": 2}, 3, ["Nina S."]), f"je viens à 3 {r.text}")
    ok(req("PUT", f"/evenements/{EV}/reponse", tok("a7"), json={"statut": "non", "accompagnants": 4}).json()["attendus"] == 3
       and sql("SELECT accompagnants FROM reponses_evenement WHERE utilisateur_id = ?", (A7,)) == [(0,)],
       "« je ne viens pas » : accompagnants ignorés")
    ok(accueil7("n7")["a_faire"]["agenda"] == 0 and accueil7("p7")["a_faire"]["agenda"] == 1, "réponse donnée : plus à faire")
    for qui in ("e7", "b7"):
        ok(evt7(qui)["reponses"] == [{"nom": "Adam Sept", "statut": "non", "accompagnants": 0},
                                     {"nom": "Nina Sept", "statut": "oui", "accompagnants": 2}],
           f"{qui} (auteur, bureau) : liste complète")
    for corps in ({"statut": "oui", "accompagnants": 11}, {"statut": "peut-etre"}, {"statut": "oui", "accompagnants": -1}):
        ok(req("PUT", f"/evenements/{EV}/reponse", tok("n7"), json=corps).status_code == 422, f"réponse invalide {corps}")
    r = req("PUT", f"/evenements/{EV0}/reponse", tok("n7"), json={"statut": "oui"})
    ok(r.status_code == 409 and r.json()["detail"] == "Aucune réponse n'est demandée pour cet événement.", "sans réponse : 409")
    EVP = post("/evenements", tok("e7"), json={"titre": "Passé", "date": "2027-09-01", "reponse": True}).json()["id"]
    ok(req("PUT", f"/evenements/{EVP}/reponse", tok("n7"), json={"statut": "oui"}).status_code == 409, "événement passé : 409")
    ok(req("PUT", "/evenements/999999/reponse", tok("n7"), json={"statut": "oui"}).status_code == 404, "inconnu : 404")
    pref("p7", "evenements", 1)
    expo.appels.clear()
    ok(patch(f"/evenements/{EV}", tok("e7"), json={"heure": "19:30", "prevenir": False}).status_code == 200
       and envoyes7() == {"n7": [("agenda", "Événement modifié : Galette des rois", "Désormais ven. 24/09 à 19:30, Salle du club")]},
       "heure changée sans « Prévenir les membres » : seuls ceux qui viennent (catégorie agenda)")
    patch(f"/evenements/{EV}", tok("e7"), json={"heure": "20:00", "prevenir": True})
    ok({k: [c_ for c_, _, _ in v] for k, v in envoyes7().items()} == {"n7": ["agenda"], "p7": ["evenements"]},
       "avec « Prévenir » : ceux qui viennent (agenda) et une fois seulement, les autres (evenements)")
    ok(patch(f"/evenements/{EV}", tok("e7"), json={"reponse": False}).json()["reponse"] is False
       and patch(f"/evenements/{EV}", tok("e7"), json={"reponse": True}).json()["attendus"] == 3,
       "réponse demandée retirée puis remise : réponses gardées")
    H7[0] = datetime(2027, 9, 23, 18, 0, tzinfo=PARIS)
    expo.appels.clear()
    ok(vie.rappels_agenda() == 1 and envoyes7() == {"n7": [("agenda", "Demain : Galette des rois",
                                                             "Ven. 24/09 à 20:00, Salle du club")]},
       "la veille : rappel à ceux qui viennent")
    ok(vie.rappels_agenda() == 0 and envoyes7() == {}, "rappel envoyé une seule fois")
    r = post(f"/evenements/{EV}/annulation", tok("e7"), json={"prevenir": False})
    ok(r.status_code == 200 and r.json()["statut"] == "annule"
       and envoyes7() == {"n7": [("agenda", "Événement annulé : Galette des rois", "Prévu ven. 24/09 à 20:00.")]},
       "annulation : ceux qui viennent sont prévenus")
    ok(req("PUT", f"/evenements/{EV}/reponse", tok("p7"), json={"statut": "oui"}).status_code == 409, "annulé : 409")
    ok(req("DELETE", f"/evenements/{EV}", tok("e7")).status_code == 200
       and nb("reponses_evenement", "evenement_id = ?", (EV,)) == 0, "suppression : réponses effacées")
    H7[0] = datetime(2027, 9, 17, 12, 0, tzinfo=PARIS)

    # --- AE7. Droit à l'image (une autorisation ; adulte pour lui, parent pour son enfant mineur ; papier par le bureau)
    s_a = get("/moi/suivi", tok("a7")).json()
    ok(s_a["saison"] == "2027-2028" and s_a["licencies"] == [{
        "joueur_id": JA, "prenom": "Adam", "nom": "SEPT", "lien": "moi", "mineur": False, "image": None, "image_source": None,
        "image_le": None, "repondre": True, "dossier": None}], f"suivi d'un adulte (suivi des dossiers pas commencé) {s_a}")
    ok(get("/moi/suivi", tok("p7")).json()["licencies"][0]["mineur"] is True and accueil7("p7")["a_faire"]["image"] == 1,
       "parent : enfant mineur, réponse attendue")
    r = req("PUT", f"/moi/droit-image/{JA}", tok("a7"), json={"autorise": True})
    ok(r.status_code == 200 and (r.json()["image"], r.json()["image_source"]) == (True, "app")
       and accueil7("a7")["a_faire"]["image"] == 0, "l'adulte autorise")
    ok(req("PUT", f"/moi/droit-image/{JM}", tok("p7"), json={"autorise": False}).json()["image"] is False, "le parent refuse")
    lier("p7", JX, "enfant")
    r = req("PUT", f"/moi/droit-image/{JX}", tok("p7"), json={"autorise": True})
    ok(r.status_code == 403 and r.json()["detail"].startswith("Pour un mineur, c'est un parent rattaché qui répond"),
       "parent d'un adulte : l'adulte répond pour lui-même")
    sql("DELETE FROM utilisateur_joueurs WHERE utilisateur_id = ? AND joueur_id = ?", (P7, JX))
    ok(req("PUT", f"/moi/droit-image/{JM}", tok("a7"), json={"autorise": True}).status_code == 404
       and req("PUT", f"/moi/droit-image/{JA}", tok("a7"), json={"autorise": "oui"}).status_code == 422,
       "licencié d'un autre : 404 ; valeur non booléenne : 422")
    ok(req("PUT", f"/admin/droit-image/{JX}", tok("b7"), json={"autorise": True}).json()["image_source"] == "papier"
       and req("PUT", f"/admin/droit-image/{JX}", tok("b7"), json={"autorise": None}).json()["image"] is None,
       "bureau : formulaire papier, puis réponse effacée")
    ok(req("PUT", "/admin/droit-image/999999", tok("b7"), json={"autorise": True}).status_code == 404, "licencié inconnu")

    # --- AE8. Dossiers d'inscription (statuts seulement), relances
    dos = get("/admin/dossiers", tok("b7")).json()
    lj = {j_["joueur_id"]: j_ for j_ in dos["joueurs"]}
    ok(dos["saison"] == "2027-2028" and lj[JA]["dossier"]["complet"] is False and lj[JN]["dossier"] is None
       and (lj[JA]["image"], lj[JM]["image"], lj[JX]["image"]) == (True, False, None) and lj[JX]["comptes"] == 0
       and set(dos["resume"]) == {"dossiers", "complets", "image_oui", "image_non", "image_sans"},
       "liste du bureau : dossiers (pas pour un non-licencié), droit à l'image, comptes rattachés")
    r = req("PUT", f"/admin/dossiers/{JA}", tok("b7"), json={"cotisation": True})
    ok(r.status_code == 200 and r.json()["dossier"] == {"licence": False, "cotisation": True, "sante": False,
                                                        "autorisation": None, "complet": False,
                                                        "manque": ["licence", "attestation santé"], "licence_fftt": False},
       f"cotisation réglée {r.text}")
    ok(accueil7("a7")["a_faire"]["dossier"] == 1 and accueil7("p7")["a_faire"]["dossier"] == 1,
       "suivi commencé : dossiers incomplets à l'accueil (aussi sans ligne)")
    req("PUT", f"/admin/dossiers/{JA}", tok("b7"), json={"licence": True, "sante": True})
    ok(get("/moi/suivi", tok("a7")).json()["licencies"][0]["dossier"]["complet"] is True
       and accueil7("a7")["a_faire"]["dossier"] == 0, "dossier complet")
    r = req("PUT", f"/admin/dossiers/{JM}", tok("b7"), json={"licence": True, "cotisation": True, "sante": True})
    ok(r.json()["dossier"]["manque"] == ["autorisation parentale"], "mineur : autorisation parentale demandée")
    ok(req("PUT", f"/admin/dossiers/{JN}", tok("b7"), json={"cotisation": True}).status_code == 409
       and req("PUT", f"/admin/dossiers/{JA}", tok("b7"), json={"saison": "2027"}).status_code == 422,
       "non-licencié : 409 ; saison invalide : 422")
    expo.appels.clear()
    r = post("/admin/dossiers/relance", tok("b7"), json={"joueur_ids": [JM, JA, JX]})
    ok(r.json() == {"relances": 1, "sans_compte": 1}
       and envoyes7() == {"p7": [("annonces", "Dossier d'inscription", "Mia : il manque autorisation parentale.")]},
       "relance : ce qui manque, aux comptes rattachés ; complet ignoré ; sans compte compté")
    ok(post("/admin/dossiers/relance", tok("b7"), json={"joueur_ids": [JM]}).json()["relances"] == 0 and envoyes7() == {},
       "une relance par jour et par licencié")
    ok(post("/admin/dossiers/relance", tok("b7"), json={"joueur_ids": []}).status_code == 422, "liste vide : 422")

    # --- AE9. Annuaire (sur consentement) et téléphone du conducteur
    ok(patch("/moi", tok("c7"), json={"telephone": " 06 12  34 56 78 "}).json()["telephone"] == "06 12 34 56 78"
       and C7 not in {m_["id"] for m_ in get("/annuaire", tok("n7")).json()}, "téléphone enregistré, hors annuaire")
    r = post(f"/rencontres/{R7}/covoiturages", tok("c7"), json={"places": 3})
    ok(r.status_code == 200 and r.json()["covoiturages"][0]["telephone"] is None, "covoiturage : numéro masqué sans annuaire")
    ok(patch("/moi", tok("c7"), json={"annuaire": True}).json()["annuaire"] is True, "c7 entre dans l'annuaire")
    ok(next(m_ for m_ in get("/annuaire", tok("n7")).json() if m_["id"] == C7)
       == {"id": C7, "prenom": "Carl", "nom": "Sept", "telephone": "06 12 34 56 78", "equipes": ["Ouroux Sept"]},
       "fiche d'annuaire exacte")
    ok(get(f"/rencontres/{R7}", tok("c7")).json()["covoiturages"][0]["telephone"] == "06 12 34 56 78",
       "covoiturage : numéro du conducteur qui a accepté l'annuaire")
    r = patch("/moi", tok("n7"), json={"annuaire": True})
    ok(r.status_code == 400 and r.json()["detail"] == "Ajoute d'abord ton numéro de téléphone.", "annuaire sans numéro : 400")
    for tel in ("abc", "12", "06 12 34 56 78 90 12 34 56"):
        ok(patch("/moi", tok("c7"), json={"telephone": tel}).status_code in (400, 422), f"numéro invalide {tel!r}")
    ok(patch("/moi", tok("c7"), json={"telephone": ""}).json()["annuaire"] is False
       and C7 not in {m_["id"] for m_ in get("/annuaire", tok("n7")).json()}, "numéro effacé : retiré de l'annuaire")

    # --- AE10. Documents du club (liens, bureau)
    r = post("/documents", tok("b7"), json={"titre": " Règlement intérieur ", "url": "https://club.example/reglement.pdf"})
    ok(r.status_code == 200 and r.json() == {"id": r.json()["id"], "titre": "Règlement intérieur",
                                             "url": "https://club.example/reglement.pdf", "categorie": "club"},
       f"document ajouté {r.text}")
    DOC = r.json()["id"]
    post("/documents", tok("b7"), json={"titre": "Autorisation parentale", "url": "https://club.example/a.pdf",
                                        "categorie": "inscription"})
    post("/documents", tok("b7"), json={"titre": "Affiche", "url": "http://club.example/affiche", "categorie": "autre"})
    for url in ("javascript:alert(1)", "ftp://club.example/x", "https://", "intent://x", "club.example"):
        ok(post("/documents", tok("b7"), json={"titre": "T", "url": url}).status_code == 422, f"lien refusé {url}")
    ok([d_["categorie"] for d_ in get("/documents", tok("n7")).json()] == ["club", "inscription", "autre"],
       "documents rangés : club, inscription, autre")
    ok(patch(f"/documents/{DOC}", tok("b7"), json={"titre": "Règlement 2027"}).json()["titre"] == "Règlement 2027"
       and patch("/documents/999999", tok("b7"), json={"titre": "x"}).status_code == 404, "document modifié ; inconnu : 404")
    ok(req("DELETE", f"/documents/{DOC}", tok("b7")).status_code == 200
       and req("DELETE", f"/documents/{DOC}", tok("b7")).status_code == 404, "document supprimé")

    # --- AE11. Directs en base, liés à une rencontre ; direct abandonné retiré après 6 h
    LIVE7 = {"match_id": "r7-t1", "joueur1": "Adam", "joueur2": "Visiteur", "score1": 3, "score2": 5, "set1": 1, "set2": 0,
             "service": 2}
    ok(post("/lives/update", tok("a7"), json={**LIVE7, "rencontre_id": R7}).status_code == 200
       and post("/lives/update", tok("a7"), json={**LIVE7, "match_id": "x7", "rencontre_id": 999999}).status_code == 404,
       "direct lié à la rencontre ; rencontre inconnue : 404")
    ok(post("/lives/update", tok("a7"), json={**LIVE7, "score1": 4}).status_code == 200
       and get("/lives", tok("n7")).json()["club"] == [{**LIVE7, "score1": 4, "rencontre_id": R7}],
       "mise à jour sans rencontre : le lien reste")
    ok(nb("lives", "cle = ?", ("r7-t1",)) == 1, "direct enregistré en base (survit au redémarrage)")
    H7[0] += timedelta(hours=6, minutes=1)
    ok(get("/lives", tok("n7")).json() == {"club": [], "wtt": []} and nb("lives", "cle = ?", ("r7-t1",)) == 0,
       "direct sans mise à jour depuis 6 h : retiré")
    H7[0] = datetime(2027, 9, 17, 12, 0, tzinfo=PARIS)

    # --- AE12. Accueil : à faire, prochaine rencontre et ma dispo, convocation
    acc = accueil7("a7")
    ok(set(acc) == {"a_faire", "convocation", "rencontre", "equipes", "non_lus", "salle", "entraide", "criterium", "points"}
       and set(acc["a_faire"]) == {"dispos", "convocations", "agenda", "image", "dossier", "sondages", "signalements", "jeu", "reprise",
                                   "essais"},
       f"forme de l'accueil {acc}")
    ok(acc["a_faire"]["dispos"] == 1 and acc["convocation"] is None
       and (acc["rencontre"]["id"], acc["rencontre"]["equipe"], acc["rencontre"]["saison"], acc["rencontre"]["phase"],
            acc["rencontre"]["mes"]) == (R7, "Ouroux Sept", "2027-2028", 1, [{"joueur_id": JA, "prenom": "Adam", "dispo": None}]),
       f"prochaine rencontre de mon équipe, ma dispo à donner {acc['rencontre']}")
    ok(accueil7("n7")["rencontre"] is None and accueil7("n7")["a_faire"]["dispos"] == 0, "sans équipe : rien")
    ok(accueil7("c7")["rencontre"]["id"] == R7, "capitaine : la rencontre de son équipe")
    req("PUT", "/dispos", tok("a7"), json={"joueur_id": JA, "saison": "2027-2028", "phase": 1, "journee": 1, "statut": "dispo"})
    acc = accueil7("a7")
    ok(acc["a_faire"]["dispos"] == 0 and acc["rencontre"]["mes"][0]["dispo"] == "dispo", "dispo donnée depuis l'accueil")
    ok(req("PUT", f"/rencontres/{R7}/composition", tok("c7"), json={"joueurs": [JA, JC, JM], "publier": True}).status_code == 200,
       "composition publiée")
    acc = accueil7("a7")
    ok(acc["a_faire"]["convocations"] == 1 and acc["convocation"]["id"] == R7
       and acc["convocation"]["mes"] == [{"joueur_id": JA, "prenom": "Adam", "statut": "convoque"}], "convocation à confirmer")
    post(f"/rencontres/{R7}/reponse", tok("a7"), json={"joueur_id": JA, "statut": "confirme"})
    ok(accueil7("a7")["a_faire"]["convocations"] == 0, "convocation confirmée")
    ok(accueil7("b7")["non_lus"]["messages"] >= 1, "non-lus des canaux")

    # --- AE13. Suppression du compte : lectures, réponses et directs effacés
    post("/lives/update", tok("a7"), json=LIVE7)
    sql("UPDATE evenements SET reponse = 1 WHERE id = ?", (EV0,))
    req("PUT", f"/evenements/{EV0}/reponse", tok("a7"), json={"statut": "oui"})
    ok(nb("canal_etats", "utilisateur_id = ?", (A7,)) >= 1 and nb("reponses_evenement", "utilisateur_id = ?", (A7,)) == 1
       and nb("lives", "compte_id = ?", (A7,)) == 1, "avant la suppression : lecture, réponse et direct de a7")
    r = req("DELETE", "/moi", tok("a7"), json={"mdp": MDP})
    ok(r.status_code == 200 and nb("canal_etats", "utilisateur_id = ?", (A7,)) == 0
       and nb("reponses_evenement", "utilisateur_id = ?", (A7,)) == 0 and nb("lives", "compte_id = ?", (A7,)) == 0
       and nb("messages", "auteur_id = ?", (A7,)) == 0 and nb("messages", "auteur = 'Ancien membre'") >= 3,
       "compte supprimé : lectures, réponses, directs effacés ; messages signés « Ancien membre »")

    # --- AE14. Anonymisation des joueurs inactifs depuis 3 saisons (la saison de la désactivation compte)
    JZ = joueur7("Zoé", "J1", actif=0, licence="7799001")
    JR = joueur7("Rémi", actif=0, licence="7799002")
    JV = joueur7("Vide", actif=0)
    lier("p7", JZ, "enfant")
    sql("INSERT INTO points_historique (club_id, joueur_id, date, points) VALUES (1, ?, '2026-06-01', 700)", (JZ,))
    sql("INSERT INTO droit_image (joueur_id, autorise, source, maj_le) VALUES (?, 1, 'papier', 'x')", (JZ,))
    sql("INSERT INTO dossiers (club_id, joueur_id, saison, maj_le) VALUES (1, ?, '2026-2027', 'x')", (JZ,))
    sql("INSERT INTO disponibilites (club_id, joueur_id, saison, phase, journee, statut, commentaire, maj_le) "
        "VALUES (1, ?, '2026-2027', 1, 1, 'indispo', 'malade', 'x')", (JZ,))
    sql("INSERT INTO seances (club_id, titre, date, statut) VALUES (1, 'Ancienne', '2026-09-10', 'prevue')")
    sid = sql("SELECT MAX(id) FROM seances")[0][0]
    sql("INSERT INTO presences (seance_id, joueur_id, date, statut, motif, motif_texte) VALUES (?, ?, '2026-09-10', "
        "'absent_prevenu', 'autre', 'texte personnel')", (sid, JZ))
    sql("UPDATE joueurs SET inactif_depuis = '2026-09-20', main = 'gaucher', style = 'defense' WHERE id IN (?, ?)", (JZ, JR))
    sql("UPDATE joueurs SET inactif_depuis = 'illisible' WHERE id = ?", (JV,))
    sql("UPDATE joueurs SET actif = 1 WHERE id = ?", (JR,))

    def fiche7(jid):
        return sql("SELECT prenom, nom, licence, points, sexe, categorie, type_licence, inactif_depuis, anonymise_le "
                   "FROM joueurs WHERE id = ?", (jid,))[0]

    vie.anonymiser(date(2029, 6, 30))
    ok(fiche7(JZ)[:3] == ("Zoé", "SEPT", "7799001") and fiche7(JR)[7] is None and fiche7(JV)[7] == "2029-06-30",
       "30/06/2029 (saison 2028) : pas encore ; réactivé : date effacée ; date illisible : remise au jour")
    vie.anonymiser(date(2029, 7, 1))
    ok(fiche7(JZ) == ("Ancien", "Licencié", None, None, None, None, None, "2026-09-20", "2029-07-01"),
       f"01/07/2029 : 3 saisons sans licence, fiche anonymisée {fiche7(JZ)}")
    ok(sql("SELECT main, style FROM joueurs WHERE id IN (?, ?) ORDER BY id", (JZ, JR)) == [(None, None), ("gaucher", "defense")], "main et style effacés avec elle")
    ok(all(nb(t, "joueur_id = ?", (JZ,)) == 0 for t in vie.EFFACES), "historique, rattachements, image, dossiers, dispos effacés")
    ok(sql("SELECT statut, motif, motif_texte FROM presences WHERE joueur_id = ?", (JZ,)) == [("absent_prevenu", "autre", None)],
       "présence gardée (statistiques), sans texte libre")
    ok(fiche7(JR)[:3] == ("Rémi", "SEPT", "7799002") and fiche7(JV)[8] is None, "actif et récent : intacts")
    vie.anonymiser(date(2030, 7, 1))
    ok(fiche7(JZ)[8] == "2029-07-01", "déjà anonymisée : laissée telle quelle")
    ok(get(f"/joueurs/{JZ}", tok("b7")).json()["prenom"] == "Ancien", "fiche visible du bureau, anonyme")

    # --- AE15. Migration 8 sur une base qui a des comptes (la production) : tout est lu ; « Tous les messages »
    #     activé au lot 3 devient « Général suivi » ; inactifs datés
    M8, M9 = nouveau_compte("m8", "Mona", "Huit")["id"], nouveau_compte("m9", "Max", "Neuf")["id"]
    pref("m8", "messages", 1)
    pref("m9", "messages", 0)
    sql("UPDATE utilisateurs SET annonces_lues = NULL WHERE id IN (?, ?)", (M8, M9))
    JW = joueur7("Wanda", actif=0)
    sql("UPDATE joueurs SET maj_le = '2025-10-02' WHERE id = ?", (JW,))
    conn = database.get_db_connection()
    database._vie_du_club(conn.cursor())
    conn.commit()
    conn.close()
    lu_gen = sql("SELECT MAX(id) FROM messages WHERE canal_id = ?", (CAN["general"],))[0][0]
    ok(sql("SELECT utilisateur_id, suivi, dernier_lu FROM canal_etats WHERE canal_id = ? AND utilisateur_id IN (?, ?) "
           "ORDER BY utilisateur_id", (CAN["general"], M8, M9)) == [(M8, 1, lu_gen), (M9, None, lu_gen)],
       "Général : suivi si « Tous les messages » était activé, lu jusqu'au dernier message")
    ok(sql("SELECT annonces_lues FROM utilisateurs WHERE id = ?", (M8,)) == sql("SELECT MAX(id) FROM posts")
       and sql("SELECT annonces_lues FROM utilisateurs WHERE id = ?", (N7,)) == [(max(PB, PJ),)],
       "annonces : lues jusqu'à la dernière, lecture déjà notée gardée")
    ok(fiche7(JW)[7] == "2025-10-02", "inactif : date de la dernière modification de sa fiche")

entrainements.maintenant, push.maintenant = heure_ent7, heure_push7
push.reinitialiser()
expo.vider()

# =====================================================================
# AF. Fin du lot 7 (P3) : tenues du club, sondages rapides, signalements du matériel. Heure de Paris réglable
#     (samedi 20/11/2027) ; comptes et contenus inventés.
# =====================================================================
H8 = [datetime(2027, 11, 20, 10, 0, tzinfo=PARIS)]
heure_ent8, heure_push8 = entrainements.maintenant, push.maintenant
entrainements.maintenant = lambda: H8[0]
push.maintenant = lambda: H8[0].astimezone(timezone.utc)
for table in ("tickets_push", "appareils", "preferences_notif"):
    sql(f"DELETE FROM {table}")
push.reinitialiser()
expo.vider()
securite.reinitialiser_limite()

MAILLOT = {"fond": "#1D4ED8", "manches": "#FFFFFF", "col": "#FFFFFF", "col_forme": "v", "motif": "diagonale",
           "motif_couleur": "#F59E0B", "texte": "J.S. OUROUX", "texte_couleur": "#FFFFFF"}
SHORT = {"fond": "#111827", "motif": "bande", "motif_couleur": "#1D4ED8"}
MODELE = {"maillot": MAILLOT, "short": SHORT}


def envoyes8():
    par = defaultdict(list)
    for m_ in expo.messages():
        par[TOK8[m_["to"]]].append((m_["channelId"], m_["title"], m_["body"], m_["data"]["lien"]))
    expo.appels.clear()
    return dict(par)


with TestClient(api.app) as anon:
    for cle, prenom, role in (("s1", "Sam", None), ("s2", "Sarah", None), ("se", "Sylvain", "entraineur"),
                              ("sb", "Sophie", "bureau")):
        nouveau_compte(cle, prenom, "Sondage", role)
    S1, S2, SE, SB = (U[k]["id"] for k in ("s1", "s2", "se", "sb"))
    TOK8 = {appareil(k, f"{k}-8")[1]: k for k in ("s1", "s2", "se", "sb")}

    # --- AF1. Tenues : dessin (couleurs, motif, col, texte), actuelle et anciennes ; bureau seulement pour écrire
    r = post("/tenues", tok("sb"), json={"nom": " Tenue 2024 ", "periode": "Depuis 2024", "actuelle": True, "modele": MODELE})
    ok(r.status_code == 200 and r.json() == {"id": r.json()["id"], "nom": "Tenue 2024", "periode": "Depuis 2024",
                                             "actuelle": True, "modele": MODELE}, f"tenue actuelle {r.text}")
    T1 = r.json()["id"]
    ok(post("/tenues", tok("se"), json={"nom": "T", "modele": MODELE}).status_code == 403, "entraîneur : 403")
    for libelle, m_ in (("couleur", {**MODELE, "maillot": {**MAILLOT, "fond": "bleu"}}),
                        ("motif", {**MODELE, "maillot": {**MAILLOT, "motif": "zebre"}}),
                        ("col", {**MODELE, "maillot": {**MAILLOT, "col_forme": "roule"}}),
                        ("texte", {**MODELE, "maillot": {**MAILLOT, "texte": "X" * 25}}),
                        ("champ inconnu", {**MODELE, "chaussettes": {"fond": "#FFFFFF"}}),
                        ("short absent", {"maillot": MAILLOT})):
        ok(post("/tenues", tok("sb"), json={"nom": "T", "modele": m_}).status_code == 422, f"dessin invalide : {libelle}")
    simple = {"maillot": {"fond": "#DC2626", "manches": "#DC2626", "col": "#000000", "motif_couleur": "#000000",
                          "texte_couleur": "#FFFFFF"}, "short": {"fond": "#000000", "motif_couleur": "#000000"}}
    r = post("/tenues", tok("sb"), json={"nom": "Tenue rouge", "periode": "2018-2024", "modele": simple})
    ok(r.json()["modele"]["maillot"]["motif"] == "uni" and r.json()["modele"]["maillot"]["col_forme"] == "rond"
       and r.json()["modele"]["short"]["motif"] == "uni" and r.json()["modele"]["maillot"]["texte"] == "",
       "valeurs par défaut du dessin : uni, col rond, sans texte")
    T2 = r.json()["id"]
    T3 = post("/tenues", tok("sb"), json={"nom": "Très ancienne", "modele": simple}).json()["id"]
    ok([t["id"] for t in get("/tenues", tok("s1")).json() if t["id"] in (T1, T2, T3)] == [T1, T2, T3],
       "galerie : actuelle d'abord, puis par période (sans période en dernier)")
    r = patch(f"/tenues/{T1}", tok("sb"), json={"periode": "", "nom": "Tenue bleue"})
    ok(r.status_code == 200 and (r.json()["nom"], r.json()["periode"], r.json()["actuelle"]) == ("Tenue bleue", None, True),
       "modification : nom, période effacée, le reste inchangé")
    ok(patch(f"/tenues/{T1}", tok("sb"), json={"modele": None}).status_code == 400
       and patch(f"/tenues/{T1}", tok("sb"), json={"nom": None}).status_code == 400, "dessin et nom obligatoires")
    ok(patch("/tenues/999999", tok("sb"), json={"nom": "x"}).status_code == 404, "tenue inconnue : 404")
    ok(req("DELETE", f"/tenues/{T3}", tok("sb")).status_code == 200 and req("DELETE", f"/tenues/{T3}", tok("sb")).status_code == 404,
       "tenue supprimée")

    # --- AF2. Sondages : encadrement ; un ou plusieurs choix ; nominatif ou anonyme ; clôture
    QR = {"question": "Date du repas de fin de saison ?", "options": ["Sam. 19 juin", "Sam. 26 juin", "Dim. 27 juin"]}
    r = post("/sondages", tok("se"), json={**QR, "prevenir": True})
    ok(r.status_code == 200, f"sondage créé {r.text}")
    d = r.json()
    SQ, (O1, O2, O3) = d["id"], [o["id"] for o in d["options"]]
    ok({k: d[k] for k in ("question", "multiple", "anonyme", "cloture", "ouvert", "auteur", "gerer", "votants", "a_vote")}
       == {"question": QR["question"], "multiple": False, "anonyme": False, "cloture": None, "ouvert": True,
           "auteur": "Sylvain S.", "gerer": True, "votants": 0, "a_vote": False}
       and d["options"][0] == {"id": O1, "libelle": "Sam. 19 juin", "votes": 0, "moi": False, "noms": []},
       f"forme d'un sondage {d}")
    ok(envoyes8() == {k: [("sondages", "Sondage : Date du repas de fin de saison ?", "Donne ton avis dans l'app.", "/sondages")]
                      for k in ("s1", "s2", "sb")}, "« Prévenir » : tout le club sauf l'auteur, catégorie sondages")
    for libelle, corps, statut in (("un seul choix", {"question": "Q", "options": ["a"]}, 422),
                                   ("11 choix", {"question": "Q", "options": [str(i) for i in range(11)]}, 422),
                                   ("question vide", {"question": " ", "options": ["a", "b"]}, 422),
                                   ("choix en double", {"question": "Q", "options": ["Oui", " oui "]}, 400),
                                   ("clôture passée", {"question": "Q", "options": ["a", "b"], "cloture": "2027-11-20T09:59"}, 400),
                                   ("clôture illisible", {"question": "Q", "options": ["a", "b"], "cloture": "20/11/2027"}, 422)):
        ok(post("/sondages", tok("se"), json=corps).status_code == statut, f"sondage refusé : {libelle} ({statut})")
    ok(envoyes8() == {}, "sans « Prévenir » ou refusé : aucune notification")

    def vote(qui, sid, *opts):
        return req("PUT", f"/sondages/{sid}/vote", tok(qui), json={"options": list(opts)})

    def opt(d_, oid):
        return next(o for o in d_["options"] if o["id"] == oid)

    r = vote("s1", SQ, O2)
    ok(r.status_code == 200 and opt(r.json(), O2) == {"id": O2, "libelle": "Sam. 26 juin", "votes": 1, "moi": True,
                                                      "noms": ["Sam S."]}
       and r.json()["a_vote"] and r.json()["votants"] == 1 and not r.json()["gerer"], f"vote nominatif {r.text}")
    ok(vote("s1", SQ, O1, O2).status_code == 400 and vote("s1", SQ, 999999).status_code == 400,
       "un seul choix ; choix inconnu : 400")
    r = vote("s1", SQ, O1)
    ok((opt(r.json(), O1)["votes"], opt(r.json(), O2)["votes"]) == (1, 0), "vote changé : l'ancien choix est retiré")
    r = vote("s2", SQ, O1)
    ok(opt(r.json(), O1)["noms"] == ["Sam S.", "Sarah S."] and r.json()["votants"] == 2, "prénoms de ceux qui ont choisi")
    ok(get("/accueil", tok("s2")).json()["a_faire"]["sondages"] == 0 and vote("s2", SQ).json()["a_vote"] is False
       and get("/accueil", tok("s2")).json()["a_faire"]["sondages"] == 1, "vote retiré : de nouveau à faire")
    r = post("/sondages", tok("sb"), json={"question": "Créneaux du stage ?", "options": ["Lundi", "Mardi", "Jeudi"],
                                           "multiple": True, "anonyme": True, "cloture": "2027-11-21T20:00"})
    SA, (L, M_, J) = r.json()["id"], [o["id"] for o in r.json()["options"]]
    r = vote("s1", SA, L, J, L)
    ok(r.status_code == 200 and [o["votes"] for o in r.json()["options"]] == [1, 0, 1] and r.json()["votants"] == 1
       and all("noms" not in o for o in r.json()["options"]), "choix multiples, anonyme : totaux seulement")
    ok(all("noms" not in o for o in next(x for x in get("/sondages", tok("sb")).json() if x["id"] == SA)["options"]),
       "anonyme aussi pour son auteur (bureau)")
    H8[0] = datetime(2027, 11, 21, 20, 0, tzinfo=PARIS)
    r = vote("s2", SA, M_)
    ok(r.status_code == 409 and r.json()["detail"] == "Sondage clos : le vote est fermé.", "clôture atteinte : vote fermé")
    ok(next(x for x in get("/sondages", tok("s1")).json() if x["id"] == SA)["ouvert"] is False, "sondage clos")
    lst = get("/sondages", tok("s1")).json()
    ok([x["ouvert"] for x in lst] == sorted((x["ouvert"] for x in lst), reverse=True), "ouverts d'abord")
    r = post(f"/sondages/{SQ}/cloture", tok("s1"))
    ok(r.status_code == 403 and r.json()["detail"] == "Action réservée : auteur du sondage, bureau ou admin.",
       "un membre ne clôt pas")
    ok(post(f"/sondages/{SQ}/cloture", tok("se")).json()["ouvert"] is False
       and post(f"/sondages/{SQ}/cloture", tok("se")).status_code == 409, "l'auteur clôt ; déjà clos : 409")
    ok(req("DELETE", f"/sondages/{SQ}", tok("s1")).status_code == 403
       and req("DELETE", f"/sondages/{SQ}", tok("sb")).status_code == 200
       and nb("sondage_votes", "sondage_id = ?", (SQ,)) == 0 and nb("sondage_options", "sondage_id = ?", (SQ,)) == 0,
       "le bureau supprime : votes et choix effacés")
    ok(req("PUT", "/sondages/999999/vote", tok("s1"), json={"options": []}).status_code == 404, "sondage inconnu : 404")

    # --- AF3. Signalements : tout membre ; suivi par l'encadrement ; retrait par l'auteur tant que rien n'est fait
    r = post("/signalements", tok("s1"), json={"categorie": "filet", "objet": " Table 4 ", "detail": "Pince du filet cassée."})
    x = r.json()
    ok(r.status_code == 200 and {k: x[k] for k in ("categorie", "objet", "detail", "statut", "reponse", "auteur", "moi",
                                                   "gerer")}
       == {"categorie": "filet", "objet": "Table 4", "detail": "Pince du filet cassée.", "statut": "ouvert", "reponse": None,
           "auteur": "Sam S.", "moi": True, "gerer": False}, f"signalement {r.text}")
    SG = x["id"]
    for corps in ({"categorie": "robot", "detail": "x"}, {"categorie": "table", "detail": " "},
                  {"categorie": "table", "detail": "x" * 501}, {"categorie": "table", "objet": "x" * 61, "detail": "x"}):
        ok(post("/signalements", tok("s1"), json=corps).status_code == 422, f"signalement invalide {str(corps)[:40]}")
    vu = next(y for y in get("/signalements", tok("s2")).json() if y["id"] == SG)
    ok(not vu["moi"] and not vu["gerer"] and vu["auteur"] == "Sam S.", "visible des membres, avec « Prénom N. »")
    ok(get("/accueil", tok("se")).json()["a_faire"]["signalements"] >= 1
       and get("/accueil", tok("s2")).json()["a_faire"]["signalements"] == 0, "accueil : signalements ouverts pour l'encadrement")
    ok(patch(f"/signalements/{SG}", tok("s2"), json={"statut": "resolu"}).status_code == 403, "un membre ne traite pas")
    avant = get("/accueil", tok("se")).json()["a_faire"]["signalements"]
    r = patch(f"/signalements/{SG}", tok("se"), json={"statut": "en_cours", "reponse": " Pince commandée "})
    ok(r.status_code == 200 and (r.json()["statut"], r.json()["reponse"], r.json()["gerer"]) == ("en_cours", "Pince commandée", True)
       and get("/accueil", tok("se")).json()["a_faire"]["signalements"] == avant - 1, "pris en charge, réponse")
    ok(patch(f"/signalements/{SG}", tok("se"), json={"statut": None}).status_code == 400, "statut obligatoire")
    r = req("DELETE", f"/signalements/{SG}", tok("s1"))
    ok(r.status_code == 409 and r.json()["detail"] == "Déjà pris en charge : il ne peut plus être retiré.",
       "pris en charge : l'auteur ne le retire plus")
    SG2 = post("/signalements", tok("s1"), json={"categorie": "balles", "detail": "Plus de balles d'entraînement."}).json()["id"]
    ok(req("DELETE", f"/signalements/{SG2}", tok("s2")).status_code == 403
       and req("DELETE", f"/signalements/{SG2}", tok("s1")).status_code == 200, "l'auteur retire le sien, pas un autre")
    patch(f"/signalements/{SG}", tok("se"), json={"statut": "resolu"})
    ok(next(y for y in get("/signalements", tok("s2")).json() if y["id"] == SG)["statut"] == "resolu", "résolu : encore affiché")
    sql("UPDATE signalements SET maj_le = ? WHERE id = ?", (push.horodatage(push.maintenant() - timedelta(days=31)), SG))
    ok(SG not in {y["id"] for y in get("/signalements", tok("s2")).json()}, "résolu depuis plus d'un mois : masqué")
    SG3 = post("/signalements", tok("s2"), json={"categorie": "eclairage", "detail": "Néon qui clignote."}).json()["id"]
    ok(req("DELETE", f"/signalements/{SG3}", tok("sb")).status_code == 200, "le bureau retire tout signalement")

    # --- AF4. Suppression du compte : votes effacés, sondages et signalements anonymes
    SV = post("/sondages", tok("se"), json={"question": "Tournoi de Noël ?", "options": ["Oui", "Non"]}).json()
    vote("s2", SV["id"], SV["options"][0]["id"])
    SG4 = post("/signalements", tok("s2"), json={"categorie": "table", "detail": "Table 2 rayée."}).json()["id"]
    ok(req("DELETE", "/moi", tok("s2"), json={"mdp": MDP}).status_code == 200
       and nb("sondage_votes", "utilisateur_id = ?", (S2,)) == 0
       and next(y for y in get("/signalements", tok("s1")).json() if y["id"] == SG4)["auteur"] == "Ancien membre",
       "compte supprimé : votes effacés, signalement « Ancien membre »")
    ok(req("DELETE", "/moi", tok("se"), json={"mdp": MDP}).status_code == 200
       and next(x for x in get("/sondages", tok("s1")).json() if x["id"] == SV["id"])["auteur"] == "Ancien membre",
       "auteur supprimé : sondage gardé, « Ancien membre »")

entrainements.maintenant, push.maintenant = heure_ent8, heure_push8
push.reinitialiser()
expo.vider()

# =====================================================================
# AG. Fin du lot 7 : photos (annonces, rencontres) chez un faux Cloudinary (aucun appel réseau), salle ouverte.
#     Heure de Paris réglable (samedi 20/11/2027) ; images inventées (quelques octets).
# =====================================================================
import nuage  # noqa: E402

H9 = [datetime(2027, 11, 20, 18, 30, tzinfo=PARIS)]
heure_ent9, heure_push9 = entrainements.maintenant, push.maintenant
entrainements.maintenant = lambda: H9[0]
push.maintenant = lambda: H9[0].astimezone(timezone.utc)
expo.vider()
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 200
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 200


class FauxNuage:
    def __init__(self):
        self.envois, self.retraits, self.panne = [], [], False

    def envoyer(self, contenu, club_id):
        if self.panne:
            raise ConnectionError("hors ligne")
        self.envois.append((len(contenu), club_id))
        n = len(self.envois)
        return {"public_id": f"pingmaster/club{club_id}/photo{n}", "version": 1700000000 + n, "width": 1600, "height": 1200,
                "bytes": 54321}

    def supprimer(self, public_id):
        self.retraits.append(public_id)


faux = FauxNuage()
envoyer_reel, supprimer_reel = nuage.envoyer, nuage.supprimer
nuage.envoyer, nuage.supprimer = faux.envoyer, faux.supprimer


def photo(qui, cible, cible_id, contenu=JPEG, accord="true", nom="photo.jpg"):
    return post("/photos", tok(qui), data={"cible": cible, "cible_id": str(cible_id), "accord": accord},
                files={"fichier": (nom, contenu, "image/jpeg")})


with TestClient(api.app) as anon:
    nouveau_compte("ph", "Pierre", "Photo", "entraineur")

    # --- AG1. Sans CLOUDINARY_URL : 503, rien n'est envoyé
    os.environ.pop("CLOUDINARY_URL", None)
    PP = post("/vestiaire", tok("ph"), json={"titre": "Stage de Toussaint", "contenu": "Merci à tous !"}).json()["id"]
    r = photo("ph", "post", PP)
    ok(r.status_code == 503 and r.json()["detail"].startswith("Photos indisponibles") and faux.envois == [],
       "stockage non configuré : 503")
    os.environ["CLOUDINARY_URL"] = "cloudinary://123456789:secret-de-test@demo"

    # --- AG2. Annonce : son auteur (4 photos au plus) ; accord, format, poids vérifiés
    r = photo("ph", "post", PP, accord="false")
    ok(r.status_code == 400 and "droit à l'image" in r.json()["detail"] and faux.envois == [], "accord obligatoire")
    ok(photo("ph", "post", PP, contenu=b"GIF89a" + b"\x00" * 50, nom="x.gif").status_code == 415, "GIF refusé : 415")
    ok(photo("ph", "post", PP, contenu=JPEG + b"\x00" * (10 * 1024 * 1024)).status_code == 413, "plus de 10 Mo : 413")
    ok(photo("e7", "post", PP).status_code == 403 and photo("s1", "post", PP).status_code == 403,
       "autre entraîneur, membre : 403")
    ok(photo("ph", "post", 999999).status_code == 404, "annonce inconnue : 404")
    r = photo("ph", "post", PP)
    v = r.json()
    ok(r.status_code == 200 and set(v) == {"id", "mini", "url", "largeur", "hauteur", "retirer"}
       and (v["largeur"], v["hauteur"], v["retirer"]) == (1600, 1200, True) and faux.envois == [(len(JPEG), 1)],
       f"photo envoyée {r.text}")
    ok(v["mini"].startswith("https://res.cloudinary.com/demo/image/authenticated/s--") and "c_fill" in v["mini"]
       and "/v1700000001/pingmaster/club1/photo1.jpg" in v["url"] and "c_limit" in v["url"],
       f"liens signés (miniature, grande) {v['url']}")
    ok(sql("SELECT cible, cible_id, public_id, octets FROM photos WHERE id = ?", (v["id"],))
       == [("post", PP, "pingmaster/club1/photo1", 54321)], "référence enregistrée, pas l'image")
    for _ in range(3):
        photo("ph", "post", PP, contenu=PNG, nom="p.png")
    r = photo("ph", "post", PP)
    ok(r.status_code == 409 and r.json()["detail"] == "4 photos au plus.", "5e photo d'une annonce : 409")
    fil = {p_["id"]: p_ for p_ in get("/vestiaire", tok("s1")).json()}
    ok(len(fil[PP]["photos"]) == 4 and not any(x["retirer"] for x in fil[PP]["photos"])
       and all(p_["photos"] == [] for i_, p_ in fil.items() if i_ != PP), "photos dans le fil ; un membre ne les retire pas")
    faux.panne = True
    n_ = nb("photos")
    PQ = post("/vestiaire", tok("ph"), json={"titre": "Panne", "contenu": "x"}).json()["id"]
    r = photo("ph", "post", PQ)
    ok(r.status_code == 502 and nb("photos") == n_, "Cloudinary injoignable : 502, rien d'enregistré")
    faux.panne = False

    # --- AG3. Rencontre : joueurs de la composition (leurs comptes), capitaine, bureau ; joueurs sans accord signalés
    ok(photo("n7", "rencontre", R7).status_code == 403, "membre hors de la rencontre : 403")
    ok(photo("p7", "rencontre", R7).status_code == 200, "parent d'un joueur de la composition")
    r = photo("c7", "rencontre", R7)
    ok(r.status_code == 200, f"capitaine {r.text}")
    PH_C7 = r.json()["id"]
    d = get(f"/rencontres/{R7}", tok("c7")).json()
    ok(len(d["photos"]) == 2 and d["photos_ajout"] is True and d["sans_accord"] == ["Carl SEPT", "Mia SEPT"],
       f"page de la rencontre : photos ; joueurs sans accord pour qui ajoute {d.get('sans_accord')}")
    d = get(f"/rencontres/{R7}", tok("n7")).json()
    ok(len(d["photos"]) == 2 and d["photos_ajout"] is False and "sans_accord" not in d, "vue d'un membre")
    ok(photo("b7", "rencontre", 999999).status_code == 404, "rencontre inconnue : 404")

    # --- AG4. Retrait : son auteur, le bureau ; fichiers retirés chez Cloudinary avec l'annonce ou la rencontre
    r = req("DELETE", f"/photos/{PH_C7}", tok("p7"))
    ok(r.status_code == 403 and r.json()["detail"] == "Action réservée : auteur de la photo, bureau ou admin.", "pas la sienne")
    ok(req("DELETE", f"/photos/{PH_C7}", tok("c7")).status_code == 200 and faux.retraits == ["pingmaster/club1/photo6"]
       and nb("photos", "id = ?", (PH_C7,)) == 0, "l'auteur retire sa photo (fichier compris)")
    ok(req("DELETE", f"/photos/{PH_C7}", tok("c7")).status_code == 404, "déjà retirée : 404")
    faux.retraits.clear()
    ok(req("DELETE", f"/vestiaire/{PP}", tok("ph")).status_code == 200 and nb("photos", "cible = 'post' AND cible_id = ?", (PP,)) == 0
       and len(faux.retraits) == 4, "annonce supprimée : ses 4 photos aussi")
    R8 = post("/rencontres", tok("bur"), json={"equipe_id": EQ7, "journee": 2, "date": "2027-10-09", "adversaire": "Mâcon 3"}).json()["id"]
    photo("b7", "rencontre", R8)
    faux.retraits.clear()
    ok(req("DELETE", f"/rencontres/{R8}", tok("bur")).status_code == 200 and nb("photos", "cible = 'rencontre' AND cible_id = ?", (R8,)) == 0
       and len(faux.retraits) == 1, "rencontre supprimée : ses photos aussi")

    # --- AG5. Qui n'a pas donné son accord (pour qui publie)
    lst = {f"{x['prenom']} {x['nom']}": x for x in get("/droit-image/sans-accord", tok("ph")).json()}
    ok(lst["Mia SEPT"]["refus"] is True and lst["Carl SEPT"]["refus"] is False and "Adam SEPT" not in lst
       and set(lst["Mia SEPT"]) == {"joueur_id", "prenom", "nom", "categorie", "refus"},
       "liste des licenciés sans accord : refus ou pas de réponse")

    # --- AG6. Salle ouverte : porteurs de clé désignés par le bureau ; état du jour ; aucune notification
    ok(get("/salle", tok("n7")).json() == {"etat": None, "annoncer": False, "gerer": False}, "sans annonce : comme d'habitude")
    r = post("/salle", tok("n7"), json={"statut": "ouverte"})
    ok(r.status_code == 403 and r.json()["detail"] == "Action réservée : porteurs de clé et bureau.", "pas porteur : 403")
    ok(req("PUT", f"/salle/porteurs/{U['n7']['id']}", tok("s1"), json={"porte_cle": True}).status_code == 403
       and req("PUT", f"/salle/porteurs/{U['n7']['id']}", tok("sb"), json={"porte_cle": "oui"}).status_code == 422
       and req("PUT", "/salle/porteurs/999999", tok("sb"), json={"porte_cle": True}).status_code == 404, "porteurs : bureau")
    r = req("PUT", f"/salle/porteurs/{U['n7']['id']}", tok("sb"), json={"porte_cle": True})
    ok(r.status_code == 200 and {"id": U["n7"]["id"], "prenom": "Nina", "nom": "Sept"} in r.json()["porteurs"],
       "Nina porte une clé")
    expo.appels.clear()
    r = post("/salle", tok("n7"), json={"statut": "ouverte", "message": " Jusqu'à 22 h "})
    ok(r.status_code == 200 and r.json()["etat"] == {"statut": "ouverte", "message": "Jusqu'à 22 h", "le": push.horodatage(),
                                                     "par": "Nina S."} and r.json()["annoncer"] is True,
       f"salle ouverte {r.text}")
    ok(expo.appels == [], "aucune notification")
    acc = get("/accueil", tok("s1")).json()["salle"]
    ok(acc == {"etat": {"statut": "ouverte", "message": "Jusqu'à 22 h", "le": push.horodatage(), "par": "Nina S."},
               "annoncer": False, "viennent": 0}, "accueil : état du jour")
    ok(post("/salle", tok("n7"), json={"statut": "fermee"}).json()["etat"]["statut"] == "fermee"
       and post("/salle", tok("n7"), json={"statut": "peut-etre"}).status_code == 422, "« pas d'entraînement » remplace l'état")
    H9[0] += timedelta(days=1)
    ok(get("/salle", tok("s1")).json()["etat"] is None, "le lendemain : de nouveau comme d'habitude")
    post("/salle", tok("sb"), json={"statut": "ouverte"})
    ok(req("DELETE", "/salle", tok("n7")).json()["etat"] is None and req("DELETE", "/salle", tok("s1")).status_code == 403,
       "un porteur efface l'état ; un membre : 403")
    req("PUT", f"/salle/porteurs/{U['n7']['id']}", tok("sb"), json={"porte_cle": False})
    ok(post("/salle", tok("n7"), json={"statut": "ouverte"}).status_code == 403, "clé retirée : 403")

os.environ.pop("CLOUDINARY_URL", None)
nuage.envoyer, nuage.supprimer = envoyer_reel, supprimer_reel
entrainements.maintenant, push.maintenant = heure_ent9, heure_push9
expo.vider()

# =====================================================================
# AH. Lot 8 : notifications web (Web Push signé VAPID) pour la version web, iPhone compris.
#     Faux service Web Push (aucun appel réseau) ; clés VAPID et clés de navigateur générées pour le test.
# =====================================================================
import http_ece  # noqa: E402
import requests  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec  # noqa: E402
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat  # noqa: E402


def b64u(octets):
    return base64.urlsafe_b64encode(octets).rstrip(b"=").decode()


def point(cle):
    return cle.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)


class FauxWeb:
    """Remplace push.poster_web : enregistre chaque envoi ; statut 201, ou celui de `statuts` (adresse -> statut ou
    exception)."""

    def __init__(self):
        self.appels, self.statuts = [], {}

    def __call__(self, abonnement, donnees, entetes, ttl, session=None):
        self.appels.append({"abonnement": abonnement, "donnees": json.loads(donnees), "entetes": dict(entetes), "ttl": ttl})
        r = self.statuts.get(abonnement["endpoint"], 201)
        if isinstance(r, Exception):
            raise r
        return r

    def vers(self):
        return [a["abonnement"]["endpoint"] for a in self.appels]


class FauxSession:
    def __init__(self):
        self.appels = []

    def post(self, url, timeout=None, data=None, headers=None, **kw):
        self.appels.append((url, timeout, data, {k.lower(): v for k, v in headers.items()}))
        return type("Reponse", (), {"status_code": 201, "text": "", "headers": {}})()


web = FauxWeb()
poster_web_reel, push.poster_web = push.poster_web, web
VAPID_K = ec.generate_private_key(ec.SECP256R1())
VAPID = b64u(VAPID_K.private_numbers().private_value.to_bytes(32, "big"))
VAPID_PUB = b64u(point(VAPID_K))
NAV = ec.generate_private_key(ec.SECP256R1())
CLES = {"p256dh": b64u(point(NAV)), "auth": b64u(os.urandom(16))}
E1 = "https://fcm.googleapis.com/fcm/send/test-wp1:APA91b-inventee_0123"
E2 = "https://web.push.apple.com/QTestInventee-wp2"
E3 = "https://updates.push.services.mozilla.com/wpush/v2/gAAAAA-test-wp3"
E4 = "https://wns2-par02p.notify.windows.com/w/?token=BQYAAA-test%2Bwp4"
nouvelle_section()
os.environ.pop("VAPID_PRIVE", None)


def abonner(qui, endpoint, cles=None, plateforme="web"):
    return post("/moi/appareils", tok(qui), json={"token": endpoint, "plateforme": plateforme,
                                                  "cles": CLES if cles is None else cles})


def appareil_web(endpoint):
    r_ = sql("SELECT id, utilisateur_id, plateforme, cles, actif FROM appareils WHERE expo_token = ?", (endpoint,))
    return r_[0] if r_ else None


with TestClient(api.app) as anon:
    nouveau_compte("wp1", "Web", "Un")
    nouveau_compte("wp2", "Web", "Deux")
    reponses_web = []

    # --- AH1. Clé publique : 401 sans session ; 503 sans VAPID_PRIVE (ou illisible) ; sinon celle de la clé privée
    ok(get("/moi/notifications/web").status_code == 401, "clé web : session obligatoire")
    r = get("/moi/notifications/web", tok("wp1"))
    ok(r.status_code == 503 and r.json()["detail"] == "Notifications web pas encore activées sur le serveur.",
       "sans VAPID_PRIVE : 503")
    for illisible in ("abc", "!!!!", b64u(b"x" * 31), b64u(b"\x00" * 32), b64u(b"\xff" * 32)):
        os.environ["VAPID_PRIVE"] = illisible
        ok(push.cle_vapid() is None and get("/moi/notifications/web", tok("wp1")).status_code == 503,
           f"VAPID_PRIVE illisible {illisible[:8]!r} : 503")
    os.environ["VAPID_PRIVE"] = f"  {VAPID}=\n"
    r = get("/moi/notifications/web", tok("wp1"))
    ok(r.status_code == 200 and r.json() == {"cle": VAPID_PUB} and len(push.b64(VAPID_PUB)) == 65,
       "clé publique tirée de la clé privée (point non compressé, 65 octets)")

    # --- AH2. Abonnement : services Web Push connus seulement ; clés d'un vrai navigateur ; rien de recopié
    T_AH = push.horodatage()
    for e_ in (E1, E2, E3, E4):
        r = abonner("wp1", e_)
        reponses_web.append(r)
        ok(r.status_code == 200 and r.json() == {"status": "enregistré"}, f"abonnement accepté {e_[:40]} {r.text}")
    ok(appareil_web(E1)[1:] == (U["wp1"]["id"], "web", json.dumps(CLES), 1), f"ligne web {appareil_web(E1)}")
    for e_ in ("http://fcm.googleapis.com/fcm/send/x", "https://fcm.googleapis.com.evil.test/x",
               "https://evil.test/fcm.googleapis.com/x", "https://fcm.googleapis.com", "https://fcm.googleapis.com/",
               "https://user@fcm.googleapis.com/x", "https://fcm.googleapis.com:8443/x", "https://fcm.googleapis.com/a\\b",
               "https://fcm.googleapis.com/a b", "https://x.notify.windows.com.evil.test/x", "https://NOTIFY.windows.com/x",
               "https://web.push.apple.com/" + "x" * 901, " " + E1, E1 + "\n", jeton_w("wp1-web"), "", "x" * 1025):
        r = abonner("wp1", e_)
        reponses_web.append(r)
        ok(r.status_code == 422 and r.json() == {"detail": "Jeton de notification invalide."},
           f"adresse refusée {e_[:45]!r} -> {r.status_code}")
    r = abonner("wp1", E1, plateforme="android")
    ok(r.status_code == 422 and r.json()["detail"] == "Jeton de notification invalide.", "adresse web déclarée android : 422")
    r = abonner("wp1", jeton_w("wp1-ios"), plateforme="ios")
    ok(r.status_code == 422 and r.json()["detail"] == "Plateforme non prise en charge : android ou web.", "ios : 422")
    compresse = NAV.public_key().public_bytes(Encoding.X962, PublicFormat.CompressedPoint)
    for cles in ("x", [], {}, {"p256dh": CLES["p256dh"]}, {**CLES, "autre": 1}, {"p256dh": 12, "auth": CLES["auth"]},
                 {"p256dh": b64u(b"\x04" + b"\x01" * 64), "auth": CLES["auth"]}, {"p256dh": b64u(compresse), "auth": CLES["auth"]},
                 {"p256dh": CLES["p256dh"], "auth": b64u(b"x" * 15)}, {"p256dh": CLES["p256dh"], "auth": b64u(b"x" * 17)},
                 {"p256dh": "!!" + CLES["p256dh"], "auth": CLES["auth"]}, {"p256dh": CLES["p256dh"], "auth": "a" * 200}):
        r = post("/moi/appareils", tok("wp2"), json={"token": E1.replace("wp1", "wp2"), "plateforme": "web", "cles": cles})
        reponses_web.append(r)
        ok(r.status_code == 422 and r.json() == {"detail": "Clés de notification invalides."},
           f"clés refusées {str(cles)[:40]} -> {r.status_code}")
    r = post("/moi/appareils", tok("wp2"), json={"token": E1.replace("wp1", "wp2"), "plateforme": "web"})
    ok(r.status_code == 422 and r.json() == {"detail": "Clés de notification invalides."}, "clés absentes : 422")
    ok(appareil_web(E1.replace("wp1", "wp2")) is None, "rien d'enregistré pour un abonnement refusé")
    ok(not any(x in r_.text for r_ in reponses_web for x in ("fcm.googleapis", "apple.com", CLES["auth"])),
       "aucune réponse ne recopie l'adresse ni les clés")
    autres = {"p256dh": b64u(point(ec.generate_private_key(ec.SECP256R1()))), "auth": b64u(os.urandom(16))}
    ok(abonner("wp2", E2, autres).status_code == 200 and appareil_web(E2)[1:4] == (U["wp2"]["id"], "web", json.dumps(autres)),
       "même navigateur, autre compte : l'abonnement passe au compte connecté, nouvelles clés")

    # --- AH3. Envoi : Android chez Expo, navigateurs un par un ; message chiffré pour lui, signé VAPID, sans personne
    _, J_WP1 = appareil("wp1", "wp1-android")
    expo.vider()
    r = post("/moi/notifications/essai", tok("wp1"))
    ok(r.status_code == 200 and r.json() == {"appareils": 4, "acceptes": 4, "ecartes": 0, "erreurs": {}},
       f"essai : 1 téléphone + 3 navigateurs {r.text}")
    ok([m["to"] for m in expo.messages()] == [J_WP1] and sorted(web.vers()) == sorted([E1, E3, E4]),
       "Expo ne reçoit que le jeton Android ; chaque navigateur reçoit le sien")
    a = next(x for x in web.appels if x["abonnement"]["endpoint"] == E1)
    ok(a["abonnement"] == {"endpoint": E1, "keys": CLES} and a["ttl"] == push.GENERAL.ttl
       and a["donnees"] == {"title": "PingMaster", "body": "Notification d'essai : tout fonctionne.", "lien": "/notifications",
                            "categorie": "general"}, f"message web {a['donnees']}")
    m = re.fullmatch(r"vapid t=([^,]+),k=([A-Za-z0-9_-]+)", a["entetes"]["Authorization"])
    ok(m is not None and m.group(2) == VAPID_PUB and a["entetes"]["Urgency"] == "high", "en-têtes VAPID et urgence")
    cle_pub = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), push.b64(m.group(2)))
    claims = jwt.decode(m.group(1), cle_pub, algorithms=["ES256"], audience="https://fcm.googleapis.com",
                        options={"verify_exp": False})
    ok(claims == {"sub": push.SUJET, "aud": "https://fcm.googleapis.com", "exp": int(push.maintenant().timestamp()) + 12 * 3600},
       f"jeton VAPID signé, propre au service {claims}")
    aud_wns = next(x for x in web.appels if x["abonnement"]["endpoint"] == E4)["entetes"]["Authorization"]
    ok(jwt.decode(re.match(r"vapid t=([^,]+),", aud_wns).group(1), cle_pub, algorithms=["ES256"],
                  audience="https://wns2-par02p.notify.windows.com", options={"verify_exp": False})["aud"]
       == "https://wns2-par02p.notify.windows.com", "aud = origine de chaque service")

    # --- AH4. Catégories, PUSH_POUR et urgence comme sur Android
    web.appels.clear()
    pref("wp2", "annonces", 0)
    push.diffuser(1, "annonces", "Annonce", "Texte", "/", comptes=(U["wp1"]["id"], U["wp2"]["id"]))
    ok(E2 not in web.vers() and E1 in web.vers(), "catégorie coupée : ce navigateur n'est pas visé")
    web.appels.clear()
    push.diffuser(1, "messages", "Général", "Nouveau message", "/canal/1", comptes=(U["wp1"]["id"],), tag="canal-1")
    ok({x["entetes"]["Urgency"] for x in web.appels} == {"high"} and web.appels[0]["donnees"]["tag"] == "canal-1"
       and web.appels[0]["ttl"] == push.PAR_CODE["messages"].ttl, "messages : urgence haute, tag transmis")
    web.appels.clear()
    os.environ["PUSH_POUR"] = str(U["wp2"]["id"])
    push.diffuser(1, "sondages", "Sondage", "Vote", "/sondages", comptes=(U["wp1"]["id"], U["wp2"]["id"]))
    os.environ.pop("PUSH_POUR")
    ok(web.vers() == [E2], "PUSH_POUR s'applique aussi au web")

    # --- AH5. Réponses du service : 404/410 = abonnement fini (désactivé) ; erreurs comptées ; sans VAPID : rien
    web.appels.clear()
    web.statuts = {E1: 410, E3: 500, E4: requests.ConnectionError("hors ligne")}
    _, sortie = journal_de(push.diffuser, 1, "annonces", "A", "B", "/", (U["wp1"]["id"],))
    ok(appareil_web(E1)[4] == 0 and appareil_web(E3)[4] == 1 and appareil_web(E4)[4] == 1,
       "410 : abonnement désactivé ; 500 et réseau : gardé")
    ok("erreurs {DeviceNotRegistered: 1, web HTTP 500: 1, web réseau: 1}" in sortie and "fcm" not in sortie,
       f"journal : des compteurs, jamais l'adresse {sortie}")
    web.statuts = {}
    abonner("wp1", E1)
    ok(appareil_web(E1)[4] == 1, "navigateur réabonné : de nouveau actif")
    sql("UPDATE appareils SET cles = ? WHERE expo_token = ?", ("pas du json", E3))
    _, sortie = journal_de(push.diffuser, 1, "annonces", "A", "B", "/", (U["wp1"]["id"],))
    ok("web JSONDecodeError: 1" in sortie and appareil_web(E3)[4] == 1, "clés illisibles en base : erreur comptée, rien d'autre")
    abonner("wp1", E3)
    web.appels.clear()
    os.environ.pop("VAPID_PRIVE")
    _, sortie = journal_de(push.diffuser, 1, "annonces", "A", "B", "/", (U["wp1"]["id"],))
    ok(web.appels == [] and "VAPID absente: 3" in sortie and "clé VAPID à vérifier" in sortie
       and len(expo.messages()) > 0, "sans VAPID_PRIVE : aucun envoi web, alerte dans le journal ; Android continue")
    os.environ["VAPID_PRIVE"] = VAPID

    # --- AH6. Retrait sans session (déconnexion) avec l'adresse du navigateur
    ok(post("/appareils/retrait", json={"token": E3}).json() == {"status": "retiré"} and appareil_web(E3) is None,
       "retrait : abonnement effacé")
    ok(post("/appareils/retrait", json={"token": "https://evil.test/x"}).json() == {"status": "retiré"}, "adresse inconnue")

    # --- AH7. Vrai poster_web, sans réseau : chiffré aes128gcm pour ce navigateur, que lui seul déchiffre
    session_w = FauxSession()
    statut_w = poster_web_reel({"endpoint": E1, "keys": CLES}, '{"title": "Été 🏓"}', {"Urgency": "high"}, 3600,
                               session=session_w)
    url_w, delai_w, corps_w, h_w = session_w.appels[0]
    clair = http_ece.decrypt(corps_w, private_key=NAV, auth_secret=push.b64(CLES["auth"]), version="aes128gcm")
    ok(statut_w == 201 and url_w == E1 and delai_w == push.DELAI_COURT and h_w["ttl"] == "3600"
       and h_w["content-encoding"] == "aes128gcm" and h_w["urgency"] == "high" and json.loads(clair) == {"title": "Été 🏓"},
       "chiffrement : le navigateur retrouve le message")
    ok(b"\xc3\x89t\xc3\xa9" not in corps_w, "rien en clair dans le corps envoyé")

    # --- AH8. Suppression du compte : ses navigateurs aussi
    ok(req("DELETE", "/moi", tok("wp2"), json={"mdp": MDP}).status_code == 200 and appareil_web(E2) is None,
       "compte supprimé : abonnement effacé")

push.poster_web = poster_web_reel
os.environ.pop("VAPID_PRIVE", None)
expo.vider()

# =====================================================================
# AI. Audit de sécurité (12/2026) : en-têtes, HTTPS, CORS, environnement, débit, tailles, mots de passe temporaires,
#     politique des mots de passe, autres appareils, journal de sécurité, alertes, erreurs internes
# =====================================================================
with TestClient(api.app) as anon:
    push.reinitialiser()
    securite.reinitialiser_limite()
    r = connexion(ADMIN, ip="198.18.0.1")
    ok(r.status_code == 200, f"connexion de l'admin {r.status_code}")
    U["chef"]["tok"] = r.json()["jeton"]
    nouveau_compte("secu1", "Sacha", "Audit")
    nouveau_compte("secu2", "Sami", "Bureau", "bureau")
    nouveau_compte("secu3", "Simone", "Courant")

    # --- AI1. En-têtes de sécurité sur toutes les réponses ; production : HSTS et HTTP clair refusé
    r = get("/")
    h = r.headers
    ok(r.json() == {"status": "online", "version": "1.21.0", "base": ENGINE}, f"racine en développement {r.json()}")
    ok(h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY" and h["referrer-policy"] == "no-referrer"
       and h["cache-control"] == "no-store" and h["content-security-policy"] == protections.CSP
       and "permissions-policy" in h and "strict-transport-security" not in h, f"en-têtes de sécurité {dict(h)}")
    ok(get("/joueurs", tok("secu1")).headers["x-frame-options"] == "DENY", "en-têtes sur une route protégée")
    ok(get("/nexiste-pas").headers["x-content-type-options"] == "nosniff", "en-têtes sur un 404")
    ok(get("/moi").headers["content-security-policy"] == protections.CSP, "en-têtes sur un 401")
    ok("content-security-policy" not in get("/docs").headers, "documentation (développement seulement) : sans CSP")
    prod = TestClient(protections.EnTetes(api.app, production=True))
    r = prod.get("/", headers={"X-Forwarded-Proto": "http"})
    ok(r.status_code == 400 and r.json()["detail"] == "HTTPS obligatoire." and r.headers["strict-transport-security"] == protections.HSTS,
       "production : requête en HTTP clair refusée")
    r = prod.get("/", headers={"X-Forwarded-Proto": "https"})
    ok(r.status_code == 200 and r.headers["strict-transport-security"] == protections.HSTS, "production : HTTPS et HSTS")

    # --- AI2. CORS : le site web et le développement local seulement, sans cookie
    def preflight(origine, methode="GET"):
        return anon.options("/joueurs", headers={"Origin": origine, "Access-Control-Request-Method": methode,
                                                 "Access-Control-Request-Headers": "authorization"})

    r = preflight(protections.ORIGINE_WEB)
    ok(r.status_code == 200 and r.headers.get("access-control-allow-origin") == protections.ORIGINE_WEB
       and "access-control-allow-credentials" not in r.headers, f"CORS : site web autorisé {dict(r.headers)}")
    for origine in ("http://localhost:8081", "http://192.168.1.20:8081", "http://127.0.0.1:19006"):
        ok(preflight(origine).headers.get("access-control-allow-origin") == origine, f"CORS : {origine} (développement)")
    for origine in ("https://pirate.example", "http://pingmaster-web.onrender.com", "null",
                    "https://pingmaster-web.onrender.com.pirate.example", "http://localhost.pirate.example"):
        r = preflight(origine)
        ok(r.status_code == 400 and "access-control-allow-origin" not in r.headers, f"CORS : {origine} refusée")
    ok(preflight(protections.ORIGINE_WEB, "TRACE").status_code == 400, "CORS : méthode inconnue refusée")
    r = get("/joueurs", tok("secu1"), entetes={"Origin": "https://pirate.example"})
    ok("access-control-allow-origin" not in r.headers, "CORS : réponse illisible pour une autre origine")
    ok(protections.origines("https://a.fr, http://b.fr,https://C.fr/ ,javascript:x") == ["https://a.fr", "https://c.fr"]
       and protections.origines("") == [protections.ORIGINE_WEB], "CORS_ORIGINS : origines https seulement")

    # --- AI3. Variables d'environnement : démarrage refusé en production si une variable indispensable manque
    BON = {"JWT_SECRET": "j" * 40, "DATABASE_URL": "postgresql://x", "TASKS_TOKEN": "t" * 40, "ADMIN_EMAIL": "a@b.fr",
           "CLOUDINARY_URL": "cloudinary://x", "VAPID_PRIVE": "v", "FFTT_ID": "S1", "FFTT_MDP": "m", "FFTT_SERIE": "s"}
    ok(protections.controler(BON, True) == ([], []), "production complète : ni erreur ni alerte")
    _, alertes = protections.controler({k: v for k, v in BON.items() if k != "FFTT_SERIE"}, True)
    ok(len(alertes) == 1 and alertes[0].startswith("FFTT_SERIE") and "FFTT" in alertes[0],
       f"production sans identifiants FFTT : alerte, démarrage accepté {alertes}")
    for manque, nom in (({"JWT_SECRET": "j" * 31}, "JWT_SECRET"), ({"DATABASE_URL": " "}, "DATABASE_URL"),
                        ({"BCRYPT_ROUNDS": "10"}, "BCRYPT_ROUNDS")):
        erreurs, _ = protections.controler({**BON, **manque}, True)
        ok(len(erreurs) == 1 and erreurs[0].startswith(nom), f"production : {nom} refusée {erreurs}")
    erreurs, alertes = protections.controler({}, False)
    ok(not erreurs and len(alertes) == 3, f"développement : des alertes seulement {alertes}")
    ok(len(protections.controler({**BON, "PUSH_POUR": "x", "CORS_ORIGINS": "http://x.fr"}, True)[1]) == 2,
       "PUSH_POUR et origine CORS invalide signalées")
    try:
        protections.verifier_environnement({"JWT_SECRET": "court"}, True)
        ok(False, "démarrage refusé en production")
    except RuntimeError as e:
        ok("JWT_SECRET" in str(e) and "DATABASE_URL" in str(e), "démarrage refusé en production")
    code_prod = """
import json
from fastapi.testclient import TestClient
import api
c = TestClient(api.app)
r = c.get("/")
sortie = {"racine": r.json(), "docs": c.get("/docs").status_code, "openapi": c.get("/openapi.json").status_code,
          "hsts": r.headers.get("strict-transport-security")}
try:
    with TestClient(api.app):
        sortie["demarrage"] = "accepté"
except RuntimeError as e:
    sortie["demarrage"] = str(e)
print(json.dumps(sortie))
"""
    p = subprocess.run([sys.executable, "-c", code_prod], cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       env={**os.environ, "RENDER": "true", "DATABASE_URL": "", "PYTHONIOENCODING": "utf-8"},
                       capture_output=True, text=True, encoding="utf-8", timeout=120)
    sortie = json.loads(p.stdout.strip().splitlines()[-1]) if p.returncode == 0 and p.stdout.strip() else {}
    ok(sortie.get("racine") == {"status": "online"} and sortie.get("docs") == 404 and sortie.get("openapi") == 404
       and sortie.get("hsts") == protections.HSTS, f"production : documentation fermée, racine muette, HSTS {sortie or p.stderr[-500:]}")
    ok("DATABASE_URL" in sortie.get("demarrage", "") and "BCRYPT_ROUNDS" in sortie.get("demarrage", ""),
       f"production : démarrage refusé sans DATABASE_URL ({sortie.get('demarrage')})")

    # --- AI4. Débit : seau à jetons par adresse ou par compte (jeton signé), 429 avec Retry-After, GET / exempté
    horloge_debit = push.maintenant
    T = [datetime(2027, 3, 1, 12, 0, tzinfo=timezone.utc)]
    push.maintenant = lambda: T[0]
    protections.vider_debit()
    protections.DEBIT_ACTIF = True
    try:
        s = protections.Seau(3, 60, max_cles=2)
        ok([s.prendre("a", 0.0) for _ in range(4)] == [0, 0, 0, 1.0] and s.prendre("a", 1.0) == 0,
           "seau : 3 d'affilée, puis 1 par seconde")
        s.prendre("b", 2.0)
        s.prendre("c", 3.0)
        ok(len(s) == 2 and "a" not in s._etats, "seau : au-delà du maximum, la clé la moins récente est oubliée")
        securite.reinitialiser_limite()
        for i in range(40):
            connexion(f"debit{i}@test.fr", "mauvais", ip="198.18.1.1")
        r = connexion(U["secu1"]["email"], ip="198.18.1.1")
        ok(r.status_code == 429 and r.json()["detail"] == protections.TROP and r.headers.get("retry-after") == "15",
           f"41e connexion d'une adresse en une minute : 429 ({r.status_code}, {r.headers.get('retry-after')})")
        ok(connexion(U["secu1"]["email"], ip="198.18.1.2").status_code == 200, "connexion : autre adresse non concernée")
        T[0] += timedelta(seconds=15)
        ok(connexion(U["secu1"]["email"], ip="198.18.1.1").status_code == 200, "15 secondes plus tard : un essai de plus")
        for i in range(5):
            ok(post("/signalements", tok("secu2"), json={}).status_code == 422, "signalement incomplet : 422")
        r = post("/signalements", tok("secu2"), json={})
        ok(r.status_code == 429 and r.headers.get("retry-after") == "720", f"6e signalement de l'heure : 429 ({r.status_code})")
        ok(post("/signalements", tok("secu3"), json={}).status_code == 422, "compteur par compte : un autre membre passe")
        faux = jeton(U["secu2"]["id"], secret="x" * 40)
        for i in range(5):
            post("/signalements", faux, ip="198.18.2.1", json={})
        ok(post("/signalements", faux, ip="198.18.2.1", json={}).status_code == 429,
           "jeton forgé : compté sur l'adresse IP, pas sur le compte visé")
        ok(post("/signalements", tok("secu3"), ip="198.18.2.1", json={}).status_code == 422, "un vrai compte de la même adresse passe")
        regle = protections.REGLES[0]
        protections.REGLES[0] = regle._replace(seau=protections.Seau(2, 1))
        statuts = [get("/joueurs", tok("secu1"), ip="198.18.3.1").status_code for _ in range(3)]
        ok(statuts == [200, 200, 429], f"plafond par adresse IP {statuts}")
        ok(get("/", ip="198.18.3.1").status_code == 200, "GET / jamais limité (réveil, contrôle de santé de Render)")
        message = next(r for r in protections.REGLES if r.nom == "message")
        ok(all(message.chemin.fullmatch(p) for n in ("1", " 1", "+1", "1.0") for p in (f"/canaux/{n}/messages", f"/prives/{n}")),
           "plafond des messages : le même quelle que soit l'écriture du numéro")
        protections.REGLES[0] = regle
        ok(sql("SELECT COUNT(*) FROM journal_securite WHERE type = 'limite_debit'")[0][0] >= 3, "dépassements journalisés")
    finally:
        protections.DEBIT_ACTIF = False
        protections.vider_debit()
        push.maintenant = horloge_debit

    # --- AI5. Taille des requêtes : 256 Kio hors fichiers, comptée même sans Content-Length ; fichiers en multipart
    json_ = {"Content-Type": "application/json"}
    r = post("/signalements", tok("secu1"), content=b"x" * (protections.MAX_CORPS + 1), entetes=json_)
    ok(r.status_code == 413 and r.json()["detail"] == protections.TROP_GROS, "corps de plus de 256 Kio : 413 avant lecture")
    r = post("/signalements", tok("secu1"), content=iter([b"x" * 200_000, b"x" * 200_000]), entetes=json_)
    ok(r.status_code == 413, f"envoi par morceaux de plus de 256 Kio : 413 ({r.status_code})")
    ok(post("/signalements", content=b"x" * (protections.MAX_CORPS + 1), entetes=json_).status_code == 413,
       "413 même sans connexion")
    r = post("/photos", tok("secu1"), content=b"cible=post&cible_id=1",
             entetes={"Content-Type": "application/x-www-form-urlencoded"})
    ok(r.status_code == 415 and r.json()["detail"] == protections.FORMULAIRE, "envoi de fichier : multipart seulement (415)")
    for m_, p_ in (("GET", "/moi"), ("GET", "/public/joueurs"), ("POST", "/photos"), ("POST", "/auth/connexion")):
        ok(req(m_, p_ + "%0A", tok("secu1")).status_code == 404, f"{m_} {p_} suivi d'un saut de ligne : 404")
    r = post("/photos", content=b"x" * 100, entetes={"Content-Type": "multipart/form-data; boundary=x"})
    ok(r.status_code == 401, "envoi de fichier sans session : 401 avant lecture")

    # --- AI6. Mot de passe temporaire : 72 heures, chemin routé (pas l'en-tête Host), nouveau mot de passe différent
    r = post(f"/admin/utilisateurs/{U['secu3']['id']}/mdp-temporaire", tok("chef"))
    temp = r.json()["mdp_temporaire"]
    fin = sql("SELECT mdp_temp_expire FROM utilisateurs WHERE id = ?", (U["secu3"]["id"],))[0][0]
    ok(r.status_code == 200 and push.horodatage(push.maintenant() + timedelta(hours=71)) < fin
       <= push.horodatage(push.maintenant() + timedelta(hours=72)), f"mot de passe temporaire valable 72 h ({fin})")
    tt = connexion(U["secu3"]["email"], temp).json()["jeton"]
    ok(get("/moi", tt).status_code == 200 and get("/joueurs", tt).status_code == 403, "temporaire : /moi seulement")
    r = get("/joueurs", tt, entetes={"Host": "testserver/moi?x="})
    ok(r.status_code == 403, f"en-tête Host forgé (Starlette 0.50) : le chemin routé fait foi ({r.status_code})")
    horloge_temp, plus_tard = push.maintenant, push.maintenant() + timedelta(hours=73)
    push.maintenant = lambda: plus_tard
    r = get("/moi", tt)
    ok(r.status_code == 401 and r.json()["detail"] == securite.TEMP_EXPIRE, f"après 72 h : session refusée {r.text}")
    r = connexion(U["secu3"]["email"], temp)
    ok(r.status_code == 401 and r.json()["detail"] == securite.TEMP_EXPIRE, f"après 72 h : connexion refusée {r.text}")
    push.maintenant = horloge_temp
    temp = post(f"/admin/utilisateurs/{U['secu3']['id']}/mdp-temporaire", tok("chef")).json()["mdp_temporaire"]
    tt = connexion(U["secu3"]["email"], temp).json()["jeton"]
    for nouveau, motif in ((temp, "Choisis un mot de passe différent"), ("azerty123", politique.COURANT),
                           ("Simone-Courant-71", politique.PERSO)):
        r = post("/moi/mdp", tt, json={"ancien": temp, "nouveau": nouveau})
        ok(r.status_code == 400 and r.json()["detail"].startswith(motif), f"nouveau mot de passe {nouveau!r} refusé {r.text}")
    r = post("/moi/mdp", tt, json={"ancien": temp, "nouveau": "Kx7-Wq2-Pz9-Lm5"})
    ok(r.status_code == 200 and sql("SELECT doit_changer_mdp, mdp_temp_expire FROM utilisateurs WHERE id = ?",
                                    (U["secu3"]["id"],)) == [(0, None)], f"mot de passe changé, expiration effacée {r.text}")
    U["secu3"]["tok"] = r.json()["jeton"]

    # --- AI7. Politique des mots de passe : liste noire, suites, informations personnelles (pas de règle de composition)
    for m in ("motdepasse1", "Azerty2026!", "12345678", "aaaaaaaa", "abcdefgh", "Soleil-2026", "P@ssw0rd!", "M0tdepasse1",
              "        x", "!!!!!!!!", "azertyuiop"):
        ok(politique.refus(m) is not None, f"mot de passe refusé : {m!r}")
    for m in (MDP, "correct cheval pile agrafe", "Tennis de table à Ouroux", "Volant-Rouge-Lift"):
        ok(politique.refus(m) is None, f"mot de passe accepté : {m!r}")
    ok(politique.refus("Camille.Durand-1", "camille.durand@x.fr", "Camille", "Durand") is not None, "e-mail ou nom refusé")
    r = inscrire("faible@test.fr", mdp="azerty123")
    ok(r.status_code == 400 and r.json()["detail"] == politique.COURANT, "inscription : mot de passe courant refusé")

    # --- AI8. Déconnecter les autres appareils : tous les jetons tombent, sauf celui qui est renvoyé
    t1 = connexion(U["secu1"]["email"]).json()["jeton"]
    r = post("/moi/deconnexion", t1)
    t3 = r.json()["jeton"]
    ok(r.status_code == 200 and get("/moi", t1).status_code == 401 and get("/moi", tok("secu1")).status_code == 401
       and get("/moi", t3).status_code == 200, "autres appareils déconnectés, celui-ci reste connecté")
    U["secu1"]["tok"] = t3

    # --- AI9. Journal de sécurité : admin seulement, sans mot de passe ni secret
    ok(get("/admin/journal", tok("secu2")).status_code == 403, "journal : réservé aux admins")
    r = get("/admin/journal", tok("chef"))
    j = r.json()
    vus = {e["type"] for e in j["evenements"]}
    ok(r.status_code == 200 and set(j) == {"evenements", "suite", "resume", "types"} and set(j["types"]) == set(jsec.TYPES),
       f"journal {r.status_code}")
    attendus = {"limite_debit", "mdp_temporaire", "mdp_temporaire_expire", "mdp_change", "deconnexion_partout", "refus_droits",
                "connexion_privilegiee", "role_modifie", "inscription", "connexion_echec", "jeton_invalide"}
    ok(attendus <= vus, f"événements journalisés, manquants : {attendus - vus}")
    ok([e["id"] for e in j["evenements"]] == sorted((e["id"] for e in j["evenements"]), reverse=True), "du plus récent au plus ancien")
    e = next(e for e in j["evenements"] if e["type"] == "mdp_temporaire")
    ok(e["compte"] and e["cible"] == "Simone Courant" and e["ip"] and not e["alerte"], f"compte, cible et adresse {e}")
    texte = json.dumps(sql("SELECT * FROM journal_securite"), default=str)
    ok(MDP not in texte and temp not in texte and SECRET not in texte and "Kx7-Wq2-Pz9-Lm5" not in texte,
       "journal : ni mot de passe ni secret")
    r = get("/admin/journal?type=mdp_temporaire", tok("chef")).json()["evenements"]
    ok(r and all(e["type"] == "mdp_temporaire" for e in r), "filtre par type")
    r2 = get(f"/admin/journal?type=mdp_temporaire&avant={r[0]['id']}", tok("chef")).json()["evenements"]
    ok(all(e["id"] < r[0]["id"] for e in r2) and len(r2) == len(r) - 1, "page suivante : événements plus anciens")
    ok(get("/admin/journal?type=inconnu", tok("chef")).status_code == 400, "type inconnu : 400")

    # --- AI10. Alertes aux admins : une par type et par heure au plus (par jour pour une requête anonyme)
    alertes = []
    diffuser_vrai, threading_vrai = push.diffuser, jsec.threading

    class Direct:
        def __init__(self, target, args, daemon):
            self.f, self.a = target, args

        def start(self):
            self.f(*self.a)

    push.diffuser = lambda *a, **k: alertes.append((a, k))
    jsec.threading, jsec.ALERTES = SimpleNamespace(Thread=Direct), True
    try:
        push.reinitialiser()
        securite.reinitialiser_limite()
        ok(post("/taches/quotidiennes", entetes={"X-Tasks-Token": "faux"}).status_code == 401, "tâche : jeton refusé")
        admins = {r[0] for r in sql("SELECT id FROM utilisateurs WHERE role = 'admin' AND actif = 1")}
        ok(len(alertes) == 1 and alertes[0][0] == (1, "securite", "Alerte de sécurité", jsec.TYPES["tache_refusee"].libelle,
                                                   "/securite") and set(alertes[0][1]["comptes"]) == admins,
           f"alerte aux admins actifs {alertes}")
        post("/taches/quotidiennes", ip="198.18.9.9", entetes={"X-Tasks-Token": "faux2"})
        ok(len(alertes) == 1, "une alerte par type au plus (une par jour pour une requête anonyme)")
        ok(patch(f"/admin/utilisateurs/{U['secu1']['id']}", tok("chef"), json={"role": "admin"}).status_code == 200
           and len(alertes) == 2 and alertes[1][0][3] == jsec.TYPES["admin_nomme"].libelle, "nouvel admin : alerte")
        ok(patch(f"/admin/utilisateurs/{U['secu1']['id']}", tok("chef"), json={"role": "membre"}).status_code == 200
           and len(alertes) == 3 and alertes[2][0][3] == jsec.TYPES["compte_admin_modifie"].libelle,
           "rôle retiré à un autre admin : alerte")
    finally:
        push.diffuser, jsec.threading, jsec.ALERTES = diffuser_vrai, threading_vrai, False
        securite.reinitialiser_limite()

    # --- AI11. Erreur imprévue : réponse générique, seule la classe de l'erreur est journalisée
    api.app.add_api_route("/test-panne", lambda: 1 / 0)
    try:
        r = TestClient(api.app, raise_server_exceptions=False).get("/test-panne")
        ok(r.status_code == 500 and r.json() == {"detail": "Erreur interne du serveur."}, f"erreur interne générique {r.text}")
        ok(sql("SELECT detail FROM journal_securite WHERE type = 'erreur_interne' ORDER BY id DESC LIMIT 1") == [("ZeroDivisionError",)],
           "erreur interne : classe seule au journal")
    finally:
        api.app.router.routes.pop()

    # --- AI12. Entrées : points d'un invité infinis ou hors bornes, XML géant dans un classeur
    for points in ("Infinity", "NaN", "1e308", "1.5"):
        r = post("/tournois/inscription", tok("chef"), entetes=json_,
                 content=f'{{"tournoi_id": 999999, "nom_invite": "Infini", "points": {points}}}')
        ok(r.status_code == 422 and "input" not in r.json()["detail"][0], f"points {points} : 422 ({r.status_code})")
    r = post("/auth/inscription", json={"email": "long@test.fr", "mdp": "Secret-Trop-Long-" * 10, "prenom": "L", "nom": "L",
                                        "code_club": CODE, "consentement": True})
    ok(r.status_code == 422 and "Secret-Trop-Long" not in r.text, "422 : le mot de passe refusé n'est pas renvoyé")
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("xl/workbook.xml", "<workbook/>")
        z.writestr("xl/styles.xml", "<styleSheet>" + " " * 1_100_000 + "</styleSheet>")
    try:
        import_licencies._extraire(tampon.getvalue())
        ok(False, "styles.xml de plus de 1 Mo : refusé")
    except import_licencies.FichierInvalide as e:
        ok(e.motif == import_licencies.DECOMPRESSE, "styles.xml de plus de 1 Mo : refusé")

    # --- AI13. Rétention : journal de plus de 90 jours effacé par la tâche quotidienne
    vieux = push.horodatage(push.maintenant() - timedelta(days=91))
    sql("INSERT INTO journal_securite (club_id, le, type) VALUES (1, ?, 'inscription')", (vieux,))
    ok(jsec.purger() >= 1 and sql("SELECT COUNT(*) FROM journal_securite WHERE le < ?", (push.horodatage(push.maintenant() - jsec.GARDE),)) == [(0,)],
       "journal : lignes de plus de 90 jours effacées")

# =====================================================================
# AJ — relecture comptes (13/12/2026) : jeton d'appareil, calculs bcrypt bornés et réseau /48, version de session
#      écrite en SQL, réinscription aux notifications, prénom ou nom dans une phrase de passe
# =====================================================================
import threading  # noqa: E402

import bcrypt  # noqa: E402
import routers.auth as rauth  # noqa: E402
import routers.club as rclub  # noqa: E402

with TestClient(api.app) as anon:
    push.reinitialiser()
    securite.reinitialiser_limite()
    U["chef"]["tok"] = connexion(ADMIN, ip="198.18.0.1").json()["jeton"]
    nouveau_compte("cpt1", "Lou", "Titulaire")
    nouveau_compte("cpt2", "Noé", "Voisin")
    nouveau_compte("cpt3", "Inès", "Version")
    E1, E2 = U["cpt1"]["email"], U["cpt2"]["email"]

    def connexion_app(email, appareil, mdp=MDP, ip=None):
        return post("/auth/connexion", ip=ip, json={"email": email, "mdp": mdp, "appareil": appareil})

    def ver(cle):
        return sql("SELECT jeton_version FROM utilisateurs WHERE id = ?", (U[cle]["id"],))[0][0]

    # --- auth-4. Jeton d'appareil (« device cookie » de l'OWASP) : signé, lié au compte, sans adresse IP ni stockage
    s = connexion(E1, ip="203.0.113.77").json()
    app1, charge = s["appareil"], jwt.decode(s["appareil"], options={"verify_signature": False})
    ok(set(charge) == {"sub", "jti", "exp"} and charge["sub"] == str(U["cpt1"]["id"])
       and charge["exp"] - time.time() > 300 * 86400, f"jeton d'appareil : compte, identifiant et échéance seulement {charge}")
    ok(securite.appareil_connu(app1, U["cpt1"]["id"]) == charge["jti"], "jeton d'appareil reconnu pour son compte")
    ok(securite.appareil_connu(app1, U["cpt2"]["id"]) is None and securite.appareil_connu(app1, None) is None
       and securite.appareil_connu(s["jeton"], U["cpt1"]["id"]) is None
       and securite.appareil_connu("x.y.z", U["cpt1"]["id"]) is None,
       "autre compte, e-mail inconnu, jeton de session ou illisible : pas un jeton d'appareil")
    ok(get("/moi", app1).status_code == 401, "jeton d'appareil : n'ouvre aucune session")
    r = inscrire("cpt4@test.fr", "Léo", "Nouveau")
    ok(r.status_code == 200 and securite.appareil_connu(r.json()["appareil"], r.json()["utilisateur"]["id"]),
       "inscription : jeton d'appareil remis")

    # Constat : 50 échecs sur l'e-mail, de 5 adresses (un /64 chacune), bloquaient le titulaire partout
    securite.reinitialiser_limite()
    for i in range(5):
        for _ in range(10):
            connexion(E1, "mauvais", ip=f"2001:db8:0:{i}::1")
    r = connexion(E1, ip="203.0.113.77")
    ok(r.status_code == 429 and r.json()["detail"] == securite.TROP, "sans jeton d'appareil : plafond par e-mail inchangé")
    r = connexion_app(E1, app1, ip="203.0.113.77")
    ok(r.status_code == 200 and r.json()["appareil"] != app1,
       f"avec son jeton d'appareil, le titulaire se connecte et en reçoit un nouveau ({r.status_code})")
    app1 = r.json()["appareil"]
    app2 = connexion(E2, ip="203.0.113.78").json()["appareil"]
    perime = jwt.encode({"sub": str(U["cpt1"]["id"]), "jti": "perime", "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
                        securite._CLE_APPAREIL, algorithm="HS256")
    forge = jwt.encode({"sub": str(U["cpt1"]["id"]), "jti": "forge", "exp": datetime.now(timezone.utc) + timedelta(days=1)},
                       SECRET, algorithm="HS256")
    for faux, quoi in ((app2, "d'un autre compte"), (perime, "expiré"), (forge, "signé avec la clé des sessions"),
                       (s["jeton"], "de session"), ("n'importe quoi", "illisible")):
        ok(connexion_app(E1, faux, ip="203.0.113.77").status_code == 429, f"jeton {quoi} : pas d'exemption")

    # Échecs avec le jeton d'appareil : sur son propre compteur (10), ni sur l'e-mail ni sur l'adresse
    securite.reinitialiser_limite()
    for i in range(50):
        connexion(E1, "mauvais", ip=f"198.51.100.{i}")
    ok(connexion(E1, ip="203.0.113.79").status_code == 429, "e-mail bloqué par 50 échecs")
    for i in range(10):
        ok(connexion_app(E1, app1, "mauvais", ip="203.0.113.79").status_code == 401, f"échec n°{i + 1} avec le jeton d'appareil")
    ok(len(securite._echecs["email"][E1]) == 50 and "203.0.113.79" not in securite._echecs["ip"]
       and len(securite._echecs["appareil"]) == 1, "échecs avec le jeton d'appareil : comptés sur lui seul")
    ok(connexion_app(E1, app1, ip="203.0.113.79").status_code == 429, "après 10 échecs, le jeton d'appareil n'exempte plus")

    # --- auth-5. IPv6 : 100 échecs par réseau /48, quel que soit le /64 ; calculs bcrypt simultanés bornés
    ok(securite.cles_ip("2001:db8:7:1:2:3:4:5") == ("2001:db8:7:1::/64", "2001:db8:7::/48")
       and securite.cles_ip("203.0.113.5") == ("203.0.113.5", "") and securite.cles_ip("::ffff:203.0.113.5") == ("203.0.113.5", "")
       and securite.cles_ip("inconnue") == ("inconnue", ""), "clés d'adresse : /64 et /48 en IPv6, IPv4 seule (même écrite en IPv6)")
    securite.reinitialiser_limite()
    for i in range(100):
        connexion(f"rotation{i}@test.fr", "mauvais", ip=f"2001:db8:7:{i:x}::1")
    ok(connexion(E2, ip="2001:db8:7:ffff::1").status_code == 429, "100 échecs d'un /48, un /64 neuf à chaque fois : réseau bloqué")
    ok(connexion(E2, ip="2001:db8:8::1").status_code == 200 and connexion(E2, ip="203.0.113.81").status_code == 200,
       "autre /48 et IPv4 : non concernés")
    r = connexion_app(E2, app2, ip="2001:db8:7:ffff::1")
    ok(r.status_code == 200, f"jeton d'appareil : le titulaire passe malgré le réseau bloqué ({r.status_code})")
    app2 = r.json()["appareil"]
    ok(inscrire("reseau-aj@test.fr", code="faux-code", ip="2001:db8:7:fffe::1").status_code == 429,
       "inscription : même plafond par réseau")

    def places():
        n = 0
        while securite._calculs.acquire(blocking=False):
            n += 1
        for _ in range(n):
            securite._calculs.release()
        return n

    ok(places() == securite.BCRYPT_SIMULTANES, f"{securite.BCRYPT_SIMULTANES} calculs bcrypt simultanés au plus")
    with securite.calcul():
        autres = [securite._calculs.acquire(blocking=False) for _ in range(securite.BCRYPT_SIMULTANES - 1)]
        try:
            ok(all(autres) and securite.verifier(MDP, securite.hacher(MDP)), "le fil qui tient une place la réutilise")
        finally:
            for _ in autres:
                securite._calculs.release()
    try:
        with securite.calcul():
            raise RuntimeError("panne")
    except RuntimeError:
        pass
    ok(places() == securite.BCRYPT_SIMULTANES and not getattr(securite._fil, "tenu", False),
       "erreur pendant un calcul : place rendue, fil libéré")

    securite.reinitialiser_limite()
    pris = 0
    try:
        while securite._calculs.acquire(blocking=False):
            pris += 1
        appels = (("connexion", lambda: connexion(E2, ip="203.0.113.83")),
                  ("e-mail inconnu", lambda: connexion("inconnu-aj@test.fr", ip="203.0.113.83")),
                  ("inscription", lambda: inscrire("occupe-aj@test.fr", ip="203.0.113.83")),
                  ("changement de mot de passe",
                   lambda: post("/moi/mdp", tok("cpt2"), json={"ancien": MDP, "nouveau": "Volant-Rouge-Lift-9"})),
                  ("suppression du compte", lambda: req("DELETE", "/moi", tok("cpt2"), json={"mdp": MDP})),
                  ("mot de passe temporaire", lambda: post(f"/admin/utilisateurs/{U['cpt3']['id']}/mdp-temporaire", tok("chef"))),
                  ("code du club", lambda: post("/admin/club/code", tok("chef"), json={"code": "Autre-Code-2027"})))
        for quoi, appel in appels:
            r = appel()
            ok(r.status_code == 429 and r.json()["detail"] == securite.OCCUPE and r.headers.get("retry-after") == "2",
               f"{quoi} : 429 immédiat, toutes les places de calcul prises ({r.status_code})")
        ok(not any(securite._echecs.values()), "refus faute de place : aucun échec compté")
        ok(get("/moi", tok("cpt2")).status_code == 200, "routes sans mot de passe : non concernées")
        ok(sql("SELECT COUNT(*) FROM journal_securite WHERE type = 'limite_debit' AND detail = ?",
               ("calculs de mots de passe",))[0][0] >= 1, "refus faute de place : journalisé")
        securite._calculs.release()
        pris -= 1
        ok(connexion(E2, ip="203.0.113.83").status_code == 200 and connexion("inconnu-aj@test.fr", ip="203.0.113.83").status_code == 401,
           "une seule place libre : la vérification (même factice) se fait sur la place prise par la requête")
    finally:
        for _ in range(pris):
            securite._calculs.release()
    ok(sql("SELECT COUNT(*) FROM utilisateurs WHERE email = ?", ("occupe-aj@test.fr",)) == [(0,)]
       and get("/moi", tok("cpt2")).status_code == 200, "rien d'écrit par les requêtes refusées")

    # Connexions simultanées, bcrypt ralenti : jamais plus de BCRYPT_SIMULTANES calculs à la fois, les autres refusées
    checkpw_vrai, compte_t, verrou_t = bcrypt.checkpw, {"en_cours": 0, "pic": 0}, threading.Lock()

    def lent(*a):
        with verrou_t:
            compte_t["en_cours"] += 1
            compte_t["pic"] = max(compte_t["pic"], compte_t["en_cours"])
        time.sleep(0.3)
        with verrou_t:
            compte_t["en_cours"] -= 1
        return checkpw_vrai(*a)

    statuts, depart = [], threading.Barrier(8)

    def essai(i):
        depart.wait()
        statuts.append(connexion(E2, ip=f"203.0.113.{100 + i}").status_code)

    bcrypt.checkpw = lent
    try:
        fils = [threading.Thread(target=essai, args=(i,)) for i in range(8)]
        for f in fils:
            f.start()
        for f in fils:
            f.join(60)
    finally:
        bcrypt.checkpw = checkpw_vrai
    ok(len(statuts) == 8 and set(statuts) == {200, 429} and compte_t["pic"] <= securite.BCRYPT_SIMULTANES,
       f"8 connexions simultanées : {compte_t['pic']} calculs à la fois au plus, le reste refusé {sorted(statuts)}")
    ok(places() == securite.BCRYPT_SIMULTANES, "toutes les places rendues")

    def panne(*a):
        raise RuntimeError("panne de bcrypt")

    bcrypt.checkpw = panne
    try:
        r = TestClient(api.app, raise_server_exceptions=False).post("/auth/connexion", json={"email": E2, "mdp": MDP})
    finally:
        bcrypt.checkpw = checkpw_vrai
    ok(r.status_code == 500 and places() == securite.BCRYPT_SIMULTANES, f"erreur pendant une connexion : place rendue ({r.status_code})")

    # --- auth-7. Version de session : toujours un incrément en SQL, jamais une valeur relue puis réécrite
    admins_vrai, sortie = rclub.admins_actifs, []

    def modifier_pendant(cle, corps, action):
        """PATCH /admin/utilisateurs, avec `action` (une autre requête) passée entre sa lecture du compte et son écriture."""
        attente = [action]

        def crochet(*a, **k):
            if attente:
                sortie.append(attente.pop()())
            return admins_vrai(*a, **k)

        sortie.clear()
        rclub.admins_actifs = crochet
        try:
            return patch(f"/admin/utilisateurs/{U[cle]['id']}", tok("chef"), json=corps)
        finally:
            rclub.admins_actifs = admins_vrai

    securite.reinitialiser_limite()
    v0, t_ancien = ver("cpt3"), tok("cpt3")
    r = modifier_pendant("cpt3", {"role": "bureau"}, lambda: post("/moi/deconnexion", t_ancien))
    t_nouveau = sortie[0].json()["jeton"]
    ok(r.status_code == 200 and r.json()["role"] == "bureau" and sortie[0].status_code == 200 and ver("cpt3") == v0 + 1
       and get("/moi", t_ancien).status_code == 401 and get("/moi", t_nouveau).status_code == 200,
       "rôle changé pendant « Déconnecter mes autres appareils » : la déconnexion n'est pas annulée")
    r = modifier_pendant("cpt3", {"actif": False}, lambda: post("/moi/deconnexion", t_nouveau))
    ok(r.status_code == 200 and sortie[0].status_code == 200 and ver("cpt3") == v0 + 3,
       f"désactivation pendant une déconnexion : les deux incréments comptent ({ver('cpt3') - v0})")
    ok(patch(f"/admin/utilisateurs/{U['cpt3']['id']}", tok("chef"), json={"actif": True}).status_code == 200
       and ver("cpt3") == v0 + 3, "réactivation : version inchangée")
    t4 = connexion(U["cpt3"]["email"]).json()["jeton"]
    r = modifier_pendant("cpt3", {"role": "membre"},
                         lambda: patch(f"/admin/utilisateurs/{U['cpt3']['id']}", tok("chef"), json={"actif": False}))
    ok(r.status_code == 200 and sortie[0].status_code == 200
       and sql("SELECT role, actif FROM utilisateurs WHERE id = ?", (U["cpt3"]["id"],)) == [("membre", 0)]
       and ver("cpt3") == v0 + 4 and get("/moi", t4).status_code == 401,
       "rôle seul : une désactivation simultanée n'est pas annulée, ses sessions restent fermées")
    ok(patch(f"/admin/utilisateurs/{U['cpt3']['id']}", tok("chef"), json={"actif": True}).status_code == 200, "compte réactivé")
    U["cpt3"]["tok"] = connexion(U["cpt3"]["email"]).json()["jeton"]

    hacher_vrai, conn_vraie = rauth.hacher, rauth.get_db_connection

    def couper():
        sql("UPDATE utilisateurs SET jeton_version = jeton_version + 1 WHERE id = ?", (U["cpt2"]["id"],))

    v = ver("cpt2")
    rauth.hacher = lambda m: (couper(), hacher_vrai(m))[1]
    try:
        r = post("/moi/mdp", tok("cpt2"), json={"ancien": MDP, "nouveau": "Volant-Rouge-Lift-9"})
    finally:
        rauth.hacher = hacher_vrai
    ok(r.status_code == 401 and ver("cpt2") == v + 1 and connexion(E2).status_code == 200,
       f"sessions fermées pendant un changement de mot de passe : refusé, mot de passe inchangé ({r.status_code})")
    t = connexion(E2).json()["jeton"]
    v = ver("cpt2")
    rauth.get_db_connection = lambda: (couper(), conn_vraie())[1]
    try:
        r = post("/moi/deconnexion", t)
    finally:
        rauth.get_db_connection = conn_vraie
    ok(r.status_code == 401 and ver("cpt2") == v + 1,
       f"sessions fermées juste avant « Déconnecter mes autres appareils » : aucun jeton renouvelé ({r.status_code})")
    U["cpt2"]["tok"] = connexion(E2).json()["jeton"]

    # Écriture de jeton_version autre que « jeton_version = jeton_version + 1 » (la comparaison d'un WHERE est permise)
    ECRITURE = re.compile(r"(?<!AND )(?<!WHERE )\bjeton_version\s*=(?!=)\s*(?!\s|jeton_version \+ 1\b)\S*")
    ok(ECRITURE.findall("UPDATE utilisateurs SET role = ?, actif = ?, jeton_version = ? WHERE id = ?") == ["jeton_version = ?"]
       and not ECRITURE.findall("SET jeton_version = jeton_version + 1 WHERE id = ? AND jeton_version = ?"),
       "repérage des écritures de jeton_version")
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sources = [os.path.join(d, f) for d in (racine, os.path.join(racine, "routers")) for f in os.listdir(d) if f.endswith(".py")]
    trouvees = []
    for chemin in sources:
        with open(chemin, encoding="utf-8") as f:
            trouvees += [(os.path.basename(chemin), e) for e in ECRITURE.findall(f.read())]
    ok(len(sources) > 20 and not trouvees, f"jeton_version : jamais écrite avec une valeur calculée en Python {trouvees}")

    # --- auth-1. « Déconnecter mes autres appareils » : l'appareil courant se réinscrit avec son nouveau jeton (ce que fait
    #     désormais l'application, comme après un changement de mot de passe), sinon il ne reçoit plus rien
    J_AJ = "ExponentPushToken[test-aj-courant]"

    def vises():
        expo.appels.clear()
        push.diffuser(1, "annonces", "Titre AJ", "Corps AJ", "/", comptes=(U["cpt1"]["id"],))
        return {m["to"] for m in expo.messages()}

    securite.reinitialiser_limite()
    t = connexion(E1).json()["jeton"]
    ok(post("/moi/appareils", t, json={"token": J_AJ, "plateforme": "android"}).status_code == 200 and vises() == {J_AJ},
       "appareil inscrit : visé par les notifications")
    t = post("/moi/deconnexion", t).json()["jeton"]
    ok(vises() == set(), "après la déconnexion des autres appareils : l'inscription de l'ancienne session ne vaut plus")
    ok(post("/moi/appareils", t, json={"token": J_AJ, "plateforme": "android"}).status_code == 200 and vises() == {J_AJ},
       "réinscrit avec le nouveau jeton : de nouveau visé")
    U["cpt1"]["tok"] = t

    # --- auth-8. Politique : une phrase de passe solide peut contenir un prénom ou un nom court, mais un mot de passe
    #     construit sur l'e-mail, le prénom ou le nom reste refusé
    for m, e, p, n in (("Aléatoire-Cerise-Hublot-42", "lea.martin@x.fr", "Léa", "Martin"),
                       ("Cheval-Brioche-Tonnerre-8", "eva.durand@x.fr", "Eva", "Durand"),
                       ("Royaume-Fougère-Tilleul-5", "p.roy@x.fr", "Pierre", "Roy"),
                       ("Climax-Orage-Pivoine-3", "max.l@x.fr", "Max", "Leroux"),
                       ("Léa-Volant-Rouge-Lift", "lea.martin@x.fr", "Léa", "Martin"),
                       ("Camille-Volant-Rouge-Lift", "camille.durand@x.fr", "Camille", "Durand"),
                       ("Cheval-Brioche-Tonnerre-71", "jdupont71@x.fr", "Jean", "Dupont")):
        ok(politique.refus(m, e, p, n) is None, f"phrase de passe acceptée malgré {p} {n} : {m!r}")
    for m, e, p, n in (("Camille.Durand-1", "camille.durand@x.fr", "Camille", "Durand"),
                       ("Lea-Martin-2010", "lea.martin@x.fr", "Léa", "Martin"),
                       ("MartinLea!2026", "lm71@x.fr", "Léa", "Martin"),
                       ("LeaMartinTennis", "lm71@x.fr", "Léa", "Martin"),
                       ("Lea20102010", "lm71@x.fr", "Léa", "Martin"),
                       ("camille.durand@x.fr", "camille.durand@x.fr", "Camille", "Durand"),
                       ("Jdupont71-Volant", "jdupont71@x.fr", "Jean", "Dupont"),
                       ("Tennis-Durand-2026", "cd@x.fr", "Camille", "Durand"),
                       ("LeaLeaLea1", "lm71@x.fr", "Léa", "Martin"),
                       ("Supercamille1", "cd@x.fr", "Camille", "Durand")):
        ok(politique.refus(m, e, p, n) == politique.PERSO, f"mot de passe construit sur l'e-mail, le prénom ou le nom : {m!r}")
    debut = time.perf_counter()
    politique.refus("a" * 127 + "b", "aa.aaa@x.fr", "aa", "aaa")
    ok(time.perf_counter() - debut < 0.5, "prénom et nom choisis pour piéger le découpage : réponse immédiate")
    ok(inscrire("lea.phrase@test.fr", "Léa", "Phrase", mdp="Aléatoire-Cerise-Hublot-42").status_code == 200,
       "inscription : phrase de passe contenant « léa » acceptée")
    r = inscrire("lea.perso@test.fr", "Léa", "Perso", mdp="Lea-Perso-2010")
    ok(r.status_code == 400 and r.json()["detail"] == politique.PERSO, "inscription : prénom, nom et année refusés")
    securite.reinitialiser_limite()

# =====================================================================
# AJ — relecture protections (13/12/2026) : débit sans prélèvement quand une règle refuse, quota d'inscriptions
#      décompté à la création, IPv6 par /64, jeton révoqué hors des compteurs du compte, envois simultanés bornés,
#      classeurs (plafond total, styles, première feuille seule), erreur 500 avec en-têtes CORS et de sécurité
# =====================================================================
from openpyxl.chart import BarChart, Reference  # noqa: E402

with TestClient(api.app) as anon:
    push.reinitialiser()
    securite.reinitialiser_limite()
    U["chef"]["tok"] = connexion(ADMIN, ip="198.18.0.1").json()["jeton"]
    nouveau_compte("pro1", "Paul", "Débit")
    nouveau_compte("pro2", "Rose", "Révoquée")
    nouveau_compte("pro3", "Hugo", "Envoi")
    panne = TestClient(api.app, raise_server_exceptions=False)

    def signaler(t, ip=None):
        return post("/signalements", t, ip=ip, json={})

    horloge_pro, quota_pro = push.maintenant, protections.INSCRIPTIONS
    T = [datetime(2027, 4, 1, 12, 0, tzinfo=timezone.utc)]
    push.maintenant = lambda: T[0]
    protections.vider_debit()
    protections.DEBIT_ACTIF = True
    try:
        # --- protections-1. Une règle qui refuse ne prélève rien dans les autres seaux
        statuts = [signaler(tok("pro1")).status_code for _ in range(105)]
        ok(statuts[:5] == [422] * 5 and set(statuts[5:]) == {429}, "signalements : 5 par heure, puis 429")
        statuts = [post("/nexiste-pas", tok("pro1")).status_code for _ in range(56)]
        ok(statuts[:55] == [404] * 55 and statuts[55] == 429,
           f"100 signalements refusés n'ont rien pris aux 60 écritures du compte ({statuts.count(404)} passées)")

        # --- protections-1. Quota du club : seuls les comptes créés (code club valide) le décomptent
        statuts = [post("/auth/inscription", ip="203.0.113.5", json={}).status_code for _ in range(200)]
        ok(statuts.count(422) == 20 and statuts.count(429) == 180 and len(protections.INSCRIPTIONS) == 0,
           "constat : 200 inscriptions au corps vide d'une adresse (20 × 422, 180 × 429) ne touchent pas au quota du club")
        statuts = {inscrire(f"pro-code{i}@test.fr", code="Mauvais-Code", ip=f"198.19.{i // 200}.{i % 200 + 1}").status_code
                   for i in range(250)}
        ok(statuts == {400}, f"250 inscriptions sans le bon code (250 adresses) : jamais 429 {statuts}")
        ok(inscrire("pro-vrai@test.fr", ip="198.19.8.1").status_code == 200, "une vraie inscription passe ensuite")
        protections.INSCRIPTIONS = protections.Seau(2, 1 / 1440)
        ok(inscrire("pro-q1@test.fr", ip="198.19.9.1").status_code == 200
           and inscrire(U["pro1"]["email"], ip="198.19.9.2").status_code == 409
           and inscrire("pro-q2@test.fr", ip="198.19.9.3").status_code == 200, "quota de 2 : un e-mail déjà inscrit ne compte pas")
        r = inscrire("pro-q3@test.fr", ip="198.19.9.4")
        ok(r.status_code == 429 and r.json()["detail"] == protections.TROP and r.headers.get("retry-after") == "86400"
           and sql("SELECT COUNT(*) FROM utilisateurs WHERE email = 'pro-q3@test.fr'") == [(0,)],
           f"quota atteint : 429 avec Retry-After, aucun compte créé ({r.status_code}, {r.headers.get('retry-after')})")
        ok(sql("SELECT COUNT(*) FROM journal_securite WHERE type = 'limite_debit' AND detail = 'inscriptions'")[0][0] == 1,
           "quota atteint : journalisé")
        protections.INSCRIPTIONS = quota_pro

        # --- protections-3. Débit par adresse : un /64 en IPv6, une adresse IPv4 écrite en IPv6 est la même
        statuts = [inscrire(f"pro-v6{i}@test.fr", consentement=False, ip=f"2001:db8:7:1::{i + 1:x}").status_code
                   for i in range(21)]
        ok(statuts == [400] * 20 + [429], f"21 inscriptions d'un même /64, une adresse chacune : la 21e refusée {statuts[-2:]}")
        ok(inscrire("pro-v6x@test.fr", consentement=False, ip="2001:db8:7:2::1").status_code == 400, "un autre /64 passe")
        statuts = [inscrire("pro-v4@test.fr", consentement=False, ip="198.18.77.7").status_code for _ in range(20)]
        ok(statuts == [400] * 20 and inscrire("pro-v4@test.fr", consentement=False, ip="::ffff:198.18.77.7").status_code == 429,
           "::ffff:198.18.77.7 compte comme 198.18.77.7")

        # --- auth-2. Un jeton révoqué retombe sur son adresse IP : il n'épuise pas les compteurs du titulaire
        uid2, ancien = U["pro2"]["id"], tok("pro2")
        nouveau = post("/moi/deconnexion", ancien, ip="198.18.70.1").json()["jeton"]
        statuts = [req(m, p, ancien, ip="198.18.70.2").status_code
                   for m, p in [("GET", "/moi")] * 245 + [("POST", "/moi/deconnexion")] * 62]
        ok(statuts.count(401) == 300 and statuts.count(429) == 7,
           "jeton révoqué : 401, puis 429 au-delà des 240 lectures et des 60 écritures de sa propre adresse")
        ok(get("/moi", nouveau, ip="198.18.70.3").status_code == 200
           and patch("/moi", nouveau, ip="198.18.70.3", json={"annuaire": False}).status_code == 200,
           "le titulaire, lui, n'est pas bloqué (lecture et écriture)")
        # Redémarrage : versions oubliées, et le jeton révoqué vise des routes qui ne relisent pas la base (404)
        securite._versions.pop(uid2)
        ok(securite.sujet(ancien)[1] != securite.sujet(nouveau)[1], "version inconnue : chaque jeton a ses propres compteurs")
        statuts = [req(m, "/nexiste-pas", ancien, ip="198.18.70.4").status_code for m in ["GET"] * 250 + ["POST"] * 70]
        ok(statuts.count(404) == 300 and statuts.count(429) == 20, f"jeton révoqué inconnu : 240 lectures, 60 écritures {statuts[-3:]}")
        ok(get("/moi", nouveau, ip="198.18.70.6").status_code == 200
           and patch("/moi", nouveau, ip="198.18.70.6", json={"annuaire": False}).status_code == 200,
           "après un redémarrage non plus, le titulaire n'est pas bloqué")
        ok(securite.sujet(ancien) is None and securite.sujet(nouveau) == (uid2, str(uid2)),
           "une requête du titulaire suffit à réapprendre la version : le jeton révoqué retombe sur l'adresse")
        statuts = [signaler(nouveau, ip="198.18.70.5").status_code for _ in range(6)]
        r = post("/moi/deconnexion", nouveau, ip="198.18.70.5")
        U["pro2"]["tok"] = r.json()["jeton"]
        ok(statuts == [422] * 5 + [429] and signaler(tok("pro2"), ip="198.18.70.5").status_code == 429,
           "fermer ses sessions ne remet pas ses compteurs à zéro (version connue : clé sans version)")
        r = post("/photos", ancien, content=b"x" * 100, entetes={"Content-Type": "multipart/form-data; boundary=x"})
        ok(r.status_code == 401 and r.json()["detail"] == "Connexion requise.", "jeton révoqué : fichier refusé avant lecture")

        # --- protections-6. Photos : 60 envoyées à la suite passent (album de rencontre), puis 2 par minute ; les essais
        #     refusés faute de place, que l'app renvoie après Retry-After, n'entament pas ce débit
        protections._envois.update({-1: 1, -2: 1, -3: 1})
        try:
            statuts = [photo("pro3", "post", 1).status_code for _ in range(100)]
        finally:
            protections._envois.clear()
        reponses = [photo("pro3", "post", 1) for _ in range(61)]
        ok(statuts == [429] * 100 and {x.status_code for x in reponses[:60]} == {503} and reponses[60].status_code == 429
           and reponses[60].headers.get("retry-after") == "30",
           "100 essais refusés faute de place, puis 60 photos d'affilée (album de rencontre), puis 2 par minute")
    finally:
        protections.DEBIT_ACTIF = False
        protections.INSCRIPTIONS = quota_pro
        protections.vider_debit()
        push.maintenant = horloge_pro
    securite.reinitialiser_limite()

    # --- protections-2. Envois simultanés bornés (par compte, dans tout le club) : refus immédiat, place toujours rendue
    push.reinitialiser()
    occupes = protections._envois

    def refus_journal():
        return sql("SELECT COUNT(*) FROM journal_securite WHERE type = 'limite_debit' AND detail = 'envois simultanés'")[0][0]

    avant = refus_journal()
    occupes[securite.sujet(tok("pro3"))[1]] += 1
    r = photo("pro3", "post", 1)
    ok(r.status_code == 429 and r.json()["detail"] == protections.EN_COURS and r.headers.get("retry-after") == "3"
       and refus_journal() == avant + 1, "un envoi déjà en cours pour ce compte : 429 immédiat, journalisé")
    ok(photo("pro1", "post", 1).status_code == 503, "un autre compte passe")
    occupes.update({-1: 1, -2: 1})
    r = photo("pro1", "post", 1)
    ok(r.status_code == 429 and r.json()["detail"] == securite.OCCUPE, "3 envois en cours dans le club : 429 immédiat")
    r = post("/admin/licencies/import", tok("chef"), files={"fichier": ("l.csv", b"a;b", "text/csv")})
    ok(r.status_code == 429 and r.json()["detail"] == securite.OCCUPE, "imports comptés avec les photos")
    ok(refus_journal() == avant + 1, "serveur occupé par les envois des autres (usage normal) : ni ligne au journal ni alerte")
    occupes.clear()
    ok(photo("pro1", "post", 1).status_code == 503 and not occupes, "place rendue après un refus de la route")
    actif_reel = nuage.actif
    nuage.actif = lambda: 1 / 0
    try:
        r = panne.post("/photos", headers={"Authorization": f"Bearer {tok('pro1')}"},
                       data={"cible": "post", "cible_id": "1", "accord": "true"}, files={"fichier": ("p.jpg", JPEG, "image/jpeg")})
    finally:
        nuage.actif = actif_reel
    ok(r.status_code == 500 and not occupes, "place rendue après une erreur imprévue")

    # Envois réellement simultanés, stockage ralenti : 3 en cours, le 4e et un 2e du même compte refusés sans attendre
    porte, entres, statuts = threading.Event(), [], {}

    def stockage_lent():
        entres.append(1)
        porte.wait(30)
        return False

    def envoi_lent(cle):
        statuts[cle] = photo(cle, "post", 1).status_code

    nuage.actif = stockage_lent
    fils = [threading.Thread(target=envoi_lent, args=(cle,)) for cle in ("pro1", "pro2", "pro3")]
    try:
        for f in fils:
            f.start()
        fin = time.monotonic() + 30
        while len(entres) < 3 and time.monotonic() < fin:
            time.sleep(0.01)
        debut = time.perf_counter()
        r1, r2 = photo("chef", "post", 1), photo("pro1", "post", 1)
        duree = time.perf_counter() - debut
    finally:
        porte.set()
        for f in fils:
            f.join(30)
        nuage.actif = actif_reel
    ok(len(entres) == 3 and r1.status_code == 429 and r1.json()["detail"] == securite.OCCUPE
       and r2.status_code == 429 and r2.json()["detail"] == protections.EN_COURS and duree < 5,
       f"3 envois en cours : le 4e et un 2e du même compte refusés aussitôt ({r1.status_code}, {r2.status_code}, {duree:.1f} s)")
    ok(statuts == {"pro1": 503, "pro2": 503, "pro3": 503} and not occupes, f"les 3 envois aboutissent, places rendues {statuts}")

    # --- protections-7. Erreur 500 : en-têtes CORS et de sécurité, même corps générique, même ligne de journal
    api.app.add_api_route("/test-panne-pro", lambda: 1 / 0)
    try:
        avant = sql("SELECT COUNT(*) FROM journal_securite WHERE type = 'erreur_interne'")[0][0]
        sortie = io.StringIO()
        with contextlib.redirect_stdout(sortie):
            r = panne.get("/test-panne-pro", headers={"Origin": protections.ORIGINE_WEB, "True-Client-IP": "198.18.71.1"})
        ok(r.status_code == 500 and r.json() == {"detail": "Erreur interne du serveur."}, f"500 générique {r.text}")
        ok(r.headers.get("access-control-allow-origin") == protections.ORIGINE_WEB
           and r.headers.get("access-control-expose-headers") == "Retry-After",
           f"500 : en-têtes CORS (le site web lit l'erreur) {dict(r.headers)}")
        ok(r.headers.get("x-content-type-options") == "nosniff" and r.headers.get("content-security-policy") == protections.CSP
           and r.headers.get("cache-control") == "no-store", "500 : en-têtes de sécurité")
        ok("[api] erreur interne ZeroDivisionError : GET /test-panne-pro" in sortie.getvalue()
           and sql("SELECT COUNT(*) FROM journal_securite WHERE type = 'erreur_interne'")[0][0] == avant + 1
           and sql("SELECT detail FROM journal_securite WHERE type = 'erreur_interne' ORDER BY id DESC LIMIT 1")
           == [("ZeroDivisionError",)], "500 : même ligne de console, une seule ligne au journal (classe seule)")
    finally:
        api.app.router.routes.pop()

# --- protections-5. Classeurs : plafond sur le total décompressé, quel que soit le nom des parties ; styles à part ;
#     seule la première feuille est ouverte ; un export de 150 licenciés sur 60 colonnes passe
lu_ = zipfile.ZipFile(io.BytesIO(en_xlsx([CLUB] + FICTIFS)))
base = {i.filename: lu_.read(i.filename) for i in lu_.infolist()}
vide = b"<a/>" * 300_000
e = refus(zip_de({**base, feuille: base[feuille].replace(b"<sheetData>", vide + b"<sheetData>")}))
ok(e.motif == import_licencies.DECOMPRESSE and "CSV" in e.motif, "1,2 Mo de vide dans la vraie feuille : refusé (CSV conseillé)")
types = base["[Content_Types].xml"].replace(b'PartName="/xl/workbook.xml"', b'PartName="/xl/worksheets/wb.xml"')
piege = {**base, "[Content_Types].xml": types,
         "xl/worksheets/wb.xml": base["xl/workbook.xml"].replace(b"<sheets>", vide + b"<sheets>")}
pic = pic_memoire(lambda: ok(refus(zip_de(piege)).motif == import_licencies.DECOMPRESSE,
                             "classeur déclaré sous xl/worksheets/ : le plafond ne dépend plus du nom"))
ok(pic < 10_000_000, f"refusé pendant la copie, jamais lu ({pic} octets)")
styles = base["xl/styles.xml"].replace(b"</styleSheet>", b"<xf/>" * 52_000 + b"</styleSheet>")
ok(len(styles) > import_licencies.MAX_STYLES
   and refus(zip_de({**base, "xl/styles.xml": styles})).motif == import_licencies.DECOMPRESSE,
   "styles de plus de 250 Ko (120 fois leur taille en mémoire) : refusés")
geant = zip_de({**base, feuille: base[feuille].replace(b"</sheetData>", b'<row r="20">' + b"<c/>" * 240_000 + b"</row></sheetData>")})
lus = []
pic = pic_memoire(lambda: lus.append(lu(geant)))
ok(champs(lus[0]) == ATTENDU and pic < 100_000_000,
   f"rangée de 240 000 cases, pire cas mesuré sous le plafond : lue, mémoire bornée ({pic} octets)")
classeur_ = base["xl/workbook.xml"].replace(b"</sheets>", b'<sheet name="F" sheetId="9" r:id="rId1"/>' * 2000 + b"</sheets>")
lent = base[feuille].replace(b"<dimension", b"<a/>" * 50_000 + b"<dimension")
t0 = time.perf_counter()
x = lu(zip_de({**base, "xl/workbook.xml": classeur_, feuille: lent}))
ok(champs(x) == ATTENDU and time.perf_counter() - t0 < 5, "2 000 feuilles déclarées sur la même partie : seule la première est ouverte")
cg = openpyxl.Workbook()
for ligne in [CLUB] + FICTIFS:
    cg.active.append(ligne)
graphique = BarChart()
for _ in range(300):
    graphique.add_data(Reference(cg.active, min_col=4, min_row=1, max_row=14), titles_from_data=True)
cg.create_chartsheet().add_chart(graphique)
tampon = io.BytesIO()
cg.save(tampon)
cz = zipfile.ZipFile(io.BytesIO(tampon.getvalue()))
cparts = {i.filename: cz.read(i.filename) for i in cz.infolist()}
ancre = re.search(rb"<(\w+:)?absoluteAnchor.*?</(\w+:)?absoluteAnchor>", cparts["xl/drawings/drawing1.xml"], re.S).group(0)
cparts["xl/drawings/drawing1.xml"] = cparts["xl/drawings/drawing1.xml"].replace(ancre, ancre * 1000)
lus = []
pic = pic_memoire(lambda: lus.append(lu(zip_de(cparts))))
ok(champs(lus[0]) == ATTENDU and pic < 20_000_000,
   f"feuille graphique citant 1 000 fois un graphique : jamais lue ({pic} octets)")
ENTETE_SPID = ["N° licence", "Nom", "Prénom", "Sexe", "Catégorie", "Points mensuels", "Type licence"] + [f"Rubrique {i}" for i in range(8, 61)]
SPID = [[7100000 + i, f"NOMINVENTÉ-{i:03}", f"Prénom-Composé-{i:03}", "MF"[i % 2], "Vétéran 45", 500 + i, "Compétition"]
        + [f"Valeur inventée {i:03}-{j:02}" for j in range(8, 61)] for i in range(150)]
export = en_xlsx([ENTETE_SPID] + SPID)
taille = sum(i.file_size for i in zipfile.ZipFile(io.BytesIO(export)).infolist())
lus = []
pic = pic_memoire(lambda: lus.append(lu(export)))
ok(len(lus[0].lignes) == 150 and not lus[0].erreurs and 500_000 < taille < import_licencies.MAX_DECOMPRESSE and pic < 20_000_000,
   f"export de 150 licenciés sur 60 colonnes ({taille} octets décompressés) : lu ({pic} octets en mémoire)")


# =====================================================================
# AJ — relecture journal (13/12/2026) : plafonds séparés (anonymes par adresse et pour le club, par compte, types
#      d'alerte sans compte) avec ligne de synthèse, alertes anonymes une fois par jour dans une catégorie « securite »
#      que les admins coupent, caractères refusés par la base, taux de l'export sans blessure déductible, fin de
#      validité du mot de passe temporaire
# =====================================================================
from starlette.requests import Request  # noqa: E402


def evt(type_, ip, **kw):
    """Événement journalisé comme par une route appelée depuis cette adresse (en-tête True-Client-IP)."""
    securite.journaliser(type_, Request({"type": "http", "headers": [(b"true-client-ip", ip.encode())]}), **kw)


def dernier_j():
    return sql("SELECT COALESCE(MAX(id), 0) FROM journal_securite")[0][0]


def lignes_j(apres, type_):
    """(compte, cible, adresse, précision) des lignes de ce type écrites après l'identifiant `apres`."""
    return sql("SELECT utilisateur_id, cible_id, ip, detail FROM journal_securite WHERE id > ? AND type = ? ORDER BY id",
               (apres, type_))


def admins_j():
    return tuple(sorted(r[0] for r in sql("SELECT id FROM utilisateurs WHERE role = 'admin' AND actif = 1")))


with TestClient(api.app) as anon:
    push.reinitialiser()
    securite.reinitialiser_limite()
    jsec._coupes.clear()
    horloge_jo, diffuser_jo, threading_jo = push.maintenant, push.diffuser, jsec.threading
    T = [datetime(2027, 6, 7, 9, 0, tzinfo=timezone.utc)]
    push.maintenant = lambda: T[0]

    def avancer_j(**duree):
        T[0] += timedelta(**duree)

    try:
        U["chef"]["tok"] = connexion(ADMIN, ip="198.18.0.1").json()["jeton"]
        for cle, prenom in (("jo1", "Jules"), ("jo2", "Inès"), ("jo3", "Noé")):
            nouveau_compte(cle, prenom, "Journal")
        CHEF, JO1, JO2, JO3 = (U[k]["id"] for k in ("chef", "jo1", "jo2", "jo3"))

        # --- journal-3. NUL ou demi-caractère UTF-16 isolé : remplacé par « \ufffd » avant la base, sur les deux moteurs ;
        #     un texte valide ne change pas
        ok(database.nettoyer(("a\x00b", "c\ud800d", 3, None, b"\x00", ["e\x00", 2.5], "Zoé 😀 \t")) ==
           ("a\ufffdb", "c\ufffdd", 3, None, b"\x00", ["e\ufffd", 2.5], "Zoé 😀 \t"),
           "paramètres : NUL et demi-caractère remplacés, nombres, octets et texte valide identiques")
        a0 = dernier_j()
        r = patch("/admin/utilisateurs/1%00", tok("jo2"), ip="198.51.170.1", json={"role": "admin"})
        ok(r.status_code == 403
           and lignes_j(a0, "refus_droits") == [(JO2, None, "198.51.170.1", "PATCH /admin/utilisateurs/1\ufffd")],
           f"constat : refus avec un NUL dans le chemin, la ligne du journal est écrite {lignes_j(a0, 'refus_droits')}")
        def profil_j(echappe):
            return req("PATCH", "/moi", tok("jo3"), entetes={"content-type": "application/json"},
                       content=f'{{"prenom": "No{echappe}é"}}'.encode())

        r = profil_j("\\u0000")
        ok(r.status_code == 200 and sql("SELECT prenom FROM utilisateurs WHERE id = ?", (JO3,)) == [("No\ufffdé",)],
           f"profil : NUL remplacé, plus d'erreur 500 sous PostgreSQL ({r.status_code})")
        ok(profil_j("\\ud800").status_code == 422, "profil : demi-caractère UTF-16 refusé par la validation (422)")
        patch("/moi", tok("jo3"), json={"prenom": "Noé"})
        if database.psycopg2:
            def cite(v):
                q_ = database.psycopg2.extensions.QuotedString(v)
                q_.encoding = "utf8"
                return q_.getquoted()

            try:
                cite("a\x00b")
                refuse = False
            except ValueError:
                refuse = True
            ok(refuse and cite(database.nettoyer("a\x00b")) == "'a\ufffdb'".encode(),
               "psycopg2 refuse le NUL et accepte « \ufffd »")

            class FauxPg:
                closed = False

                def __init__(self):
                    self.vus = []

                def cursor(self, cursor_factory=None):
                    return SimpleNamespace(connection=self, execute=lambda q_, v=None: self.vus.append((q_, v)))

            fpg, lot_vrai = FauxPg(), database.execute_batch
            database.execute_batch = lambda c_, q_, suite, page_size: fpg.vus.append((q_, suite))
            try:
                cur_pg = database.PostgresWrapper(fpg).cursor()
                cur_pg.execute("UPDATE t SET a = ? WHERE b = ?", ("x\x00y", 2))
                cur_pg.executemany("INSERT INTO t (a) VALUES (?)", [("\ud800",), ("ok",)])
            finally:
                database.execute_batch = lot_vrai
            ok(fpg.vus == [("UPDATE t SET a = %s WHERE b = %s", ("x\ufffdy", 2)),
                           ("INSERT INTO t (a) VALUES (%s)", [("\ufffd",), ("ok",)])],
               f"PostgreSQL : paramètres nettoyés avant psycopg2 (execute et executemany) {fpg.vus}")

        # --- journal-5. Export : blessure comptée comme absence prévenue dans les taux aussi (ni la colonne ni le taux ne
        #     la trahissent) ; les écrans de l'encadrement gardent la blessure hors du taux
        def taux_de(*statuts, blesses=False):
            return entrainements.taux([entrainements.Pointage(1, i, None, "2026-11-02", s, None)
                                       for i, s in enumerate(statuts)], blesses)

        ok(all(taux_de(*["present"] * p_, *["absent_prevenu"] * a_, *["blesse"] * b_, blesses=True)
               == taux_de(*["present"] * p_, *["absent_prevenu"] * (a_ + b_), blesses=True)
               for p_ in range(5) for a_ in range(4) for b_ in range(4) if p_ + a_ + b_),
           "export : une blessure donne le même taux qu'une absence prévenue")
        ok(taux_de("blesse", "blesse", blesses=True) == {"total": 2, "present": 0, "pourcentage": 0}
           and taux_de("blesse", "blesse") is None, "blessé à toutes les séances : 0 % dans l'export, pas de case vide")
        ok(taux_de("present", "present", "blesse") == {"total": 2, "present": 2, "pourcentage": 100},
           "écrans de l'encadrement : blessure toujours hors du taux")

        # --- auth-9. Mot de passe temporaire : sa fin de validité (72 h) est renvoyée à l'admin, que l'app la montre
        r = post(f"/admin/utilisateurs/{JO3}/mdp-temporaire", tok("chef"))
        ok(r.status_code == 200 and r.json()["expire_le"] == push.horodatage(T[0] + timedelta(hours=72))
           == sql("SELECT mdp_temp_expire FROM utilisateurs WHERE id = ?", (JO3,))[0][0], f"fin de validité renvoyée {r.text}")

        alertes = []
        push.diffuser = lambda *a, **k: alertes.append((a[1], a[3], tuple(sorted(k["comptes"]))))
        jsec.threading, jsec.ALERTES = SimpleNamespace(Thread=Direct), True

        # --- journal-1. Constat : 400 faux jetons de 400 adresses n'écartent que des anonymes ; un admin nommé, le code
        #     du club changé, une session fermée et une tâche refusée sont journalisés, les alertes partent
        a1 = dernier_j()
        statuts = {get("/moi", "abc.def.ghi", ip=f"198.51.{100 + i // 200}.{i % 200 + 1}").status_code for i in range(400)}
        ok(statuts == {401} and len(lignes_j(a1, "jeton_invalide")) == 300,
           "400 faux jetons, une adresse chacun : les 300 premiers journalisés (plafond des anonymes du club)")
        ok(lignes_j(a1, "journal_plafond") == [(None, None, None, "1 événement anonyme non journalisé : plus de 300 par heure "
                                                                  "pour le club.")],
           f"ligne de synthèse écrite dès le premier écarté {lignes_j(a1, 'journal_plafond')}")
        ok(patch(f"/admin/utilisateurs/{JO1}", tok("chef"), json={"role": "admin"}).status_code == 200
           and post("/admin/club/code", tok("chef"), json={"code": "Code-Journal-2027"}).status_code == 200
           and post("/taches/quotidiennes", ip="198.51.120.1", entetes={"X-Tasks-Token": "faux"}).status_code == 401,
           "après le flot : admin nommé, code du club changé, tâche refusée")
        r = post("/moi/deconnexion", tok("jo2"), ip="198.51.120.2")
        U["jo2"]["tok"] = r.json()["jeton"]
        ok([len(lignes_j(a1, t_)) for t_ in ("admin_nomme", "code_club_change", "tache_refusee", "deconnexion_partout")]
           == [1, 1, 1, 1], "événements des comptes et alertes journalisés malgré le plafond des anonymes atteint")
        ADM = admins_j()
        ok(JO1 in ADM and alertes == [("securite", jsec.TYPES["admin_nomme"].libelle, ADM),
                                      ("securite", jsec.TYPES["code_club_change"].libelle, ADM),
                                      ("securite", jsec.TYPES["tache_refusee"].libelle, ADM)],
           f"alertes envoyées aux admins actifs, catégorie « securite » {alertes}")
        ok(post("/admin/club/code", tok("chef"), json={"code": CODE}).status_code == 200 and len(alertes) == 3,
           "code du club rétabli : journalisé, pas de seconde alerte dans l'heure")
        get("/moi", "abc.def.ghi", ip="198.51.121.1")
        r = get("/admin/journal", tok("chef")).json()["evenements"]
        e = next(e for e in r if e["type"] == "journal_plafond")
        ok(e["detail"] == "101 événements anonymes non journalisés : plus de 300 par heure pour le club."
           and e["libelle"] == "Événements non journalisés (trop nombreux)" and not e["alerte"] and e["compte"] is None,
           f"lecture du journal : ligne de synthèse à jour {e}")

        # --- journal-1. Par adresse : 60 événements anonymes par heure et par /64 ; les autres adresses, les comptes et les
        #     types d'alerte continuent
        avancer_j(hours=2)
        a2 = dernier_j()
        ok([get("/moi", "abc.def.ghi", ip=f"2001:db8:5:6::{i + 1}").status_code for i in range(2)] == [401, 401]
           and lignes_j(a2, "jeton_invalide") == [(None, None, "2001:db8:5:6::1", None)],
           "deux adresses du même /64 dans la minute : une ligne (rafale par /64), avec l'adresse exacte")
        for k in range(70):
            evt("connexion_echec", f"2001:db8:5:6::{k + 10:x}", cible_id=k + 1)
        ok(len(lignes_j(a2, "connexion_echec")) == 59
           and lignes_j(a2, "journal_plafond") == [(None, None, "2001:db8:5:6::/64", "1 événement anonyme non journalisé : "
                                                                                    "plus de 60 par heure pour cette adresse.")],
           f"un /64 : 60 événements par heure, puis une ligne de synthèse à son nom {lignes_j(a2, 'journal_plafond')}")
        a3 = dernier_j()
        evt("connexion_echec", "198.51.130.1", cible_id=1)
        evt("refus_droits", "2001:db8:5:6::99", utilisateur_id=JO2, detail="GET /admin/journal")
        evt("connexion_bloquee", "2001:db8:5:6::98", detail="connexion")
        ok([len(lignes_j(a3, t_)) for t_ in ("connexion_echec", "refus_droits", "connexion_bloquee")] == [1, 1, 1],
           "même heure : une autre adresse, un compte du même /64, un type d'alerte du même /64 journalisés")

        # --- journal-1. Par compte : 100 événements par heure et par type ; ses autres types et les autres comptes
        #     continuent. Ligne de synthèse mise à jour au plus une fois par minute pendant le flot
        a4 = dernier_j()
        for k in range(105):
            evt("refus_droits", f"198.51.140.{k + 1}", utilisateur_id=JO3, detail="PATCH /admin/club")
        SYN = "« Action refusée : droits insuffisants » non journalisé{} : plus de 100 par heure pour ce compte."
        ok(len(lignes_j(a4, "refus_droits")) == 100
           and lignes_j(a4, "journal_plafond") == [(JO3, None, None, "1 événement " + SYN.format(""))],
           f"un compte : 100 par heure et par type, puis une ligne de synthèse à son nom {lignes_j(a4, 'journal_plafond')}")
        avancer_j(seconds=61)
        evt("refus_droits", "198.51.141.1", utilisateur_id=JO3, detail="PATCH /admin/club")
        ok(lignes_j(a4, "journal_plafond")[0][3] == "6 événements " + SYN.format("s"),
           "une minute plus tard : la ligne de synthèse compte les 6 écartés")
        a5 = dernier_j()
        evt("mdp_change", "198.51.141.2", utilisateur_id=JO3)
        evt("refus_droits", "198.51.141.3", utilisateur_id=JO2, detail="PATCH /admin/club")
        ok(len(lignes_j(a5, "mdp_change")) == 1 and len(lignes_j(a5, "refus_droits")) == 1,
           "même compte, autre type ; autre compte, même type : journalisés")
        r = get("/admin/journal?type=journal_plafond", tok("chef")).json()["evenements"]
        ok([(e["compte"], e["ip"], e["detail"]) for e in r[:2]] == [
            ("Noé Journal", None, "6 événements " + SYN.format("s")),
            (None, "2001:db8:5:6::/64", "11 événements anonymes non journalisés : plus de 60 par heure pour cette adresse.")],
           f"lecture du journal : lignes de synthèse à jour, le compte ou l'adresse nommés {r[:2]}")

        # --- journal-1. Type d'alerte sans compte : 60 par heure pour ce type ; la ligne de synthèse de l'heure finie est
        #     complétée quand la suivante commence
        a6 = dernier_j()
        for k in range(63):
            evt("tache_refusee", f"198.51.150.{k + 1}")
        ok(len(lignes_j(a6, "tache_refusee")) == 60 and [x[3] for x in lignes_j(a6, "journal_plafond")]
           == ["1 événement « Jeton de la tâche quotidienne refusé » non journalisé : plus de 60 par heure sans compte."],
           f"type d'alerte sans compte : 60 par heure {lignes_j(a6, 'journal_plafond')}")
        avancer_j(hours=1, minutes=1)
        a7 = dernier_j()
        for k in range(61):
            evt("tache_refusee", f"198.51.151.{k + 1}")
        ok(len(lignes_j(a7, "tache_refusee")) == 60 and len(lignes_j(a7, "journal_plafond")) == 1
           and lignes_j(a6, "journal_plafond")[0][3] == "3 événements « Jeton de la tâche quotidienne refusé » non "
                                                          "journalisés : plus de 60 par heure sans compte.",
           "heure suivante : nouvelle ligne, celle de l'heure finie complétée (3 écartés)")
        get("/admin/journal", tok("chef"))
        ok([c_.plafond for c_ in jsec._coupes.values()] == [jsec.ANONYME], "épisodes de plus d'une heure oubliés")
        ok([x[1] for x in alertes].count(jsec.TYPES["tache_refusee"].libelle) == 1,
           "tâche refusée 124 fois de plus dans la journée : toujours une seule alerte (requêtes anonymes)")

        # --- journal-2. Alertes : une par jour et par type pour une requête anonyme, une par heure pour un compte
        avancer_j(hours=2)
        push.reinitialiser()
        alertes.clear()
        for ip in ("198.51.160.1", "198.51.160.2"):
            post("/taches/quotidiennes", ip=ip, entetes={"X-Tasks-Token": "faux"})
        avancer_j(hours=2)
        post("/taches/quotidiennes", ip="198.51.160.3", entetes={"X-Tasks-Token": "faux"})
        ok([x[1] for x in alertes] == [jsec.TYPES["tache_refusee"].libelle],
           f"tâche refusée trois fois en deux heures : une alerte {alertes}")
        avancer_j(hours=22)
        post("/taches/quotidiennes", ip="198.51.160.4", entetes={"X-Tasks-Token": "faux"})
        ok(len(alertes) == 2 and alertes[1] == alertes[0], "le lendemain : une nouvelle alerte")
        alertes.clear()
        evt("limite_debit", "198.51.161.1", utilisateur_id=JO2, detail="lecture")
        evt("limite_debit", "198.51.161.2", utilisateur_id=JO3, detail="lecture")
        evt("limite_debit", "198.51.161.3", detail="lecture")
        evt("limite_debit", "198.51.161.4", detail="lecture")
        ok(len(alertes) == 2, "trop de requêtes : une alerte pour les comptes, une pour les anonymes")
        avancer_j(hours=1)
        evt("limite_debit", "198.51.161.5", utilisateur_id=JO2, detail="lecture")
        evt("limite_debit", "198.51.161.6", detail="lecture")
        ok(len(alertes) == 3, "une heure après : de nouveau pour un compte, pas pour un anonyme")

        # --- journal-2. Catégorie « Alertes de sécurité » : admins seulement ; coupée, elle n'arrête que ces alertes
        SECU = {"categorie": "securite", "libelle": "Alertes de sécurité", "detail": push.PAR_CODE["securite"].detail, "active": True}
        avant = get("/moi/notifications", tok("chef")).json()
        ok(avant[-1] == SECU, f"admin : catégorie listée en dernier, active par défaut {avant[-1]}")
        ok("securite" not in {x["categorie"] for x in get("/moi/notifications", tok("jo2")).json()}
           and req("PUT", "/moi/notifications/securite", tok("jo2"), json={"active": False}).status_code == 404,
           "membre : ni listée ni réglable")
        r = req("PUT", "/moi/notifications/securite", tok("chef"), json={"active": False})
        ok(r.status_code == 200 and r.json() == {**SECU, "active": False}
           and get("/moi/notifications", tok("chef")).json() == [*avant[:-1], {**SECU, "active": False}],
           "admin : alertes coupées, ses autres choix inchangés")
        req("PUT", "/moi/notifications/annonces", tok("chef"), json={"active": True})
        ok(enregistrer("chef", jeton_w("jo-chef")).status_code == 200 and enregistrer("jo1", jeton_w("jo-1")).status_code == 200,
           "appareils des deux admins")
        push.diffuser = diffuser_jo
        expo.vider()
        jsec._alerter(1, "admin_nomme")
        vers = {m["to"]: m["channelId"] for m in expo.messages()}
        ok(vers.get(jeton_w("jo-1")) == "securite" and jeton_w("jo-chef") not in vers,
           f"alerte : canal « securite », plus envoyée à l'admin qui l'a coupée {vers}")
        expo.vider()
        push.diffuser(1, "annonces", "Annonce", "Texte", "/", comptes=(CHEF,))
        ok([m["to"] for m in expo.messages()] == [jeton_w("jo-chef")], "ses annonces continuent d'arriver")
    finally:
        push.maintenant, push.diffuser, jsec.threading, jsec.ALERTES = horloge_jo, diffuser_jo, threading_jo, False
        push.reinitialiser()
        securite.reinitialiser_limite()

# =====================================================================
# AJ — relecture reprise (14/12/2026) : places de calcul bcrypt (anonymes bornés, une seule pour les sources actives,
#      place gardée aux comptes connus), débit par réseau /48, envoi de fichier qui n'avance plus arrêté, version relue
#      ou retenue (redémarrage, action d'admin), chiffres autour du reste d'un mot de passe construit sur le prénom
# =====================================================================
DEBUT_PHOTO = (b'--xyz\r\nContent-Disposition: form-data; name="fichier"; filename="a.jpg"\r\n'
               b"Content-Type: image/jpeg\r\n\r\n" + JPEG)


def envoi_suspendu(jeton_, pause=None, ip="198.18.92.1", corps=None):
    """POST /photos à travers toute l'API (ASGI, dans un fil à part), depuis l'adresse `ip`. Sans `corps` : un début de
    photo, puis plus rien (pause None : connexion ouverte et muette, comme un téléphone passé du Wi-Fi à la 4G) ou un
    octet toutes les `pause` secondes ; avec `corps` : envoyé en entier, 1 000 octets toutes les `pause` secondes.
    Renvoie le fil et la liste où arrive (statut, détail, durée)."""
    resultat = []
    parts = [corps[i:i + 1000] for i in range(0, len(corps), 1000)] if corps else None

    async def scenario():
        recus, reponse = [], []

        async def recevoir():
            recus.append(1)
            if len(recus) > 1:
                if pause is None or (parts and len(recus) > len(parts)):
                    await asyncio.Event().wait()
                await asyncio.sleep(pause)
            if parts:
                return {"type": "http.request", "body": parts[len(recus) - 1], "more_body": len(recus) < len(parts)}
            return {"type": "http.request", "body": DEBUT_PHOTO if len(recus) == 1 else b"\x00", "more_body": True}

        async def envoyer(message):
            reponse.append(message)

        entetes = [(b"host", b"testserver"), (b"authorization", f"Bearer {jeton_}".encode()),
                   (b"content-type", b"multipart/form-data; boundary=xyz"),
                   (b"content-length", str(len(corps)).encode() if corps else b"5000000")]
        debut = time.monotonic()
        await api.app({"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST", "scheme": "http",
                       "path": "/photos", "raw_path": b"/photos", "query_string": b"", "root_path": "", "headers": entetes,
                       "client": (ip, 50000), "server": ("testserver", 80)}, recevoir, envoyer)
        brut = b"".join(m.get("body", b"") for m in reponse if m["type"] == "http.response.body")
        resultat.append((reponse[0]["status"], json.loads(brut)["detail"], time.monotonic() - debut))

    fil = threading.Thread(target=lambda: asyncio.run(scenario()))
    fil.start()
    return fil, resultat


def attendre_que(condition, delai=10.0):
    fin = time.monotonic() + delai
    while not condition() and time.monotonic() < fin:
        time.sleep(0.01)
    return condition()


with TestClient(api.app) as anon:
    push.reinitialiser()
    securite.reinitialiser_limite()
    U["chef"]["tok"] = connexion(ADMIN, ip="198.18.0.1").json()["jeton"]
    for cle, prenom in (("rep1", "Lina"), ("rep2", "Yanis"), ("rep3", "Sacha"), ("rep4", "Tom")):
        nouveau_compte(cle, prenom, "Reprise")
    R1, R2, R3 = (U[k]["email"] for k in ("rep1", "rep2", "rep3"))
    a1 = connexion(R1, ip="203.0.113.160").json()["appareil"]
    a2 = connexion(R2, ip="203.0.113.161").json()["appareil"]

    def occuper(*cles, sorte="discrete"):
        """Places prises comme par des calculs en cours : clés de securite._tenus (« ip:… » anonyme, « compte:… »)."""
        for c in cles:
            ok(securite._calculs.acquire(blocking=False), f"place libre pour {c}")
            securite._tenus[c] = "compte" if c.startswith("compte:") else sorte

    def rendre():
        for c in list(securite._tenus):
            del securite._tenus[c]
            securite._calculs.release()

    def anonymes():
        return sum(1 for s in list(securite._tenus.values()) if s != "compte")

    # --- auth-5. Requêtes anonymes : 2 places au plus ; la 3e reste aux comptes connus
    occuper("ip:2001:db8:77::/48", "ip:198.51.100.7")
    try:
        for quoi, r in (("connexion sans jeton d'appareil", connexion(R1, ip="203.0.113.162")),
                        ("e-mail inconnu", connexion("inconnu-rep@test.fr", ip="203.0.113.162")),
                        ("inscription", inscrire("rep-occupe@test.fr", ip="203.0.113.163"))):
            ok(r.status_code == 429 and r.json()["detail"] == securite.OCCUPE,
               f"places anonymes prises : {quoi} refusée ({r.status_code})")
        r = connexion_app(R1, a1, ip="203.0.113.162")
        ok(r.status_code == 200, f"jeton d'appareil : la place des comptes connus ({r.status_code})")
        a1 = r.json()["appareil"]
        r = req("DELETE", "/moi", tok("rep3"), json={"mdp": "pas-le-bon"})
        ok(r.status_code == 400 and r.json()["detail"] == "Mot de passe incorrect.", "session (suppression du compte) : aussi")
        ok(post("/admin/club/code", tok("chef"), json={"code": "Code-Reprise-2027"}).status_code == 200
           and post("/admin/club/code", tok("chef"), json={"code": CODE}).status_code == 200, "admin (code du club) : aussi")
        ok(anonymes() == 2 and "compte" not in securite._tenus.values(), "places des comptes rendues")
    finally:
        rendre()
    occuper("ip:2001:db8:77::/48#1")
    try:
        r = connexion("inconnu-rep@test.fr", ip="2001:db8:77:5::1")
        ok(r.status_code == 401, "source discrète : la seconde place anonyme aussi, même quand elle tient la première "
                                 f"(inscriptions groupées au gymnase, reprise 2) ({r.status_code})")
    finally:
        rendre()
    occuper(f"compte:{U['rep1']['id']}")
    try:
        ok(connexion_app(R1, a1, ip="203.0.113.164").status_code == 429, "compte connu : un calcul à la fois")
        r = connexion_app(R2, a2, ip="203.0.113.164")
        ok(r.status_code == 200, f"un autre compte connu passe ({r.status_code})")
        a2 = r.json()["appareil"]
    finally:
        rendre()

    # Budget des comptes connus : 20 calculs par 15 minutes, puis le compte rejoint les anonymes (et leurs places)
    securite.reinitialiser_limite()
    statuts = []
    for _ in range(securite.SEUILS["calcul"]):
        r = connexion_app(R2, a2, ip="203.0.113.165")
        statuts.append(r.status_code)
        a2 = r.json().get("appareil", a2)
    ok(statuts == [200] * 20 and len(securite._echecs["calcul"][str(U["rep2"]["id"])]) == 20,
       f"20 connexions réussies avec le jeton d'appareil : 20 calculs comptés {statuts[-3:]}")
    occuper("ip:198.51.100.9", "ip:198.51.100.10")
    try:
        r = connexion_app(R2, a2, ip="203.0.113.165")
        ok(r.status_code == 429 and r.json()["detail"] == securite.OCCUPE,
           "21e calcul en 15 minutes : le compte rejoint les anonymes, dont les places sont prises")
        r = connexion_app(R1, a1, ip="203.0.113.166")
        ok(r.status_code == 200, "les autres comptes connus gardent leur place")
        a1 = r.json()["appareil"]
    finally:
        rendre()
    r = connexion_app(R2, a2, ip="203.0.113.165")
    ok(r.status_code == 200, "places anonymes libres : ce compte se connecte toujours")
    a2 = r.json()["appareil"]

    # Constat rejoué, bcrypt ralenti : un afflux sans compte depuis 8 adresses, puis des connexions réussies d'un compte
    # sans jeton d'appareil, un /64 neuf à chaque essai ; le membre muni de son jeton d'appareil passe à chaque fois
    checkpw_vrai, pic_r, verrou_r = bcrypt.checkpw, [0, 0], threading.Lock()  # places anonymes, places des sources actives

    def lent_r(*a):
        with verrou_r:
            pic_r[0] = max(pic_r[0], anonymes())
            pic_r[1] = max(pic_r[1], list(securite._tenus.values()).count("active"))
        time.sleep(0.03)
        return checkpw_vrai(*a)

    def afflux(essai, fils=8, essais=6):
        """`fils` fils qui enchaînent essai(i, k) tant que le membre rep1 n'a pas fait `essais` connexions avec son jeton
        d'appareil, une toutes les 0,1 s. Renvoie (statuts de l'afflux, statuts du membre)."""
        global a1
        arret, vus, membre = threading.Event(), [], []

        def boucle(i):
            k = 0
            while not arret.is_set():
                k += 1
                vus.append(essai(i, k).status_code)

        tous = [threading.Thread(target=boucle, args=(i,)) for i in range(fils)]
        for f in tous:
            f.start()
        try:
            time.sleep(0.1)
            while len(membre) < essais:
                r = connexion_app(R1, a1, ip="203.0.113.170")
                membre.append(r.status_code)
                a1 = r.json().get("appareil", a1)
                time.sleep(0.1)
        finally:
            arret.set()
            for f in tous:
                f.join(30)
        return vus, membre

    securite.reinitialiser_limite()
    bcrypt.checkpw = lent_r
    try:
        vus, membre = afflux(lambda i, k: connexion(f"pirate{i}-{k}@test.fr", "mauvais", ip=f"198.51.110.{i + 1}"))
        pic_a = pic_r[0]
        pic_r[:] = [0, 0]
        vus_b, membre_b = afflux(lambda i, k: connexion(R3, ip=f"2001:db8:56:{(i * 37 + k) % 256:x}::{k % 30 + 1:x}"), fils=6)
    finally:
        bcrypt.checkpw = checkpw_vrai
    ok(membre == [200] * 6 and 401 in vus and 429 in vus and pic_a <= securite.BCRYPT_ANONYMES,
       f"afflux sans compte (8 adresses) : membre servi {membre}, {pic_a} places anonymes au plus, afflux {sorted(set(vus))}")
    ok(membre_b == [200] * 6 and 200 in vus_b and 429 in vus_b and pic_r[1] <= 1
       and len(securite._echecs["source"].get("2001:db8:56::/48", ())) >= securite.SEUILS["source"],
       f"connexions réussies en boucle depuis un /48, devenu source active : une place au plus ({pic_r[1]}), "
       f"membre servi {membre_b}")
    ok(places() == securite.BCRYPT_SIMULTANES and not securite._tenus, "toutes les places rendues")

    # Sources actives (5 calculs anonymes en 15 minutes, réussis ou non) : une seule place à elles toutes, l'autre place
    # anonyme reste aux sources discrètes (nouveau membre, appareil neuf)
    securite.reinitialiser_limite()
    for _ in range(securite.SEUILS["source"]):
        connexion("inconnu-rep@test.fr", "mauvais", ip="198.51.100.21")
    ok(len(securite._echecs["source"]["198.51.100.21"]) == 5, "5 calculs anonymes comptés pour la source")
    occuper("ip:198.51.100.20", sorte="active")
    try:
        r = connexion("inconnu-rep@test.fr", "mauvais", ip="198.51.100.21")
        ok(r.status_code == 429 and r.json()["detail"] == securite.OCCUPE and len(securite._echecs["source"]["198.51.100.21"]) == 5,
           "source active, une autre source active calcule déjà : refusée, rien de compté")
        ok(connexion("inconnu-rep@test.fr", "mauvais", ip="198.51.100.22").status_code == 401
           and inscrire("rep-discrete@test.fr", ip="2001:db8:5e::1").status_code == 200,
           "source discrète (connexion, inscription) : la place laissée libre")
        occuper("ip:198.51.100.23")
        ok(connexion("inconnu-rep@test.fr", "mauvais", ip="198.51.100.24").status_code == 429,
           "les deux places anonymes prises : une autre source discrète attend aussi")
        r = connexion_app(R1, a1, ip="198.51.100.21")
        ok(r.status_code == 200, "le jeton d'appareil garde sa place")
        a1 = r.json()["appareil"]
    finally:
        rendre()

    # Constat rejoué, bcrypt ralenti : afflux sans compte de 5 réseaux /48 (un /64 neuf à chaque essai) et connexions
    # réussies en boucle d'un membre depuis 2 autres /48. Une fois ces 7 sources actives, une connexion sans jeton
    # d'appareil et une inscription venues d'ailleurs passent à chaque fois, comme le membre muni de son jeton.
    securite.reinitialiser_limite()
    arret, vus_f, verrou_f = threading.Event(), [], threading.Lock()
    sources_f = [f"2001:db8:{0x60 + i:x}::/48" for i in range(7)]

    def pirate(i):
        k = 0
        while not arret.is_set():
            k += 1
            ip = f"2001:db8:{0x60 + i:x}:{k:x}::1"
            r = connexion(R3, ip=ip) if i >= 5 else connexion(f"pirate{i}-{k}@test.fr", "mauvais", ip=ip)
            with verrou_f:
                vus_f.append(r.status_code)

    fils_f = [threading.Thread(target=pirate, args=(i,)) for i in range(7)]
    legit = []
    bcrypt.checkpw = lent_r
    try:
        for f in fils_f:
            f.start()
        actives = attendre_que(lambda: all(len(securite._echecs["source"].get(s, ())) >= 5 for s in sources_f)
                               and "discrete" not in list(securite._tenus.values()))
        for j in range(1, 9):
            r1 = connexion(R2, ip=f"198.18.95.{j}")
            r2 = inscrire(f"rep-flot{j}@test.fr", ip=f"198.18.96.{j}")
            r3 = connexion_app(R1, a1, ip="198.18.97.1")
            a1 = r3.json().get("appareil", a1)
            legit.append((r1.status_code, r2.status_code, r3.status_code))
            time.sleep(0.03)
    finally:
        arret.set()
        for f in fils_f:
            f.join(30)
        bcrypt.checkpw = checkpw_vrai
    ok(actives and {200, 401, 429} <= set(vus_f), f"afflux de 7 sources, toutes actives {sorted(set(vus_f))}")
    ok(legit == [(200, 200, 200)] * 8,
       f"connexion sans jeton d'appareil, inscription, jeton d'appareil : servis à chaque fois {legit}")
    ok(places() == securite.BCRYPT_SIMULTANES and not securite._tenus, "toutes les places rendues")
    securite.reinitialiser_limite()

    # --- protections-3. Débit : plafond par réseau /48 en plus de celui du /64 (changer de /64 ne donne plus de compteurs
    #     neufs), plus large que celui d'une adresse ; une adresse IPv4 n'a pas de réseau
    horloge_rep = push.maintenant
    T = [datetime(2027, 8, 2, 12, 0, tzinfo=timezone.utc)]
    push.maintenant = lambda: T[0]
    protections.vider_debit()
    protections.DEBIT_ACTIF = True
    try:
        statuts = [inscrire(f"rep-v6-{i}@test.fr", consentement=False, ip=f"2001:db8:48:{i:x}::1").status_code
                   for i in range(40)]
        ok(statuts == [400] * 30 + [429] * 10,
           f"constat : 40 inscriptions de 40 /64 d'un même /48, les 30 premières passent (20 par /64) {statuts[28:32]}")
        ok(sql("SELECT COUNT(*) FROM journal_securite WHERE type = 'limite_debit' AND detail = 'inscription (réseau)'")[0][0]
           >= 1, "refus par réseau journalisé")
        ok(inscrire("rep-v6x@test.fr", consentement=False, ip="2001:db8:49::1").status_code == 400
           and inscrire("rep-v4@test.fr", consentement=False, ip="198.18.93.1").status_code == 400,
           "un autre /48 et une adresse IPv4 passent")
        statuts = [connexion(f"rep-c{i}@test.fr", "mauvais", ip=f"2001:db8:4a:{i:x}::1").status_code for i in range(81)]
        r = connexion(R2, ip="2001:db8:4a:ffff::1")
        ok(statuts[:80] == [401] * 80 and statuts[80] == 429 and r.status_code == 429 and r.json()["detail"] == protections.TROP,
           f"connexion : 80 essais par /48, quel que soit le /64, puis 429 du débit {statuts[78:]}")
        T[0] += timedelta(seconds=8)
        ok(connexion(R2, ip="2001:db8:4a:1234::1").status_code == 200, "8 secondes plus tard : un essai de plus pour le /48")
    finally:
        protections.DEBIT_ACTIF = False
        protections.vider_debit()
        push.maintenant = horloge_rep
    securite.reinitialiser_limite()

    # --- Envoi de fichier qui n'avance plus : place rendue (408) après ATTENTE_ENVOI sans octet, ou ATTENTE_ENVOI de retard
    #     sur DEBIT_ENVOI ; place rangée par compte, version relue après un redémarrage : un jeton révoqué est refusé
    reglages_rep = protections.ATTENTE_ENVOI, protections.DEBIT_ENVOI
    protections.ATTENTE_ENVOI, protections.DEBIT_ENVOI = 0.8, 2000
    try:
        cle1 = securite.sujet(tok("rep1"))[1]
        fil, res = envoi_suspendu(tok("rep1"))
        ok(attendre_que(lambda: protections._envois.get(cle1)), "envoi suspendu : il tient sa place")
        r = photo("rep1", "post", 1)
        ok(r.status_code == 429 and r.json()["detail"] == protections.EN_COURS, "pendant ce temps : « envoi déjà en cours »")
        fil.join(10)
        ok(res and res[0][:2] == (408, protections.LENT) and 0.7 < res[0][2] < 2 and not protections._envois,
           f"connexion muette : 408 après ATTENTE_ENVOI, place rendue {res}")
        ok(photo("rep1", "post", 1).status_code == 503, "le membre envoie de nouveau")
        fil, res = envoi_suspendu(tok("rep1"), pause=0.2)
        fil.join(10)
        ok(res and res[0][:2] == (408, protections.LENT) and 0.7 < res[0][2] < 2 and not protections._envois,
           f"envoi au goutte-à-goutte : 408 dès ATTENTE_ENVOI de retard sur DEBIT_ENVOI, place rendue {res}")

        ancien = tok("rep2")
        U["rep2"]["tok"] = post("/moi/deconnexion", ancien).json()["jeton"]
        securite._versions.pop(U["rep2"]["id"])
        fil, res = envoi_suspendu(ancien)
        fil.join(10)
        ok(res and res[0][0] == 401 and not protections._envois,
           f"redémarrage : version relue avant d'accorder une place, le jeton révoqué est refusé {res}")
        r = photo("rep2", "post", 1)
        ok(r.status_code == 503, f"le titulaire, avec son jeton en cours, envoie ({r.status_code})")
    finally:
        protections.ATTENTE_ENVOI, protections.DEBIT_ENVOI = reglages_rep
        protections._lents.clear()

    # --- Désactivation et mot de passe temporaire (admin) : la version est retenue aussitôt, sans attendre une requête du
    #     compte : l'ancien jeton est écarté du débit du compte et de ses envois
    t4, uid4 = tok("rep4"), U["rep4"]["id"]
    ok(securite.sujet(t4) == (uid4, str(uid4)), "jeton en cours reconnu")
    ok(post(f"/admin/utilisateurs/{uid4}/mdp-temporaire", tok("chef")).status_code == 200 and securite.sujet(t4) is None,
       "mot de passe temporaire : l'ancien jeton aussitôt écarté")
    r = post("/photos", t4, content=b"x" * 100, entetes={"Content-Type": "multipart/form-data; boundary=x"})
    ok(r.status_code == 401, "son envoi de fichier : refusé avant lecture")
    t1 = tok("rep1")
    securite._versions.pop(U["rep1"]["id"])
    ok(securite.sujet(t1) is not None, "redémarrage : version inconnue, jeton accepté sans SQL")
    ok(patch(f"/admin/utilisateurs/{U['rep1']['id']}", tok("chef"), json={"actif": False}).status_code == 200
       and securite.sujet(t1) is None, "désactivation : l'ancien jeton aussitôt écarté")
    ok(patch(f"/admin/utilisateurs/{U['rep1']['id']}", tok("chef"), json={"actif": True}).status_code == 200,
       "compte réactivé")

    # --- auth-8. Prénom + mot + année : le reste se mesure sans les chiffres placés autour
    for m, e, p, n in (("Lea-Chat-2010", "lea.martin@x.fr", "Léa", "Martin"),
                       ("SuperCamille2024", "cb@x.fr", "Camille", "Bernard"),
                       ("Emma-Chien-2011", "emma.p@x.fr", "Emma", "Petit"),
                       ("Nathan-Basket-2012", "nathan.r@x.fr", "Nathan", "Roux"),
                       ("Mart1n-Lea-2010", "lea.martin@x.fr", "Léa", "Martin")):
        ok(politique.refus(m, e, p, n) == politique.PERSO, f"prénom ou nom, un mot et des chiffres : refusé {m!r}")
    for m, e, p, n in (("Lea-Kx7Wq2Pz9t", "lea.martin@x.fr", "Léa", "Martin"),
                       ("Lea-Chat-Tilleul-2010", "lea.martin@x.fr", "Léa", "Martin"),
                       ("Léa-Volant-Rouge-Lift", "lea.martin@x.fr", "Léa", "Martin"),
                       ("Cheval-Brioche-Tonnerre-71", "jdupont71@x.fr", "Jean", "Dupont"),
                       ("Aléatoire-Cerise-Hublot-42", "lea.martin@x.fr", "Léa", "Martin")):
        ok(politique.refus(m, e, p, n) is None, f"phrase de passe toujours acceptée : {m!r}")
    r = inscrire("lea.chat@test.fr", "Léa", "Reprise", mdp="Lea-Chat-2010")
    ok(r.status_code == 400 and r.json()["detail"] == politique.PERSO, "inscription : « Lea-Chat-2010 » refusé")
    securite.reinitialiser_limite()

# =====================================================================
# AJ — relecture reprise 2 (14/12/2026) : prénom accolé à un mot ou lettre après l'année, inscriptions groupées d'une
#      même adresse (refus « occupé » rendus au débit, seconde place anonyme, renvois de l'app), envois de fichier jugés
#      sur leur débit (dernière place bornée, pénalité après un arrêt), version de session relue avant un envoi
# =====================================================================
ECH = 20  # bcrypt ralenti à 2 s le calcul, temps divisé par ECH


def lent_g(vrai, verrou_):
    def f(*a):
        with verrou_:  # un seul processeur : les calculs passent un à un
            time.sleep(2 / ECH)
            return vrai(*a)
    return f


def comme_app(envoi, alea):
    """L'envoi, renvoyé comme le fait l'app (retrying) tant que le serveur répond « occupé » : après Retry-After, puis
    le double, chaque attente tirée jusqu'à moitié plus longue, une minute au plus. Renvoie (réponse, renvois)."""
    attendu, n = 0.0, 0
    while True:
        r = envoi()
        if r.status_code != 429 or r.json()["detail"] != securite.OCCUPE:
            return r, n
        s = int(r.headers["retry-after"])
        d = (2 * s if n else s) * (1 + alea.random() / 2)
        if attendu + d > 60:
            return r, n
        time.sleep(d / ECH)
        attendu, n = attendu + d, n + 1


def groupe(departs, envoi):
    """Un membre par départ (secondes, à l'échelle) ; renvoie [(statut, renvois, fin à l'échelle)]."""
    res, debut = [None] * len(departs), time.monotonic()

    def membre(i):
        time.sleep(departs[i] / ECH)
        r, n = comme_app(lambda: envoi(i), random.Random(i))
        res[i] = (r.status_code, n, round((time.monotonic() - debut) * ECH))

    fils = [threading.Thread(target=membre, args=(i,)) for i in range(len(departs))]
    for f in fils:
        f.start()
    for f in fils:
        f.join(60)
    return res


with TestClient(api.app) as anon:
    securite.reinitialiser_limite()
    protections.vider_debit()
    for cle, prenom in (("rp1", "Lina"), ("rp2", "Yanis"), ("rp3", "Sacha"), ("rp4", "Tom"), ("rp5", "Inès")):
        nouveau_compte(cle, prenom, "Reprise")

    # --- auth-8 (reprise 2). Prénom accolé à un mot (« LeaChat »), lettre après l'année : refusés comme leurs voisins
    LEA = ("lea.martin@x.fr", "Léa", "Martin")
    for m, perso in (("LeaChat2010", LEA), ("TomChat2012!", ("tom.r@x.fr", "Tom", "Roux")),
                     ("Lucas-Chat-2012a", ("lucas.b@x.fr", "Lucas", "Blanc")),
                     ("SuperCamille2024x", ("cb@x.fr", "Camille", "Bernard")), ("ChatLea2010", LEA), ("2010LeaChat", LEA),
                     ("XLeaChat2010", LEA), ("LEACHAT2010", LEA), ("Lea.Chat.10", LEA),
                     ("Lu-cas-Chat-2012", ("lucas.b@x.fr", "Lucas", "Blanc")),
                     ("EmmaLeChien11", ("emma.p@x.fr", "Emma", "Petit"))):
        ok(politique.refus(m, *perso) == politique.PERSO, f"prénom accolé à un mot, lettre après l'année : refusé {m!r}")
    for m, perso in (("AléatoireCeriseHublot42", LEA), ("ChevalBriocheTonnerre8", ("eva.d@x.fr", "Eva", "Durand")),
                     ("TomEtLesChatsNoirs", ("tom.r@x.fr", "Tom", "Roux")),
                     ("Tomate-Cerise-Hublot-42", ("tom.r@x.fr", "Tom", "Roux")),
                     ("Maximilien-Cerise-Hublot", ("max.p@x.fr", "Max", "Petit")),
                     ("Diane-Cerise-Hublot-42", ("ian.ng@x.fr", "Ian", "Ng")), ("Kx7Wq2Pz9t-Lea", LEA),
                     ("Lea aime 3 chats et 2 chiens", LEA)):
        ok(politique.refus(m, *perso) is None, f"phrase de passe, mots accolés compris : acceptée {m!r}")
    r = inscrire("leachat@test.fr", "Léa", "Reprise", mdp="LeaChat2010")
    ok(r.status_code == 400 and r.json()["detail"] == politique.PERSO, "inscription : « LeaChat2010 » refusé")

    # --- Refus « occupé » (places de calcul prises) : rien n'est prélevé sur le débit de la route, que l'app renvoie,
    #     seul le plafond général par adresse les compte
    horloge_g, hashpw_vrai, checkpw_vrai = push.maintenant, bcrypt.hashpw, bcrypt.checkpw
    T = [datetime(2027, 9, 4, 18, 0, tzinfo=timezone.utc)]
    push.maintenant = lambda: T[0]
    protections.vider_debit()
    protections.DEBIT_ACTIF = True
    try:
        occuper("ip:198.51.100.90#1", "ip:198.51.100.91#2")
        try:
            rs = [inscrire(f"occ{i}@test.fr", ip="198.18.140.1") for i in range(25)]
            ok(all(r.status_code == 429 and r.json()["detail"] == securite.OCCUPE for r in rs),
               "25 inscriptions sans place de calcul : « Serveur occupé » à chaque fois, jamais « Trop de requêtes »")
        finally:
            rendre()
        ok(inscrire("occ-fin@test.fr", ip="198.18.140.1").status_code == 200, "places rendues : l'inscription passe")
        niveaux = {r.nom: r.seau._niveau(f"{r.nom}:ip:198.18.140.1", T[0].timestamp())
                   for r in protections.REGLES if r.nom in ("ip", "ecriture", "inscription")}
        ok(niveaux == {"ip": 1000 - 26, "ecriture": 60 - 1, "inscription": 20 - 1},
           f"seul le plafond général compte les 25 refus {niveaux}")

        # Inscriptions groupées au gymnase, un seul processeur : toutes passent, sans « Trop de requêtes »
        verrou_g = threading.Lock()
        bcrypt.hashpw, bcrypt.checkpw = lent_g(hashpw_vrai, verrou_g), lent_g(checkpw_vrai, verrou_g)
        for k, (quoi, departs) in enumerate((("en 40 s", [i * 40 / 11 for i in range(12)]), ("au même instant", [0] * 12))):
            securite.reinitialiser_limite()
            protections.vider_debit()
            ip_g = f"198.18.141.{k + 1}"
            res = groupe(departs, lambda i: inscrire(f"gym{k}-{i}@test.fr", ip=ip_g))
            ok([s for s, _, _ in res] == [200] * 12 and sum(n for _, n, _ in res) > 0,
               f"12 inscriptions depuis une même adresse {quoi}, bcrypt à 2 s : toutes servies, certaines renvoyées "
               f"(statut, renvois, fin) {res}")
            statuts = [inscrire(f"gym{k}-x{j}@test.fr", consentement=False, ip=ip_g).status_code for j in range(9)]
            ok(statuts == [400] * 8 + [429], f"{quoi} : les renvois n'ont rien prélevé, 20 - 12 = 8 inscriptions restent {statuts}")
        securite.reinitialiser_limite()
        protections.vider_debit()
        res = groupe([0] * 10, lambda i: connexion(f"rp{i % 5 + 1}@test.fr", ip="198.18.141.9"))
        ok([s for s, _, _ in res] == [200] * 10, f"10 connexions sans jeton d'appareil au même instant, d'une même adresse : "
                                                  f"toutes servies (statut, renvois, fin) {res}")
    finally:
        protections.DEBIT_ACTIF = False
        protections.vider_debit()
        push.maintenant = horloge_g
        bcrypt.hashpw, bcrypt.checkpw = hashpw_vrai, checkpw_vrai
        securite.reinitialiser_limite()

    # --- Envois de fichier jugés sur leur débit : lent mais régulier, l'envoi aboutit ; en dessous de DEBIT_ENVOI, il
    #     s'arrête (408). Celui qui prend la dernière place finit en DERNIERE_PLACE. Après un arrêt, ni le compte ni sa
    #     source (adresse IPv4, réseau /48) ne prennent la dernière place pendant PENALITE
    reglages_g = protections.ATTENTE_ENVOI, protections.DEBIT_ENVOI, protections.DERNIERE_PLACE, protections.PENALITE
    protections.ATTENTE_ENVOI, protections.DEBIT_ENVOI, protections.DERNIERE_PLACE, protections.PENALITE = 0.8, 2000, 2.0, 60

    def photo_de(qui, ip, jeton_=None):
        return post("/photos", jeton_ or tok(qui), ip=ip, data={"cible": "post", "cible_id": "1", "accord": "true"},
                    files={"fichier": ("p.jpg", JPEG, "image/jpeg")})

    champs = b"".join(f'--xyz\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
                      for k, v in (("cible", "post"), ("cible_id", "1"), ("accord", "true")))
    lente = champs + DEBUT_PHOTO + b"\x00" * 11000 + b"\r\n--xyz--\r\n"  # 12 morceaux de 1 000 octets
    try:
        fil, res = envoi_suspendu(tok("rp1"), pause=0.25, ip="198.18.150.1", corps=lente)
        fil.join(20)
        ok(res and res[0][0] == 503 and res[0][2] > 2.5 and not protections._envois and not protections._lents,
           f"4 Ko/s, au-dessus de DEBIT_ENVOI : reçu en entier, bien après ATTENTE_ENVOI {res}")
        fil, res = envoi_suspendu(tok("rp2"), pause=0.8, ip="2001:db8:99:1::1", corps=lente)
        fil.join(20)
        ok(res and res[0][:2] == (408, protections.LENT) and res[0][2] < 4 and not protections._envois,
           f"1,25 Ko/s, en dessous de DEBIT_ENVOI : 408 avant la fin, place rendue {res}")
        ok(set(protections._lents) == {f"compte:{U['rp2']['id']}", "source:2001:db8:99::/48"},
           f"compte et réseau /48 pénalisés {sorted(protections._lents)}")
        protections._envois.update({"-1": 1, "-2": 1})
        try:
            for quoi, r in (("le compte, d'une autre adresse", photo_de("rp2", "198.18.150.2")),
                            ("un autre compte du même /48", photo_de("rp3", "2001:db8:99:2::1"))):
                ok(r.status_code == 429 and r.json()["detail"] == securite.OCCUPE and r.headers.get("retry-after") == "3",
                   f"pénalité : {quoi} ne prend pas la dernière place ({r.status_code})")
            r = photo_de("rp3", "198.18.150.3")
            ok(r.status_code == 503, f"un autre membre la prend ({r.status_code})")
        finally:
            for c in ("-1", "-2"):
                del protections._envois[c]
        ok(photo_de("rp2", "2001:db8:99:1::1").status_code == 503, "pénalité : les autres places restent ouvertes au compte")

        protections._lents.clear()
        protections._envois.update({"-1": 1, "-2": 1})
        try:
            fil, res = envoi_suspendu(tok("rp4"), pause=0.25, ip="198.18.150.4", corps=lente)
            fil.join(20)
        finally:
            for c in ("-1", "-2"):
                del protections._envois[c]
        ok(res and res[0][:2] == (408, protections.LENT) and 1.9 < res[0][2] < 2.7 and not protections._envois,
           f"dernière place : le même envoi lent mais régulier s'arrête après DERNIERE_PLACE {res}")

        # Constat rejoué : 3 comptes envoient au goutte-à-goutte, chacun de son adresse, et relancent aussitôt après
        # chaque arrêt ; un 4e membre, qui réessaie toutes les 0,15 s, est servi dès le premier arrêt, puis à chaque fois
        protections._lents.clear()
        arret, vus_g = threading.Event(), []

        def goutte(cle, ip):
            while not arret.is_set():
                f, rg = envoi_suspendu(tok(cle), pause=0.2, ip=ip)
                f.join(10)
                vus_g.append(rg[0][0] if rg else None)
                time.sleep(0.05)

        fils_g = [threading.Thread(target=goutte, args=(f"rp{i}", f"198.18.151.{i}")) for i in (1, 2, 3)]
        for f in fils_g:
            f.start()
        try:
            ok(attendre_que(lambda: sum(protections._envois.values()) == 3), "les 3 places prises au goutte-à-goutte")
            essais, debut_g = [], time.monotonic()
            while time.monotonic() - debut_g < 3:
                essais.append((round(time.monotonic() - debut_g, 2), photo_de("rp4", "198.18.151.4").status_code))
                time.sleep(0.15)
        finally:
            arret.set()
            for f in fils_g:
                f.join(20)
        servis = [t for t, s in essais if s == 503]
        ok(servis and servis[0] < 2.5 and all(s == 503 for t, s in essais if t >= servis[0]),
           f"4e membre servi dès le premier arrêt, puis à chaque essai (instant, statut) {essais}")
        ok(408 in vus_g and not protections._envois, f"envois au goutte-à-goutte arrêtés, places rendues {sorted(set(vus_g))}")

        # --- Redémarrage (versions oubliées) : version de session relue avant d'accorder une place, rangée par compte ;
        #     seul le jeton en cours l'obtient, un jeton révoqué ou d'un compte supprimé reçoit 401 avant lecture
        protections._lents.clear()
        uid5, t_a = U["rp5"]["id"], tok("rp5")
        t_b = post("/moi/deconnexion", t_a).json()["jeton"]
        U["rp5"]["tok"] = t_c = post("/moi/deconnexion", t_b).json()["jeton"]
        securite._versions.pop(uid5)
        for quoi, t in (("le plus ancien", t_a), ("le précédent", t_b)):
            fil, res = envoi_suspendu(t, ip="198.18.152.1")
            fil.join(10)
            ok(res and res[0][0] == 401 and not protections._envois,
               f"redémarrage : jeton révoqué ({quoi}) refusé avant lecture {res}")
        fil, res = envoi_suspendu(t_c, ip="198.18.152.1")
        ok(attendre_que(lambda: protections._envois.get(str(uid5))) and len(protections._envois) == 1,
           f"le jeton en cours prend une place, rangée par compte {dict(protections._envois)}")
        r = photo_de("rp5", "198.18.152.2")
        ok(r.status_code == 429 and r.json()["detail"] == protections.EN_COURS, "une place par compte après un redémarrage")
        fil.join(10)
        ok(res and res[0][0] == 408 and not protections._envois, f"place rendue {res}")
        r = inscrire("rp-sup@test.fr", "Zoé", "Reprise")
        t_s, uid_s = r.json()["jeton"], r.json()["utilisateur"]["id"]
        ok(req("DELETE", "/moi", t_s, json={"mdp": MDP}).status_code == 200, "compte supprimé")
        securite._versions.pop(uid_s)
        r = photo_de(None, "198.18.152.3", t_s)
        ok(r.status_code == 401 and securite.version(uid_s) == securite.SUPPRIME,
           f"redémarrage : jeton d'un compte supprimé refusé avant lecture, retenu sans nouvelle requête SQL ({r.status_code})")
    finally:
        protections.ATTENTE_ENVOI, protections.DEBIT_ENVOI, protections.DERNIERE_PLACE, protections.PENALITE = reglages_g
        protections._lents.clear()
    securite.reinitialiser_limite()

# =====================================================================
# AJ. Lot 10 : données FFTT (API Smartping) chez une fausse API (signature vérifiée à chaque appel, aucun réseau) :
#     cache de 23 h servi 24 h au plus en panne, relance, refus journalisé, plafond, interrupteur, champs gardés,
#     pages publiques, registre tenu par la FFTT. Licenciés inventés.
# =====================================================================
securite.reinitialiser_limite()
faux_fftt.vider()
oublier_fftt()


def ilya(heures):
    return smartping._iso(smartping._maintenant() - timedelta(hours=heures))


def indispo(f, *a, **k):
    try:
        f(*a, **k)
    except smartping.Indisponible as e:
        return str(e)
    return None


# --- Signature, horodatage, champs gardés
tm_ = smartping.horodatage(datetime(2026, 12, 16, 7, 30, 5, 123456, tzinfo=timezone.utc))
ok(tm_ == "20261216083005123", f"horodatage : heure de Paris, millisecondes {tm_}")
sig = smartping.signer(tm_, MDP_FFTT)
ok(re.fullmatch(r"[0-9a-f]{40}", sig) and sig != smartping.signer(tm_, "autre") and MDP_FFTT not in sig
   and sig != smartping.signer("20261216083005124", MDP_FFTT), "signature HMAC-SHA1 : propre au timestamp et au mot de passe")
brut_ = xml_fftt("licence", [{"idlicence": "1", "licence": "123", "nom": "N", "certif": "C", "natio": "E", "mutation": "1",
                              "mail": "x@y.fr", "tel": "0600000000", "adresse": "1 rue X"}])
ok(smartping._lire(brut_, "xml_licence_b") == [{"idlicence": "1", "licence": "123", "nom": "N"}],
   "champs gardés : ni certificat, ni nationalité, ni mutation, ni coordonnées")
ok(smartping._lire(xml_fftt("joueur", [{"licence": "1", "point": "500", "natio": "F", "grade": "JA1"}]), "xml_joueur")
   == [{"licence": "1", "point": "500"}], "fiche joueur : ni nationalité ni grades")
lu_ = smartping._lire('<?xml version="1.0" encoding="ISO-8859-1"?><liste><licence><nom>LÉA</nom></licence></liste>'
                      .encode("latin-1"), "xml_licence_b")
ok(lu_ == [{"nom": "LÉA"}], "réponse en ISO-8859-1")
for mauvais in (b"<liste><licence>", b'<!DOCTYPE x [<!ENTITY a "b">]><liste>&a;</liste>'):
    try:
        smartping._lire(mauvais, "xml_licence_b")
        ok(False, "XML illisible ou à entités refusé")
    except smartping._Panne:
        ok(True, "XML illisible ou à entités : panne")

# --- Appels : cache frais (23 h), renouvelé ensuite, servi en panne jusqu'à 24 h
licence_fftt("7310001", "CACHE", "Camille", 1234.5, 1200)
faux_fftt.vider()
r1, recu1 = smartping.lire("xml_licence_b", club=NUMERO)
ok(faux_fftt.flux() == ["xml_licence_b"] and faux_fftt.appels[0][1] == {"club": NUMERO} and RECU.fullmatch(recu1),
   "premier appel : signé, seul le numéro du club en paramètre")
contenu_ = sql("SELECT contenu FROM fftt_cache")[0][0]
ok(all(m not in contenu_ for m in ("certif", "natio", "mutation")), "cache : champs écartés jamais gardés")
ok(smartping.lire("xml_licence_b", club=NUMERO) == (r1, recu1) and len(faux_fftt.appels) == 1, "moins de 23 h : du cache")
sql("UPDATE fftt_cache SET recu = ?", (ilya(23.5),))
faux_fftt.vider()
_, recu2 = smartping.lire("xml_licence_b", club=NUMERO)
ok(len(faux_fftt.appels) == 1 and recu2 > ilya(1), "plus de 23 h : renouvelé")
VIEUX = ilya(23.5)
sql("UPDATE fftt_cache SET recu = ?", (VIEUX,))
faux_fftt.vider()
faux_fftt.pannes.add("xml_licence_b")
ok(smartping.lire("xml_licence_b", club=NUMERO)[1] == VIEUX and len(faux_fftt.appels) == 2,
   "panne (une relance) : cache de moins de 24 h servi, avec sa date")
sql("UPDATE fftt_cache SET recu = ?", (ilya(25),))
ok(indispo(smartping.lire, "xml_licence_b", club=NUMERO) == smartping.HORS_SERVICE, "panne, cache de plus de 24 h : indisponible")
ok(smartping.purger() == 1 and sql("SELECT COUNT(*) FROM fftt_cache") == [(0,)], "tâche : réponses de plus de 24 h effacées")
faux_fftt.vider()
faux_fftt.reponses.extend([smartping._Panne("coupure"), xml_fftt("licence", [faux_fftt.licences["7310001"]])])
ok(smartping.lire("xml_licence_b", club=NUMERO)[0][0]["nom"] == "CACHE" and len(faux_fftt.appels) == 2,
   "panne passagère : relancé une fois")

# --- Refus de la FFTT : journalisé (sans secret), pas de relance
oublier_fftt()
faux_fftt.vider()
faux_fftt.reponses.append(xml_fftt("autorisation", [{"statut": "0", "motif": "Compte inconnu"}], racine=False))
avant_j = sql("SELECT COUNT(*) FROM journal_securite WHERE type = 'fftt_refus'")[0][0]
ok(indispo(smartping.lire, "xml_licence_b", club=NUMERO) == smartping.HORS_SERVICE and len(faux_fftt.appels) == 1,
   "refus : indisponible, sans relance")
detail_ = sql("SELECT detail FROM journal_securite WHERE type = 'fftt_refus' ORDER BY id DESC LIMIT 1")
ok(sql("SELECT COUNT(*) FROM journal_securite WHERE type = 'fftt_refus'")[0][0] == avant_j + 1
   and "Compte inconnu" in detail_[0][0] and MDP_FFTT not in detail_[0][0] and "SERIEDETEST" not in detail_[0][0],
   f"refus journalisé (alerte), sans identifiant ni secret {detail_}")
mauvais_mdp = os.environ["FFTT_MDP"]
os.environ["FFTT_MDP"] = "faux-mot-de-passe"
ok(indispo(smartping.lire, "xml_licence_b", club=NUMERO) == smartping.HORS_SERVICE, "mauvaise signature : refusée par l'API")
os.environ["FFTT_MDP"] = mauvais_mdp

# --- Non configuré, coupé par variable, plafond du jour
for var, val in (("FFTT_SERIE", ""), ("FFTT_ACTIF", "0")):
    avant_v = os.environ.get(var)
    os.environ[var] = val
    faux_fftt.vider()
    ok(indispo(smartping.lire, "xml_licence_b", club=NUMERO) == smartping.NON_CONFIGURE and not faux_fftt.appels,
       f"{var}={val!r} : aucun appel")
    if avant_v is None:
        os.environ.pop(var)
    else:
        os.environ[var] = avant_v
smartping._etat.update(jour=date.today(), appels=smartping.MAX_JOUR)
faux_fftt.vider()
ok(indispo(smartping.lire, "xml_licence_b", club=NUMERO) == smartping.PLAFOND and not faux_fftt.appels,
   "plafond du jour atteint : plus d'appel")
smartping._etat["appels"] = 0

# --- Un seul appel pour des demandes simultanées
oublier_fftt()
faux_fftt.vider()
lent = smartping.transport
smartping.transport = lambda url, params: (time.sleep(0.05), faux_fftt(url, params))[1]
fils_f = [threading.Thread(target=smartping.lire, args=("xml_licence_b",), kwargs={"club": NUMERO}) for _ in range(5)]
for f_ in fils_f:
    f_.start()
for f_ in fils_f:
    f_.join(10)
smartping.transport = lent
ok(len(faux_fftt.appels) == 1, f"5 demandes simultanées : un seul appel ({len(faux_fftt.appels)})")

with TestClient(api.app) as anon:
    # --- Interrupteur de l'admin
    r = get("/admin/fftt", tok("chef"))
    ok(r.status_code == 200 and set(r.json()) == {"configure", "coupe", "registre", "interne", "adversaires", "appels_jour",
                                                  "dernier_succes", "derniere_erreur", "reponses", "fin", "numero"}
       and (r.json()["configure"], r.json()["coupe"], r.json()["registre"], r.json()["numero"]) == (True, False, False, True)
       and r.json()["appels_jour"] >= 1, f"état de l'accès FFTT {r.text}")
    ok(MDP_FFTT not in r.text and "T999" not in r.text and "SERIEDETEST" not in r.text, "état : aucun identifiant")
    for qui in ("bur", "ent", "mem"):
        ok(get("/admin/fftt", tok(qui)).status_code == 403 and req("PUT", "/admin/fftt", tok(qui), json={"coupe": True}).status_code == 403,
           f"{qui} : interrupteur réservé à l'admin")
    ok(anon.get("/admin/fftt").status_code == 401, "état FFTT sans connexion : 401")
    smartping.lire("xml_licence_b", club=NUMERO)
    r = req("PUT", "/admin/fftt", tok("chef"), json={"coupe": True})
    ok(r.status_code == 200 and r.json()["coupe"] is True and sql("SELECT COUNT(*) FROM fftt_cache") == [(0,)],
       "coupé : cache vidé sur-le-champ")
    ok(sql("SELECT detail, utilisateur_id FROM journal_securite WHERE type = 'fftt_coupe' ORDER BY id DESC LIMIT 1")
       == [("coupées", U["chef"]["id"])], "coupure journalisée")
    faux_fftt.vider()
    cl_ = get("/classement", tok("mem")).json()
    ok(cl_["maj"] is None and all(x["points"] is None and not x["classe"] for x in cl_["joueurs"]) and not faux_fftt.appels,
       "coupé : classement sans points ni appel")
    r = anon.get("/public/joueurs")
    ok(r.status_code == 503 and r.json()["detail"] == smartping.COUPE, f"coupé : page publique indisponible {r.text}")
    ok(indispo(smartping.lire, "xml_licence_b", club=NUMERO) == smartping.COUPE and not faux_fftt.appels, "coupé : aucun appel")
    r = req("PUT", "/admin/fftt", tok("chef"), json={"coupe": False})
    ok(r.status_code == 200 and r.json()["coupe"] is False and get("/classement", tok("mem")).json()["maj"] is not None,
       "rétabli : données de nouveau servies")
    ok(req("PUT", "/admin/fftt", tok("chef"), json={"coupe": "peut-être"}).status_code == 422, "interrupteur : booléen")

    # --- Pages publiques : sans compte, club seul, identifiant FFTT (jamais la licence)
    licence_fftt("7310002", "NONVALIDE", "Noé", 900, valide=False)
    faux_fftt.fiches["7600001"] = {"xml_joueur": [{"licence": "7600001", "rangdep": "3", "rangreg": "40", "clnat": "900"}],
                                   "xml_histo_classement": HISTO_API, "xml_partie_mysql": VALIDES_API, "xml_partie": SPID_API}
    r = anon.get("/public/joueurs")
    pj_ = r.json()
    ok(r.status_code == 200 and set(pj_) == {"club", "source", "maj", "phase", "joueurs"} and pj_["club"] == "Club Test"
       and pj_["source"] == "FFTT" and RECU.fullmatch(pj_["maj"]), f"liste publique {r.text[:200]}")
    ok(all(set(x) == {"id", "prenom", "nom", "points", "clt", "categorie", "sexe", "classe", "progression", "mois", "saison"}
           for x in pj_["joueurs"]), "liste publique : champs limités, aucune licence")
    ok(not re.search(r"(?<!\d)(7600001|7310001)(?!\d)", r.text), "liste publique : aucun numéro de licence")
    noms_ = [x["nom"] for x in pj_["joueurs"]]
    pts_ = [x["points"] for x in pj_["joueurs"]]
    ok("NONVALIDE" not in noms_ and "CACHE" in noms_ and "VUE" in noms_, "licences validées cette saison seulement")
    ok(pts_ == sorted((p for p in pts_ if p is not None), reverse=True) + [None] * pts_.count(None), "par points, sans points à la fin")
    va_ = next(x for x in pj_["joueurs"] if x["prenom"] == "Ana")
    faux_fftt.vider()
    r = anon.get(f"/public/joueurs/{va_['id']}")
    fp_ = r.json()
    ok(r.status_code == 200 and fp_["id"] == "97600001" and (fp_["points"], fp_["officiels"], fp_["progression"]) == (3000.0, 2950.0, 50.0)
       and fp_["rangs"] == {"departement": 3, "region": 40, "national": 900, "mois": None} and len(fp_["phases"]) == 3
       and len(fp_["parties"]) == 3 and fp_["bilan"] == {"victoires": 1, "defaites": 1} and fp_["incomplet"] is False
       and (fp_["club"], fp_["source"]) == ("Club Test", "FFTT") and "licence" not in fp_, f"fiche publique {r.text[:300]}")
    ok(faux_fftt.flux() == ["xml_joueur", "xml_histo_classement", "xml_partie_mysql", "xml_partie"]
       and all(set(p_.values()) == {"7600001"} for _, p_ in faux_fftt.appels),
       f"fiche : liste du club en cache, flux du joueur d'après sa seule licence {faux_fftt.appels}")
    faux_fftt.vider()
    ok(anon.get(f"/public/joueurs/{va_['id']}").json() == fp_ and not faux_fftt.appels, "fiche publique : du cache")
    oublier_fftt()
    faux_fftt.pannes.add("xml_partie")
    fp2_ = anon.get(f"/public/joueurs/{va_['id']}").json()
    ok(fp2_["incomplet"] is True and len(fp2_["parties"]) == 2 and fp2_["points"] == 3000.0,
       "un flux en panne : fiche incomplète, le reste servi")
    faux_fftt.vider()
    for ident, statut in (("123", 404), ("97310002", 404), ("abc", 422), ("1" * 13, 422), ("-1", 422)):
        ok(anon.get(f"/public/joueurs/{ident}").status_code == statut, f"fiche publique {ident} : {statut}")
    ok(not [a for a in faux_fftt.appels if a[0] != "xml_licence_b"], "identifiant inconnu : aucun appel sur un tiers")
    sql("UPDATE club SET numero_affiliation = NULL WHERE id = 1")
    r = anon.get("/public/joueurs")
    ok(r.status_code == 503 and r.json()["detail"] == smartping.SANS_NUMERO, "numéro d'affiliation manquant : 503 explicite")
    ok(get("/admin/fftt", tok("chef")).json()["numero"] is False, "état : numéro manquant signalé")
    sql("UPDATE club SET numero_affiliation = ? WHERE id = 1", (NUMERO,))

    # --- Registre tenu par la FFTT (FFTT_REGISTRE=1, après l'accord écrit) : synchronisation d'un club à part
    sql("INSERT INTO club (nom, numero_affiliation) VALUES ('Club Synchro', '00000001')")
    CS = sql("SELECT id FROM club WHERE nom = 'Club Synchro'")[0][0]
    for k_ in range(1, 6):
        sql("INSERT INTO joueurs (club_id, club, licence, nom, prenom, points, actif) "
            "VALUES (?, 'Club Synchro', ?, ?, 'Sam', NULL, 1)",
            (CS, f"781000{k_}", f"SYNC{k_}"))
    sql("INSERT INTO joueurs (club_id, nom, prenom, points, actif) VALUES (?, 'RAPPROCHE', 'Rita', NULL, 1)", (CS,))
    sql("INSERT INTO joueurs (club_id, nom, prenom, points, type_licence, actif) "
        "VALUES (?, 'BENEVOLE', 'Bea', NULL, 'non_licencie', 1)", (CS,))

    def fftt_sync(licence, nom, prenom, valide=True, cat="S"):
        return {"idlicence": f"9{licence}", "licence": licence, "nom": nom, "prenom": prenom, "sexe": "F", "cat": cat,
                "type": "T", "validation": "01/09/2026" if valide else "", "point": "800", "pointm": "810"}

    faux_fftt.clubs["00000001"] = ([fftt_sync(f"781000{k_}", f"SYNC{k_}", "Sam", cat="V40" if k_ == 1 else "S")
                                    for k_ in range(1, 5)]
                                   + [fftt_sync("7810006", "NEUF", "Nils"), fftt_sync("7810007", "RAPPROCHE", "Rita"),
                                      fftt_sync("7810008", "PASVALIDE", "Paul", valide=False)])
    oublier_fftt()
    res_ = rl.synchroniser(CS)
    ok(res_ == {"nouveaux": 1, "modifies": 4, "rapproches": 1, "reactives": 0, "absents": 1, "inchanges": 0, "erreurs": 0,
                "applique": True}, f"synchronisation : nouveaux, mis à jour, rapproché, absent {res_}")
    etat_cs = dict(sql("SELECT nom, actif FROM joueurs WHERE club_id = ?", (CS,)))
    ok(etat_cs == {"SYNC1": 1, "SYNC2": 1, "SYNC3": 1, "SYNC4": 1, "SYNC5": 0, "NEUF": 1, "RAPPROCHE": 1, "BENEVOLE": 1},
       f"absent du registre FFTT : inactif ; licence non validée : pas importée ; non-licencié intact {etat_cs}")
    ok(sql("SELECT categorie, sexe, points FROM joueurs WHERE club_id = ? AND nom = 'SYNC1'", (CS,)) == [("V40", "F", None)]
       and sql("SELECT licence FROM joueurs WHERE club_id = ? AND nom = 'RAPPROCHE'", (CS,)) == [("7810007",)],
       "catégorie et sexe de la FFTT ; rapproché par le nom ; aucun point gardé")
    ok(sql("SELECT utilisateur_id, nouveaux, desactives FROM imports WHERE club_id = ? ORDER BY id DESC LIMIT 1", (CS,))
       == [(None, 1, 1)], "synchronisation journalisée comme un import (sans auteur)")
    n_imports = sql("SELECT COUNT(*) FROM imports WHERE club_id = ?", (CS,))
    oublier_fftt()
    ok(rl.synchroniser(CS) == {"nouveaux": 0, "modifies": 0, "rapproches": 0, "reactives": 0, "absents": 0, "inchanges": 6,
                               "erreurs": 0, "applique": True}
       and sql("SELECT COUNT(*) FROM imports WHERE club_id = ?", (CS,)) == n_imports, "rien de neuf : rien d'écrit")
    for liste_, motif in (([], "réponse vide"), ([fftt_sync("7810006", "NEUF", "Nils")], "trop d'absents")):
        faux_fftt.clubs["00000001"] = liste_
        oublier_fftt()
        avant_cs = sql("SELECT id, actif, maj_le FROM joueurs WHERE club_id = ? ORDER BY id", (CS,))
        ok(rl.synchroniser(CS)["applique"] is False
           and sql("SELECT id, actif, maj_le FROM joueurs WHERE club_id = ? ORDER BY id", (CS,)) == avant_cs,
           f"{motif} : rien d'appliqué")

    os.environ["FFTT_REGISTRE"] = "1"
    try:
        r = importer(en_csv([CLUB] + lignes_u()))
        ok(r.status_code == 409 and r.json()["detail"] == rl.PAR_FFTT, "registre FFTT : import de fichier refusé")
        ok(get("/admin/licencies", tok("bur")).json()["par_fftt"] is True, "registre FFTT : signalé au bureau")
        ok(get("/admin/fftt", tok("chef")).json()["registre"] is True, "état : registre tenu par la FFTT")
        req("PUT", "/admin/fftt", tok("chef"), json={"coupe": True})
        r = tache(TASKS)
        ok(r.status_code == 200 and r.json()["fftt_registre"] == "indisponible", f"tâche : FFTT coupée, le reste fait {r.text}")
        req("PUT", "/admin/fftt", tok("chef"), json={"coupe": False})
        r = tache(TASKS)
        ok(r.status_code == 200 and isinstance(r.json()["fftt_registre"]["applique"], bool), f"tâche : registre synchronisé {r.text}")
    finally:
        os.environ.pop("FFTT_REGISTRE")
    ok(sql("SELECT COUNT(*) FROM joueurs WHERE points IS NOT NULL AND club_id = ?", (CS,)) == [(0,)]
       and sql("SELECT COUNT(*) FROM points_historique") == [(0,)], "fin : aucun point de la FFTT gardé en base")

# =====================================================================
# AK. Lot 11 : championnat par équipes d'après la FFTT (fausse API) : lecture des flux, synchronisation des équipes et
#     du calendrier, résultats officiels prioritaires, brûlage sur les feuilles officielles, suggestion de composition,
#     pages publiques des équipes, tâche quotidienne, usages internes, pause après une panne. Équipes, clubs et
#     joueurs inventés ; saison 2028-2029 (aucune équipe dans les sections précédentes).
# =====================================================================
import equipes_fftt as ef  # noqa: E402

securite.reinitialiser_limite()
faux_fftt.vider()
oublier_fftt()
S11 = "2028-2029"
H11 = [datetime(2028, 10, 20, 10, 0, tzinfo=PARIS)]
entrainements.maintenant = lambda: H11[0]

# --- Lecture des flux
ok(ef.division_de("L02_REGIONALE 3 1ère phase Poule 7") == ("R3", "7") and ef.division_de("D71_D2 Phase 1 Poule 1") == ("D2", "1")
   and ef.division_de("cnv d71 2026 tab A +40 Poule 1") == ("cnv d71 2026 tab A +40", "1")
   and ef.division_de("L01_PRE-REGIONALE 2 2ème phase Poule 3") == ("PR2", "3")
   and ef.division_de("Z01_NATIONALE 3 Phase 2") == ("N3", None), "division et poule lues dans le libellé de la FFTT")
eq_ = ef.equipe_de({"idequipe": "55", "libequipe": "JS TEST TT 2 A - Phase 2", "libdivision": "D99_D2 Phase 2 Poule 4",
                    "liendivision": "cx_poule=12&D1=34&organisme_pere=75", "libepr": "FED_Championnat de France par Equipes Feminin"})
ok((eq_["cle"], eq_["numero"], eq_["phase"], eq_["championnat"], eq_["division"], eq_["poule"], eq_["libelle"])
   == ("55-12", 2, 2, "feminin", "D2", "4", "JS TEST TT 2 A"), f"équipe FFTT lue {eq_}")
ok(ef.equipe_de({"libequipe": "X 1 - Phase 1", "liendivision": "cx_poule=abc&D1=1"}) is None
   and ef.championnat_de("GRAND PRIX JEUNES") is None and ef.epreuve_de("GRAND PRIX JEUNES") == "Grand prix jeunes"
   and eq_["epreuve"] == "Championnat par équipes feminin" and ef.epreuve_de("FED_Critérium Fédéral") == "Critérium Fédéral",
   "lien de division illisible : écartée ; autre épreuve que le championnat")
x_ = ef.rencontre_de({"libelle": "Poule 7 - tour n°3 du 25/10/2028", "equa": "A 1", "equb": "B 2", "scorea": "", "scoreb": "",
                      "lien": "renc_id=9&equip_id1=1&equip_id2=2&clubnum_1=00000000&clubnum_2=00000002&autre=x",
                      "dateprevue": "25/10/2028", "datereelle": "", "heurereelle": "15h30"})
ok((x_["journee"], x_["date"], x_["heure"], x_["jouee"], x_["id"]) == (3, "2028-10-25", "15:30", False, "9")
   and "autre" not in x_["lien"], f"rencontre à venir : date prévue, heure, paramètres de la feuille filtrés {x_}")
ok(ef.manches("-05 07 -10 11 -00") == ["5-11", "11-7", "10-12", "13-11", "0-11"], "manches vues du joueur A")
ok([ef._nb_joueurs([{"jouee": True, "score_a": a_, "score_b": b_}]) for a_, b_ in ((9, 5), (10, 8), (6, 4), (5, 4), (12, 8))]
   == [4, 4, 3, 3, 6] and ef._nb_joueurs([]) is None, "joueurs par équipe d'après le nombre de parties")
lu_ = smartping._lire(xml_fftt("club", [{"numero": "00000201", "nomsalle": "Gymnase", "nomcor": "Secret", "mailcor": "a@b.fr",
                                          "telcor": "0600000000"}]), "xml_club_detail")
ok(lu_ == [{"numero": "00000201", "nomsalle": "Gymnase"}], "salle d'un club : jamais les coordonnées du correspondant")
lu_ = smartping._lire(xml_multi([("resultat", {"equa": "A", "resa": "9"}), ("joueur", {"xja": "NOM Prénom", "xca": "M 1200pts"}),
                                 ("partie", {"ja": "NOM Prénom", "scorea": "1", "detail": "05", "secret": "x"})]), "xml_chp_renc")
ok([r_["_"] for r_ in lu_] == ["resultat", "joueur", "partie"] and "secret" not in lu_[2], "feuille : plusieurs éléments, champs filtrés")


# --- Club inventé : deux équipes du championnat, une coupe des vétérans, une équipe d'une autre saison
def joueur11(prenom, points):
    lic = f"79{len(faux_fftt.licences):05}"
    conn_ = database.get_db_connection()
    try:
        jid = database.insert(conn_.cursor(), "INSERT INTO joueurs (club_id, licence, nom, prenom, points, sexe, categorie, "
                              "type_licence, actif) VALUES (1, ?, 'ONZE', ?, NULL, 'M', 'S', 'competition', 1)", (lic, prenom))
        conn_.commit()
    finally:
        conn_.close()
    licence_fftt(lic, "ONZE", prenom, points)
    return jid


P = {i: joueur11(n, 1600 - 100 * i) for i, n in enumerate(("Ana", "Bob", "Cyr", "Dan", "Eve", "Fil", "Gus", "Hugo"), 1)}
ADV = "00000201"


def lien11(renc, a, b, ida, idb, ca, cb):
    return (f"renc_id={renc}&is_retour=0&phase=1&res_1=&res_2=&equip_1={a.replace(' ', '+')}&equip_2={b.replace(' ', '+')}"
            f"&equip_id1={ida}&equip_id2={idb}&clubnum_1={ca}&clubnum_2={cb}")


def tour11(k, jour, a, b, sa, sb, renc, ida, idb, ca=NUMERO, cb=ADV, heure="14:00"):
    return {"libelle": f"Poule 7 - tour n°{k} du {jour}", "equa": a, "equb": b, "scorea": sa, "scoreb": sb,
            "lien": lien11(renc, a, b, ida, idb, ca, cb), "dateprevue": jour, "datereelle": jour, "heurereelle": heure}


def equipe11(ident, lib, div, d1, cx, epreuve="FED_Championnat de France par Equipes Masculin"):
    return {"idequipe": ident, "libequipe": lib, "libdivision": div, "liendivision": f"cx_poule={cx}&D1={d1}&organisme_pere=1",
            "idepr": "1", "libepr": epreuve}


faux_fftt.equipes[NUMERO] = [equipe11("101", "CLUB TEST 1 - Phase 1", "L99_REGIONALE 3 1ère phase Poule 7", "901", "7001"),
                             equipe11("102", "CLUB TEST 2 - Phase 1", "D99_D2 Phase 1 Poule 1", "902", "7002"),
                             equipe11("103", "CLUB TEST 2 A - Phase 1", "cnv d99 2028 tab A +40 Poule 1", "903", "7003",
                                      "FED_Coupe Nationale Vétérans"),
                             equipe11("104", "CLUB TEST 3 - Phase 2", "D99_D3 Phase 2 Poule 2", "904", "7004")]
T1 = [tour11(1, "20/09/2028", "CLUB TEST 1", "ADV A 1", "9", "5", "5001", "101", "201"),
      tour11(1, "20/09/2028", "ADV B 1", "ADV C 1", "7", "7", "5002", "202", "203", ADV, ADV),
      tour11(2, "04/10/2028", "ADV B 1", "CLUB TEST 1", "6", "8", "5003", "202", "101", ADV, NUMERO),
      tour11(3, "25/10/2028", "CLUB TEST 1", "ADV C 1", "", "", "5004", "101", "203", heure="15:00"),
      tour11(4, "08/11/2028", "ADV A 1", "CLUB TEST 1", "", "", "5005", "201", "101", ADV, NUMERO)]
faux_fftt.poules[("901", "7001")] = {"tour": T1, "classement": [
    {"poule": "7", "clt": str(i + 1), "equipe": nom_, "joue": "2", "pts": str(7 - i), "numero": num_, "idequipe": id_,
     "vic": "2", "def": "0", "nul": "0", "pf": "0", "pg": "17", "pp": "11"}
    for i, (nom_, num_, id_) in enumerate((("CLUB TEST 1", NUMERO, "101"), ("ADV B 1", ADV, "202"), ("ADV C 1", ADV, "203"),
                                           ("ADV A 1", ADV, "201")))]}
faux_fftt.poules[("902", "7002")] = {"tour": [
    tour11(1, "20/09/2028", "CLUB TEST 2", "ADV D 2", "7", "7", "6001", "102", "204"),
    tour11(2, "04/10/2028", "ADV E 2", "CLUB TEST 2", "10", "4", "6003", "205", "102", ADV, NUMERO),
    tour11(3, "25/10/2028", "CLUB TEST 2", "ADV E 2", "", "", "6004", "102", "205")]}
faux_fftt.poules[("904", "7004")] = {"tour": [tour11(1, "10/02/2028", "CLUB TEST 3", "ADV F 3", "8", "6", "8001", "104", "206")]}


def feuille11(a, b, sa, sb, gauche, droite):
    return ([("resultat", {"equa": a, "equb": b, "resa": sa, "resb": sb})]
            + [("joueur", {"xja": ja_, "xca": "M 1500pts", "xjb": jb_, "xcb": "M 900pts"}) for ja_, jb_ in zip(gauche, droite)]
            + [("partie", {"ja": gauche[0], "scorea": "1", "jb": droite[0], "scoreb": "-", "detail": "05 -08 09 07"}),
               ("partie", {"ja": f"{gauche[0]} et {gauche[1]}", "scorea": "-", "jb": f"{droite[0]} et {droite[1]}", "scoreb": "1",
                           "detail": "-05 -04 -03"})])


def nom11(i):
    return f"ONZE {('Ana', 'Bob', 'Cyr', 'Dan', 'Eve', 'Fil', 'Gus', 'Hugo')[i - 1]}"


ADVS = [f"ADVERSE Joueur{i}" for i in range(1, 5)]
faux_fftt.feuilles["5001"] = feuille11("CLUB TEST 1", "ADV A 1", "9", "5", [nom11(i) for i in (1, 2, 3, 4)], ADVS)
faux_fftt.feuilles["5003"] = feuille11("CLUB TEST 1", "ADV B 1", "8", "6", [nom11(i) for i in (1, 2, 3, 5)], ADVS)
faux_fftt.feuilles["6001"] = feuille11("ADV D 2", "CLUB TEST 2", "7", "7", ADVS, [nom11(i) for i in (5, 6, 7, 8)])
faux_fftt.feuilles["6003"] = feuille11("ADV E 2", "CLUB TEST 2", "10", "4", ADVS, [nom11(i) for i in (6, 7, 8)] + ["INCONNU Zed"])
faux_fftt.salles[ADV] = {"numero": ADV, "nom": "ADV", "nomsalle": "Gymnase Test", "adressesalle1": "1 rue du Test",
                         "codepsalle": "71000", "villesalle": "Testville", "nomcor": "CORRESPONDANT", "mailcor": "cor@test.fr"}
# Équipe 2 de la phase précédente (2027-2028, phase 2) : capitaine et effectif repris
sql("INSERT INTO equipes (club_id, saison, phase, championnat, numero, nom, nb_joueurs, capitaine_id, maj_le) "
    "VALUES (1, '2027-2028', 2, 'masculin', 2, 'Ancienne 2', 4, ?, '2028-01-01T00:00:00Z')", (U["ent"]["id"],))
ANC2 = sql("SELECT id FROM equipes WHERE saison = '2027-2028' AND phase = 2 AND numero = 2")[0][0]
for i in (5, 6, 7, 8):
    sql("INSERT INTO equipe_joueurs (equipe_id, joueur_id, titulaire) VALUES (?, ?, 1)", (ANC2, P[i]))


def synchro(simulation=True, qui="bur"):
    return post("/championnat/fftt", tok(qui), params={"simulation": str(simulation).lower()})


def eq11(numero):
    return sql("SELECT id FROM equipes WHERE club_id = 1 AND saison = ? AND phase = 1 AND numero = ? AND championnat = 'masculin'",
               (S11, numero))[0][0]


def renc11(numero, k):
    return sql("SELECT id FROM rencontres WHERE equipe_id = ? AND journee = ?", (eq11(numero), k))[0][0]


with TestClient(api.app) as anon:
    # --- Synchronisation : aperçu, droits, application, idempotence
    for qui in ("mem", "ent"):
        ok(synchro(qui=qui).status_code == 403, f"{qui} : synchronisation réservée au bureau")
    r = synchro()
    s_ = r.json()
    ok(r.status_code == 200 and s_["simulation"] is True and s_["saison"] == S11
       and [(e["equipe"], e["division"], e["poule"], e["nouvelle"]) for e in s_["equipes"]]
       == [("Club Test 1", "R3", "7", True), ("Club Test 2", "D2", "1", True)]
       and len(s_["nouvelles"]) == 7 and s_["modifiees"] == [] and s_["autres"] == ["CLUB TEST 2 A (Coupe Nationale Vétérans)"]
       and s_["ecartees"] == ["CLUB TEST 3"] and "changees" not in s_, f"aperçu : équipes, 7 rencontres, autres écartées {r.text}")
    ok(sql("SELECT COUNT(*) FROM equipes WHERE saison = ?", (S11,)) == [(0,)], "aperçu : rien d'écrit")
    r = synchro(False)
    ok(r.status_code == 200 and r.json()["simulation"] is False and len(r.json()["nouvelles"]) == 7, f"synchronisation appliquée {r.text}")
    ok(sql("SELECT numero, division, poule, nb_joueurs, capitaine_id FROM equipes WHERE saison = ? ORDER BY numero", (S11,))
       == [(1, "R3", "7", 4, None), (2, "D2", "1", 4, U["ent"]["id"])], "équipes créées ; capitaine repris de la phase précédente")
    ok(sorted(x[0] for x in sql("SELECT joueur_id FROM equipe_joueurs WHERE equipe_id = ?", (eq11(2),))) == sorted(P[i] for i in (5, 6, 7, 8)),
       "effectif repris de la phase précédente")
    ok(sql("SELECT journee, date, heure, domicile, adversaire, statut FROM rencontres WHERE equipe_id = ? ORDER BY journee", (eq11(1),))
       == [(1, "2028-09-20", "14:00", 1, "ADV A 1", "prevue"), (2, "2028-10-04", "14:00", 0, "ADV B 1", "prevue"),
           (3, "2028-10-25", "15:00", 1, "ADV C 1", "prevue"), (4, "2028-11-08", "14:00", 0, "ADV A 1", "prevue")],
       "calendrier : journée, date, heure, domicile et adversaire de la FFTT ; aucun score gardé")
    r = synchro(False)
    ok(r.json()["nouvelles"] == [] and r.json()["modifiees"] == [] and r.json()["inchangees"] == 7, "deuxième synchronisation : rien à faire")

    # --- Report à la FFTT : date et heure suivies, « reportée » redevient « prévue », rencontre jouée intouchée
    lier("par", P[1], "moi")
    r_, _ = compo5("bur", renc11(1, 3), [P[1], P[2], P[3], P[4]], publier=True)
    ok(r_.status_code == 200, "composition publiée pour la J3")
    sql("UPDATE rencontres SET statut = 'reportee' WHERE id = ?", (renc11(1, 4),))
    sql("UPDATE rencontres SET statut = 'jouee', score_pour = 1, score_contre = 13 WHERE id = ?", (renc11(1, 1),))
    T1[3].update(datereelle="26/10/2028", heurereelle="16:00")
    T1[4].update(datereelle="15/11/2028")
    T1[0].update(equb="ADV A 1 RENOMMEE")
    oublier_fftt()
    s_ = synchro(False).json()
    ok([(m["journee"], m["date"], m["heure"]) for m in s_["modifiees"]] == [(3, "2028-10-26", "16:00"), (4, "2028-11-15", "14:00")],
       f"report : nouvelles date et heure {s_['modifiees']}")
    ok(sql("SELECT statut, date FROM rencontres WHERE id = ?", (renc11(1, 4),)) == [("prevue", "2028-11-15")]
       and sql("SELECT adversaire, score_pour FROM rencontres WHERE id = ?", (renc11(1, 1),)) == [("ADV A 1", 1)],
       "reportée : de nouveau prévue ; rencontre jouée jamais modifiée")
    T1[0].update(equb="ADV A 1")
    sql("UPDATE rencontres SET statut = 'prevue', score_pour = NULL, score_contre = NULL WHERE id = ?", (renc11(1, 1),))

    # --- Avant la tâche du jour : rien en cache pour les classements et feuilles
    v_ = get("/championnat", tok("mem"), params={"saison": S11, "phase": 1}).json()
    e1_ = next(e for e in v_["equipes"] if e["numero"] == 1)
    ok(e1_["fftt"] is None and e1_["bilan"]["victoires"] == 2 and e1_["derniere"]["officiel"] is True
       and (e1_["derniere"]["score_pour"], e1_["derniere"]["score_contre"]) == (8, 6),
       f"résultats officiels du cache (calendrier lu à la synchronisation), sans classement encore {e1_}")
    faux_fftt.vider()
    get(f"/equipes/{eq11(1)}", tok("mem"))
    get(f"/rencontres/{renc11(1, 2)}", tok("mem"))
    ok(set(faux_fftt.flux()) <= {"xml_licence_b"}, f"écrans : aucun appel des flux du championnat (cache seul) {faux_fftt.flux()}")
    for passage in (4, 0):
        faux_fftt.vider()
        get(f"/rencontres/{renc11(1, 3)}/candidats", tok("bur"))
        ok(faux_fftt.flux().count("xml_chp_renc") == passage, "composition : les 4 feuilles qui manquent sont lues, une seule fois")
    sql("DELETE FROM fftt_cache WHERE cle LIKE 'xml_chp_renc%'")

    # --- Tâche quotidienne : synchronisation, convoqués prévenus, cache rempli (classements, feuilles)
    T1[3].update(heurereelle="17:00")
    oublier_fftt()
    faux_fftt.vider()
    r = tache(TASKS)
    ch_ = r.json()["fftt_championnat"]
    ok(r.status_code == 200 and ch_ == {"equipes": 2, "rencontres": 1, "prevenus": 1, "feuilles": 4},
       f"tâche : heure changée, convoqué (compte rattaché) prévenu, 4 feuilles du club en cache {r.text}")
    ok(sorted(p_["renc_id"] for s, p_ in faux_fftt.appels if s == "xml_chp_renc") == ["5001", "5003", "6001", "6003"],
       "feuilles : seulement les rencontres jouées du club, paramètres pris dans le calendrier")
    ok(sql("SELECT heure FROM rencontres WHERE id = ?", (renc11(1, 3),)) == [("17:00",)], "tâche : heure suivie")

    # --- Vue d'ensemble, équipe, rencontre : résultat officiel, classement de poule, salle de l'adversaire
    v_ = get("/championnat", tok("mem"), params={"saison": S11, "phase": 1}).json()
    e1_ = next(e for e in v_["equipes"] if e["numero"] == 1)
    ok(e1_["fftt"] == {"cle": "101-7001", "rang": 1, "pts": 7, "ga": 6, "egalite": 0, "regle": None, "equipes": 4}, f"place dans la poule {e1_['fftt']}")
    q_ = get(f"/equipes/{eq11(1)}", tok("mem")).json()
    ok(q_["fftt"]["cle"] == "101-7001" and [c["rang"] for c in q_["fftt"]["classement"]] == [1, 2, 3, 4]
       and [c["club"] for c in q_["fftt"]["classement"]] == [True, False, False, False]
       and all("numero" not in c and "idequipe" not in c for c in q_["fftt"]["classement"])
       and [x["officiel"] for x in q_["rencontres"]] == [True, True, False, False], f"équipe : classement FFTT {q_['fftt']}")
    sql("UPDATE rencontres SET statut = 'jouee', score_pour = 7, score_contre = 7 WHERE id = ?", (renc11(1, 1),))
    d_ = get(f"/rencontres/{renc11(1, 1)}", tok("mem")).json()
    ok((d_["score_pour"], d_["score_contre"], d_["resultat"], d_["officiel"]) == (9, 5, "victoire", True)
       and d_["fftt"] == {"equipe": "101-7001", "rencontre": "5001", "feuille": True},
       f"résultat du capitaine remplacé par le résultat officiel {d_['fftt']}")
    sql("UPDATE rencontres SET statut = 'prevue', score_pour = NULL, score_contre = NULL WHERE id = ?", (renc11(1, 1),))
    d_ = get(f"/rencontres/{renc11(1, 4)}", tok("mem"))
    ok(d_.json()["salle"] == {"nom": "Gymnase Test", "adresse": "1 rue du Test, 71000 Testville", "lat": None, "lon": None, "km": None}
       and "CORRESPONDANT" not in d_.text and "cor@test.fr" not in d_.text, f"déplacement : salle de l'adversaire {d_.json()['salle']}")
    ok(all("CORRESPONDANT" not in c[0] for c in sql("SELECT contenu FROM fftt_cache")), "cache : jamais le correspondant")
    ok(get(f"/rencontres/{renc11(1, 3)}", tok("mem")).json()["salle"] is None, "à domicile : pas de salle de la FFTT")

    # --- Contrôles sur les feuilles officielles (aucune composition saisie pour les J1 et J2)
    rid23 = renc11(2, 3)
    cand_ = {c["joueur_id"]: c for c in get(f"/rencontres/{rid23}/candidats", tok("bur")).json()["joueurs"]}
    ok(cand_[P[1]]["brule_en"] == 1 and [(m["journee"], m["numero"], m["type"]) for m in cand_[P[1]]["matchs"]]
       == [(1, 1, "feuille"), (2, 1, "feuille")] and cand_[P[5]]["brule_en"] == 2, "brûlage d'après les feuilles officielles")
    r = post(f"/rencontres/{rid23}/controle", tok("bur"), json={"joueurs": [P[1], P[6], P[7], P[8]]})
    ok(("brulage", P[1]) in codes_api(r), f"brûlé en équipe 1 : alerte pour l'équipe 2 {r.text[:300]}")
    req("PUT", "/admin/fftt", tok("chef"), json={"coupe": True})
    r = post(f"/rencontres/{rid23}/controle", tok("bur"), json={"joueurs": [P[1], P[6], P[7], P[8]]})
    ok(("brulage", P[1]) not in codes_api(r), "FFTT coupée : plus de feuille, plus d'alerte")
    v_ = get("/championnat", tok("mem"), params={"saison": S11, "phase": 1}).json()
    ok(next(e for e in v_["equipes"] if e["numero"] == 1)["fftt"] is None, "FFTT coupée : plus de classement")
    req("PUT", "/admin/fftt", tok("chef"), json={"coupe": False})
    faux_fftt.vider()
    tache(TASKS)

    # --- Suggestion de composition
    rid13 = renc11(1, 3)
    ok(get(f"/rencontres/{rid13}/suggestion", tok("mem")).status_code == 403, "suggestion : capitaine ou bureau")
    r = get(f"/rencontres/{rid13}/suggestion", tok("bur"))
    ok(r.status_code == 200 and r.json()["joueurs"] == [P[1], P[2], P[3], P[4]] and isinstance(r.json()["alertes"], list),
       f"joueurs qui ont joué dans l'équipe, par points ; ceux de l'équipe 2 restent en 2 {r.json()['joueurs']}")
    req("PUT", "/dispos", tok("bur"), json={"saison": S11, "phase": 1, "joueur_id": P[2], "journee": 3, "statut": "indispo"})
    s1_ = get(f"/rencontres/{rid13}/suggestion", tok("bur")).json()["joueurs"]
    ok(len(s1_) == 4 and {P[1], P[3], P[4]} <= set(s1_) and not {P[2], P[5], P[6], P[7], P[8]} & set(s1_),
       f"indisponible remplacé par un joueur sans équipe, sans dégarnir l'équipe 2 {s1_}")
    s2_ = get(f"/rencontres/{rid23}/suggestion", tok("bur")).json()["joueurs"]
    ok(s2_ == [P[5], P[6], P[7], P[8]], f"équipe 2 : sa dernière feuille et son effectif, sans les joueurs de la composition de l'équipe 1 {s2_}")
    compo5("bur", rid23, [P[6], P[7], P[8], P[4]])
    s1_ = get(f"/rencontres/{rid13}/suggestion", tok("bur")).json()["joueurs"]
    ok(len(s1_) == 4 and {P[1], P[3], P[5]} <= set(s1_) and not {P[2], P[4], P[6], P[7], P[8]} & set(s1_),
       f"composition déjà faite de l'équipe 2 gardée {s1_}")
    ok(sql("SELECT COUNT(*) FROM compositions WHERE rencontre_id = ?", (rid23,)) == [(4,)]
       and [x[0] for x in sql("SELECT joueur_id FROM compositions WHERE rencontre_id = ? ORDER BY position", (rid13,))]
       == [P[1], P[2], P[3], P[4]], "suggestion : rien d'enregistré")

    # --- Pages publiques des équipes
    faux_fftt.vider()
    r = anon.get("/public/equipes")
    pe_ = r.json()
    ok(r.status_code == 200 and pe_["source"] == "FFTT" and pe_["club"] == "Club Test"
       and [(e["libelle"], e["championnat"], e["rang"]) for e in pe_["equipes"]][:2] == [("CLUB TEST 1", "masculin", 1),
                                                                                           ("CLUB TEST 2", "masculin", None)]
       and pe_["equipes"][-1]["epreuve"] == "Coupe Nationale Vétérans", f"équipes du club, championnat d'abord {r.text[:400]}")
    ok(ADV not in r.text and NUMERO not in r.text, "liste publique : aucun numéro de club")
    r = anon.get("/public/equipes/101-7001")
    po_ = r.json()
    ok(r.status_code == 200 and [c["club"] for c in po_["classement"]] == [True, False, False, False]
       and [(x["journee"], x["id"], x["club"]) for x in po_["rencontres"]]
       == [(1, "5001", "a"), (1, None, None), (2, "5003", "b"), (3, None, "a"), (4, None, "b")]
       and po_["rencontres"][1]["score_a"] == 7 and po_["rencontres"][3]["score_a"] is None, f"poule publique {r.text[:400]}")
    ok(ADV not in r.text and "clubnum" not in r.text, "poule publique : ni numéro de club ni paramètres d'appel")
    faux_fftt.vider()
    r = anon.get("/public/equipes/101-7001/rencontres/5003")
    fe_ = r.json()
    ok(r.status_code == 200 and (fe_["a"], fe_["b"], fe_["score_a"], fe_["score_b"], fe_["journee"]) == ("CLUB TEST 1", "ADV B 1", 8, 6, 2)
       and fe_["joueurs"][0] == {"a": "Ana ONZE", "a_points": 1500, "b": "Joueur1 ADVERSE", "b_points": 900}
       and fe_["parties"][0] == {"a": "Ana ONZE", "b": "Joueur1 ADVERSE", "vainqueur": "a", "manches": ["11-5", "8-11", "11-9", "11-7"]}
       and {k: fe_["parties"][1][k] for k in ("a", "b", "vainqueur")}
       == {"a": "Ana ONZE et Bob ONZE", "b": "Joueur1 ADVERSE et Joueur2 ADVERSE", "vainqueur": "b"}
       and fe_["source"] == "FFTT", f"feuille publique {r.text[:400]}")
    ok(not re.search(r"(?<!\d)79\d{5}(?!\d)", r.text), "feuille publique : aucun numéro de licence")
    for chemin, statut in (("/public/equipes/999-1", 404), ("/public/equipes/abc", 422), ("/public/equipes/101-7001/rencontres/5002", 404),
                           ("/public/equipes/101-7001/rencontres/5004", 404), ("/public/equipes/101-7001/rencontres/x", 422)):
        faux_fftt.vider()
        ok(anon.get(chemin).status_code == statut and not [a for a in faux_fftt.appels if a[0] == "xml_chp_renc"],
           f"{chemin} : {statut}, aucune feuille demandée")
    req("PUT", "/admin/fftt", tok("chef"), json={"coupe": True})
    ok(anon.get("/public/equipes").status_code == 503 and anon.get("/public/equipes/101-7001").status_code == 503,
       "coupé : pages publiques des équipes indisponibles")
    req("PUT", "/admin/fftt", tok("chef"), json={"coupe": False})

    # --- Usages internes (FFTT_INTERNE=1, à l'accord de la FFTT) : étranger, muté, grades ; jamais publiés
    lic5, lic6, lic7 = (sql("SELECT licence FROM joueurs WHERE id = ?", (P[i],))[0][0] for i in (5, 6, 7))
    faux_fftt.licences[lic5].update(natio="E", mutation="15/06/2028")
    faux_fftt.licences[lic7].update(natio="E", mutation="10/06/2027")
    faux_fftt.licences[lic6].update(natio="C", arb="AR", ja="JA1")
    oublier_fftt()
    st_ = {x["joueur_id"]: x for x in get("/championnat/joueurs", tok("bur")).json()}
    ok(st_[P[5]]["etranger"] is False and st_[P[5]]["fftt"] is False, "sans FFTT_INTERNE : statuts du bureau")
    ok(all(m not in c[0] for c in sql("SELECT contenu FROM fftt_cache") for m in ('"natio"', '"mutation"', '"arb"')),
       "sans FFTT_INTERNE : nationalité, mutation et grades jamais gardés")
    os.environ["FFTT_INTERNE"] = "1"
    try:
        ok(fftt.saison_mutation("15/06/2028") == "2028-2029" and fftt.saison_mutation("20/09/2028") == "2028-2029"
           and fftt.saison_mutation("10/04/2029") == "2028-2029" and fftt.saison_mutation("") is None, "saison de mutation")
        st_ = {x["joueur_id"]: x for x in get("/championnat/joueurs", tok("bur")).json()}
        ok((st_[P[5]]["etranger"], st_[P[5]]["mute"], st_[P[5]]["fftt"]) == (True, True, True)
           and (st_[P[7]]["etranger"], st_[P[7]]["mute"]) == (True, False) and st_[P[6]]["etranger"] is False,
           "étranger (hors UE) et muté de la saison d'après la FFTT")
        ok(req("PATCH", f"/championnat/joueurs/{P[5]}", tok("bur"), json={"etranger": False}).status_code == 409
           and req("PATCH", f"/championnat/joueurs/{P[5]}", tok("bur"), json={"mutation_exceptionnelle": True}).status_code == 200,
           "étranger et muté tenus par la FFTT ; mutation exceptionnelle toujours du bureau")
        r = post(f"/rencontres/{rid23}/controle", tok("bur"), json={"joueurs": [P[5], P[7], P[8], P[4]]})
        ok(("etrangers", None) in codes_api(r), "deux étrangers d'après la FFTT : alerte")
        of_ = get("/officiels", tok("bur")).json()
        ok({(o["joueur_id"], o["grade"], o["fftt"], o["id"]) for o in of_ if o["joueur_id"] == P[6]}
           == {(P[6], "AR", True, None), (P[6], "JA1", True, None)} and get("/officiels", tok("mem")).status_code == 403,
           "officiels : grades de la FFTT, pour le bureau seulement")
        ok(req("PATCH", f"/rencontres/{renc11(1, 3)}", tok("bur"), json={"juge_arbitre_id": P[6], "prevenir": False}).status_code == 200,
           "juge-arbitre désigné d'après son grade FFTT")
        for chemin in ("/public/joueurs", "/public/equipes", "/public/equipes/101-7001/rencontres/5003"):
            t_ = anon.get(chemin).text
            ok(all(m not in t_ for m in ("etranger", "mute_saison", "JA1", "interne", "natio", "2028-2029")),
               f"{chemin} : aucun usage interne publié")
        ok(get("/admin/fftt", tok("chef")).json()["interne"] is True, "état : usages internes signalés")
    finally:
        os.environ.pop("FFTT_INTERNE")
    st_ = {x["joueur_id"]: x for x in get("/championnat/joueurs", tok("bur")).json()}
    ok(st_[P[5]]["etranger"] is False and st_[P[5]]["fftt"] is False, "FFTT_INTERNE retiré : statuts du bureau")
    ok(req("PATCH", f"/rencontres/{renc11(1, 3)}", tok("bur"), json={"juge_arbitre_id": None}).status_code == 200,
       "désignation retirée")

    # --- Pause après une panne : plus d'appel pendant REPOS, le cache reste servi
    smartping.REPOS = 60
    try:
        oublier_fftt()
        faux_fftt.vider()
        faux_fftt.pannes.add("xml_equipe")
        ok(anon.get("/public/equipes").status_code == 503 and len(faux_fftt.appels) == 2, "panne : une relance, puis indisponible")
        ok(indispo(smartping.lire, "xml_licence_b", club=NUMERO) == smartping.HORS_SERVICE and len(faux_fftt.appels) == 2,
           "pendant la pause : aucun appel")
    finally:
        smartping.REPOS = 0
        smartping._etat["repos"] = 0.0
        faux_fftt.vider()
    faux_fftt.equipes.clear()
    oublier_fftt()
    r = tache(TASKS)
    ok(r.status_code == 200 and r.json()["fftt_championnat"]["equipes"] == 0, f"plus d'équipe à la FFTT : rien de supprimé {r.text}")
    ok(sql("SELECT COUNT(*) FROM equipes WHERE saison = ?", (S11,)) == [(2,)], "équipes de l'app gardées")
    ok(sql("SELECT COUNT(*) FROM rencontres WHERE score_pour IS NOT NULL AND equipe_id IN (SELECT id FROM equipes WHERE saison = ?)",
           (S11,)) == [(0,)], "fin : aucun score de la FFTT gardé en base")


# =====================================================================
# AL. Lot 12 : critérium fédéral d'après la FFTT (fausse API) : lecture des flux, repères de la saison (divisions du
#     club parmi celles du comité, de la ligue, de la zone et du national), pages publiques (parcours, tour), fiche,
#     accueil lu dans le cache, tâche quotidienne (parcours seulement les jours utiles, agenda, résultats, rappel de la
#     veille), coupure. Club, divisions et joueurs inventés ; saison 2029-2030.
# =====================================================================
import criterium as crit  # noqa: E402

securite.reinitialiser_limite()
faux_fftt.vider()
oublier_fftt()
sql("DELETE FROM reglages WHERE cle = 'criterium'")
H12 = [datetime(2029, 11, 20, 10, 0, tzinfo=PARIS)]
entrainements.maintenant = lambda: H12[0]

# --- Lecture des flux
ok(crit.codes("02710041") == [("D", "D71"), ("L", "L02"), ("Z", "Z05"), ("F", "FEDE")] and crit.codes("30971234")[2] == ("Z", "Z07"),
   "organismes d'après le numéro d'affiliation")
ok([crit.division_de(x) for x in ("D71_SENIORS M 71 D1 (M,F)", "Z05_N2_Seniors Messieurs (M)", "L02_Moins 15 R2 BO (M,F)",
                                  "D71_BENJ. POUSSINS 71 D1 (M,F)", "FED_N1_Juniors Garçons A (M)")]
   == ["Seniors M D1", "N2 Seniors Messieurs", "Moins 15 R2 BO", "Benj. Poussins D1", "N1 Juniors Garçons A"],
   "libellés des divisions")
ok(crit.tour_de({"libelle": "T2 Gr1", "lien": "epr=1&res_division=2&cx_tableau=258148", "date": "14/11/2026"})
   == {"tableau": "258148", "tour": 2, "groupe": "1", "date": "2026-11-14"}
   and crit.tour_de({"libelle": "T2", "lien": "cx_tableau=x"}) is None and crit.tour_de({"libelle": "Finale", "lien": "cx_tableau=1"}) is None,
   "tableau d'une division : tour, groupe, date")
ok(crit.ligne_de({"rang": "999", "points": "100E", "clt": "1348"})["rang"] is None
   and crit.ligne_de({"rang": "4", "points": "50E"})["points"] == 50, "non classé (999) ; points du critérium")
lu_ = smartping._lire(xml_fftt("classement", [{"rang": "1", "nom": "A", "licence": "7100000", "club": "X"}]), "xml_result_indiv")
ok(lu_ == [{"rang": "1", "nom": "A", "club": "X", "_": "classement"}], "classement : champs gardés (jamais de licence)")


# --- Club inventé : trois licenciés au critérium, divisions du comité (D00), de la ligue (L00), de la zone et du national
def joueur12(prenom, sexe):
    lic = f"78{len(faux_fftt.licences):05}"
    conn_ = database.get_db_connection()
    try:
        jid = database.insert(conn_.cursor(), "INSERT INTO joueurs (club_id, licence, nom, prenom, points, sexe, categorie, "
                              "type_licence, actif) VALUES (1, ?, 'CRIT', ?, NULL, ?, 'S', 'competition', 1)", (lic, prenom, sexe))
        conn_.commit()
    finally:
        conn_.close()
    licence_fftt(lic, "CRIT", prenom, 1000, sexe=sexe)
    return jid, lic


J12 = {n: joueur12(n, x) for n, x in (("Ana", "F"), ("Bob", "M"), ("Cyr", "M"))}
lier("mem", J12["Ana"][0], "enfant")
faux_fftt.salles[NUMERO] = {"numero": NUMERO, "nom": "CLUB TEST"}
faux_fftt.organismes[:] = [{"libelle": "AUTRE", "id": "99", "code": "D99"}, {"libelle": "COMITE", "id": "75", "code": "D00"},
                           {"libelle": "LIGUE", "id": "10", "code": "L00"}, {"libelle": "ZONE 7", "id": "2", "code": "Z07"},
                           {"libelle": "FFTT", "id": "1", "code": "FEDE"}]
faux_fftt.epreuves["75"] = [{"idepreuve": "256", "libelle": "Criterium federal", "typepreuve": "C"},
                            {"idepreuve": "500", "libelle": "FED_Critérium Fédéral", "typepreuve": "C"},
                            {"idepreuve": "400", "libelle": "FED_Critérium Fédéral", "typepreuve": "C"},
                            {"idepreuve": "900", "libelle": "FED_Challenge Bernard Jeu", "typepreuve": "I"}]
faux_fftt.divisions[("75", "500")] = [{"iddivision": "601", "libelle": "D00_SENIORS M 00 D1 (M,F)"},
                                      {"iddivision": "602", "libelle": "D00_SENIORS M 00 D2 (M,F)"},
                                      {"iddivision": "abc", "libelle": "illisible"}]
faux_fftt.divisions[("10", "500")] = [{"iddivision": "611", "libelle": "L00_Elite Reg Senior R1 (M,F)"}]
faux_fftt.divisions[("2", "500")] = [{"iddivision": "621", "libelle": "Z07_N2_Seniors Messieurs (M)"}]
faux_fftt.divisions[("1", "500")] = [{"iddivision": "631", "libelle": "FED_N1_Seniors Messieurs A (M)"}]


def tours12(div, jours):
    return [{"libelle": f"T{k} Gr1", "lien": f"epr=500&res_division={div}&cx_tableau={div}{k}", "date": j}
            for k, j in sorted(jours.items(), reverse=True)]


def cl12(*lignes):
    return [{"rang": r, "nom": n, "prenom": p, "clt": "1200", "club": c, "points": f"{pts}E"} for r, n, p, c, pts in lignes]


JD = {1: "13/10/2029", 2: "17/11/2029", 3: "26/01/2030", 4: "06/04/2030"}
JL = {1: "14/10/2029", 2: "18/11/2029", 3: "27/01/2030", 4: "07/04/2030"}
faux_fftt.indiv["601"] = {"tours": tours12("601", JD), "tableaux": {
    "6011": {"classement": cl12(("1", "ADV", "One", "CLUB ADV", 100), ("2", "CRIT", "Ana", "CLUB TEST", 80),
                                ("3", "CRIT", "Bob", "Club Test", 65), ("999", "ADV", "Two", "CLUB ADV", 0))},
    "6012": {"classement": cl12(("1", "CRIT", "Ana", "CLUB TEST", 100), ("2", "ADV", "One", "CLUB ADV", 80),
                                ("3", "CRIT", "Cyr", "CLUB TEST", 65), ("4", "ADV", "Three", "CLUB ADV", 50)),
             "partie": [{"libelle": "Finale", "vain": "CRIT Ana", "perd": "ADV One", "forfait": ""},
                        {"libelle": "Places 3/4", "vain": "CRIT Cyr", "perd": "ADV Three", "forfait": "(F)"},
                        {"libelle": "Places 5/6", "vain": "ADV One", "perd": "ADV Three", "forfait": ""}]}}}
faux_fftt.indiv["602"] = {"tours": tours12("602", JD), "tableaux": {"6021": {"classement": cl12(("1", "ADV", "Four", "CLUB ADV", 100))}}}
faux_fftt.indiv["611"] = {"tours": tours12("611", JL), "tableaux": {
    "6111": {"classement": cl12(("1", "ADV", "Five", "CLUB ADV", 100))},
    "6112": {"classement": cl12(("1", "ADV", "Six", "CLUB ADV", 100), ("2", "CRIT", "Bob", "CLUB TEST", 80))}}}
faux_fftt.indiv["621"] = {"tours": tours12("621", JD), "tableaux": {}}


def evt12(tour):
    return sql("SELECT id, date, heure, lieu, description, auteur_id FROM evenements WHERE type = 'criterium' AND titre = ?",
               (crit.EVENEMENT.format(tour),))


with TestClient(api.app) as anon:
    appareil("mem", "crit-mem")
    # --- Première lecture de la saison : repères, sans nom ni résultat
    r = anon.get("/public/criterium")
    cr_ = r.json()
    rep_ = json.loads(sql("SELECT valeur FROM reglages WHERE cle = 'criterium'")[0][0])
    ok(r.status_code == 200 and rep_["epreuve"] == "500" and rep_["club"] == "CLUB TEST"
       and [(d["niveau"], d["id"], d["libelle"]) for d in rep_["divisions"]] == [("L", "611", "Elite Reg Senior R1"), ("D", "601", "Seniors M D1")]
       and rep_["calendrier"] == {"1": "2029-10-13", "2": "2029-11-17", "3": "2030-01-26", "4": "2030-04-06"},
       f"repères : épreuve la plus récente, divisions du club (ligue d'abord), calendrier du comité {rep_}")
    ok(all(m not in json.dumps(rep_) for m in ("CRIT", "Ana", "ADV", "100")), "repères : aucun nom, aucun résultat")
    ok(sorted(p_["res_division"] for s, p_ in faux_fftt.appels if s == "xml_result_indiv" and p_["action"] == "poule") == ["601", "611"]
       and "99" not in [p_.get("organisme") for _, p_ in faux_fftt.appels], "tableaux lus des seules divisions du club")
    ok([(j["prenom"], [(t["tour"], t["division"], t["niveau"], t["rang"], t["points"], t["tableau"]) for t in j["tours"]]) for j in cr_["joueurs"]]
       == [("Bob", [(1, "Seniors M D1", "Comité", 3, 65, "6011"), (2, "Elite Reg Senior R1", "Ligue", 2, 80, "6112")]),
           ("Ana", [(1, "Seniors M D1", "Comité", 2, 80, "6011"), (2, "Seniors M D1", "Comité", 1, 100, "6012")]),
           ("Cyr", [(2, "Seniors M D1", "Comité", 3, 65, "6012")])]
       and cr_["joueurs"][1]["id"] == f"9{J12['Ana'][1]}" and cr_["source"] == "FFTT" and cr_["incomplet"] is False,
       f"parcours des joueurs du club, tour par tour {r.text[:600]}")
    ok(cr_["prochain"] == {"tour": 3, "dates": [{"niveau": "Comité", "date": "2030-01-26"}, {"niveau": "Ligue", "date": "2030-01-27"}]},
       f"prochain tour {cr_['prochain']}")
    ok(not re.search(r"(?<!\d)78\d{5}(?!\d)", r.text) and "res_division" not in r.text and "ADV" not in r.text,
       "page publique : ni licence, ni paramètre d'appel, ni joueur d'un autre club")
    faux_fftt.vider()
    ok(anon.get("/public/criterium").status_code == 200 and faux_fftt.appels == [], "relu dans le cache : aucun appel")

    # --- Un tour : classement complet du groupe, parties des joueurs du club
    r = anon.get("/public/criterium/6012")
    to_ = r.json()
    ok(r.status_code == 200 and (to_["tour"], to_["groupe"], to_["date"], to_["division"], to_["niveau"]) == (2, "1", "2029-11-17", "Seniors M D1", "Comité")
       and [(x["rang"], x["prenom"], x["du_club"], x["id"] is not None) for x in to_["classement"]]
       == [(1, "Ana", True, True), (2, "One", False, False), (3, "Cyr", True, True), (4, "Three", False, False)]
       and [(p_["vainqueur"], p_["forfait"], p_["club"]) for p_ in to_["parties"]] == [("Ana CRIT", False, "vainqueur"), ("Cyr CRIT", True, "vainqueur")]
       and to_["parties"][0]["perdant"] == "One ADV", f"tour : groupe complet, parties du club seulement {r.text[:600]}")
    ok(anon.get("/public/criterium/6011").json()["classement"][3]["rang"] is None, "absent : non classé")
    for chemin, statut in (("/public/criterium/6013", 404), ("/public/criterium/6021", 404), ("/public/criterium/9999", 404),
                           ("/public/criterium/abc", 422)):
        faux_fftt.vider()
        ok(anon.get(chemin).status_code == statut and not [a for a in faux_fftt.appels if a[0] == "xml_result_indiv"],
           f"{chemin} : {statut}, aucun appel")

    # --- Fiche FFTT et accueil (cache seul)
    fi_ = anon.get(f"/public/joueurs/9{J12['Ana'][1]}").json()
    ok([(t["tour"], t["rang"], t["division"]) for t in fi_["criterium"]] == [(1, 2, "Seniors M D1"), (2, 1, "Seniors M D1")],
       f"fiche : tours du critérium {fi_.get('criterium')}")
    faux_fftt.vider()
    ac_ = get("/accueil", tok("mem")).json()["criterium"]
    ok(ac_ == {"prochain": cr_["prochain"], "dernier": {"tour": 2, "joueurs": [
        {"nom": "Bob C.", "division": "Elite Reg Senior R1", "rang": 2}, {"nom": "Ana C.", "division": "Seniors M D1", "rang": 1},
        {"nom": "Cyr C.", "division": "Seniors M D1", "rang": 3}]}} and faux_fftt.appels == [],
       f"accueil : prochain tour et places du dernier, sans appel {ac_}")

    # --- Tâche du soir : agenda (tours à venir), résultats du tour 2 au club ; une seule fois
    expo.vider()
    r = tache(TASKS)
    ok(r.status_code == 200 and r.json()["fftt_criterium"] == {"divisions": 2, "evenements": 2, "notifications": 1}, f"tâche {r.text}")
    ok(not evt12(1) and not evt12(2) and [(e[1], e[2], e[3], e[5]) for e in evt12(3)] == [("2030-01-26", "", "Selon convocation", None)]
       and "Comité : sam. 26/01 ; Ligue : dim. 27/01" in evt12(3)[0][4] and "CRIT" not in evt12(3)[0][4],
       f"agenda : tours à venir, sans nom {evt12(3)}")
    m_ = [m for m in expo.messages() if m["title"] == "Critérium fédéral : résultats du tour 2"]
    ok(m_ and {m["body"] for m in m_} == {"Bob C. 2e (Elite Reg Senior R1), Ana C. 1re (Seniors M D1), Cyr C. 3e (Seniors M D1)"}
       and "ExponentPushToken[test-crit-mem]" in {m["to"] for m in m_}
       and m_[0]["data"]["lien"] == "/public/criterium" and m_[0]["channelId"] == "championnat", f"résultats du tour {m_}")
    ok(tache(TASKS).json()["fftt_criterium"] == {"divisions": 2, "evenements": 0, "notifications": 0}, "tâche relancée : rien de plus")

    # --- Lundi : divisions reparcourues ; date de la FFTT suivie, heure et lieu du bureau gardés ; tour supprimé : pas recréé
    sql("UPDATE evenements SET heure = '09:00', lieu = 'Gymnase' WHERE id = ?", (evt12(3)[0][0],))
    ok(req("DELETE", f"/evenements/{evt12(4)[0][0]}", tok("bur")).status_code == 200, "bureau : tour 4 retiré de l'agenda")
    faux_fftt.indiv["601"]["tours"] = tours12("601", {**JD, 3: "02/02/2030"})
    oublier_fftt()
    H12[0] = datetime(2029, 11, 26, 10, 0, tzinfo=PARIS)
    faux_fftt.vider()
    r = tache(TASKS)
    ok(r.json()["fftt_criterium"]["evenements"] == 0 and "xml_division" in faux_fftt.flux() and not evt12(4)
       and [(e[1], e[2], e[3]) for e in evt12(3)] == [("2030-01-27", "09:00", "Gymnase")]
       and "Ligue : dim. 27/01 ; Comité : sam. 02/02" in evt12(3)[0][4], f"lundi : date suivie {evt12(3)} {r.text}")
    H12[0] = datetime(2029, 12, 5, 10, 0, tzinfo=PARIS)
    faux_fftt.vider()
    tache(TASKS)
    ok("xml_division" not in faux_fftt.flux() and "xml_result_indiv" not in faux_fftt.flux(),
       "mercredi hors tour : ni parcours ni appel (classements du cache)")

    # --- Veille du tour 3 : rappel aux joueurs du club (le parent d'Ana), une fois
    H12[0] = datetime(2030, 1, 26, 10, 0, tzinfo=PARIS)
    expo.vider()
    r = tache(TASKS)
    m_ = [m for m in expo.messages() if m["title"] == "Critérium fédéral, tour 3"]
    ok(r.json()["fftt_criterium"]["notifications"] == 1 and "ExponentPushToken[test-crit-mem]" in {m["to"] for m in m_}
       and {m["body"] for m in m_} == {"Dim. 27/01 (ligue), sam. 02/02 (comité). Lieu et horaire : ta convocation."}
       and {m["to"] for m in m_} <= {a[0] for a in sql("SELECT expo_token FROM appareils WHERE utilisateur_id = ?", (U["mem"]["id"],))},
       f"veille du tour : le seul parent rattaché {m_} {r.text}")
    ok(tache(TASKS).json()["fftt_criterium"]["notifications"] == 0, "rappel envoyé une seule fois")

    # --- Nouvelle saison avant le nouveau critérium : la saison passée n'est pas reprise
    H12[0] = datetime(2030, 7, 8, 10, 0, tzinfo=PARIS)
    r = anon.get("/public/criterium")
    rep_ = json.loads(sql("SELECT valeur FROM reglages WHERE cle = 'criterium'")[0][0])
    ok(r.status_code == 200 and r.json()["joueurs"] == [] and r.json()["prochain"] is None and rep_["saison"] == "2030-2031"
       and rep_["divisions"] == [] and rep_["calendrier"] == {}, f"juillet : critérium de la saison passée écarté {r.text[:300]}")
    ok(get("/accueil", tok("mem")).json()["criterium"] is None, "juillet : pas de carte à l'accueil")
    H12[0] = datetime(2030, 1, 26, 10, 0, tzinfo=PARIS)
    sql("DELETE FROM reglages WHERE cle = 'criterium'")
    ok(len(anon.get("/public/criterium").json()["joueurs"]) == 3, "saison rétablie : repères relus")

    # --- Coupé : pages indisponibles, l'accueil garde le seul calendrier
    req("PUT", "/admin/fftt", tok("chef"), json={"coupe": True})
    ok(anon.get("/public/criterium").status_code == 503 and anon.get("/public/criterium/6012").status_code == 503,
       "coupé : pages du critérium indisponibles")
    ac_ = get("/accueil", tok("mem")).json()["criterium"]
    ok(ac_["dernier"] is None and ac_["prochain"]["tour"] == 3, f"coupé : accueil sans résultat {ac_}")
    req("PUT", "/admin/fftt", tok("chef"), json={"coupe": False})
    ok(all("CRIT" not in (x[0] or "") for x in sql("SELECT description FROM evenements WHERE type = 'criterium'")),
       "fin : aucun nom ni résultat du critérium gardé en base")


# =====================================================================
# AM. Lot 13 : suites des données FFTT (fausse API) : analyse des parties, le club en chiffres, lectures groupées et
#     fraîcheur, rencontres et bilans individuels des équipes, prochain adversaire, salle et distance, brûlage, licence
#     validée dans les dossiers, points du mois (accueil, notification), actualisation, fin de l'habilitation, invité
#     de tournoi, classement général du critérium. Équipes de la section AK (saison 2028-2029), critérium de la section AL.
# =====================================================================
import suivi_fftt  # noqa: E402
from routers import fftt as rfftt  # noqa: E402

securite.reinitialiser_limite()
push.reinitialiser()
faux_fftt.vider()
faux_fftt.equipes[NUMERO] = [equipe11("101", "CLUB TEST 1 - Phase 1", "L99_REGIONALE 3 1ère phase Poule 7", "901", "7001"),
                             equipe11("102", "CLUB TEST 2 - Phase 1", "D99_D2 Phase 1 Poule 1", "902", "7002"),
                             equipe11("103", "CLUB TEST 2 A - Phase 1", "cnv d99 2028 tab A +40 Poule 1", "903", "7003",
                                      "FED_Coupe Nationale Vétérans")]
oublier_fftt()
H13 = [datetime(2028, 10, 20, 10, 0, tzinfo=PARIS)]
entrainements.maintenant = lambda: H13[0]
LIC1 = sql("SELECT licence FROM joueurs WHERE id = ?", (P[1],))[0][0]


def vieillir(heures, comme="%"):
    sql("UPDATE fftt_cache SET recu = ? WHERE cle LIKE ?", (ilya(heures), comme))


# --- Noms de la FFTT, affichés dans l'ordre de l'application
ok([fftt.prenom_nom(x) for x in ("DUPONT Jean", "LE GOFF Anne-Marie", "DUPONT-DURAND Jean Paul", "D'ALMEIDA Zoé", "DE la TOUR Jean",
                                 "ÉTIENNE Éric", "MARTIN J", "DUPONT Jean et LE GOFF Anne")]
   == ["Jean DUPONT", "Anne-Marie LE GOFF", "Jean Paul DUPONT-DURAND", "Zoé D'ALMEIDA", "Jean DE la TOUR", "Éric ÉTIENNE", "J MARTIN",
       "Jean DUPONT et Anne LE GOFF"], "« NOM Prénom » de la FFTT : affiché « Prénom NOM », doubles compris")
ok([fftt.prenom_nom(x) for x in ("DUPONT JEAN", "Jean DUPONT", "Absent Absent", "DUPONT", "")]
   == ["DUPONT JEAN", "Jean DUPONT", "Absent Absent", "DUPONT", ""] and fftt.decoupe(" DUPONT  Jean ") == ("DUPONT", "Jean"),
   "nom et prénom impossibles à distinguer : texte inchangé")

# --- Analyse des parties : classement de l'adversaire, performances, belle victoire, regroupements
ok([fftt._clt_adverse(*v) for v in (("13", "1348"), ("", "1348"), (None, "N183 - 2598"), ("0", ""), (None, "499"), ("NC",))]
   == [13, 13, 25, None, 5, None], "classement de l'adversaire : base classement, sinon centaines de ses points")
ok([fftt._perf({"victoire": v, "niveau": fftt._niveau({"forfait": f, "clt": c}, s)}) for f, v, c, s in (
    (False, True, 13, 12), (False, True, 12, 12), (False, True, 11, 12), (False, False, 11, 12), (False, False, 13, 12),
    (True, True, 13, 12), (False, True, None, 12), (False, True, 13, None))]
   == ["perf", None, None, "contre", None, None, None, None], "performance et contre-performance ; ni forfait, ni classement inconnu")
SPID_13 = [{"idpartie": str(i), "date": d, "nom": n, "classement": c, "epreuve": e, "victoire": v, "forfait": f, "coefchamp": "1"}
           for i, (d, n, c, e, v, f) in enumerate((
               ("20/09/2028", "ADV Un", "1310", "FED_Championnat", "V", "0"), ("20/09/2028", "ADV Deux", "950", "FED_Championnat", "D", "0"),
               ("04/10/2028", "Adv UN", "1310", "FED_Championnat", "D", "0"), ("14/10/2028", "ADV Trois", "1390", "FED_Critérium", "V", "0"),
               ("14/10/2028", "ADV Quatre", "1800", "FED_Critérium", "V", "1")), 1)]
VALIDES_13 = [{"idpartie": "1", "date": "20/09/2028", "advnompre": "ADV Un", "advclaof": "13", "vd": "V", "pointres": "10.5"},
              {"idpartie": "2", "date": "20/09/2028", "advnompre": "ADV Deux", "advclaof": "9", "vd": "D", "pointres": "-7"}]
o_ = fftt.licencie({**LIC_API, "apointm": "1190"})
JOUEUR_13 = {"clglob": "1200", "aclglob": "1250", "rangdep": "4", "rangreg": "30", "clnat": "1200", "clpro": "12"}
f13 = fftt.fiche(o_, JOUEUR_13, [{"saison": "Saison 2028 / 2029", "phase": "1", "point": "1180"}], VALIDES_13, SPID_13)
ok((f13["mois"], f13["saison"], f13["propose"], f13["rangs"]["mois"]) == (14.5, 54.5, 12, 50),
   "fiche : écarts du mois et de la saison, classement proposé par la FFTT, places gagnées")
ok([(p["adversaire"], p["perf"], p["validee"]) for p in f13["parties"]]
   == [("ADV Trois", "perf", False), ("ADV Quatre", None, False), ("Adv UN", None, False), ("ADV Un", "perf", True), ("ADV Deux", "contre", True)],
   f"parties : performances d'après le classement de la phase {f13['parties']}")
a13 = f13["analyse"]
ok((a13["perfs"], a13["contres"], a13["belle"]) == (2, 1, {"date": "2028-10-14", "adversaire": "Trois ADV", "clt": 13, "epreuve": "Critérium"}),
   f"analyse : performances, plus belle victoire (à classement égal, le plus de points) {a13}")
ok(a13["attente"] == {"parties": 2, "victoires": 1, "defaites": 1}
   and a13["adversaires"] == [{"nom": "Adv UN", "clt": 13, "victoires": 1, "defaites": 1}]
   and a13["epreuves"] == [{"epreuve": "Championnat", "victoires": 1, "defaites": 2}, {"epreuve": "Critérium", "victoires": 1, "defaites": 0}]
   and a13["mois"] == [{"mois": "2028-09", "victoires": 1, "defaites": 1, "points": 3.5},
                       {"mois": "2028-10", "victoires": 1, "defaites": 1, "points": None}],
   f"analyse : parties en attente, adversaires retrouvés, épreuves, mois (points des parties validées, forfait exclu) {a13}")
ok(fftt.fiche(o_, None, [], None, SPID_13)["analyse"]["attente"] is None and fftt.fiche(o_, None, [], [], [])["analyse"]["belle"] is None
   and fftt.fiche({**o_, "classe": False}, JOUEUR_13, [], [], [])["propose"] is None,
   "base classement indisponible : attente inconnue ; aucune partie ; non classé : rien de proposé")

# --- Le club en chiffres
LISTE_13 = [fftt.licencie({"idlicence": str(i), "nom": n, "prenom": "X", "sexe": s, "cat": c, "type": t, "validation": "01/09/2028",
                           "point": p, "pointm": m, "apointm": a, "initm": d})
            for i, (n, s, c, t, p, m, a, d) in enumerate((
                ("A", "M", "S", "T", "1250", "1290", "1270", "1200"), ("B", "F", "V40", "T", "900", "880", "890", "0"),
                ("C", "M", "J2", "T", "1050", "1050", "1050", "1000"), ("D", "M", "B1", "P", "500", "500", "", ""),
                ("E", "F", "V50", "A", "1190", "1200.5", "1190", "1100"), ("F", "M", "S", "T", "", "", "", "")), 1)]
c13 = fftt.chiffres(LISTE_13)
ok((c13["licencies"], c13["competition"], c13["loisir"], c13["hommes"], c13["femmes"]) == (6, 5, 1, 4, 2)
   and [(x["libelle"], x["joueurs"]) for x in c13["categories"]] == [("Poussins", 0), ("Benjamins", 1), ("Minimes", 0), ("Cadets", 0),
                                                                     ("Juniors", 1), ("Seniors", 2), ("Vétérans", 2)],
   f"effectif : type de licence, sexe, catégories {c13}")
ok([(x["clt"], x["joueurs"]) for x in c13["classements"]] == [(9, 1), (10, 1), (11, 1), (12, 1)] and (c13["moyenne"], c13["mediane"]) == (1105, 1125),
   f"joueurs par classement ; moyenne et médiane des points {c13}")
ok([(x["nom"], x["ecart"]) for x in c13["progressions"]["mois"]] == [("A", 20.0), ("E", 10.5)]
   and [(x["nom"], x["ecart"]) for x in c13["progressions"]["progression"]] == [("A", 40.0), ("E", 10.5)]
   and [(x["nom"], x["ecart"]) for x in c13["progressions"]["saison"]] == [("E", 100.5), ("A", 90.0), ("C", 50.0)]
   and all("licence" not in x for l_ in c13["progressions"].values() for x in l_), "plus fortes progressions du mois, de la phase, de la saison")
ok(fftt.chiffres([])["moyenne"] is None and fftt.chiffres([])["classements"] == [], "aucun licencié : pas de moyenne")

# --- Lectures groupées, fraîcheur
D13 = [("xml_result_equ", {"auto": "1", "D1": "901", "cx_poule": "7001"}), ("xml_result_equ", {"auto": "1", "D1": "902", "cx_poule": "7002"})]
faux_fftt.vider()
ok(smartping.lire_lot(D13, -1) == {} and not faux_fftt.appels, "budget épuisé : aucun appel, réponses absentes")
l13 = smartping.lire_lot(D13)
ok(set(l13) == {smartping.cle(s, **p_) for s, p_ in D13} and len(faux_fftt.appels) == 2, "lecture groupée : un appel par réponse manquante")
ok(smartping.lire_lot(D13) == l13 and len(faux_fftt.appels) == 2, "relue : du cache")
oublier_fftt()
faux_fftt.vider()
faux_fftt.reponses.extend([smartping._Panne("x"), smartping._Panne("x")])
ok(set(smartping.lire_lot(D13)) == {smartping.cle(D13[1][0], **D13[1][1])}, "une réponse en panne : absente, les autres servies")
faux_fftt.vider()
oublier_fftt()
faux_fftt.pannes.add("xml_result_equ")
ok(indispo(smartping.lire_lot, D13) == smartping.HORS_SERVICE and smartping.lire_lot([]) == {}, "tout en panne : indisponible")
faux_fftt.vider()
smartping.lire_lot(D13)
vieillir(7)
faux_fftt.vider()
smartping.lire(D13[0][0], **D13[0][1])
ok(not faux_fftt.appels, "7 heures : du cache pour les pages")
with smartping.renouveler():
    smartping.lire(D13[0][0], **D13[0][1])
ok(len(faux_fftt.appels) == 1, "7 heures : relu par la tâche quotidienne")
smartping.lire(D13[1][0], **D13[1][1])
ok(len(faux_fftt.appels) == 1, "tâche finie : fraîcheur habituelle")
faux_fftt.feuilles["5002"] = feuille11("ADV B 1", "ADV C 1", "7", "7", ADVS, ["CDV Un", "CDV Deux", "CDV Trois", "CDV Quatre"])
faux_fftt.feuilles["6001"].append(("partie", {"ja": ADVS[1], "scorea": "-", "jb": nom11(6), "scoreb": "1", "detail": "-05 -06 -07"}))
faux_fftt.feuilles["6001"].append(("partie", {"ja": "Absent Absent", "scorea": "-", "jb": nom11(7), "scoreb": "1", "detail": ""}))

with TestClient(api.app) as anon:
    # --- Le club en chiffres, liste et fiche publiques
    faux_fftt.licences[LIC1].update(apointm="1480", initm="1450")
    oublier_fftt()
    r = anon.get("/public/club")
    c_ = r.json()
    valides_ = [x for x in faux_fftt.licences.values() if x["validation"]]
    ok(r.status_code == 200 and c_["source"] == "FFTT" and c_["club"] == "Club Test" and RECU.fullmatch(c_["maj"])
       and c_["licencies"] == len(valides_) and c_["hommes"] + c_["femmes"] == len(valides_)
       and sum(x["joueurs"] for x in c_["classements"]) <= c_["competition"]
       and c_["progressions"]["mois"] == [{"id": f"9{LIC1}", "prenom": "Ana", "nom": "ONZE", "ecart": 20.0}],
       f"le club en chiffres {r.text[:500]}")
    ok(not re.search(rf"(?<!\d){LIC1}(?!\d)", r.text), "chiffres : aucun numéro de licence")
    pj_ = next(x for x in anon.get("/public/joueurs").json()["joueurs"] if x["id"] == f"9{LIC1}")
    ok((pj_["points"], pj_["mois"], pj_["saison"], pj_["progression"]) == (1500.0, 20.0, 50.0, 0.0), f"liste publique : écarts {pj_}")
    ok({"mois": 20.0, "saison": 50.0}.items() <= get(f"/joueurs/{P[1]}", tok("mem")).json().items()
       and next(x for x in get("/classement", tok("mem")).json()["joueurs"] if x["id"] == P[1])["mois"] == 20.0,
       "fiche et classement du club : écarts du mois et de la saison")

    # --- Équipes : rencontres de chacune ; poule relue après 3 h tant qu'un résultat du club est attendu
    e_ = anon.get("/public/equipes").json()["equipes"][0]
    ok([(x["journee"], x["id"], x["domicile"], x["adversaire"], x["score_pour"], x["score_contre"]) for x in e_["rencontres"]]
       == [(1, "5001", True, "ADV A 1", 9, 5), (2, "5003", False, "ADV B 1", 8, 6), (3, None, True, "ADV C 1", None, None),
           (4, None, False, "ADV A 1", None, None)], f"rencontres de l'équipe, vues de son côté {e_['rencontres']}")
    H13[0] = datetime(2028, 10, 27, 10, 0, tzinfo=PARIS)  # lendemain de la J3, sans résultat
    vieillir(4, "xml_result_equ%")
    faux_fftt.vider()
    anon.get("/public/equipes/101-7001")
    ok([p_.get("action") for s_, p_ in faux_fftt.appels] == [None, "classement"] and {p_["cx_poule"] for _, p_ in faux_fftt.appels} == {"7001"},
       f"résultat attendu : calendrier et classement relus après 3 h {faux_fftt.appels}")
    faux_fftt.vider()
    anon.get("/public/equipes/101-7001")
    ok(not faux_fftt.appels, "relus il y a moins de 3 h : du cache")
    H13[0] = datetime(2028, 10, 20, 10, 0, tzinfo=PARIS)
    vieillir(4, "xml_result_equ%")
    anon.get("/public/equipes/101-7001")
    ok(not faux_fftt.appels, "aucun résultat attendu : du cache")

    # --- Bilan individuel d'après les feuilles du club
    budget_, rfftt.BUDGET = rfftt.BUDGET, -1
    b_ = anon.get("/public/equipes/bilan").json()
    ok((b_["feuilles"], b_["lues"], b_["incomplet"], b_["joueurs"]) == (4, 0, True, []) and "xml_chp_renc" not in faux_fftt.flux(),
       f"feuilles pas encore lues : bilan incomplet {b_}")
    rfftt.BUDGET = budget_
    r = anon.get("/public/equipes/bilan")
    b_ = r.json()
    ok((b_["feuilles"], b_["lues"], b_["incomplet"]) == (4, 4, False)
       and [(e["cle"], e["championnat"]) for e in b_["equipes"]] == [("101-7001", "masculin"), ("102-7002", "masculin")],
       f"bilan complet : championnat seulement {r.text[:300]}")
    par_ = {x["nom"]: x for x in b_["joueurs"]}

    def ligne13(prenom):
        return tuple(par_[f"{prenom} ONZE"][k] for k in ("rencontres", "victoires", "defaites", "doubles_v", "doubles_d", "perfs"))
    ok([ligne13(x) for x in ("Ana", "Bob", "Dan", "Eve", "Fil", "Gus")] == [(2, 2, 0, 0, 2, 0), (2, 0, 0, 0, 2, 0), (1, 0, 0, 0, 0, 0), (2, 0, 1, 1, 0, 0),
                                                           (2, 1, 1, 2, 0, 1), (2, 0, 0, 1, 0, 0)],
       f"simples, doubles, performance ; partie contre un absent ignorée {b_['joueurs']}")
    ok([(e["cle"], e["rencontres"], e["defaites"]) for e in par_["Eve ONZE"]["equipes"]] == [("101-7001", 1, 0), ("102-7002", 1, 1)]
       and par_["Ana ONZE"]["id"] == f"9{LIC1}" and par_["Zed INCONNU"]["id"] is None and not any("ADV" in n for n in par_),
       "par équipe ; identifiant FFTT des licenciés ; jamais les adversaires")
    faux_fftt.vider()
    ok(anon.get("/public/equipes/bilan").json() == b_ and not faux_fftt.appels, "bilan : du cache")

    # --- Prochain adversaire : place et résultats sans appel de plus ; joueurs de ses feuilles avec FFTT_ADVERSAIRES=1
    r = anon.get("/public/equipes/101-7001/adversaire/3")
    a_ = r.json()
    ok(r.status_code == 200 and (a_["adversaire"], a_["domicile"], a_["date"], a_["heure"]) == ("ADV C 1", True, "2028-10-26", "17:00")
       and (a_["rang"]["rang"], a_["equipes"], a_["joueurs"], a_["incomplet"]) == (3, 4, None, False)
       and [(x["journee"], x["id"], x["domicile"], x["adversaire"], x["score_pour"]) for x in a_["resultats"]] == [(1, None, False, "ADV B 1", 7)]
       and not faux_fftt.appels, f"prochain adversaire {r.text[:500]}")
    ok(ADV not in r.text and "idequipe" not in r.text, "adversaire : ni numéro de club ni identifiant d'équipe")
    ok([x["id"] for x in anon.get("/public/equipes/101-7001/adversaire/4").json()["resultats"]] == ["5001"],
       "sa rencontre contre le club : feuille consultable")
    for chemin, statut in (("/public/equipes/101-7001/adversaire/1", 404), ("/public/equipes/101-7001/adversaire/9", 404),
                           ("/public/equipes/999-1/adversaire/3", 404), ("/public/equipes/101-7001/adversaire/0", 422)):
        ok(anon.get(chemin).status_code == statut, f"{chemin} : {statut}")
    ok(anon.get("/public/equipes/101-7001/rencontres/5002").status_code == 404, "feuille d'une autre rencontre de la poule : fermée")
    os.environ["FFTT_ADVERSAIRES"] = "1"
    try:
        a_ = anon.get("/public/equipes/101-7001/adversaire/3").json()
        ok([(j["nom"], j["points"], j["rencontres"]) for j in a_["joueurs"]]
           == [("Deux CDV", 900, 1), ("Quatre CDV", 900, 1), ("Trois CDV", 900, 1), ("Un CDV", 900, 1)] and a_["resultats"][0]["id"] == "5002",
           f"FFTT_ADVERSAIRES=1 : joueurs déjà alignés {a_}")
        ok(anon.get("/public/equipes/101-7001/rencontres/5002").json()["a"] == "ADV B 1"
           and [x["id"] for x in anon.get("/public/equipes/101-7001").json()["rencontres"]][:2] == ["5001", "5002"]
           and get("/admin/fftt", tok("chef")).json()["adversaires"] is True, "FFTT_ADVERSAIRES=1 : feuilles de la poule consultables")
    finally:
        os.environ.pop("FFTT_ADVERSAIRES")

    # --- Salle de l'adversaire : coordonnées et distance à vol d'oiseau
    faux_fftt.salles[NUMERO].update(latitude="46.72", longitude="4.95")
    faux_fftt.salles[ADV].update(latitude="46.78", longitude="4.85")
    tache(TASKS)
    s_ = get(f"/rencontres/{renc11(1, 4)}", tok("mem")).json()["salle"]
    ok((s_["lat"], s_["lon"], s_["km"]) == (46.78, 4.85, 10), f"salle : coordonnées, distance {s_}")
    ok([ef._position({"latitude": a, "longitude": b}) for a, b in (("0", "0"), ("", "4.9"), ("4.9", "46.7"), ("46.7", "4.9"))]
       == [None, None, None, (46.7, 4.9)], "coordonnées absentes ou hors de France : ignorées")

    # --- Tableau du brûlage : capitaines de la phase et bureau
    params_ = {"saison": S11, "phase": 1}
    ok(get("/championnat/brulage", tok("mem"), params=params_).status_code == 403 and anon.get("/championnat/brulage").status_code == 401,
       "brûlage : fermé aux autres membres")
    r = get("/championnat/brulage", tok("ent"), params=params_)
    b_ = {x["joueur_id"]: x for x in r.json()["joueurs"]}
    ok(r.status_code == 200 and (r.json()["saison"], r.json()["phase"], r.json()["seuil"]) == (S11, 1, 2)
       and (b_[P[1]]["brule_en"], [(m["journee"], m["numero"], m["prevu"]) for m in b_[P[1]]["matchs"]]) == (1, [(1, 1, False), (2, 1, False), (3, 1, True)])
       and (b_[P[5]]["brule_en"], b_[P[5]]["equipe"]) == (2, 2)
       and (b_[P[4]]["brule_en"], b_[P[4]]["points"], len(b_[P[4]]["matchs"])) == (None, 1200.0, 2),
       f"capitaine : brûlage d'après les feuilles officielles {r.text[:400]}")
    ok(get("/championnat/brulage", tok("bur"), params=params_).json() == r.json(), "bureau : même tableau")

    # --- Dossiers : licence validée à la FFTT, sans rien enregistrer
    get("/classement", tok("mem"))
    faux_fftt.vider()
    d_ = {x["joueur_id"]: x["dossier"] for x in get("/admin/dossiers", tok("bur")).json()["joueurs"]}
    ok((d_[P[1]]["licence"], d_[P[1]]["licence_fftt"]) == (True, True) and "licence" not in d_[P[1]]["manque"] and not faux_fftt.appels,
       f"dossier : licence validée à la FFTT, sans appel {d_[P[1]]}")
    r = req("PUT", f"/admin/dossiers/{P[1]}", tok("bur"), json={"cotisation": True})
    ok(r.json()["dossier"]["licence_fftt"] is True and not sql("SELECT licence FROM dossiers WHERE joueur_id = ?", (P[1],))[0][0],
       "rien d'enregistré pour la licence")
    m_ = {x["joueur_id"]: x["dossier"] for x in get("/moi/suivi", tok("par")).json()["licencies"]}
    ok(m_[P[1]]["licence_fftt"] is True, f"membre : même information {m_}")
    d_ = {x["joueur_id"]: x["dossier"] for x in get("/admin/dossiers", tok("bur"), params={"saison": "2027-2028"}).json()["joueurs"]}
    ok(d_[P[1]]["licence_fftt"] is False, "autre saison : la case du bureau seulement")

    # --- Accueil : points de mes joueurs, d'après le cache seul
    ac_ = get("/accueil", tok("par")).json()["points"]
    ok(ac_[0] == {"joueur_id": P[1], "prenom": "Ana", "id": f"9{LIC1}", "points": 1500.0, "clt": 15, "mois": 20.0, "progression": 0.0}
       and [x["prenom"] for x in ac_] == sorted(x["prenom"] for x in ac_) and not faux_fftt.appels, f"accueil : mes points {ac_}")
    oublier_fftt()
    ok(get("/accueil", tok("par")).json()["points"] == [] and not faux_fftt.appels, "accueil : rien sans réponse en cache, aucun appel")

    # --- Points du mois : notification au joueur, une fois par situation ; rien de gardé que des empreintes
    appareil("par", "points-par")

    def points13(**champs):
        faux_fftt.licences[LIC1].update(champs)
        oublier_fftt()
        expo.vider()
        r_ = tache(TASKS)
        return r_.json()["fftt_points"], [(m["body"], m["data"]["lien"], m["channelId"]) for m in expo.messages() if m["title"] == "Points FFTT du mois"]
    sql("DELETE FROM reglages WHERE cle = 'situation'")
    ok(points13() == (0, []), "première lecture : silencieuse")
    n_ = points13(pointm="1512.5", apointm="1500")
    ok(n_ == (1, [("Ana : 1512,5 points (+12,5 sur le mois).", f"/joueur/{P[1]}", "championnat")]), f"nouvelle situation : le joueur est prévenu {n_}")
    ok(points13() == (0, []), "même situation : une seule fois")
    ok(points13(pointm="1505", apointm="1512.5")[1] == [("Ana : 1505 points (−7,5 sur le mois).", f"/joueur/{P[1]}", "championnat")], "baisse du mois")
    ok(points13(pointm="1505", apointm="1505") == (0, []), "points inchangés : pas de notification")
    v_ = sql("SELECT valeur FROM reglages WHERE cle = 'situation'")[0][0]
    ok("150" not in re.sub(r'"[0-9a-f]{16}"', "", v_).replace(f'"{P[1]}"', "") and LIC1 not in v_
       and all(re.fullmatch(r"[0-9a-f]{16}", x) for x in json.loads(v_).values()), f"réglage : empreintes seulement {v_}")
    cle_, securite.JWT_SECRET = securite.JWT_SECRET, SECRET + "-autre"
    faux_fftt.licences[LIC1].update(pointm="1530")
    oublier_fftt()
    ok(suivi_fftt.annoncer(1) == 0, "clé du serveur changée : empreintes refaites sans notifier")
    securite.JWT_SECRET = cle_
    sql("UPDATE reglages SET valeur = 'illisible' WHERE cle = 'situation'")
    ok(suivi_fftt.annoncer(1) == 0, "réglage illisible : repris sans notifier")
    req("PUT", "/admin/fftt", tok("chef"), json={"coupe": True})
    ok(tache(TASKS).json()["fftt_points"] == "indisponible", "coupé : les autres tâches continuent")
    req("PUT", "/admin/fftt", tok("chef"), json={"coupe": False})

    # --- Fin de l'habilitation : un rappel aux admins par seuil
    appareil("chef", "fin-chef")
    fin_ = smartping.FIN
    for reste, attendu in ((200, 0), (90, 1), (89, 0), (30, 1), (6, 1), (3, 0), (-1, 0)):
        if reste in (90, 30, 6, 200, -1):
            smartping.FIN = "2029-06-30" if reste != 200 else "2029-12-31"
        H13[0] = datetime(2029, 6, 30, 10, 0, tzinfo=PARIS) - timedelta(days=reste) if reste != 200 else datetime(2029, 6, 1, 10, 0, tzinfo=PARIS)
        expo.vider()
        ok(suivi_fftt.rappel_fin(1) == attendu and bool([m for m in expo.messages() if m["title"] == "Accès aux données FFTT"]) == bool(attendu),
           f"fin de l'habilitation dans {reste} jours : {attendu} rappel")
    smartping.FIN = fin_
    H13[0] = datetime(2028, 10, 20, 10, 0, tzinfo=PARIS)

    # --- Actualisation demandée par l'admin : tout est relu, sauf les feuilles déjà en cache ; une fois par heure
    tache(TASKS)
    push.reinitialiser()
    ok(post("/admin/fftt/actualiser", tok("bur")).status_code == 403 and post("/admin/fftt/actualiser").status_code == 401, "actualiser : admin seulement")
    faux_fftt.vider()
    r = post("/admin/fftt/actualiser", tok("chef"))
    ok(r.status_code == 200 and r.json()["fin"] == fin_ and r.json()["reponses"] > 0
       and {"xml_licence_b", "xml_equipe", "xml_result_equ"} <= set(faux_fftt.flux()) and "xml_chp_renc" not in faux_fftt.flux(),
       f"actualisation {r.text} {faux_fftt.flux()}")
    ok(sql("SELECT COUNT(*) FROM fftt_cache WHERE cle LIKE 'xml_licence_b%' AND recu > ?", (ilya(1),)) == [(1,)], "réponses relues")
    ok(post("/admin/fftt/actualiser", tok("chef")).status_code == 429, "une fois par heure au plus")
    push.reinitialiser()
    req("PUT", "/admin/fftt", tok("chef"), json={"coupe": True})
    faux_fftt.vider()
    ok(post("/admin/fftt/actualiser", tok("chef")).status_code == 409 and not faux_fftt.appels, "coupé : pas d'actualisation")

    # --- Invité d'un tournoi interne : nom, club et points d'après son numéro de licence, sans rien garder
    ok(post("/tournois/invite", tok("ent"), json={"licence": "8800001"}).status_code == 503, "coupé : recherche indisponible")
    req("PUT", "/admin/fftt", tok("chef"), json={"coupe": False})
    faux_fftt.fiches["8800001"] = {"xml_joueur": [{"licence": "8800001", "nom": "INVITE", "prenom": "Ines", "club": "CLUB ADV", "point": "1234.5"}]}
    faux_fftt.fiches["8800002"] = {"xml_joueur": [{"licence": "8800002", "nom": "INVITE", "prenom": "Sans", "club": "", "point": "", "valcla": ""}]}
    ok(post("/tournois/invite", tok("mem"), json={"licence": "8800001"}).status_code == 403, "invité : organisateurs seulement")
    r = post("/tournois/invite", tok("ent"), json={"licence": " 8800001 "})
    ok(r.status_code == 200 and r.json() == {"nom": "Ines INVITE", "club": "CLUB ADV", "points": 1235, "source": "FFTT"},
       f"invité trouvé, sans son numéro de licence {r.text}")
    ok(post("/tournois/invite", tok("ent"), json={"licence": "8800002"}).json()["points"] is None, "invité sans points")
    ok(post("/tournois/invite", tok("ent"), json={"licence": "8800009"}).status_code == 404, "licence inconnue : 404")
    for mauvais in ("", "12", "abc4567", "12345678901", "88 00001", None):
        ok(post("/tournois/invite", tok("ent"), json={"licence": mauvais}).status_code == 422, f"licence {mauvais!r} : 422")

    # --- Critérium : classement général des divisions où la FFTT le publie
    H13[0] = datetime(2030, 1, 26, 10, 0, tzinfo=PARIS)
    ok(anon.get("/public/criterium").json()["generaux"] == [] and anon.get("/public/criterium/divisions/611").status_code == 404,
       "classement général non publié : rien")
    faux_fftt.generaux["611"] = [{"rang": "1", "nom": "ADV Six", "clt": "N183 - 2598", "club": "CLUB ADV", "points": "240F"},
                                 {"rang": "2", "nom": "CRIT Bob", "clt": "1234", "club": "CLUB TEST", "points": "180F"}]
    oublier_fftt()
    ge_ = anon.get("/public/criterium").json()["generaux"]
    ok(ge_ == [{"division": "611", "libelle": "Elite Reg Senior R1", "niveau": "Ligue", "joueurs": [{"rang": 2, "nom": "Bob CRIT", "points": 180}]}],
       f"classement général : joueurs du club {ge_}")
    r = anon.get("/public/criterium/divisions/611")
    ok(r.status_code == 200 and [(x["rang"], x["nom"], x["prenom"], x["clt"], x["points"], x["du_club"], x["id"] is not None)
                                 for x in r.json()["classement"]]
       == [(1, "ADV", "Six", 2598, 240, False, False), (2, "CRIT", "Bob", 1234, 180, True, True)], f"classement général complet {r.text}")
    for ident, statut in (("601", 404), ("602", 404), ("9999", 404), ("abc", 422)):
        ok(anon.get(f"/public/criterium/divisions/{ident}").status_code == statut, f"classement général {ident} : {statut}")
    faux_fftt.equipes.clear()
    oublier_fftt()


# =====================================================================
# AN. Lot 13 : sauvegarde du club (sauvegarde.py) : ce que le fichier contient et ne contient jamais, droits, mot de
#     passe redemandé, puis remise en place dans une seconde base neuve, comparée table par table.
# =====================================================================
@contextlib.contextmanager
def base_neuve(nom):
    """Une autre base, vide, le temps du bloc : un autre fichier (SQLite), un autre schéma (PostgreSQL)."""
    avant = database.DATABASE_URL, database.SQLITE_PATH

    def vider():
        while database._libres:
            database._fermer(database._libres.pop()[1])

    if database.IS_PG:
        sql(f"DROP SCHEMA IF EXISTS {nom} CASCADE")
        sql(f"CREATE SCHEMA {nom}")
        database.DATABASE_URL += ("&" if "?" in database.DATABASE_URL else "?") + f"options=-csearch_path%3D{nom}"
    else:
        database.SQLITE_PATH = os.path.join(tempfile.mkdtemp(), f"{nom}.db")
    vider()
    try:
        yield
    finally:
        vider()
        database.DATABASE_URL, database.SQLITE_PATH = avant


def refus_de(contenu):
    try:
        sauvegarde.restaurer(contenu)
    except ValueError as e:
        return str(e)


def lignes_de(contenu, table):
    t = contenu["tables"][table]
    return [dict(zip(t["colonnes"], ligne)) for ligne in t["lignes"]]


with TestClient(api.app) as anon:
    securite.reinitialiser_limite()
    push.reinitialiser()
    U["chef"]["tok"] = connexion(ADMIN).json()["jeton"]
    if database.IS_PG:
        existantes = {r[0] for r in sql("SELECT table_name FROM information_schema.tables WHERE table_schema = current_schema()")}
    else:
        existantes = {r[0] for r in sql("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")}
    ok(existantes == set(sauvegarde.TABLES) | set(sauvegarde.ABSENTES)
       and len(existantes) == len(sauvegarde.TABLES) + len(sauvegarde.ABSENTES),
       f"chaque table est sauvegardée ou écartée {existantes ^ (set(sauvegarde.TABLES) | set(sauvegarde.ABSENTES))}")

    # --- AN1. Droits, mot de passe redemandé, un seul club
    CORPS_S = {"mdp": MDP}
    ok(post("/admin/sauvegarde", json=CORPS_S).status_code == 401 and post("/admin/sauvegarde", tok("bur"), json=CORPS_S).status_code == 403,
       "sauvegarde : admin seulement")
    ok(post("/admin/sauvegarde", tok("chef")).status_code == 422
       and post("/admin/sauvegarde", tok("chef"), json={"mdp": "mauvais"}).status_code == 400, "sauvegarde : mot de passe redemandé")
    ok(post("/admin/sauvegarde", tok("chef"), json=CORPS_S).status_code == 409, "plusieurs clubs dans la base : refus, aucun mélange")
    for table in ("utilisateurs", "joueurs"):
        sql(f"UPDATE {table} SET club_id = 1 WHERE club_id <> 1")
    sql("DELETE FROM club WHERE id <> 1")
    ok(get("/admin/club", tok("chef")).json()["sauvegarde"] is None, "aucune sauvegarde encore téléchargée")

    # --- AN2. Contenu : ni secret, ni motif d'absence, ni auteur d'un vote anonyme
    SQ = [post("/sondages", tok("ent"), json={"question": f"Vote {a} ?", "options": ["Oui", "Non"], "anonyme": a}).json() for a in (True, False)]
    for s_ in SQ:
        for qui, choix in (("chef", 0), ("bur", 0), ("ent", 1)):
            sql("INSERT INTO sondage_votes (sondage_id, option_id, utilisateur_id, vote_le) VALUES (?, ?, ?, '2026-12-21T10:00:00Z')",
                (s_["id"], s_["options"][choix]["id"], U[qui]["id"]))
    sql("UPDATE presences SET motif = 'malade', motif_texte = 'Détail' WHERE id = (SELECT MIN(id) FROM presences)")
    r = post("/admin/sauvegarde", tok("chef"), json=CORPS_S)
    SAU = r.json()
    ok(r.status_code == 200 and r.headers["content-type"] == "application/json" and r.headers["cache-control"] == "no-store"
       and r.headers["content-disposition"] == f'attachment; filename="pingmaster-{SAU["le"][:10]}.json"', f"sauvegarde {r.headers}")
    ok((SAU["application"], SAU["format"], SAU["schema"], SAU["source"][-9:]) == ("PingMaster", 1, database.MIGRATIONS[-1][0], f"FFTT {SAU['le'][:4]}"),
       "en-tête du fichier")
    colonnes_ = {(t, c) for t, x in SAU["tables"].items() for c in x["colonnes"]}
    ok(not {(t, c) for t, c in colonnes_ if re.search("hash|mdp|token|motif", c) and (t, c) not in
            {("evenements", "motif_annulation"), ("seances", "motif_annulation"), ("fermetures", "motif")}}, "aucun secret, aucun motif d'absence")
    empreintes = {x[0] for x in sql("SELECT mdp_hash FROM utilisateurs") + sql("SELECT code_invitation_hash FROM club")
                  + sql("SELECT expo_token FROM appareils") + sql("SELECT ip FROM journal_securite") if x[0] and len(x[0]) > 8}
    ok(empreintes and not [e for e in empreintes if e in r.text], "ni empreinte, ni jeton d'appareil, ni adresse IP dans le fichier")
    votes_ = lignes_de(SAU, "sondage_votes")
    ok(not [v for v in votes_ if v["sondage_id"] == SQ[0]["id"]] and len([v for v in votes_ if v["sondage_id"] == SQ[1]["id"]]) == 3
       and [v for v in SAU["votes_anonymes"]["lignes"] if v[0] in [o["id"] for o in SQ[0]["options"]]]
       == [[SQ[0]["options"][0]["id"], 2], [SQ[0]["options"][1]["id"], 1]], "vote anonyme : le total seulement")
    ok({t: len(x["lignes"]) for t, x in SAU["tables"].items() if t != "sondage_votes"}
       == {t: sql(f"SELECT COUNT(*) FROM {t}")[0][0] for t in sauvegarde.TABLES if t != "sondage_votes"}, "toutes les lignes y sont")
    ok(get("/admin/club", tok("chef")).json()["sauvegarde"] == SAU["le"], "date de la dernière sauvegarde")
    ok(sql("SELECT utilisateur_id FROM journal_securite WHERE type = 'sauvegarde'") == [(U["chef"]["id"],)], "téléchargement inscrit au journal")
    suite_ = [post("/admin/sauvegarde", tok("chef"), json=CORPS_S).status_code for _ in range(4)]
    ok(suite_ == [200, 200, 200, 429], f"cinq par heure au plus {suite_}")

    # --- AN3. Remise en place : base neuve seulement, tout ou rien, puis la même base, table par table
    PLUS_HAUT = sql("SELECT MAX(id) FROM posts")[0][0]
    FICHIER_S = os.path.join(tempfile.mkdtemp(), "sauvegarde.json")
    with open(FICHIER_S, "w", encoding="utf-8") as f:
        f.write(r.text)
    ok(refus_de(SAU) == sauvegarde.NEUVE, "base déjà utilisée : refus")
    with base_neuve("restauree"):
        database.initialiser_db()
        ok(refus_de({"tables": {}}) and refus_de([]) and "plus récente" in refus_de({**SAU, "schema": SAU["schema"] + 1}), "fichiers refusés")
        abime = json.loads(r.text)
        abime["tables"]["joueurs"]["lignes"].append(abime["tables"]["joueurs"]["lignes"][0])
        try:
            sauvegarde.restaurer(abime)
            ok(False, "fichier abîmé accepté")
        except database.INTEGRITY_ERRORS:
            ok(sql("SELECT COUNT(*) FROM utilisateurs") == [(0,)] and sql("SELECT nom FROM club") == [("Mon club",)]
               and sql("SELECT COUNT(*) FROM canaux")[0][0] > 0, "fichier abîmé : rien d'écrit")
        sortie = sauvegarde.main([FICHIER_S])
        temp = re.search(r"Compte (\S+) : mot de passe temporaire (\S+) \(72 h\)", sortie)
        ok(temp and temp[1] == ADMIN and f"{len(SAU['tables']['joueurs']['lignes'])} joueurs" in sortie, f"compte rendu {sortie[-90:]}")
        REFAIT = sauvegarde.exporter(1)
        for table in sauvegarde.TABLES:
            ok(SAU["tables"][table]["colonnes"] == REFAIT["tables"][table]["colonnes"]
               and sorted(map(repr, SAU["tables"][table]["lignes"])) == sorted(map(repr, REFAIT["tables"][table]["lignes"])),
               f"table {table} remise en place à l'identique")
        ok(get("/moi", tok("ent")).status_code == 200, "un téléphone déjà connecté le reste")
        ok(connexion(U["ent"]["email"]).status_code == 401 and connexion(ADMIN).status_code == 401, "anciens mots de passe : refusés")
        s_ = connexion(ADMIN, temp[2])
        ok(s_.status_code == 200 and s_.json()["utilisateur"]["role"] == "admin" and s_.json()["utilisateur"]["doit_changer_mdp"],
           "l'admin entre avec le mot de passe temporaire")
        n_ = database.get_db_connection()
        ok(database.insert(n_.cursor(), "INSERT INTO posts (auteur, titre, contenu) VALUES ('A', 'B', 'C')") > PLUS_HAUT, "les numéros continuent")
        n_.rollback()
        n_.close()
        ok(refus_de(SAU) == sauvegarde.NEUVE, "remise en place une seule fois")
    with base_neuve("avant17"):
        database.initialiser_db()
        sauvegarde.restaurer({**SAU, "schema": 18, "tables": {t: x for t, x in SAU["tables"].items() if not t.startswith(("entraide", "reprise"))}})
        ok(sql("SELECT COUNT(*) FROM entraide_taches") == [(len(database.ENTRAIDE),)], "sauvegarde d'avant le lot 17 : la liste habituelle de départ reste")
    ok(refus_de(SAU) == sauvegarde.NEUVE and get("/moi", tok("chef")).status_code == 200, "base des tests intacte")
    for arguments in ([], ["a", "b"]):
        try:
            sauvegarde.main(arguments)
            ok(False, "arguments acceptés")
        except ValueError as e:
            ok("sauvegarde.py <fichier.json>" in str(e), "mode d'emploi")


# =====================================================================
# AO. Lot 14 : goal-average et règle qui départage les ex æquo, nombre de joueurs d'une équipe, forme, bête noire et
#     face-à-face, détail des présences d'un joueur, feuille de rencontre .xlsx, messages privés entre adultes.
#     Équipes de la section AK (saison 2028-2029). Comptes : a14, b14 et c14 (adultes), m14 (mineure), s14 (sans
#     rattachement), p14 (parent) ; bureau et admin des sections précédentes.
# =====================================================================
import base64  # noqa: E402
import io  # noqa: E402

import openpyxl  # noqa: E402

import canaux  # noqa: E402
import feuille  # noqa: E402

securite.reinitialiser_limite()
nouvelle_section()
faux_fftt.vider()
H14 = [datetime(2028, 10, 20, 10, 0, tzinfo=PARIS)]
entrainements.maintenant = lambda: H14[0]


# --- Goal-average, équipes à égalité de points et règle qui les départage
def eqx(nom, rang, pts, pg, pp, joue=2):
    return ef.classement_de({"clt": str(rang), "equipe": nom, "joue": str(joue), "pts": str(pts), "pg": str(pg), "pp": str(pp),
                             "idequipe": str(rang)})


def rcx(a, b, sa, sb):
    return {"jouee": True, "a": a, "b": b, "score_a": sa, "score_b": sb}


A_, B_, C_ = eqx("A 1", 1, 5, 20, 8), eqx("B 1", 2, 5, 16, 12), eqx("C 1", 3, 2, 6, 22)
ok((A_["ga"], C_["ga"], ef.classement_de({"clt": "1", "equipe": "X", "pg": "4"})["ga"]) == (12, -16, None), "goal-average : gagnées moins perdues")
TOUTES = [rcx("A 1", "C 1", 11, 3), rcx("B 1", "C 1", 10, 4), rcx("B 1", "A 1", 9, 5)]
ok(ef.egalites((A_, B_, C_), TOUTES) == [{"pts": 5, "equipes": ["A 1", "B 1"], "regle": "parties"}],
   "toutes les parties jouées : le quotient général passe avant la rencontre directe (I.202.2)")
ACQUIS = [rcx("A 1", "B 1", 8, 3), rcx("A 1", "C 1", 8, 5), rcx("B 1", "C 1", 8, 2)]
ok(ef.egalites((A_, B_, C_), ACQUIS)[0]["regle"] == "directe" and ef.egalites((B_, A_, C_), ACQUIS)[0]["regle"] is None,
   "score acquis : la rencontre directe (I.202.1) ; ordre de la FFTT inexpliqué : aucune règle annoncée")
ok(ef.egalites((A_, eqx("B 1", 2, 5, 20, 8), C_), [rcx("A 1", "C 1", 11, 3)])[0]["regle"] is None and ef.egalites((A_, C_), TOUTES) == []
   and ef.egalites((), []) == [], "quotients égaux sans rencontre directe : rien ; aucune égalité : liste vide")
ok(ef.egalites((A_, B_, C_), TOUTES * 3 + [rcx("A 1", "B 1", 10, 0)])[0]["regle"] == "parties", "un forfait ne change pas la règle de la poule")
place_ = lambda rs, x, eqs=(A_, B_, C_): ef.place_de(eqs, x, ef.egalites(eqs, rs))
ok([(p["egalite"], p["regle"]) for p in (place_(TOUTES, A_), place_(ACQUIS, B_), place_(TOUTES, C_), place_(TOUTES, None))]
   == [(1, "parties"), (1, "directe"), (0, None), (0, None)]
   and place_(TOUTES, B_) == {"rang": 2, "pts": 5, "ga": 4, "egalite": 1, "regle": "parties", "equipes": 3}
   and place_([], None)["rang"] is None, "place : autres équipes au même total de points, et règle qui les départage")
NEUF_ = (eqx("A", 1, 0, 0, 0, 0), eqx("B", 2, 0, 0, 0, 0))
ok(place_([], NEUF_[0], NEUF_)["egalite"] == 0, "poule pas commencée : aucune égalité annoncée")
ok([ef._parties(x) for x in ([], TOUTES, ACQUIS)] == [None, 14, 11], "nombre de parties d'une rencontre : le plus courant")

# --- Chances d'après le barème officiel, forme, bête noire
ok([round(fftt.chances(e) * 100) for e in (0, 37.5, 75, 125, 175, 250, 350, 450, 700)] == [50, 52, 58, 67, 77, 86, 94, 98, 99]
   and all(abs(fftt.chances(e) + fftt.chances(-e) - 1) < 1e-9 for e in range(0, 900, 25))
   and all(fftt.chances(e) <= fftt.chances(e + 10) for e in range(-900, 900, 10)), "chances : équilibre du barème officiel, symétriques, croissantes")


def p14(jour, nom, clt_, gagne, sien_=12, **kw):
    p_ = {"date": f"2028-10-{jour:02}", "adversaire": nom, "classement": str(clt_), "clt": clt_, "epreuve": "Championnat", "victoire": gagne,
          "forfait": False, "validee": True, "points": 1, "coefficient": 1, **kw}
    p_["niveau"] = fftt._niveau(p_, sien_)
    return {**p_, "perf": fftt._perf(p_)}


JOUEES = [p14(20 - i, n, c, g) for i, (n, c, g) in enumerate((("Noir Ed", 11, False), ("Vert Al", 14, True), ("Vert Al", 14, True), ("Noir Ed", 11, False),
                                                              ("Gris Jo", 12, True), ("Noir Ed", 11, True), ("Bleu Lu", 14, False), ("Rose Li", 14, False)))]
a14_ = fftt._analyse(JOUEES, True, 1250)
ok(a14_["bete"] == {"nom": "Noir Ed", "clt": 11, "victoires": 1, "defaites": 2}
   and a14_["favori"] == {"nom": "Vert Al", "clt": 14, "victoires": 2, "defaites": 0}, f"bête noire et adversaire préféré {a14_}")
ok(a14_["niveaux"] == [{"niveau": "mieux", "victoires": 2, "defaites": 2}, {"niveau": "egal", "victoires": 1, "defaites": 0},
                       {"niveau": "moins", "victoires": 1, "defaites": 2}], "bilan selon le classement de l'adversaire")
fo_ = a14_["forme"]
ok(fo_["parties"] == [False, False, True, True, False, True, True, False] and (fo_["victoires"], fo_["defaites"]) == (4, 4)
   and fo_["suite"] == {"victoires": False, "nombre": 1} and fo_["niveau"] == "stable" and abs(fo_["ecart"]) < 1, f"forme : de la plus ancienne à la plus récente {fo_}")
ok(fftt._forme(JOUEES[:2], 1250) is None and fftt._forme([p14(9, "X", 16, True)] * 12, 1250)["niveau"] == "hausse"
   and len(fftt._forme([p14(9, "X", 16, True)] * 12, 1250)["parties"]) == 10 and fftt._forme([p14(9, "X", 9, False)] * 4, 1250)["niveau"] == "baisse"
   and fftt._forme(JOUEES, None)["ecart"] == 0, "forme : 3 parties au moins, les 10 dernières ; hausse, baisse ; points inconnus")
ok(fftt._bete([{"nom": "U", "clt": 9, "victoires": 0, "defaites": 1}, {"nom": "D", "clt": 9, "victoires": 2, "defaites": 2}], "defaites", "victoires") is None,
   "une seule défaite, ou autant de victoires : pas de bête noire")


def fiche14(nom, points, parties):
    return {"nom": nom, "prenom": "X", "points": points, "parties": parties, "analyse": fftt._analyse(parties, True, points)}


d14 = fftt.duel(fiche14("AA", 1250, JOUEES), fiche14("Gris", 1150, [p14(3, "Noir Ed", 11, True), p14(4, "ZZ", 9, True), p14(5, "ZY", 9, True)]))
ok(d14["facteurs"]["points"] == 100 and d14["directs"] == [] and d14["facteurs"]["directs"] == 0 and 50 < d14["chances"] < 75
   and d14["communs"] == [{"nom": "Noir Ed", "clt": 11, "a": {"victoires": 1, "defaites": 2}, "b": {"victoires": 1, "defaites": 0}}], f"face-à-face : adversaires communs {d14}")
d14 = fftt.duel(fiche14("AA", 1250, JOUEES), {**fiche14("Vert", 1450, []), "prenom": "Al"})
ok([x["victoire"] for x in d14["directs"]] == [True, True] and d14["facteurs"]["directs"] == 60 and d14["facteurs"]["points"] == -200, f"parties entre eux {d14}")
ok(fftt.duel(fiche14("AA", 1250, []), None, 1250)["chances"] == 50 and fftt.duel(fiche14("AA", None, []), None, 900)["chances"] is None
   and fftt.duel(fiche14("AA", 1250, [p14(9, "X", 16, True)] * 10), None, 1250)["facteurs"]["forme"] == 60, "adversaire dont on saisit les points ; effet de la forme plafonné")

# --- Poules publiques et de l'app : goal-average, égalités ; équipe de 4 qui joue 18 parties
faux_fftt.equipes[NUMERO] = [equipe11("101", "CLUB TEST 1 - Phase 1", "L99_REGIONALE 3 1ère phase Poule 7", "901", "7001"),
                             equipe11("102", "CLUB TEST 2 - Phase 1", "D99_D2 Phase 1 Poule 1", "902", "7002")]
for i, (pts_, pg_, pp_) in enumerate(((5, 17, 11), (5, 16, 12), (4, 14, 14), (2, 9, 19))):
    faux_fftt.poules[("901", "7001")]["classement"][i].update(pts=str(pts_), pg=str(pg_), pp=str(pp_))
faux_fftt.poules[("902", "7002")]["tour"][0].update(scorea="9", scoreb="9")
faux_fftt.poules[("902", "7002")]["tour"][1].update(scorea="12", scoreb="6")
oublier_fftt()

with TestClient(api.app) as anon:
    e_ = anon.get("/public/equipes").json()["equipes"][0]
    ok((e_["rang"], e_["pts"], e_["ga"], e_["egalite"], e_["regle"], e_["equipes"]) == (1, 5, 6, 1, "parties", 4), f"équipes publiques : goal-average, ex æquo {e_}")
    r = anon.get("/public/equipes/101-7001").json()
    ok([(c["rang"], c["pts"], c["pg"], c["pp"], c["ga"]) for c in r["classement"]] == [(1, 5, 17, 11, 6), (2, 5, 16, 12, 4), (3, 4, 14, 14, 0), (4, 2, 9, 19, -10)]
       and r["egalites"] == [{"pts": 5, "equipes": ["CLUB TEST 1", "ADV B 1"], "regle": "parties"}], f"poule : goal-average et règle {r}")
    a_ = anon.get("/public/equipes/101-7001/adversaire/3").json()
    ok(a_["rang"]["ga"] == 0 and a_["nous"] == {"rang": 1, "pts": 5, "ga": 6}, f"prochain adversaire : les deux places {a_['nous']}")
    sql("UPDATE equipes SET nb_joueurs = 6 WHERE id = ?", (eq11(2),))
    ok(synchro().json()["equipes"][1]["modifiee"] is True and synchro(False).status_code == 200
       and sql("SELECT nb_joueurs FROM equipes WHERE id = ?", (eq11(2),)) == [(4,)], "18 parties : l'équipe créée avec 6 joueurs passe à 4")
    ok(synchro().json()["equipes"][1]["modifiee"] is False, "déjà corrigée : rien à changer")
    sql("UPDATE equipes SET nb_joueurs = 3 WHERE id = ?", (eq11(2),))
    synchro(False)
    ok(sql("SELECT nb_joueurs FROM equipes WHERE id = ?", (eq11(2),)) == [(3,)], "un autre nombre choisi par le bureau est gardé")
    sql("UPDATE equipes SET nb_joueurs = 4 WHERE id = ?", (eq11(2),))
    q_ = get(f"/equipes/{eq11(1)}", tok("mem")).json()["fftt"]
    ok((q_["ga"], q_["egalite"], q_["egalites"][0]["regle"], q_["classement"][1]["ga"], q_["classement"][0]["club"]) == (6, 1, "parties", 4, True), f"équipe de l'app : même poule {q_}")
    p_ = get(f"/rencontres/{renc11(1, 3)}", tok("mem")).json()["places"]
    ok((p_["nous"]["rang"], p_["nous"]["ga"], p_["nous"]["egalite"], p_["nous"]["regle"]) == (1, 6, 1, "parties") and p_["eux"] == {"rang": 3, "pts": 4, "ga": 0},
       f"rencontre : places des deux équipes {p_}")
    faux_fftt.vider()
    ac_ = get("/accueil", tok("mem")).json()["equipes"]
    ok([(x["numero"], x["mienne"], (x["fftt"] or {}).get("rang"), x["derniere"]["score_pour"], x["prochaine"]["journee"]) for x in ac_]
       == [(1, False, 1, 8, 3), (2, False, None, 6, 3)] and ac_[0]["prochaine"]["adverse"] == {"rang": 3, "pts": 4, "ga": 0} and not faux_fftt.appels,
       f"accueil : équipes du club, sans appel {ac_}")
    ENF = sql("SELECT joueur_id FROM utilisateur_joueurs WHERE utilisateur_id = ? AND statut = 'valide' ORDER BY joueur_id", (U["par"]["id"],))[0][0]
    sql("INSERT INTO equipe_joueurs (equipe_id, joueur_id) VALUES (?, ?)", (eq11(2), ENF))
    ac_ = [x["mienne"] for x in get("/accueil", tok("par")).json()["equipes"]]
    ok(ac_ == [True, True], f"accueil : l'équipe dont mon joueur fait partie (2), et celle où l'autre joue d'habitude (1) {ac_}")
    sql("DELETE FROM equipe_joueurs WHERE equipe_id = ? AND joueur_id = ?", (eq11(2), ENF))

    # --- Face-à-face public : deux joueurs du club, ou un adversaire dont on saisit les points
    LIC2 = sql("SELECT licence FROM joueurs WHERE id = ?", (P[2],))[0][0]
    faux_fftt.fiches[LIC1] = {"xml_joueur": [{"licence": LIC1}], "xml_histo_classement": [{"saison": "Saison 2028 / 2029", "phase": "1", "point": "1500"}],
                              "xml_partie_mysql": [], "xml_partie": SPID_13 + [{"idpartie": "9", "date": "15/10/2028", "nom": "ONZE Bob", "classement": "1400",
                                                                               "epreuve": "FED_Critérium", "victoire": "V", "forfait": "0", "coefchamp": "1"}]}
    faux_fftt.fiches[LIC2] = {"xml_joueur": [{"licence": LIC2}], "xml_histo_classement": [], "xml_partie_mysql": [], "xml_partie": SPID_13[:1]}
    fa_ = anon.get(f"/public/joueurs/9{LIC1}").json()
    ok([p_["adversaire"] for p_ in fa_["parties"]] == ["Bob ONZE", "Trois ADV", "Quatre ADV", "Adv UN", "Un ADV", "Deux ADV"],
       f"fiche publique : adversaires en « Prénom NOM » {fa_['parties']}")
    fa_ = fa_["analyse"]
    ok(fa_["forme"]["victoires"] == 3 and fa_["bete"] is None and [n["niveau"] for n in fa_["niveaux"]] == ["moins"], f"fiche publique : forme et niveaux {fa_}")
    duel_ = {"a": f"9{LIC1}", "b": f"9{LIC2}"}
    r = anon.get("/public/duel", params=duel_)
    d_ = r.json()
    ok(r.status_code == 200 and set(d_) == {"club", "source", "maj", "incomplet", "a", "b", "points", "chances", "facteurs", "directs", "communs"}
       and (d_["a"]["prenom"], d_["b"]["prenom"], d_["source"], d_["directs"]) == ("Ana", "Bob", "FFTT", [{"date": "2028-10-15", "epreuve": "Critérium", "victoire": True}])
       and [c["nom"] for c in d_["communs"]] == ["Adv UN"] and d_["chances"] > 50, f"face-à-face public {r.text[:600]}")
    ok(LIC1 not in re.sub(rf"9{LIC1}", "", r.text) and LIC2 not in re.sub(rf"9{LIC2}", "", r.text), "face-à-face : aucun numéro de licence")
    faux_fftt.vider()
    r = anon.get("/public/duel", params={"a": duel_["a"], "points": 1700})
    ok(r.status_code == 200 and r.json()["b"] is None and r.json()["points"] == 1700 and r.json()["chances"] < 50 and not faux_fftt.appels,
       f"adversaire extérieur : points saisis, rien d'envoyé à la FFTT {r.text[:300]}")
    for params_, statut in (({"a": duel_["a"]}, 422), ({**duel_, "points": 900}, 422), ({"a": duel_["a"], "b": duel_["a"]}, 422), ({"a": duel_["a"], "points": 100}, 422),
                            ({"a": "abc", "points": 900}, 422), ({"a": "123", "points": 900}, 404), ({"a": duel_["a"], "b": "97310002"}, 404)):
        ok(anon.get("/public/duel", params=params_).status_code == statut, f"face-à-face {params_} : {statut}")

    # --- Leurs parties dans les tournois internes : membres seulement
    conn14 = database.get_db_connection()
    c14_ = conn14.cursor()
    tid_ = database.insert(c14_, "INSERT INTO tournois (nom, club_id, status, jour) VALUES ('Tournoi de Noël', 1, 'termine', '2027-12-18')")
    pa_, pb_ = (database.insert(c14_, "INSERT INTO participants_tournoi (tournoi_id, joueur_id) VALUES (?, ?)", (tid_, P[i])) for i in (1, 2))
    for j1, j2, s1, s2, fini, forfait in ((pa_, pb_, 3, 1, True, 0), (pb_, pa_, 3, 2, True, 0), (pa_, pb_, 3, 0, True, 2), (pa_, pb_, 0, 0, False, 0)):
        c14_.execute("INSERT INTO matchs_tournoi (tournoi_id, joueur1_id, joueur2_id, score1, score2, termine, forfait) VALUES (?, ?, ?, ?, ?, ?, ?)",
                     (tid_, j1, j2, s1, s2, fini, forfait))
    conn14.commit()
    conn14.close()
    ok(get("/face-a-face", params=duel_).status_code == 401, "tournois internes : connexion requise")
    r = get("/face-a-face", tok("mem"), params=duel_)
    ok(r.json() == {"parties": [{"tournoi": "Tournoi de Noël", "date": "2027-12-18", "score": [2, 3], "victoire": False},
                                {"tournoi": "Tournoi de Noël", "date": "2027-12-18", "score": [3, 1], "victoire": True}]}, f"vues du premier joueur, hors forfaits {r.text}")
    ok([x["score"] for x in get("/face-a-face", tok("mem"), params={"a": duel_["b"], "b": duel_["a"]}).json()["parties"]] == [[3, 2], [1, 3]], "vues de l'autre")
    ok(get("/face-a-face", tok("mem"), params={"a": duel_["a"], "b": "123"}).json() == {"parties": []}, "joueur inconnu : rien")

    # --- Feuille de rencontre .xlsx
    r_, _ = compo5("bur", renc11(1, 3), [P[1], P[2], P[3], P[4]], publier=True)
    ok(r_.status_code == 200, "composition de la J3")
    sql("UPDATE rencontres SET adversaire = '=1+1' WHERE id = ?", (renc11(1, 3),))
    for qui, statut in (("mem", 403), ("ent", 403), ("bur", 200)):
        ok(get(f"/rencontres/{renc11(1, 3)}/feuille", tok(qui)).status_code == statut, f"{qui} : feuille {statut}")

    def lire14(qui, rid):
        d = get(f"/rencontres/{rid}/feuille", tok(qui)).json()
        ws_ = openpyxl.load_workbook(io.BytesIO(base64.b64decode(d["contenu"]))).active
        return d["nom"], ws_
    nom_, ws = lire14("bur", renc11(1, 3))
    ok(nom_ == "feuille-j3-clubtest1.xlsx" and (ws["B6"].value, ws["C8"].value, ws["D8"].value, ws["C11"].value) == ("Club Test 1", "ONZE Ana", LIC1, "ONZE Dan")
       and (ws["H6"].value, ws["H6"].data_type, ws["I8"].value) == ("=1+1", "s", None), "domicile : lettres A à D, licences pour le bureau ; un nom n'est jamais une formule")
    ok([ws[f"B{n}"].value for n in range(14, 28)] == ["A - W", "B - X", "C - Y", "D - Z", "A - X", "B - W", "D - Y", "C - Z", "Double", "Double", "A - Y", "C - W", "D - X", "B - Z"]
       and ws["C14"].value == '=IF($C$8="","",$C$8)' and ws["J28"].value == "=SUM(J14:J27)", "ordre officiel des 14 parties, noms repris, score additionné")
    texte_ = " ".join(str(c.value) for ligne in ws.iter_rows() for c in ligne if c.value is not None)
    ok("FFTT 20" in texte_ and "1500" not in texte_ and "Samedi" not in texte_ and "Jeudi 26/10/2028 à 17:00" in texte_, "source FFTT, date ; aucun point")
    sql("UPDATE equipes SET capitaine_id = ? WHERE id = ?", (U["mem"]["id"], eq11(2)))
    r_, _ = compo5("bur", renc11(2, 3), [P[5], P[6]])
    nom_, ws = lire14("mem", renc11(2, 3))
    ok((ws["C8"].value, ws["D8"].value) == ("ONZE Eve", None) and [ws[f"B{n}"].value for n in range(24, 32)] == ["D - W", "C - X", "A - Z", "B - Y", "C - W", "D - X", "A - Y", "B - Z"],
       "capitaine : sans numéro de licence ; 18 parties d'après la poule")
    ok(feuille.formule(4).parties == feuille.FORMULES[(4, 14)].parties and feuille.formule(5, 99) is feuille.FORMULES[(4, 14)] and feuille.formule(6, 18) is feuille.FORMULES[(6, 20)]
       and all(len(f.parties) == n for (_, n), f in feuille.FORMULES.items()), "formule habituelle sans rencontre jouée ou total inconnu")
    sql("UPDATE equipes SET capitaine_id = ? WHERE id = ?", (U["ent"]["id"], eq11(2)))

    # --- Fiche d'un joueur : détail de ses présences, pour l'encadrement et ses proches
    sql("INSERT INTO groupes (club_id, nom) VALUES (1, 'Groupe 14')")
    G14 = sql("SELECT id FROM groupes WHERE nom = 'Groupe 14'")[0][0]
    sql("INSERT INTO joueur_groupes (joueur_id, groupe_id, depuis) VALUES (?, ?, '2028-07-01')", (P[1], G14))
    for i, (jour_, statut_, motif_) in enumerate((("2028-09-12", "present", None), ("2028-09-19", "absent_prevenu", "ecole_travail"), ("2028-10-03", "absent_prevenu", "ecole_travail"),
                                                  ("2028-10-10", "present", None), ("2028-10-17", "blesse", "blessure"))):
        sql("INSERT INTO seances (club_id, groupe_id, date, heure_debut, heure_fin, statut, maj_le) VALUES (1, ?, ?, '18:00', '20:00', 'prevue', 'x')", (G14, jour_))
        sid_ = sql("SELECT id FROM seances WHERE groupe_id = ? AND date = ?", (G14, jour_))[0][0]
        sql("INSERT INTO presences (club_id, seance_id, joueur_id, date, statut, motif, par_encadrement) VALUES (1, ?, ?, ?, ?, ?, 1)", (sid_, P[1], jour_, statut_, motif_))
        sql("INSERT INTO presences (club_id, seance_id, joueur_id, date, statut, par_encadrement) VALUES (1, ?, ?, ?, 'present', 1)", (sid_, P[2], jour_))
    f_ = fiche_v("ent", P[1])
    ok(f_["assiduite"] == {"total": 4, "present": 2, "pourcentage": 50}
       and f_["presences"] == {"present": 2, "absent": 0, "absent_prevenu": 2, "blesse": 1, "sans_reponse": 0, "motifs": {"ecole_travail": 2, "blessure": 1},
                               "mois": [{"mois": "2028-09", "seances": 2, "pourcentage": 50}, {"mois": "2028-10", "seances": 3, "pourcentage": 50}]},
       f"détail des présences : statuts, motifs, mois par mois {f_['presences']}")
    ok(fiche_v("par", P[1])["presences"] == f_["presences"] and "presences" not in fiche_v("mem", P[1]) and "assiduite" in fiche_v("mem", P[1]),
       "ses proches voient le détail ; un autre membre, le seul taux d'un adulte")
    ok(fiche_v("ent", P[8])["presences"] is None, "aucune séance : pas de détail")

    # --- Messages privés : adultes seulement, lus par les deux membres et personne d'autre
    for cle, prenom, role in (("a14", "Alma", None), ("b14", "Basile", None), ("c14", "Colin", "bureau"), ("m14", "Mila", None), ("s14", "Sven", None), ("p14", "Pia", None)):
        nouveau_compte(cle, prenom, "Quatorze", role)
    lier("a14", P[3], "moi")
    lier("b14", P[4], "moi")
    MINEURE = joueur7("Mila", "M1")
    lier("m14", MINEURE, "moi")
    lier("p14", MINEURE, "enfant")
    A14, B14, C14, M14, S14, P14 = (U[k]["id"] for k in ("a14", "b14", "c14", "m14", "s14", "p14"))
    TOK14 = {appareil(k, f"{k}-1")[1]: k for k in ("a14", "b14", "c14", "m14")}

    def contacts14(qui):
        return {x["id"] for x in get("/prives/contacts", tok(qui)).json()} & {A14, B14, C14, M14, S14, P14}

    def prives14(qui):
        return get("/prives", tok(qui)).json()
    ok(contacts14("a14") == {B14, C14, P14}, "contacts : adultes par leur licence, parents, encadrement ; ni mineure, ni compte sans rattachement, ni soi")
    ok([(prives14(k)["disponible"], contacts14(k)) for k in ("m14", "s14")] == [(False, set())] * 2 and prives14("p14")["disponible"], "mineure ou compte non rattaché : messages privés fermés")
    ok(post(f"/prives/{A14}", tok("m14")).status_code == 403 and post(f"/prives/{M14}", tok("a14")).status_code == 404
       and post(f"/prives/{A14}", tok("a14")).status_code == 404 and post(f"/prives/{A14}").status_code == 401 and post("/prives/0", tok("a14")).status_code == 422, "ouvrir : refusé à une mineure, vers elle, vers soi")
    r = post(f"/prives/{B14}", tok("a14"))
    C1 = r.json()["id"]
    ok(r.status_code == 200 and post(f"/prives/{A14}", tok("b14")).json()["id"] == C1 and prives14("a14")["conversations"] == [], "une seule conversation, des deux côtés ; vide : pas encore listée")
    ok(all(c_["id"] != C1 for c_ in get("/canaux", tok("a14")).json()), "la conversation n'est pas dans la liste des canaux")
    expo.appels.clear()
    r = post(f"/canaux/{C1}/messages", tok("a14"), json={"contenu": "On covoiture samedi ?", "mentions": [B14]})
    MP1 = r.json()["id"]
    ms_ = [(TOK14.get(m["to"]), m["title"], m["body"], m["data"]["lien"], m["channelId"]) for m in expo.messages()]
    ok(ms_ == [("b14", "Message privé", "Nouveau message de Alma Q.", f"/canal/{C1}", "messages")], f"notification au destinataire seul, sans le texte ni mention {ms_}")
    v_ = prives14("b14")["conversations"]
    ok([(x["id"], x["type"], x["nom"], x["autre"], x["non_lus"], x["ouvert"], x["bloque"], x["dernier"]["contenu"]) for x in v_]
       == [(C1, "prive", "Alma Quatorze", A14, 1, True, False, "On covoiture samedi ?")] and accueil7("b14")["non_lus"]["messages"] >= 1, f"conversation reçue, non lue {v_}")
    r = get(f"/canaux/{C1}/messages", tok("b14")).json()
    ok((r["canal"]["nom"], r["canal"]["autre"], r["canal"]["ouvert"], r["canal"]["bloque"], r["canal"]["moderer"], r["canal"]["epingler"]) == ("Alma Quatorze", A14, True, False, False, False)
       and [m["contenu"] for m in r["messages"]] == ["On covoiture samedi ?"] and prives14("b14")["conversations"][0]["non_lus"] == 0, "lecture : marque la conversation lue")
    for qui in ("c14", "chef", "m14"):
        ok([get(f"/canaux/{C1}/messages", tok(qui)).status_code, get(f"/canaux/{C1}/membres", tok(qui)).status_code,
            post(f"/canaux/{C1}/messages", tok(qui), json={"contenu": "x"}).status_code, req("DELETE", f"/messages/{MP1}", tok(qui)).status_code]
           == [404] * 4, f"{qui} : la conversation des autres n'existe pas, même pour un admin")
    ok({m["id"] for m in get(f"/canaux/{C1}/membres", tok("a14")).json()} == {A14, B14}, "membres : les deux")
    CB = post(f"/prives/{C14}", tok("a14")).json()["id"]
    MP2 = post(f"/canaux/{CB}/messages", tok("a14"), json={"contenu": "Bonjour"}).json()["id"]
    ok(req("DELETE", f"/messages/{MP2}", tok("c14")).status_code == 403 and get(f"/canaux/{CB}/messages", tok("c14")).json()["canal"]["moderer"] is False
       and post(f"/messages/{MP2}/epingle", tok("c14"), json={"epingle": True}).status_code == 403, "bureau : ni modération ni épingle dans sa conversation privée")
    ok([x["autre"] for x in prives14("a14")["conversations"]] == [C14, B14], "la plus récente d'abord")
    ok(req("DELETE", f"/messages/{MP2}", tok("a14")).status_code == 200, "son auteur supprime son message")

    # --- Muet, blocage, réglage du compte
    ok(req("PUT", f"/canaux/{C1}/suivi", tok("b14"), json={"suivi": False}).status_code == 200, "notifications coupées pour cette conversation")
    avancer(minutes=11)
    expo.appels.clear()
    ok(post(f"/canaux/{C1}/messages", tok("a14"), json={"contenu": "Alors ?", "mentions": [B14]}).status_code == 200 and expo.messages() == [], "muette : aucune notification")
    ok(req("PUT", f"/prives/{A14}/blocage", tok("b14"), json={"bloque": True}).json() == {"bloque": True}
       and req("PUT", f"/prives/{A14}/blocage", tok("b14"), json={"bloque": True}).status_code == 200, "blocage (répété sans erreur)")
    r = post(f"/canaux/{C1}/messages", tok("a14"), json={"contenu": "Encore ?"})
    ok(r.status_code == 403 and "fermée" in r.json()["detail"] and post(f"/canaux/{C1}/messages", tok("b14"), json={"contenu": "x"}).status_code == 403
       and contacts14("a14") == {C14, P14} and contacts14("b14") == {C14, P14} and post(f"/prives/{B14}", tok("a14")).status_code == 404, "bloqué : plus rien dans les deux sens")
    ok([(x["ouvert"], x["bloque"]) for x in prives14("a14")["conversations"]] == [(False, False)] and [(x["ouvert"], x["bloque"]) for x in prives14("b14")["conversations"]] == [(False, True)]
       and get("/prives/blocages", tok("b14")).json() == [{"id": A14, "prenom": "Alma", "nom": "Quatorze"}] and get("/prives/blocages", tok("a14")).json() == [], "le bloqué n'est pas averti")
    ok([req("PUT", f"/prives/{x}/blocage", tok("b14"), json={"bloque": True}).status_code for x in (B14, 999999)] == [404, 404], "blocage : ni soi, ni un inconnu")
    req("PUT", f"/prives/{A14}/blocage", tok("b14"), json={"bloque": False})
    ok(post(f"/canaux/{C1}/messages", tok("a14"), json={"contenu": "Merci"}).status_code == 200, "débloqué : de nouveau ouvert")
    r = patch("/moi", tok("b14"), json={"prive": False})
    ok(r.json()["prive"] is False and prives14("b14")["actif"] is False and contacts14("a14") == {C14, P14} and contacts14("b14") == set()
       and post(f"/canaux/{C1}/messages", tok("a14"), json={"contenu": "x"}).status_code == 403, "réglage : plus de message privé, dans les deux sens")
    ok(patch("/moi", tok("b14"), json={"prive": True}).json()["prive"] is True and patch("/moi", tok("b14"), json={"prenom": "Basile"}).json()["prive"] is True, "réglage rétabli")

    # --- Sauvegarde, durée de conservation, suppression du compte
    sau_ = sauvegarde.exporter(1)
    ok(not any("On covoiture" in str(x) for x in sau_["tables"]["messages"]["lignes"]) and "prive:" not in json.dumps(sau_["tables"]["canaux"])
       and not {C1, CB} & {x["canal_id"] for x in lignes_de(sau_, "canal_etats")} and "blocages" not in sau_["tables"], "sauvegarde : aucun message privé")
    sql("UPDATE messages SET date = '2028-10-19 10:00:00' WHERE canal_id = ?", (C1,))
    sql("UPDATE messages SET date = '2027-10-01 10:00:00' WHERE id = ?", (MP1,))
    general_ = sql("SELECT id FROM canaux WHERE club_id = 1 AND code = 'general'")[0][0]
    sql("INSERT INTO messages (club_id, canal_id, auteur, contenu, date) VALUES (1, ?, 'X', 'Vieux message du canal', '2020-01-01 10:00:00')", (general_,))
    ok(tache(TASKS).json()["messages_effaces"] == 1 and nb("messages", "id = ?", (MP1,)) == 0 and nb("messages", "contenu = ?", ("Vieux message du canal",)) == 1,
       "messages privés de plus d'un an effacés, ceux des canaux gardés")
    req("PUT", f"/prives/{A14}/blocage", tok("c14"), json={"bloque": True})
    ok(req("DELETE", "/moi", tok("a14"), json={"mdp": MDP}).status_code == 200 and nb("canaux", "id IN (?, ?)", (C1, CB)) == 0 and nb("messages", "canal_id IN (?, ?)", (C1, CB)) == 0
       and nb("blocages", "bloque_id = ?", (A14,)) == 0 and prives14("b14")["conversations"] == [], "compte supprimé : ses conversations disparaissent chez les deux")
    ok(canaux._adultes(database.get_db_connection().cursor(), 1) & {B14, C14, M14, S14, P14} == {B14, C14, P14}, "adultes à coup sûr")

    # --- Migration 14 : un rendez-vous du critérium déjà créé prend le libellé sous lequel il est retrouvé
    for titre_, type_ in (("Critérium fédéral · tour 9", "criterium"), ("Repas · adultes", "autre")):
        sql("INSERT INTO evenements (club_id, titre, date, heure, type, lieu) VALUES (1, ?, '2099-01-01', '', ?, '')", (titre_, type_))
    conn = database.get_db_connection()
    database._messages_prives(conn.cursor())
    conn.commit()
    conn.close()
    ok({x[0] for x in sql("SELECT titre FROM evenements WHERE date = '2099-01-01'")} == {crit.EVENEMENT.format(9), "Repas · adultes"},
       "ancien rendez-vous du critérium renommé, les autres événements inchangés")
    faux_fftt.equipes.clear()
    oublier_fftt()


# =====================================================================
# AP. Lot 15 : brûlage (une rencontre par journée, forfaits lus sur la feuille, équipes encore ouvertes), disponibilités
#     (réserve, créneaux, voiture, toute la phase, tableau, relance), prévision des équipes, discussions des matchs et des
#     journées. Club inventé : 16 joueurs sans effectif saisi, quatre équipes, saison 2029-2030. Comptes : cap15 (capitaine de
#     l'équipe 3), jou15 (joueur), par15 (parent d'un mineur de l'équipe 4), lib15 (sans rattachement).
# =====================================================================
import itertools  # noqa: E402

import prevision  # noqa: E402

securite.reinitialiser_limite()
nouvelle_section()
faux_fftt.vider()


# --- Une seule rencontre par journée ; équipe exempte ou gagnante par forfait
def parts15(c, jour=JOUR5):
    return sorted((x.joueur_id, x.journee, x.numero, x.origine) for x in championnat.participations(c, jour))


c5 = ctx5(r5(3, 2), r5(3, 3, "prevue", issue="exempt", pub=False), r5(2, 3), r5(4, 3, issue="forfait_pour"), r5(6, 4, "prevue", pub=False),
          compos={32: [1, 2, 3, 4], 23: [1, 5], 43: [2, 6]})
ok(parts15(c5) == [(1, 2, 3, "feuille"), (1, 3, 2, "feuille"), (2, 2, 3, "feuille"), (2, 3, 4, "forfait"), (3, 2, 3, "feuille"), (3, 3, 3, "reconduite"),
                   (4, 2, 3, "feuille"), (4, 3, 3, "reconduite"), (5, 3, 2, "feuille"), (6, 3, 4, "forfait")],
   f"équipe exempte sans feuille : ses joueurs de la journée précédente, sauf ceux d'une autre feuille {parts15(c5)}")
ok([a["message"] for a in alertes5(c5, 64, [2]) if a["code"] == "brulage"]
   == ["J2 M. est brûlé en équipe 4 (J2 en 3, J3 en 4 par forfait) : il ne peut plus jouer en équipe 5."], "message : rencontre gagnée par forfait")
ok(parts15(c5, date(2026, 10, 25))[1::2][:2] == [(1, 3, 2, "feuille"), (2, 3, 4, "forfait")] and not any(x[3] == "reconduite" for x in parts15(c5, date(2026, 10, 25))),
   "avant 8 jours : rien d'office pour l'équipe exempte")
c5 = ctx5(r5(2, 1, jour="2026-09-27"), r5(3, 1), r5(2, 4, "prevue"), r5(3, 4, "prevue"), compos={21: [7], 31: [7, 8], 24: [7], 34: [7]})
ok(parts15(c5) == [(7, 1, 3, "feuille"), (7, 4, 2, "feuille"), (7, 4, 3, "feuille"), (8, 1, 3, "feuille")]
   and ("journee", 7) in codes5(c5, 34, [7]), "deux feuilles la même journée : la première jouée compte ; deux compositions prévues : signalé")
ouv15 = lambda c, j, rid, vals=SANS_DISPO: [(x["numero"], x["motif"], x["apres"]) for x in championnat.ouvertures(
    c, "masculin", FJ[j], championnat.anterieures(c, c.rencontres[rid], JOUR5)[j], vals)]
c5 = ctx5(r5(3, 1), r5(2, 2), r5(1, 3, "prevue", pub=False), compos={31: [1, 2], 22: [1]})
ok(ouv15(c5, 1, 13) == [(1, None, 2), (2, None, 2), (3, None, 3), (4, "brulage", None), (5, "brulage", None)],
   f"brûlé en 3 : 1, 2 et 3 ouvertes, avec le brûlage qui suivrait {ouv15(c5, 1, 13)}")
ok(ouv15(c5, 2, 13) == [(1, None, 3), (2, None, 3), (3, None, 3), (4, "meme_poule", None), (5, None, 5)] and ouv15(c5, 3, 13)[0] == (1, None, None),
   "une rencontre en 3 : 4 fermée (même poule), 5 encore ouverte ; aucune rencontre : pas encore brûlé après la suivante")
ok({x[1] for x in ouv15(c5, 26, 13)} == {"licence"} and [x[1] for x in ouv15(c5, 29, 13, regles5(("points_max", "D4", 550)))] == [None, None, "points", "points", None],
   "licence Loisir : aucune équipe ; points maximum d'une division")

# --- Créneaux d'une disponibilité
ok([championnat.creneau(j_, h_) for j_, h_ in (("2029-11-17", "16:00"), ("2029-11-17", "17:00"), ("2029-11-18", "09:00"), ("2029-11-16", None))]
   == ["sam-ap", "sam-so", "dim-ma", "ven-ap"] and championnat.dit_creneau("dim-ma") == "le dimanche matin", "moment d'une rencontre dans la semaine")
c5 = ctx5(r5(1, 3, "prevue", pub=False))
a5 = alertes5(c5, 13, [1, 2, 3, 4], championnat.Regles([]), {(1, 3): {"statut": "dispo", "sauf": "sam-ap,dim-ap"}, (2, 3): {"statut": "dispo", "sauf": "sam-so"},
                                                             (3, 3): {"statut": "reserve"}, (4, 3): {"statut": "dispo", "sauf": None}})
ok([(a["niveau"], a["message"]) for a in a5 if a["code"] == "dispo"]
   == [("alerte", "J1 M. n'est pas libre le samedi après-midi pour la J3."), ("info", "J3 M. est en réserve pour la J3 : à prévenir qu'on compte sur lui.")],
   f"R11 : pas libre à ce moment-là, en réserve {a5}")

# --- Forfait lu sur la feuille officielle ; résultat officiel et forfait saisi par le capitaine
f15 = lambda a_, b_: ef.feuille_de([{"_": "resultat", "equa": "A 1", "equb": "B 1", "resa": "14", "resb": "0"}] + [{"_": "joueur", "xja": x, "xjb": y} for x, y in zip(a_, b_)])
ok([ef.forfait_de(f15(a_, b_), "a") for a_, b_ in ((["X Y"], ["Z T"]), (["X Y"], [""]), ([""], ["Z T"]), (["X Y"], ["Absent"]), ([], []))]
   == [None, "forfait_pour", "forfait_contre", "forfait_pour", None] and ef.forfait_de(f15(["X Y"], [""]), "b") == "forfait_contre" and ef.forfait_de(f15(["X"], [""]), None) is None,
   "forfait : aucun joueur d'un seul côté")
off15 = lambda pour, contre, feuille=False, issue=None: {"score_pour": pour, "score_contre": contre, "feuille": feuille, "issue": issue}
ok([ef.resultat({"issue": i_}, o_).get("issue") for i_, o_ in (("forfait_pour", off15(14, 0)), ("forfait_contre", off15(14, 0)), ("forfait_contre", off15(0, 14)), (None, off15(14, 0, True, "forfait_pour")),
                                                               ("forfait_pour", off15(8, 6, True)), ("exempt", off15(8, 6)))]
   == ["forfait_pour", None, "forfait_contre", "forfait_pour", None, "exempt"] and ef.resultat({"issue": None}, off15(None, None)) == {},
   "issue : la feuille d'abord ; sans elle, le forfait saisi s'il va avec le score")
print(f"[{ENGINE}] Lot 15 : brûlage et disponibilités OK")

# --- Prévision : affectation au coût le plus bas, comparée à toutes les affectations possibles
alea = random.Random(15)
for _ in range(120):
    n_, m_ = alea.randint(1, 4), alea.randint(4, 6)
    couts_ = [[alea.uniform(-50, 100) for _ in range(m_)] for _ in range(n_)]
    choix_ = prevision.affecter(couts_)
    mieux_ = min(sum(couts_[i][x[i]] for i in range(n_)) for x in itertools.permutations(range(m_), n_))
    if len(set(choix_)) != n_ or abs(sum(couts_[i][choix_[i]] for i in range(n_)) - mieux_) > 1e-6:
        ok(False, f"affectation {couts_} {choix_}")
ok(True, "affectation optimale")

VEILLE15 = date(2026, 10, 2)


def ctx15(effectifs, journees, joues=None, brouillons=None, publiees=(), nb=4):
    """Phase inventée : équipes 1 à n (« D1 » à « Dn »), J1 le samedi 3 octobre 2026 puis chaque semaine ; joues : feuilles des
    rencontres passées ; brouillons : compositions des rencontres à venir. Rencontre : 10 × équipe + journée."""
    c = object.__new__(championnat.Contexte)
    c.saison, c.phase = S5, 1
    c.equipes = {n: {"id": n, "numero": n, "championnat": "masculin", "division": f"D{n}", "poule": "", "nb_joueurs": nb, "nom": f"Équipe {n}"} for n in effectifs}
    joues = joues or {}
    c.rencontres = {n * 10 + k: {"id": n * 10 + k, "equipe_id": n, "journee": k, "date": (date(2026, 10, 3) + timedelta(days=7 * (k - 1))).isoformat(), "heure": "14:00",
                                 "statut": "jouee" if (n, k) in joues else "prevue", "issue": None, "adversaire": f"Adversaire {k}",
                                 "compo_publiee_le": "x" if (n, k) in joues or (n, k) in publiees else None} for n in effectifs for k in journees}
    c.compos = defaultdict(list, {n * 10 + k: [{"joueur_id": j, "statut": "convoque"} for j in js] for (n, k), js in {**joues, **(brouillons or {})}.items()})
    c.membres = defaultdict(dict, {n: {j: 1 for j in js} for n, js in effectifs.items()})
    c.par_journee = {(x["equipe_id"], x["journee"]): x for x in c.rencontres.values()}
    return c


def joueurs15(n=16, **champs):
    """Joueur i : 1650 - 50 × i points."""
    return {i: {"prenom": f"J{i}", "nom": "Moteur", "points": 1650 - 50 * i, "type_licence": "competition", "actif": 1, "etranger": 0, "mute_saison": None,
                "mutation_exceptionnelle": 0, "club_quitte": None, "sexe": "M", **{k: v[i] for k, v in champs.items() if i in v}} for i in range(1, n + 1)}


def plan15(c, dispos=None, jour=VEILLE15, js=None, vals=SANS_DISPO, **kw):
    d_ = {k: {"statut": v} if isinstance(v, str) else v for k, v in (dispos or {}).items()}
    return {x.rencontre_id: x for x in prevision.prevoir(c, js or joueurs15(), vals, d_, jour, **kw).prevues}


trois = {1: [1, 2, 3, 4], 2: [5, 6, 7, 8], 3: [9, 10, 11, 12, 13]}
p15 = plan15(ctx15(trois, (1, 2, 3)))
ok([p15[x].joueurs for x in (11, 21, 31, 12, 22)] == [[1, 2, 3, 4], [5, 6, 7, 8], [9, 10, 11, 12], [1, 2, 3, 4], [5, 6, 7, 8]] and 13 in p15[32].joueurs,
   f"tout le monde là : chacun dans son équipe ; à cinq pour quatre places, celui qui n'a pas joué passe ensuite {p15}")
ok(p15[11].remplacants[0] == 13 and p15[31].remplacants == [13] + p15[31].remplacants[1:] and p15[11].gardee is None, "remplaçants : les joueurs restés libres")
p15 = plan15(ctx15(trois, (1,)), {(1, 1): "indispo"})
ok([p15[x].joueurs for x in (11, 21, 31)] == [[2, 3, 4, 5], [6, 7, 8, 9], [10, 11, 12, 13]], f"absent de l'équipe 1 : un joueur monte dans chaque équipe {p15}")
p15 = plan15(ctx15({1: [1, 2, 3, 4], 2: [5, 6, 7, 8]}, (1,)), {(1, 1): "indispo", (9, 1): "dispo", (10, 1): "reserve"})
ok(p15[11].joueurs == [2, 3, 4, 5] and p15[21].joueurs == [6, 7, 8, 9] and p15[21].remplacants[0] == 10, f"joueur sans équipe qui s'est dit disponible, avant celui en réserve {p15}")
p15 = plan15(ctx15({1: [1, 2, 3, 4], 2: [5, 6, 7, 8, 9]}, (1,)), {(5, 1): "reserve", (6, 1): "incertain"})
ok(p15[21].joueurs == [6, 7, 8, 9], f"en réserve : ne joue que s'il manque quelqu'un {p15}")
p15 = plan15(ctx15({1: [1, 2, 3, 4], 2: [5, 6, 7, 8]}, (1,)), {(5, 1): "reserve", (6, 1): "indispo"})
ok(p15[21].joueurs[:3] == [5, 7, 8] and len(p15[21].joueurs) == 4, f"il manque quelqu'un : la réserve joue {p15}")
p15 = plan15(ctx15(trois, (1,)), {(j, 1): {"statut": "dispo", "sauf": "sam-ap"} for j in (1, 6)})
ok(1 not in p15[11].joueurs and not any(6 in x.joueurs for x in p15.values()), "pas libre au moment de la rencontre : jamais proposé")
p15 = plan15(ctx15(trois, (1,)), {(j, 1): "indispo" for j in (2, 3, 6, 10, 14, 15, 16)})
ok([len(p15[x].joueurs) for x in (11, 21, 31)] == [4, 4, 1] and p15[31].remplacants == [], f"il manque du monde : la dernière équipe est incomplète {p15}")

# Limites du règlement : 2e journée, étrangers, brûlage à venir
c15 = ctx15({1: [1, 2, 3, 4, 14, 15], 2: [5, 6, 7, 8], 3: [12, 13]}, (1, 2, 3), joues={(1, 1): [1, 2, 14, 15], (2, 1): [5, 6, 7, 8], (3, 1): [12, 13]})
p15 = plan15(c15, {(j, 2): "indispo" for j in (9, 10, 11, 16)}, jour=date(2026, 10, 5), vals=regles5(("points_max", "D3", 1400)))
ok(p15[12].joueurs == [1, 2, 3, 4] and len(p15[32].joueurs) == 3 and {12, 13} <= set(p15[32].joueurs), f"J2 : un seul joueur qui a joué la J1 dans une équipe de numéro inférieur {p15}")
p15 = plan15(ctx15(trois, (1,)), js=joueurs15(etranger={1: 1, 2: 1, 5: 1}))
ok(len({1, 2, 5} & set(p15[11].joueurs)) == 1 and len({1, 2, 5} & set(p15[21].joueurs)) == 1, f"un étranger par équipe de quatre {p15}")
c15 = ctx15(trois, range(1, 7), joues={(1, 1): [1, 2, 3, 5], (2, 1): [6, 7, 8, 9], (3, 1): [10, 11, 12, 13], (1, 2): [1, 2, 3, 4], (2, 2): [5, 6, 7, 8], (3, 2): [9, 10, 11, 12]})
p15 = plan15(c15, {(4, 3): "indispo"}, jour=date(2026, 10, 12))
ok(p15[13].joueurs == [1, 2, 3, 6], f"un joueur qu'une rencontre de plus en équipe 1 brûlerait pour la sienne : un autre monte {p15[13]}")

# Modes et compositions déjà faites
c15 = ctx15({1: [2, 3, 4, 5], 2: [1, 6, 7, 8]}, (1,))
ok(plan15(c15)[11].joueurs == [2, 3, 4, 5] and plan15(c15, mode="niveau")[11].joueurs == [1, 2, 3, 4], "équipes habituelles, ou les plus forts d'abord")
c15 = ctx15(trois, (1,), brouillons={(1, 1): [9, 10]})
p15 = plan15(c15)
ok((p15[11].joueurs, p15[11].gardee) == ([9, 10], "brouillon") and not {9, 10} & {*p15[21].joueurs, *p15[31].joueurs} and plan15(c15, garder=False)[11].joueurs == [1, 2, 3, 4],
   "brouillon du capitaine gardé, ou refait sur demande")
c15 = ctx15(trois, (1,), brouillons={(1, 1): [9, 10]}, publiees=[(1, 1)])
ok(plan15(c15, garder=False)[11] == (11, [9, 10], "publiee", []) and prevision.proposer(c15, c15.rencontres[11], joueurs15(), SANS_DISPO, {}, VEILLE15) == [1, 2, 3, 4],
   "composition publiée : toujours gardée ; refaite seulement pour sa propre page")
ok(c15.compos[11][0]["joueur_id"] == 9 and c15.rencontres[21]["compo_publiee_le"] is None, "prévision : le contexte reçu n'est pas modifié")

# Sans effectif ni réponse : les plus réguliers de la phase précédente d'abord ; un joueur qui a répondu passe devant
avant15 = [championnat.Participation(j, 900 + k, n, n, "masculin", k) for n, js in ((1, {1: 7, 2: 7, 3: 7, 4: 7}), (2, {5: 1, 6: 7, 7: 7, 8: 6, 9: 5})) for j, fois in js.items()
           for k in range(1, fois + 1)]
c15 = ctx15({1: [], 2: []}, range(1, 8))
p15 = plan15(c15, avant=avant15)
fois15 = [sum(j in p15[20 + k].joueurs for k in range(1, 8)) for j in range(5, 10)]
ok(p15[11].joueurs == [1, 2, 3, 4] and p15[21].joueurs == [6, 7, 8, 9] and p15[21].remplacants[0] == 5 and 1 <= fois15[0] < min(fois15[1:]),
   f"sans réponse : les habitués, avant un joueur plus fort venu une fois, qui joue moins souvent {fois15} {p15}")
ok(plan15(c15, {(5, 1): "dispo"}, avant=avant15)[21].joueurs == [5, 6, 7, 8] and plan15(c15, avant=avant15, mode="niveau")[21].joueurs == [5, 6, 7, 8],
   "joueur occasionnel : proposé dès qu'il se dit disponible, ou dans le mode « les plus forts »")
r15_ = prevision.regularite(ctx15({1: [5], 2: []}, ()), "masculin", {5: 1, 6: 2, 8: 2, 9: 2, 10: 2}, avant15)
ok(r15_ == {5: 1.0, 6: 1.0, 8: 6 / 7, 9: 5 / 7, 10: 0.0}, f"régularité : part des rencontres du plus présent, 1 pour un titulaire du bureau {r15_}")
t15 = prevision.equipes_types(ctx15({1: [], 2: []}, ()), "masculin", joueurs15(11), SANS_DISPO, VEILLE15, avant=avant15)
ok([x["titulaires"] for x in t15] == [[1, 2, 3, 4], [6, 7, 8, 9]] and t15[1]["remplacants"] == [5, 10, 11], f"équipes de départ : les habitués, les autres en remplaçants {t15}")

# Au hasard : jamais une composition refusée par les contrôles, jamais deux fois un joueur, les joueurs par points
for essai in range(60):
    quatre = {n: alea.sample(range(1, 21), alea.randint(2, 5)) for n in (1, 2, 3, 4)}
    dispos_ = {(j, k): {"statut": alea.choice(["dispo", "dispo", "reserve", "incertain", "indispo"]), "sauf": alea.choice([None, None, "sam-ap", "dim-ap"])}
               for j in range(1, 21) for k in range(1, 6) if alea.random() < 0.6}
    js_ = joueurs15(20, etranger={j: 1 for j in alea.sample(range(1, 21), 4)}, type_licence={alea.randint(1, 20): "loisir"})
    pv_ = prevision.prevoir(ctx15(quatre, range(1, 6)), js_, championnat.Regles([("points_max", "D4", 1300)]), dispos_, VEILLE15, alea.choice(prevision.MODES))
    for x in pv_.prevues:
        r_ = pv_.ctx.rencontres[x.rencontre_id]
        a_ = [a for a in championnat.controler(pv_.ctx, r_, x.joueurs, js_, championnat.Regles([("points_max", "D4", 1300)]), dispos_, VEILLE15)
              if a["niveau"] == "alerte" and a["code"] != "incomplete"]
        autres_ = [j for y in pv_.prevues if y.rencontre_id != x.rencontre_id and pv_.ctx.rencontres[y.rencontre_id]["journee"] == r_["journee"] for j in y.joueurs]
        if a_ or set(x.joueurs) & set(autres_) or x.joueurs != sorted(x.joueurs, key=lambda j: -js_[j]["points"]) or set(x.remplacants) & {*x.joueurs, *autres_}:
            ok(False, f"prévision {essai} refusée : {x} {a_} {autres_}")
ok(True, "60 phases au hasard : règlement respecté")
t15 = prevision.equipes_types(ctx15(trois, ()), "masculin", joueurs15(), SANS_DISPO, VEILLE15)
ok([(x["equipe_id"], x["titulaires"]) for x in t15] == [(1, [1, 2, 3, 4]), (2, [5, 6, 7, 8]), (3, [9, 10, 11, 12])] and t15[2]["remplacants"] == [13, 14, 15, 16]
   and prevision.equipes_types(ctx15(trois, ()), "feminin", joueurs15(), SANS_DISPO, VEILLE15) == [], f"sans calendrier : équipes de départ et remplaçants {t15}")
ok(prevision.equipes_habituelles(ctx15({1: [1], 2: []}, (1, 2, 3), joues={(1, 1): [1, 2, 3], (2, 1): [4], (1, 2): [3], (2, 2): [1, 2], (2, 3): [3]}), "masculin",
                                 championnat.participations(ctx15({1: [1], 2: []}, (1, 2, 3), joues={(1, 1): [1, 2, 3], (2, 1): [4], (1, 2): [3], (2, 2): [1, 2], (2, 3): [3]}), date(2026, 11, 1)))
   == {1: 1, 2: 2, 3: 1, 4: 2}, "équipe habituelle : l'effectif, sinon la plus jouée, sinon la dernière")
print(f"[{ENGINE}] Lot 15 : prévision des équipes OK")


# --- Club inventé : joueurs, équipes et feuilles de la fausse FFTT, sans effectif saisi
S15 = "2029-2030"
H15 = [datetime(2029, 11, 5, 10, 0, tzinfo=PARIS)]
entrainements.maintenant = lambda: H15[0]
sql("UPDATE joueurs SET actif = 0")
faux_fftt.licences.clear()
oublier_fftt()
NOMS15 = ("Abel", "Bruno", "Clara", "David", "Elsa", "Farid", "Gaël", "Hana", "Igor", "Jeanne", "Karim", "Lise", "Marc", "Nora", "Omar", "Paul")


def joueur15(i, prenom):
    lic = f"79{i:05}"
    conn_ = database.get_db_connection()
    try:
        jid = database.insert(conn_.cursor(), "INSERT INTO joueurs (club_id, licence, nom, prenom, points, sexe, categorie, type_licence, actif) "
                              "VALUES (1, ?, 'QUINZE', ?, NULL, 'M', ?, 'competition', 1)", (lic, prenom, "M1" if i == 16 else "S"))
        conn_.commit()
    finally:
        conn_.close()
    licence_fftt(lic, "QUINZE", prenom, 1650 - 50 * i)
    return jid


Q = {i: joueur15(i, prenom) for i, prenom in enumerate(NOMS15, 1)}
nom15 = lambda i: f"QUINZE {NOMS15[i - 1]}"
JOURS15 = {1: "22/09/2029", 2: "06/10/2029", 3: "20/10/2029", 4: "17/11/2029", 5: "01/12/2029"}
DIV15 = {1: ("L99_REGIONALE 3 Phase 1 Poule 1", "911"), 2: ("D99_D1 Phase 1 Poule 2", "912"), 3: ("D99_D2 Phase 1 Poule 3", "913"), 4: ("D99_D3 Phase 1 Poule 4", "914")}
# Joueurs de chaque rencontre jouée. J2 : Paul (16, équipe 4) remplace Lise (12) en 3. J3 : l'équipe 3 est exempte, Igor (9) joue en 2 à la
# place de Hana (8) ; les adversaires de l'équipe 4 déclarent forfait : ses quatre joueurs sont sur la feuille sans avoir joué
FEUILLES15 = {(1, 1): (1, 2, 3, 4), (2, 1): (5, 6, 7, 8), (3, 1): (9, 10, 11, 12), (4, 1): (13, 14, 15, 16),
              (1, 2): (1, 2, 3, 4), (2, 2): (5, 6, 7, 8), (3, 2): (9, 10, 11, 16), (4, 2): (13, 14, 15),
              (1, 3): (1, 2, 3, 4), (2, 3): (5, 6, 7, 9), (4, 3): (13, 14, 15, 16)}


def poules15(jouees=3):
    """Calendrier de la FFTT, avec les résultats des `jouees` premières journées."""
    for n, (_, d1) in DIV15.items():
        tours = []
        for k, jour_ in JOURS15.items():
            exempt, forfait = (n, k) == (3, 3), (n, k) == (4, 3)
            score = ("", "") if exempt or k > jouees else ("14", "0") if forfait else ("8", "6")
            tours.append(tour11(k, jour_, f"CLUB TEST {n}", "Exempt" if exempt else f"ADV {n}{k} 1", *score, "" if exempt else f"15{n}{k}", str(300 + n), str(400 + 10 * n + k)))
        faux_fftt.poules[(d1, f"80{n}")] = {"tour": tours}


for (n, k), js in FEUILLES15.items():
    faux_fftt.feuilles[f"15{n}{k}"] = feuille11(f"CLUB TEST {n}", f"ADV {n}{k} 1", "14" if (n, k) == (4, 3) else "8", "0" if (n, k) == (4, 3) else "6",
                                                [nom15(i) for i in js], [""] * len(js) if (n, k) == (4, 3) else ADVS[:len(js)])
faux_fftt.equipes[NUMERO] = [equipe11(str(300 + n), f"CLUB TEST {n} - Phase 1", div_, d1, f"80{n}") for n, (div_, d1) in DIV15.items()]
poules15()


def eq15(n, phase=1):
    return sql("SELECT id FROM equipes WHERE saison = ? AND phase = ? AND numero = ?", (S15, phase, n))[0][0]


def renc15(n, k):
    return sql("SELECT id FROM rencontres WHERE equipe_id = ? AND journee = ?", (eq15(n), k))[0][0]


def brulage15(qui="bur"):
    r_ = get("/championnat/brulage", tok(qui), params={"saison": S15, "phase": 1})
    ok(r_.status_code == 200, f"tableau du brûlage {r_.text[:200]}")
    return r_.json(), {x["joueur_id"]: x for x in r_.json()["joueurs"]}


matchs15 = lambda x: [(m["journee"], m["numero"], m["type"]) for m in x["matchs"]]
P15 = {"saison": S15, "phase": 1}
with TestClient(api.app) as anon:
    ok(post("/championnat/fftt", tok("bur"), params={"simulation": "false"}).status_code == 200 and len(sql("SELECT id FROM equipes WHERE saison = ?", (S15,))) == 4,
       "quatre équipes synchronisées")
    for cle, prenom in (("cap15", "Jeanne"), ("jou15", "Igor"), ("par15", "Pauline"), ("lib15", "Libre")):
        nouveau_compte(cle, prenom, "Quinze")
    lier("cap15", Q[10], "moi")
    lier("jou15", Q[9], "moi")
    lier("par15", Q[16], "enfant")
    sql("UPDATE equipes SET capitaine_id = ? WHERE id = ?", (U["cap15"]["id"], eq15(3)))

    # --- Tableau du brûlage : feuilles officielles lues à la demande, forfait et équipe exempte
    b_, bj = brulage15()
    ok(b_["feuilles"] == {"jouees": 11, "lues": 11} and b_["seuil"] == 2 and len(bj) == 16 and [k["passee"] for k in b_["journees"]] == [True] * 3 + [False] * 2,
       f"toutes les feuilles lues au premier affichage {b_['feuilles']}")
    ok((matchs15(bj[Q[9]]), bj[Q[9]]["brule_en"]) == ([(1, 3, "feuille"), (2, 3, "feuille"), (3, 2, "feuille")], 3),
       f"son équipe exempte, il joue en 2 : une seule rencontre pour la J3 {bj[Q[9]]}")
    ok((matchs15(bj[Q[16]]), bj[Q[16]]["brule_en"], bj[Q[16]]["equipe"]) == ([(1, 4, "feuille"), (2, 3, "feuille"), (3, 4, "forfait")], 4, 4),
       f"sur la feuille d'une rencontre gagnée par forfait : elle compte, signalée, en 4 et pas en 3 {bj[Q[16]]}")
    ok(matchs15(bj[Q[10]])[-1] == matchs15(bj[Q[11]])[-1] == (3, 3, "reconduite") and matchs15(bj[Q[12]]) == [(1, 3, "feuille")], "équipe exempte sans feuille : les autres joueurs de la J2")
    ok([(x["numero"], x["motif"]) for x in bj[Q[9]]["equipes"]] == [(1, None), (2, None), (3, None), (4, "brulage")]
       and (bj[Q[12]]["brule_en"], bj[Q[12]]["reste"], [x["apres"] for x in bj[Q[12]]["equipes"]]) == (None, 1, [3, 3, 3, 4]), "équipes encore ouvertes, et le brûlage qui suivrait")
    ok([(e["numero"], e["division"]) for e in b_["equipes"]] == [(1, "R3"), (2, "D1"), (3, "D2"), (4, "D3")], "équipes et divisions de la phase")
    ok([(x["numero"], x["journee"], x["issue"], x["gere"]) for x in b_["reconduites"]] == [(3, 3, "exempt", True)], f"feuille à saisir {b_['reconduites']}")
    ok(compo5("cap15", renc15(3, 3), [Q[10]], True)[0].status_code == 200, "le capitaine saisit la feuille de l'équipe exempte")
    b_, bj = brulage15("cap15")
    ok(matchs15(bj[Q[10]])[-1] == (3, 3, "exempt") and matchs15(bj[Q[11]])[-1] == (2, 3, "feuille") and b_["reconduites"] == [], "feuille saisie : seuls ses joueurs comptent")
    ok(get("/championnat/brulage", tok("lib15"), params=P15).status_code == 403, "brûlage : capitaines et bureau")
    d_ = get(f"/rencontres/{renc15(4, 3)}", tok("lib15")).json()
    ok((d_["resultat"], d_["score_pour"], d_["compo_officielle"], [x["joueur_id"] for x in d_["compo"]]) == ("forfait_pour", 14, True, [Q[i] for i in (13, 14, 15, 16)]),
       f"rencontre gagnée par forfait : issue et joueurs de la feuille officielle {d_['resultat']} {d_['compo']}")
    ok(get(f"/rencontres/{renc15(4, 1)}", tok("lib15")).json()["resultat"] == "victoire", "les autres : le score")
    sql("DELETE FROM fftt_cache WHERE cle LIKE 'xml_chp_renc%'")
    faux_fftt.pannes.add("xml_chp_renc")
    ok(brulage15()[0]["feuilles"] == {"jouees": 11, "lues": 0}, "FFTT en panne : le tableau dit que les feuilles manquent")
    v_ = get("/dispos", tok("jou15"), params=P15).json()["joueurs"][0]
    ok((v_["brule_en"], v_["peut"]) == (None, None), "un membre ne voit pas un brûlage calculé sans les feuilles")
    faux_fftt.vider()
    brulage15()
    r = get(f"/equipes/{eq15(3)}", tok("cap15")).json()
    ok(not r["effectif_saisi"] and [x["joueur_id"] for x in r["joueurs"]] == [Q[i] for i in (9, 10, 11, 12)] and r["joueurs"][0]["peut"] == [1, 2, 3],
       f"aucun effectif saisi : ceux qui y jouent d'habitude, et où ils peuvent encore jouer {r['joueurs']}")
    r = {k: [c["code"] for c in get("/canaux", tok(k), params={"matchs": "true"}).json() if c["type"] == "match"] for k in ("jou15", "par15", "lib15")}
    ok(r == {"jou15": [f"match:{renc15(3, 4)}"], "par15": [f"match:{renc15(4, 4)}"], "lib15": []}, f"et leur match a sa discussion {r}")

    # --- Disponibilités : réserve, créneaux, voiture, toute la phase
    def dispo15(qui, i, k, statut, **kw):
        return req("PUT", "/dispos", tok(qui), json={**P15, "joueur_id": Q[i], "journee": k, "statut": statut, **kw})

    mes15 = lambda qui: get("/dispos", tok(qui), params=P15).json()
    r = dispo15("jou15", 9, 4, "reserve", commentaire="Si besoin", sauf=["sam-so", "dim-ap", "sam-so"], voiture=True)
    ok(r.status_code == 200 and r.json() == {"joueur_id": Q[9], "journee": 4, "statut": "reserve", "commentaire": "Si besoin", "sauf": ["sam-so", "dim-ap"], "voiture": True}, f"réserve {r.text}")
    r = dispo15("jou15", 9, 4, "dispo")
    ok((r.json()["commentaire"], r.json()["sauf"], r.json()["voiture"]) == ("Si besoin", ["sam-so", "dim-ap"], True), "mot, créneaux et voiture absents de la demande : gardés")
    ok(dispo15("jou15", 9, 4, "dispo", commentaire=None).json()["commentaire"] is None and dispo15("jou15", 9, 4, "dispo", commentaire="Si besoin").status_code == 200, "mot effacé")
    ok(dispo15("jou15", 9, 4, "dispo", sauf=["samedi"]).status_code == 422 and dispo15("jou15", 9, 4, "peut-etre").status_code == 422, "créneau ou statut inconnu : refusé")
    r = dispo15("jou15", 9, 5, "indispo", sauf=["sam-ap"], voiture=True)
    ok((r.json()["sauf"], r.json()["voiture"]) == ([], False), "indisponible : ni créneau ni voiture")
    v_ = mes15("jou15")
    ok([(x["joueur_id"], x["brule_en"], x["peut"]) for x in v_["joueurs"]] == [(Q[9], 3, [1, 2, 3])]
       and [(d["journee"], d["statut"]) for d in v_["joueurs"][0]["dispos"]] == [(4, "dispo"), (5, "indispo")]
       and v_["journees"][3]["creneaux"] == [{"code": "sam-ap", "date": "2029-11-17", "heure": "14:00", "equipes": [f"Club Test {n}" for n in (1, 2, 3, 4)]}],
       f"mes dispos : équipes où je peux encore jouer, moments de chaque journée {v_}")
    phase15 = lambda qui, i, statut, **kw: req("PUT", "/dispos/phase", tok(qui), json={**P15, "joueur_id": Q[i], "statut": statut, **kw})
    r = phase15("jou15", 9, "reserve")
    ok(r.status_code == 200 and [(d["journee"], d["statut"]) for d in r.json()["dispos"]] == [(4, "dispo"), (5, "indispo")], "toute la phase : les réponses déjà données restent")
    r = phase15("jou15", 9, "incertain", toutes=True)
    ok([(d["journee"], d["statut"], d["voiture"]) for d in r.json()["dispos"]] == [(4, "incertain", True), (5, "incertain", False)], "toutes : remplacées, à venir seulement")
    ok(phase15("jou15", 10, "dispo").status_code == 403 and phase15("cap15", 13, "dispo").status_code == 200 and dispo15("jou15", 9, 3, "dispo").status_code == 409,
       "pour soi ou ses enfants ; le capitaine pour tous ; pas une journée passée")
    ok(dispo15("jou15", 9, 5, None).json()["statut"] is None and [d["journee"] for d in mes15("jou15")["joueurs"][0]["dispos"]] == [4], "réponse effacée")

    # --- Tableau des dispos, relance
    tab15 = lambda qui: get("/championnat/dispos", tok(qui), params=P15)
    ok(tab15("lib15").status_code == 403 and tab15("jou15").status_code == 403 and tab15("bur").status_code == 200, "tableau des dispos : capitaines et bureau")
    t_ = tab15("cap15").json()
    tj = {x["joueur_id"]: x for x in t_["joueurs"]}
    ok(len(tj) == 16 and all(x["attendu"] for x in tj.values()) and {j for j, x in tj.items() if x["compte"]} == {Q[9], Q[10], Q[16]}, "joueurs attendus : ceux qui ont joué, même sans effectif saisi")
    ok((tj[Q[9]]["equipe"], tj[Q[9]]["peut"], tj[Q[9]]["dispos"]["4"]["statut"], tj[Q[9]]["dispos"]["4"]["sauf"]) == (3, [1, 2, 3], "incertain", ["sam-so", "dim-ap"]), f"une ligne {tj[Q[9]]}")
    ok([(k["journee"], k["places"], k["relance"]) for k in t_["journees"]] == [(1, 16, False), (2, 16, False), (3, 8, False), (4, 16, False), (5, 16, False)],
       f"places à pourvoir (ni équipe exempte, ni rencontre gagnée par forfait) {t_['journees']}")
    TOK15 = {appareil(k, f"{k}-1")[1]: k for k in ("cap15", "jou15", "par15", "lib15")}
    recus15 = lambda msgs: sorted((TOK15[m["to"]], m["title"]) for m in msgs)
    relance15 = lambda qui, k: envoi4(qui, "POST", "/championnat/dispos/relance", {**P15, "journee": k})
    ok(relance15("jou15", 4)[0].status_code == 403 and relance15("cap15", 3)[0].status_code == 409 and relance15("cap15", 9)[0].status_code == 409, "relance : capitaine ou bureau, journée à venir")
    r, msgs = relance15("cap15", 4)
    ok(r.json() == {"relances": 2, "sans_compte": 12} and recus15(msgs) == [("cap15", "Dispo pour la J4 ?"), ("par15", "Dispo pour la J4 ?")],
       f"relance : comptes des joueurs sans réponse et parents, pas ceux qui ont répondu {r.text} {recus15(msgs)}")
    r, msgs = relance15("bur", 4)
    ok(r.status_code == 409 and msgs == [] and [k["relance"] for k in tab15("bur").json()["journees"]] == [False] * 3 + [True, False], "une fois par jour et par journée")
    H15[0] = datetime(2029, 11, 6, 10, 0, tzinfo=PARIS)
    for i in Q:
        dispo15("cap15", i, 4, "dispo")
    ok(relance15("cap15", 4)[0].json()["detail"] == "Tout le monde a répondu.", "tout le monde a répondu")
    ok(phase15("cap15", 10, "dispo").status_code == 200, "réponse pour la J5")
    H15[0] = datetime(2029, 11, 25, 10, 0, tzinfo=PARIS)
    expo.vider()
    ok(tache(TASKS).json()["rappels_dispos"] == 1 and recus15([m for m in expo.messages() if m["title"] == "Disponibilités"]) == [("jou15", "Disponibilités"), ("par15", "Disponibilités")],
       "rappel à J-7 : les joueurs de la phase sans réponse, même hors effectif")
    H15[0] = datetime(2029, 11, 5, 10, 0, tzinfo=PARIS)
    sql("DELETE FROM disponibilites WHERE saison = ?", (S15,))

    # --- Prévision : toutes les rencontres à venir, capitaines et bureau
    def prev15(qui="bur", **params):
        r_ = get("/championnat/prevision", tok(qui), params={**P15, **params})
        ok(r_.status_code == 200, f"prévision {r_.text[:200]}")
        return r_.json(), {(k["journee"], next(e["numero"] for e in r_.json()["equipes"] if e["id"] == x["equipe_id"])): x for k in r_.json()["journees"] for x in k["rencontres"]}

    ok(get("/championnat/prevision", tok("lib15"), params=P15).status_code == 403 and get("/championnat/prevision", tok("bur"), params={**P15, "mode": "x"}).status_code == 422, "prévision : droits, mode")
    p_, px = prev15()
    ids15 = lambda x: [j["joueur_id"] for j in x["joueurs"]]
    ok(sorted(px) == [(4, 1), (4, 2), (4, 3), (4, 4), (5, 1), (5, 2), (5, 3), (5, 4)] and all(len(x["joueurs"]) == 4 and x["manque"] == 0 and x["gardee"] is None for x in px.values()),
       f"huit rencontres à venir, toutes complètes {sorted(px)}")
    ok(ids15(px[(4, 1)]) == [Q[1], Q[2], Q[3], Q[4]] and ids15(px[(4, 2)]) == [Q[5], Q[6], Q[7], Q[8]] and ids15(px[(4, 3)]) == [Q[9], Q[10], Q[11], Q[12]]
       and ids15(px[(4, 4)]) == [Q[13], Q[14], Q[15], Q[16]] and p_["types"] == [] and p_["types_pour"] is None, "équipes habituelles d'après les feuilles")
    ok(set(px[(4, 3)]["joueurs"][0]) == {"joueur_id", "prenom", "nom", "sexe", "points", "equipe", "dispo", "voiture", "brule"} and px[(4, 3)]["alertes"] == [], f"forme d'une ligne {px[(4, 3)]['joueurs'][0]}")
    ok({x["joueur_id"]: (x["joues"], x["brule_en"], x["brule_fin"], x["plan"]) for x in p_["joueurs"]}[Q[12]] == (1, None, 3, {"4": 3, "5": 3}), "bilan d'un joueur : joué, brûlage avant et après, équipe de chaque journée")
    dispo15("cap15", 1, 4, "indispo")
    dispo15("cap15", 5, 4, "dispo", voiture=True)
    p_, px = prev15("cap15")
    monte = next(j for j in px[(4, 1)]["joueurs"] if j["joueur_id"] == Q[5])
    ok(ids15(px[(4, 1)]) == [Q[2], Q[3], Q[4], Q[5]] and (monte["equipe"], monte["brule"], monte["dispo"], monte["voiture"]) == (2, None, "dispo", True),
       f"absent remplacé par un joueur de l'équipe 2, pas encore brûlé en 1 {px[(4, 1)]['joueurs']}")
    ok([x["gere"] for x in px.values()] == [False, False, True, False] * 2 and [e["gere"] for e in p_["equipes"]] == [False, False, True, False], "rencontres que je gère")
    dispo15("cap15", 1, 5, "indispo")
    dispo15("cap15", 8, 5, "indispo")
    dispo15("cap15", 6, 5, "indispo")
    px = prev15()[1]
    monte = [j for j in px[(5, 1)]["joueurs"] if j["equipe"] == 2]
    ok([(j["joueur_id"], j["brule"]) for j in monte] in ([(Q[5], 1)], [(Q[7], None)]), f"deux fois en équipe 1 : brûlé en 1, annoncé sur la ligne {monte}")
    ok(prev15(mode="niveau")[0]["mode"] == "niveau", "mode : les plus forts d'abord")

    # --- Brouillons : ceux des équipes que je gère, personne n'est prévenu
    brouillons15 = lambda qui, *compos: envoi4(qui, "POST", "/championnat/prevision/brouillons", {"compositions": [{"rencontre_id": rid, "joueurs": js} for rid, js in compos]})
    R34, R44 = renc15(3, 4), renc15(4, 4)
    r, msgs = brouillons15("cap15", (R34, [Q[9], Q[10], Q[11]]))
    ok(r.json() == {"enregistrees": 1} and msgs == [] and sql("SELECT compo_publiee_le FROM rencontres WHERE id = ?", (R34,)) == [(None,)]
       and [x[0] for x in sql("SELECT joueur_id FROM compositions WHERE rencontre_id = ? ORDER BY position", (R34,))] == [Q[9], Q[10], Q[11]], f"brouillon enregistré, sans convocation {r.text}")
    ok(brouillons15("cap15", (R34, [Q[9]]), (R44, [Q[13]]))[0].status_code == 403 and len(sql("SELECT 1 FROM compositions WHERE rencontre_id = ?", (R34,))) == 3,
       "une équipe que je ne gère pas : tout est refusé, rien ne change")
    ok([brouillons15("bur", *x)[0].status_code for x in (((R34, [Q[9], Q[9]]),), ((R34, [Q[9]]), (R34, [Q[10]])), ((R34, [Q[i] for i in range(1, 6)]),), ((R34, [999999]),), ((999999, [Q[1]]),), ((R34, []),))]
       == [400, 400, 400, 404, 404, 422], "joueur ou rencontre en double, trop de joueurs, inconnus, composition vide")
    px = prev15()[1]
    ok((px[(4, 3)]["gardee"], ids15(px[(4, 3)]), px[(4, 3)]["manque"]) == ("brouillon", [Q[9], Q[10], Q[11]], 1) and prev15(garder="false")[1][(4, 3)]["gardee"] is None, "brouillon gardé, ou refait")
    compo5("cap15", R34, [Q[9], Q[10], Q[11], Q[12]], True)
    ok(brouillons15("cap15", (R34, [Q[9]]))[0].status_code == 409 and prev15(garder="false")[1][(4, 3)]["gardee"] == "publiee"
       and brouillons15("bur", (renc15(1, 1), [Q[1]]))[0].status_code == 409, "composition publiée ou rencontre passée : intouchable")

    # --- Discussions des matchs et des journées
    for n, js in ((3, (9, 10, 11, 12)), (4, (13, 14, 15, 16))):
        req("PUT", f"/equipes/{eq15(n)}/joueurs", tok("bur"), json={"joueurs": [{"joueur_id": Q[i]} for i in js]})
    ok(get(f"/equipes/{eq15(3)}", tok("cap15")).json()["effectif_saisi"], "effectif choisi par le bureau")
    canaux15 = lambda qui: {c["code"]: c for c in get("/canaux", tok(qui), params={"matchs": "true"}).json()}
    J15, M3, M4 = f"journee:{S15}:1:4", f"match:{R34}", f"match:{R44}"
    ok({c["type"] for c in get("/canaux", tok("jou15")).json()} <= {"general", "equipe", "parents"}, "version précédente de l'app : aucun type nouveau")
    vus15 = {k: [c for c in canaux15(k) if c.startswith(("match", "journee"))] for k in ("jou15", "cap15", "par15", "lib15", "bur")}
    ok(vus15 == {"jou15": [J15, M3], "cap15": [J15, M3], "par15": [J15, M4], "lib15": [], "bur": []},
       f"à moins de 14 jours : la journée et le match de chacun ; le bureau, seulement si quelqu'un y a écrit {vus15}")
    c_ = canaux15("jou15")
    ok((c_[M3]["nom"], c_[M3]["type"], c_[M3]["match"], c_[M3]["suivi"], c_[M3]["epingler"]) == ("Club Test 3 – ADV 34 1", "match", {"rencontre_id": R34, "journee": 4, "date": "2029-11-17", "heure": "14:00"}, True, False)
       and (c_[J15]["nom"], c_[J15]["match"]["rencontre_id"]) == ("Journée 4, toutes les équipes", None) and canaux15("cap15")[M3]["epingler"], f"forme des discussions {c_[M3]}")
    r = get(f"/rencontres/{R34}/discussions", tok("jou15"))
    ok([c["code"] for c in r.json()] == [M3, J15] and get(f"/rencontres/{R34}/discussions", tok("lib15")).json() == [] and [c["code"] for c in get(f"/rencontres/{R44}/discussions", tok("jou15")).json()] == [J15],
       f"page du match : sa discussion et celle de la journée {r.text[:300]}")
    ID3, IDJ = c_[M3]["id"], c_[J15]["id"]
    expo.vider()
    ok(post(f"/canaux/{ID3}/messages", tok("cap15"), json={"contenu": "RDV 13 h 15 à la salle"}).status_code == 200 and recus15(expo.messages()) == [("jou15", "Club Test 3 – ADV 34 1")],
       f"message : les joueurs du match prévenus, pas le bureau ni les autres équipes {expo.messages()}")
    ok(get(f"/canaux/{ID3}/messages", tok("lib15")).status_code == 404 and get(f"/canaux/{ID3}/messages", tok("par15")).status_code == 404
       and post(f"/canaux/{ID3}/messages", tok("par15"), json={"contenu": "x"}).status_code == 404, "discussion d'un autre match : introuvable")
    c_ = canaux15("bur")
    ok(M3 in c_ and c_[M3]["suivi"] is False and c_[M3]["non_lus"] == 1 and accueil7("bur")["non_lus"]["matchs"] == 0, "bureau : la voit une fois ouverte, sans être notifié ni relancé à l'accueil")
    ok(accueil7("jou15")["non_lus"]["matchs"] == 1 and get(f"/canaux/{ID3}/messages", tok("jou15")).json()["canal"]["match"]["rencontre_id"] == R34 and accueil7("jou15")["non_lus"]["matchs"] == 0,
       "accueil : non lu jusqu'à la lecture")
    expo.vider()
    post(f"/canaux/{IDJ}/messages", tok("par15"), json={"contenu": "Qui peut dépanner ?"})
    ok({x[0] for x in recus15([m for m in expo.messages() if m["to"] in TOK15])} == {"cap15", "jou15"}, "journée : tous les joueurs du championnat, et les capitaines")
    ok({U[k]["id"] for k in ("cap15", "jou15", "bur")} <= {m["id"] for m in get(f"/canaux/{ID3}/membres", tok("jou15")).json()} and U["par15"]["id"] not in {m["id"] for m in get(f"/canaux/{ID3}/membres", tok("jou15")).json()},
       "membres de la discussion d'un match")
    compo5("bur", R44, [Q[13], Q[14], Q[12]])
    ok(M4 not in canaux15("jou15"), "brouillon : personne n'est encore au courant")
    lier("lib15", Q[12], "moi")
    ok([c for c in canaux15("lib15") if c.startswith("match")] == [M3], "joueur de l'équipe 3")
    compo5("bur", R44, [Q[13], Q[14], Q[12]], True)
    ok([c for c in canaux15("lib15") if c.startswith("match")] == [M3, M4], "convoqué dans une autre équipe : il rejoint sa discussion")
    ok(req("PUT", f"/canaux/{ID3}/suivi", tok("jou15"), json={"suivi": False}).status_code == 200 and canaux15("jou15")[M3]["suivi"] is False, "notifications coupées pour ce match")
    H15[0] = datetime(2029, 11, 25, 10, 0, tzinfo=PARIS)
    ok(M3 not in canaux15("jou15") and f"journee:{S15}:1:5" in canaux15("jou15") and get(f"/canaux/{ID3}/messages", tok("jou15")).status_code == 200
       and [c["code"] for c in get(f"/rencontres/{R34}/discussions", tok("jou15")).json()] == [M3, J15], "huit jours après : hors de la liste, encore lisible depuis la page du match")
    H15[0] = datetime(2029, 10, 1, 10, 0, tzinfo=PARIS)
    ok([c for c in canaux15("jou15") if c.startswith("journee")] == [f"journee:{S15}:1:2"], "à moins de 14 jours : la seule J2")
    H15[0] = datetime(2029, 10, 25, 10, 0, tzinfo=PARIS)
    ok([c for c in canaux15("jou15") if c.startswith("journee")] == [J15, f"journee:{S15}:1:3"] and M3 in canaux15("jou15"), f"la prochaine journée dès la fin de la précédente, même à plus de 14 jours {list(canaux15('jou15'))}")
    H15[0] = datetime(2029, 11, 5, 10, 0, tzinfo=PARIS)
    ID4 = canaux15("lib15")[M4]["id"]
    post(f"/canaux/{ID4}/messages", tok("lib15"), json={"contenu": "Présent"})
    ok(req("DELETE", f"/rencontres/{R44}", tok("bur")).status_code == 200 and nb("canaux", "id = ?", (ID4,)) == 0 and nb("messages", "canal_id = ?", (ID4,)) == 0 and nb("canal_etats", "canal_id = ?", (ID4,)) == 0,
       "rencontre supprimée : sa discussion aussi")
    sql("UPDATE messages SET date = '2028-10-01 10:00:00' WHERE canal_id = ?", (ID3,))
    ok(tache(TASKS).json()["messages_effaces"] >= 1 and nb("messages", "canal_id = ?", (ID3,)) == 0, "messages d'un match effacés après un an")

    # --- Fin de phase : feuilles toujours lues chaque jour, équipes de départ de la phase suivante
    for (n, k), js in {(n, k): {1: (1, 2, 3, 4), 2: (5, 6, 7, 8), 3: (9, 10, 11, 12), 4: (13, 14, 15, 16)}[n] for n in (1, 2, 3, 4) for k in (4, 5)}.items():
        faux_fftt.feuilles[f"15{n}{k}"] = feuille11(f"CLUB TEST {n}", f"ADV {n}{k} 1", "8", "6", [nom15(i) for i in js], ADVS)
    poules15(5)
    H15[0] = datetime(2029, 12, 20, 10, 0, tzinfo=PARIS)
    oublier_fftt()
    faux_fftt.vider()
    r = tache(TASKS).json()["fftt_championnat"]
    ok(r["feuilles"] == 19 and faux_fftt.flux().count("xml_chp_renc") == 19, f"phase finie : ses feuilles restent en cache {r}")
    r = get("/championnat/prevision", tok("cap15")).json()
    ok((r["saison"], r["phase"], r["journees"], r["types_pour"]) == (S15, 1, [], {"saison": S15, "phase": 2}) and [[j["joueur_id"] for j in t["titulaires"]] for t in r["types"]][:2]
       == [[Q[1], Q[2], Q[3], Q[4]], [Q[5], Q[6], Q[7], Q[8]]], f"sans rencontre à venir : équipes de départ de la phase 2 {r['types']}")
    ok(get("/championnat", tok("jou15")).json()["courante"] == {"saison": S15, "phase": 1, "en_cours": True}, "pas encore de calendrier : l'app reste sur la phase 1")
    # Calendrier de la phase 2 publié pendant les vacances : l'app s'ouvre dessus sans attendre janvier
    faux_fftt.equipes[NUMERO].append(equipe11("321", "CLUB TEST 1 - Phase 2", "L99_REGIONALE 3 Phase 2 Poule 1", "921", "821"))
    faux_fftt.poules[("921", "821")] = {"tour": [tour11(1, "19/01/2030", "CLUB TEST 1", "ADV P 1", "", "", "1601", "321", "501"),
                                                 tour11(2, "02/02/2030", "CLUB TEST 1", "ADV R 1", "", "", "1602", "321", "502")]}
    oublier_fftt()
    ok(tache(TASKS).json()["fftt_championnat"]["feuilles"] == 19 and sql("SELECT phase FROM equipes WHERE saison = ? AND numero = 1 ORDER BY phase", (S15,)) == [(1,), (2,)],
       "équipe de la phase 2 créée")
    nouveau_compte("tit15", "Abel", "Quinze")
    lier("tit15", Q[1], "moi")
    r = get("/championnat", tok("tit15")).json()
    ok((r["phase"], r["courante"], r["dispos_a_donner"], r["equipes"][0]["mienne"]) == (2, {"saison": S15, "phase": 2, "en_cours": False}, 2, True), f"équipes : la phase à jouer {r['courante']}")
    ok(get("/championnat", tok("tit15"), params=P15).json()["phase"] == 1, "la phase 1 reste consultable")
    r = get("/dispos", tok("tit15")).json()
    ok((r["phase"], [k["journee"] for k in r["journees"]], r["encadre"]) == (2, [1, 2], False), "dispos demandées pour la phase 2")
    r = get("/accueil", tok("tit15")).json()
    ok((r["a_faire"]["dispos"], r["rencontre"]["phase"], r["rencontre"]["journee"], [m["joueur_id"] for m in r["rencontre"]["mes"]]) == (2, 2, 1, [Q[1]]), f"accueil : prochaine rencontre de son équipe habituelle {r['rencontre']}")
    ok([(e["numero"], e["mienne"], e["derniere"]["journee"], (e["prochaine"] or {}).get("date")) for e in r["equipes"]]
       == [(1, True, 5, "2030-01-19"), (2, False, 5, None), (3, False, 5, None), (4, False, 5, None)], f"accueil : places et résultats de la phase finie, prochaine rencontre de la suivante {r['equipes']}")
    r = get("/championnat/dispos", tok("cap15"))
    ok(r.status_code == 200 and r.json()["phase"] == 2 and get("/championnat/brulage", tok("cap15")).json()["phase"] == 2
       and get("/championnat/dispos", tok("tit15")).status_code == 403, "un capitaine de la phase 1 prépare la suivante")
    ok(next(x["equipe"] for x in get("/championnat/brulage", tok("cap15")).json()["joueurs"] if x["joueur_id"] == Q[1]) == 1, "brûlage à zéro : équipe habituelle de la phase 1")
    d2_ = {"saison": S15, "phase": 2, "joueur_id": Q[1], "journee": 1, "statut": "dispo"}
    ok(req("PUT", "/dispos", tok("cap15"), json=d2_).status_code == 200 and req("PUT", "/dispos", tok("jou15"), json=d2_).status_code == 403,
       "il note une réponse reçue de vive voix ; un autre joueur ne le peut pas")
    ok(get("/accueil", tok("tit15")).json()["a_faire"]["dispos"] == 1, "une dispo de moins à donner")
    # Janvier : l'équipe habituelle vient encore de la première phase ; ses feuilles sont relues chaque jour jusqu'à la J2
    H15[0] = datetime(2030, 1, 5, 10, 0, tzinfo=PARIS)
    oublier_fftt()
    faux_fftt.vider()
    ok(tache(TASKS).json()["fftt_championnat"]["feuilles"] == 19, "début de la phase 2 : feuilles de la première")
    sql("DELETE FROM equipe_joueurs")
    r = get("/championnat/prevision", tok("bur")).json()
    ok((r["phase"], len(r["journees"]), [j["joueur_id"] for j in r["journees"][0]["rencontres"][0]["joueurs"]]) == (2, 2, [Q[1], Q[2], Q[3], Q[4]]), f"phase 2 : équipes d'après la phase 1 {r['journees'][:1]}")
    ok(all(x["brule_en"] is None for x in r["joueurs"]), "brûlage remis à zéro")
    faux_fftt.equipes.clear()
    oublier_fftt()
print(f"[{ENGINE}] Lot 15 : brûlage, prévision, discussions OK")


# =====================================================================================================================
# LOT 16 : doubles (bilan, paires conseillées), notifications par rôle, messages reçus et lus
# =====================================================================================================================
securite.reinitialiser_limite()
nouvelle_section()
faux_fftt.vider()


# --- Lecture des parties d'une feuille : côté, manches, points moyens ; ni absent, ni double contre un joueur seul
def feuille16(gauche, droite, parties, a="A 1", b="B 1", score=("8", "6")):
    """Feuille lue de l'API : joueurs « NOM Prénom » avec leurs points, parties (gauche, droite, détail vu de la gauche)."""
    def cote16(js, c):
        return {f"xj{c}": js[0], f"xc{c}": f"M {js[1]}pts" if js[1] else ""}
    recs = [{"_": "resultat", "equa": a, "equb": b, "resa": score[0], "resb": score[1]}]
    recs += [{"_": "joueur", **cote16(g, "a"), **cote16(d, "b")} for g, d in itertools.zip_longest(gauche, droite, fillvalue=("", None))]
    for g, d, detail in parties:
        gagne = sum(not x.startswith("-") for x in detail.split()) > len(detail.split()) / 2
        recs.append({"_": "partie", "ja": g, "jb": d, "scorea": "1" if gagne else "-", "scoreb": "-" if gagne else "1", "detail": detail})
    return recs


G16 = [("UN Ana", 1000), ("DEUX Bob", 900), ("TROIS Cyr", 800), ("QUATRE Dan", None)]
D16 = [("ADV Ed", 700), ("ADV Flo", 600), ("ADV Gil", 650)]
f16_ = ef.feuille_de(feuille16(G16, D16, [("UN Ana", "ADV Ed", "05 -08 09 07"), ("DEUX Bob", "ABSENT Absent", "00 00 00"),
                                          ("UN Ana et DEUX Bob", "ADV Ed et ADV Flo", "05 -08 -09 07 11"), ("TROIS Cyr et QUATRE Dan", "ADV Gil", "00 00 00"),
                                          ("TROIS Cyr et QUATRE Dan", "ADV Gil et ADV Flo", "-05 -08 -09")]))
vues16 = [(len(x.ici), x.points, x.points_face, x.gagnee, x.manches) for x in ef.parties(f16_, "A 1")]
ok(vues16 == [(1, 1000, 700, True, (3, 1)), (2, 950, 650, True, (3, 2)), (2, None, 625, False, (0, 3))], f"parties du côté gauche {vues16}")
ok([(x.points, x.points_face, x.gagnee, x.manches) for x in ef.parties(f16_, "B 1")] == [(700, 1000, False, (1, 3)), (650, 950, False, (2, 3)), (625, None, True, (3, 0))]
   and ef.parties(f16_, "C 1") == [], "les mêmes, vues de l'autre côté ; équipe absente de la feuille")
b16_ = {x["nom"]: x["total"] for x in ef.bilans([("e", f16_, "A 1")])}
ok(b16_["QUATRE Dan"] == {"rencontres": 1, "victoires": 0, "defaites": 0, "doubles_v": 0, "doubles_d": 1, "perfs": 0} and b16_["DEUX Bob"]["victoires"] == 0,
   f"bilan individuel : ni l'absent ni le double contre un joueur seul ne comptent {b16_}")


# --- Force d'une paire : points, puis entente
def partie16(ecart, gagnes, perdus):
    return ef.Partie(("a", "b"), ("c", "d"), 1000 + ecart, 1000, gagnes > perdus, (gagnes, perdus))


ok(doubles.chance(1000, 1000) == 0.5 and round(doubles.chance(1100, 1000), 2) == 0.71 and round(doubles.chance(1000, 1100), 2) == 0.29
   and doubles.chance(3000, 500) < 1, "chance d'un double : 71 % pour 100 points de plus en moyenne")
ok(doubles.attendues(partie16(0, 3, 1)) == 2 and round(doubles.attendues(partie16(100, 3, 0)), 2) == 1.86
   and doubles.attendues(ef.Partie(("a", "b"), ("c", "d"), None, 900, True, (3, 1))) == 3, "manches annoncées par les points ; feuille sans points : celles qui ont été gagnées")
ok(doubles.entente([]) == 0 and doubles.entente([partie16(0, 3, 0)]) > 0 > doubles.entente([partie16(0, 0, 3)])
   and doubles.entente([partie16(0, 3, 0)] * 3) > doubles.entente([partie16(0, 3, 0)]) and abs(doubles.entente([partie16(0, 2, 2)])) < 1e-9
   and doubles.entente([partie16(300, 3, 0)] * 7) < 60 < doubles.entente([partie16(-300, 3, 0)] * 7) < 300, "entente : résultats ensemble, à la mesure de leur nombre et de l'exploit")
ok([doubles.serree(*x) for x in ((0, 1, 1), (2, 1, 1), (2, 0, 2), (-2, 1, 1), (-2, 2, 0), (4, 2, 0), (0, 0, 0))] == [True, True, False, True, False, False, False],
   "rencontre à un double près : un nul, ou deux parties d'écart et un double qui pouvait basculer")

# --- Façons de former les doubles, et la meilleure
ok([len(doubles.combinaisons(range(n_))) for n_ in (2, 3, 4, 5, 6)] == [1, 3, 3, 15, 45]
   and all(len(set(p_) | set(q_)) == 4 for p_, q_ in doubles.combinaisons(range(6))), "trois façons à quatre joueurs ; chacun ne joue qu'un double")


def club16(paires=None):
    """paires : {(joueur, joueur): [parties]}"""
    d = doubles.Doubles(defaultdict(list), defaultdict(list), defaultdict(list))
    for p_, ps in (paires or {}).items():
        d.paires[frozenset(p_)] += ps
    return d


def conseil16(points, faces=(), paires=None, mains="", styles=""):
    """mains : « ggdd » (« . » : inconnue) ; styles : initiales (attaque, bloc, defense, tout)."""
    main_ = {"g": "gaucher", "d": "droitier"}
    style_ = {"a": "attaque", "b": "bloc", "d": "defense", "t": "tout"}
    qui = {i: doubles.Joueur(p_, main_.get(m_), style_.get(s_)) for i, (p_, m_, s_) in enumerate(itertools.zip_longest(points, mains, styles), 1)}
    choix_, raison = doubles.conseiller(qui, club16(paires), faces)
    return [c_.paires for c_ in choix_], raison, choix_


c16_, raison_, choix_ = conseil16((1000, 1000, 1000, 1000))
ok(len(c16_) == 3 and raison_ == "serre" and all(abs(x.gagnes - 1) < 1e-9 for x in choix_), f"quatre joueurs égaux : les trois se valent {choix_}")
c16_, raison_, choix_ = conseil16((1300, 1100, 900, 700), (850,))
ok(c16_[0] == ((1, 4), (2, 3)) and raison_ == "equilibre", f"équipe plus forte : des paires équilibrées {c16_} {raison_}")
c16_, raison_, choix_ = conseil16((1300, 1100, 900, 700), (1150,))
ok(c16_[0] == ((1, 2), (3, 4)) and raison_ == "forte" and choix_[0].chances[0] > 0.5 > choix_[0].chances[1], f"équipe plus faible : une paire forte, la première citée {c16_} {raison_}")
c16_, raison_, _ = conseil16((1000, 1000, 1000, 1000), (), {(1, 3): [partie16(0, 3, 0)] * 3})
ok(c16_[0] == ((1, 3), (2, 4)) and raison_ == "entente", f"des résultats meilleurs que les points {c16_} {raison_}")
c16_, raison_, _ = conseil16((1000, 1000, 1000, 1000), (), {(1, 4): [partie16(0, 2, 2)] * 3})
ok(c16_[0] in (((1, 4), (2, 3)), ((2, 3), (1, 4))) and raison_ == "habitude", f"à égalité : la paire qui a l'habitude de jouer ensemble {c16_} {raison_}")
c16_, raison_, _ = conseil16((1000, 1000, 1000, 1000), (), {(1, 2): [partie16(0, 0, 3)] * 2, (3, 4): [partie16(0, 0, 3)] * 2})
ok(((1, 2), (3, 4)) == tuple(sorted(c16_[-1])), f"des paires qui perdent : en dernier {c16_}")
ok(conseil16((1200, 1000, 800), (1000,))[:2] == ([((1, 2),), ((1, 3),), ((2, 3),)], "forte") and conseil16((1000, 900))[:2] == ([((1, 2),)], None)
   and conseil16((1000,))[:2] == ([], None), "trois joueurs : un seul double, les deux meilleurs ; deux joueurs : pas de choix")
ok(len(conseil16((1000, 990, 980, 970, 960, 950))[0]) == 3 and conseil16((None, None, None, None))[1] == "serre", "six joueurs : les trois meilleures façons ; joueurs sans points")
alea = random.Random(16)
for _ in range(60):
    pts_ = [alea.randint(500, 1500) for _ in range(4)]
    faces_ = [alea.randint(500, 1500) for _ in range(alea.randint(1, 4))]
    _, _, choix_ = conseil16(pts_, faces_)
    vrai_ = max(sum(sum(doubles.chance((pts_[i] + pts_[j]) / 2, f_) for f_ in faces_) / len(faces_) for i, j in (p_, q_))
                for p_, q_ in (((0, 1), (2, 3)), ((0, 2), (1, 3)), ((0, 3), (1, 2))))
    if abs(choix_[0].gagnes - vrai_) > 1e-9:
        ok(False, f"meilleure combinaison {pts_} {faces_}")
ok(True, "sans résultat ensemble : la combinaison qui gagne le plus de doubles")

# --- Mains et styles de jeu : l'accord de deux partenaires, que leurs résultats corrigent
J16 = doubles.Joueur
ok([doubles.accords(J16(1, *x), J16(1, *y)) for x, y in ((("gaucher", None), ("droitier", None)), (("droitier", None), ("droitier", None)), (("gaucher", None), ("gaucher", "attaque")),
                                                         (("gaucher", "bloc"), ("droitier", "attaque")), ((None, "defense"), ("gaucher", "defense")), ((None, "defense"), (None, "attaque")),
                                                         ((None, "attaque"), (None, "attaque")), ((None, "tout"), (None, "bloc")), ((None, "bloc"), (None, "defense")), ((None, None), ("gaucher", "attaque")))]
   == [["mains"], [], [], ["mains", "attaque_bloc"], ["defense_defense"], ["attaque_defense"], [], [], [], []], "accords : une main de chaque côté, styles qui se complètent ou se gênent ; rien s'il en manque un")
ok(doubles.reperes(J16(1, "gaucher", "attaque"), J16(1, "droitier", "defense")) == ["mains"] and doubles.reperes(J16(1, None, "attaque"), J16(1, None, "defense")) == [], "montré : ce qui va bien ensemble, jamais ce qui va moins bien")
ok(doubles.entente([], 20) == 20 and doubles.entente([partie16(0, 3, 0)], 20) > 20 > doubles.entente([partie16(0, 0, 3)], 20) and doubles.entente([partie16(0, 0, 3)] * 2, 20) < 0
   and 15 < doubles.entente([partie16(0, 3, 1)]) < 20 < doubles.entente([partie16(0, 3, 0)]) < 25, "un gaucher et un droitier : autant qu'un double gagné ensemble ; deux doubles perdus l'effacent")
c16_, raison_, choix_ = conseil16((1000,) * 4, mains="ggdd")
ok({frozenset(p_) for p_ in c16_[0]} in ({frozenset((1, 3)), frozenset((2, 4))}, {frozenset((1, 4)), frozenset((2, 3))}) and c16_[-1] == ((1, 2), (3, 4)) and raison_ == "jeu"
   and abs(choix_[0].gagnes - 1.09) < 0.001 and choix_[-1].gagnes == 1, f"deux gauchers : chacun avec un droitier {c16_} {raison_}")
ok(conseil16((1000,) * 4, mains="gddd")[1] == "serre" and conseil16((1000,) * 4, mains="gg..")[1] == "serre", "un seul gaucher joue toujours avec un droitier ; mains inconnues : rien à en dire")
c16_, raison_, _ = conseil16((1000,) * 4, styles="aabb")
ok(c16_[-1] == ((1, 2), (3, 4)) and raison_ == "jeu", f"chaque attaquant avec un bloqueur {c16_} {raison_}")
c16_, raison_, _ = conseil16((1000,) * 4, styles="aadd")
ok({frozenset(p_) for p_ in c16_[0]} == {frozenset((1, 2)), frozenset((3, 4))} and raison_ == "jeu", f"deux attaquants ensemble, deux défenseurs ensemble {c16_} {raison_}")
ok(conseil16((1000,) * 4, styles="tttt")[1] == conseil16((1000,) * 4, styles="a")[1] == "serre", "styles qui vont avec tout, ou inconnus")
c16_, raison_, _ = conseil16((1300, 1100, 900, 700), (1150,), mains="ggdd")
ok(c16_[0] == ((1, 2), (3, 4)) and raison_ == "forte", f"le niveau compte plus que la main {c16_} {raison_}")
c16_, raison_, _ = conseil16((1000,) * 4, (), {(1, 2): [partie16(0, 3, 0)] * 6}, mains="ggdd")
ok(c16_[0] == ((1, 2), (3, 4)) and raison_ in ("entente", "habitude"), f"deux gauchers qui gagnent ensemble le restent {c16_} {raison_}")
c16_, raison_, _ = conseil16((1000,) * 4, (), {(1, 3): [partie16(0, 0, 3)] * 3, (2, 3): [partie16(0, 0, 3)] * 3}, mains="ggdd")
ok(c16_[0] == ((1, 2), (3, 4)), f"un gaucher et un droitier qui perdent : les autres paires passent devant {c16_} {raison_}")
ok(conseil16((1000, 1000, 980), mains="ddg")[:2] == ([((1, 3),), ((2, 3),), ((1, 2),)], "jeu"), "à trois, un seul double : la main peut décider")
print(f"[{ENGINE}] Lot 16 : force des paires OK")


# --- Club du lot 15, avec les deux doubles de chaque feuille : bilan public, conseils aux capitaines
def en_flux(recs):
    return [(x["_"], {k: v for k, v in x.items() if k != "_"}) for x in recs]


PTS16 = {i: 1650 - 50 * i for i in Q}
FACE16 = {1: 1400, 2: 1200, 3: 1100, 4: 900}  # points de chaque adversaire, par équipe
FORMES16 = {(n, k): ((0, 1), (2, 3)) for n in (1, 2, 3, 4) for k in range(1, 6)}
FORMES16[(3, 5)] = ((0, 2), (1, 3))


def deux_doubles(n, k, js, gagnes):
    """Feuille d'une rencontre de l'équipe n : ses deux doubles (gagnés ou non, 3 manches à 1), un simple."""
    nous, eux = [(nom15(i), PTS16[i]) for i in js], [(x, FACE16[n]) for x in ADVS]
    duo = lambda js_, a_, b_: f"{js_[a_][0]} et {js_[b_][0]}"
    parties = [(nous[0][0], eux[0][0], "05 06 07")]
    parties += [(duo(nous, *f_), duo(eux, *g_), "05 -08 09 07" if g else "-05 08 -09 -07") for f_, g_, g in zip(FORMES16[(n, k)], ((0, 1), (2, 3)), gagnes)]
    return en_flux(feuille16(nous, eux, parties, f"CLUB TEST {n}", f"ADV {n}{k} 1"))


GAGNES16 = {(1, 1): (1, 1), (1, 2): (1, 1), (1, 3): (1, 1), (1, 4): (1, 0), (1, 5): (0, 1), (3, 1): (1, 0), (3, 2): (1, 0), (3, 4): (1, 0), (3, 5): (0, 0)}
EFF16 = {1: (1, 2, 3, 4), 2: (5, 6, 7, 8), 3: (9, 10, 11, 12), 4: (13, 14, 15, 16)}
for n, js in EFF16.items():
    for k in range(1, 6):
        if (n, k) not in ((3, 3), (4, 3)):
            faux_fftt.feuilles[f"15{n}{k}"] = deux_doubles(n, k, js, GAGNES16.get((n, k), (0, 1)))
faux_fftt.feuilles["1543"] = en_flux(feuille16([(nom15(i), PTS16[i]) for i in EFF16[4]], [], [], "CLUB TEST 4", "ADV 43 1", ("14", "0")))
faux_fftt.equipes[NUMERO] = [equipe11(str(300 + n), f"CLUB TEST {n} - Phase 1", div_, d1, f"80{n}") for n, (div_, d1) in DIV15.items()]
faux_fftt.equipes[NUMERO].append(equipe11("321", "CLUB TEST 1 - Phase 2", "L99_REGIONALE 3 Phase 2 Poule 1", "921", "821"))
poules15(5)
H15[0] = datetime(2029, 12, 20, 10, 0, tzinfo=PARIS)
ID16 = lambda i: f"979{i:05}"
with TestClient(api.app) as anon:
    # Bilan public des doubles
    budget_, rfftt.BUDGET = rfftt.BUDGET, -1
    b_ = anon.get("/public/equipes/doubles").json()
    ok((b_["feuilles"], b_["lues"], b_["incomplet"], b_["paires"]) == (19, 0, True, []) and all(e["doubles_v"] == 0 for e in b_["equipes"]), f"feuilles pas encore lues {b_}")
    rfftt.BUDGET = budget_
    r = anon.get("/public/equipes/doubles")
    b_ = r.json()
    ok(set(b_) == {"club", "source", "maj", "feuilles", "lues", "incomplet", "equipes", "paires"} and (b_["lues"], b_["incomplet"], b_["source"]) == (19, False, "FFTT"), f"bilan des doubles {r.text[:300]}")
    e16 = {(e["numero"], e["phase"]): e for e in b_["equipes"]}
    ok((e16[(1, 1)]["doubles_v"], e16[(1, 1)]["doubles_d"], e16[(1, 1)]["simples_v"], e16[(1, 1)]["simples_d"]) == (8, 2, 5, 0) and (e16[(4, 1)]["doubles_v"], e16[(4, 1)]["doubles_d"]) == (4, 4)
       and e16[(1, 2)]["doubles_v"] == 0 and (e16[(1, 1)]["division"], e16[(1, 1)]["championnat"]) == ("R3", "masculin"), f"par équipe, sans la rencontre gagnée par forfait {b_['equipes']}")
    ok([x["journee"] for x in e16[(1, 1)]["serrees"]] == [1, 2, 3, 4, 5] and e16[(1, 1)]["serrees"][0] == {"journee": 1, "adversaire": "ADV 11 1", "score_pour": 8, "score_contre": 6, "gagnes": 2, "perdus": 0}
       and [x["journee"] for x in e16[(3, 1)]["serrees"]] == [1, 2, 4], f"rencontres à un double près (8-6 avec un double gagné) {e16[(3, 1)]['serrees']}")
    p16 = {frozenset(j["id"] for j in p_["joueurs"]): p_ for p_ in b_["paires"]}
    ok(len(b_["paires"]) == 10 and p16[frozenset((ID16(1), ID16(2)))]["equipes"] == [{"cle": "301-801", "victoires": 4, "defaites": 1, "manches_g": 13, "manches_p": 7, "attendues": 14.01}]
       and [j["nom"] for j in b_["paires"][0]["joueurs"]] == ["Gaël QUINZE", "Hana QUINZE"] and b_["paires"][0]["equipes"][0]["victoires"] == 5, f"par paire, les plus victorieuses d'abord {b_['paires'][:2]}")
    ok("ADVERSE" not in r.text and "1500pts" not in r.text, "jamais les adversaires")
    faux_fftt.vider()
    ok(anon.get("/public/equipes/doubles").json() == b_ and not faux_fftt.appels, "bilan : du cache")
    b2_ = {x["id"]: x for x in anon.get("/public/equipes/bilan").json()["joueurs"]}
    ok((b2_[ID16(1)]["doubles_v"], b2_[ID16(1)]["doubles_d"], b2_[ID16(13)]["doubles_v"], b2_[ID16(13)]["rencontres"]) == (4, 1, 0, 5), "bilan individuel : les mêmes doubles")

    # Conseils : capitaines et bureau, pour la phase à jouer
    ok(get("/championnat/doubles", tok("lib15")).status_code == 403 and get("/championnat/doubles", tok("bur")).status_code == 200, "doubles conseillés : capitaines et bureau")
    d_ = get("/championnat/doubles", tok("cap15")).json()
    ok((d_["saison"], d_["phase"], d_["feuilles"], [e["numero"] for e in d_["equipes"]]) == (S15, 2, {"jouees": 19, "lues": 19}, [1]), f"phase à jouer {d_}")
    e_ = d_["equipes"][0]
    ok((e_["origine"], e_["joueurs"], e_["rencontre"]["journee"], e_["gere"]) == ("proposee", [Q[1], Q[2], Q[3], Q[4]], 1, False), f"joueurs proposés pour la prochaine rencontre {e_}")
    ok(e_["adversaires"] == {"points": 1400, "paires": 10, "division": "R3"} and len(e_["choix"]) == 3 and [sorted(p_["joueurs"]) for p_ in e_["choix"][0]["paires"]] == [[Q[1], Q[2]], [Q[3], Q[4]]],
       f"adversaires de la division, paires qui gagnent ensemble {e_['choix'][0]}")
    p_ = e_["choix"][0]["paires"][0]
    ok(set(p_) == {"joueurs", "chance", "accords", "victoires", "defaites", "manches_g", "manches_p", "attendues"} and p_["accords"] == [] and (p_["victoires"], p_["defaites"], p_["manches_g"]) == (4, 1, 13) and 80 <= p_["chance"] <= 88
       and round(sum(x["chance"] for x in e_["choix"][0]["paires"]) / 100, 1) == round(e_["choix"][0]["gagnes"], 1) and e_["raison"] in ("entente", "habitude", "equilibre", "forte", "serre"),
       f"chance de chaque paire et doubles gagnés en moyenne {e_['choix'][0]}")
    j_ = {x["joueur_id"]: x for x in d_["joueurs"]}
    ok(set(j_) == set(Q.values()) and [x["joueur_id"] for x in d_["joueurs"]][:3] == [Q[1], Q[2], Q[3]] and (j_[Q[9]]["victoires"], j_[Q[9]]["defaites"]) == (3, 1)
       and set(j_[Q[1]]) == {"joueur_id", "prenom", "nom", "sexe", "points", "main", "style", "victoires", "defaites"}, f"joueurs à choisir, avec leurs doubles {j_[Q[9]]}")
    conseil = lambda qui, n, *js, phase=1: get("/championnat/doubles/conseil", tok(qui), params={"equipe": eq15(n, phase), "joueurs": js})
    c_ = conseil("cap15", 3, Q[9], Q[10], Q[11], Q[12]).json()
    ok([(x["joueur_id"], x["victoires"], x["defaites"]) for x in c_["joueurs"]] == [(Q[9], 3, 1), (Q[10], 3, 1), (Q[11], 0, 4), (Q[12], 0, 4)] and c_["adversaires"]["division"] == "D2"
       and {len(x["paires"]) for x in c_["choix"]} == {2}, f"pour les joueurs choisis {c_}")
    ok([len(conseil("cap15", 3, *js).json()["choix"]) for js in ((Q[9], Q[10]), (Q[9], Q[10], Q[1]))] == [1, 3], "deux ou trois joueurs : un seul double")
    ok([conseil(*x).status_code for x in (("lib15", 3, Q[9], Q[10]), ("cap15", 3, Q[9]), ("cap15", 3, Q[9], Q[9]), ("cap15", 3, Q[9], 999999), ("cap15", 3, *(Q[i] for i in range(1, 8))))]
       == [403, 422, 400, 404, 422] and get("/championnat/doubles/conseil", tok("bur"), params={"equipe": 999999, "joueurs": [Q[1], Q[2]]}).status_code == 404, "droits, nombre de joueurs, joueur ou équipe inconnus")
    r = get("/championnat/prevision", tok("cap15"))
    ok([sorted(p_) for p_ in r.json()["journees"][0]["rencontres"][0]["doubles"]] == [[Q[1], Q[2]], [Q[3], Q[4]]], f"équipes proposées : leurs doubles {r.text[:200]}")

    # Main et style de jeu : dits par le joueur ou un parent, complétés par un capitaine ou le bureau
    def jeu16(qui, i, **x):
        return req("PUT", f"/joueurs/{Q.get(i, i)}/jeu", tok(qui), json=x)

    moi16 = lambda qui: [(l_["joueur_id"], l_["main"], l_["style"]) for l_ in get("/moi", tok(qui)).json()["joueurs"]]
    a_dire16 = lambda qui: get("/accueil", tok(qui)).json()["a_faire"]["jeu"]
    nouveau_compte("seul16", "Seul", "Seize")
    dire_ = {x: (moi16(x), a_dire16(x)) for x in ("jou15", "par15", "seul16")}
    ok(dire_ == {"jou15": ([(Q[9], None, None)], 1), "par15": ([(Q[16], None, None)], 1), "seul16": ([], 0)}, f"main à dire : le joueur, le parent ; personne d'autre {dire_}")
    r = jeu16("jou15", 9, main="gaucher")
    ok(r.status_code == 200 and r.json() == {"joueur_id": Q[9], "main": "gaucher", "style": None} and moi16("jou15") == [(Q[9], "gaucher", None)] and a_dire16("jou15") == 0, f"le joueur dit sa main {r.text}")
    ok(jeu16("jou15", 9, style="attaque").json() == {"joueur_id": Q[9], "main": "gaucher", "style": "attaque"} and jeu16("jou15", 9, style=None).json()["style"] is None
       and jeu16("jou15", 9).json()["main"] == "gaucher" == moi16("jou15")[0][1], "puis son style, qu'il efface ; ce qui n'est pas envoyé reste")
    ok(jeu16("par15", 16, main="droitier", style="tout").status_code == 200 and moi16("par15") == [(Q[16], "droitier", "tout")] and a_dire16("par15") == 0, "un parent, pour son enfant")
    ok([jeu16(*x, main="gaucher").status_code for x in (("jou15", 10), ("par15", 9), ("seul16", 1), ("seul16", 999999))] == [403] * 4 and jeu16("cap15", 999999, main="gaucher").status_code == 404
       and req("PUT", f"/joueurs/{Q[9]}/jeu", None, json={"main": "gaucher"}).status_code == 401, "ni les autres joueurs, ni les autres parents, ni sans compte")
    ok([jeu16("jou15", 9, **x).status_code for x in ({"main": "deux"}, {"style": "picots"}, {"main": 1})] == [422] * 3 and moi16("jou15")[0][1] == "gaucher", "réponses inconnues refusées")
    ok([jeu16(qui, i, main=m, style=s_).status_code for qui, i, m, s_ in (("cap15", 10, "gaucher", "defense"), ("cap15", 11, "droitier", "defense"), ("bur", 12, "droitier", "attaque"), ("bur", 9, "gaucher", "attaque"))] == [200] * 4,
       "capitaine et bureau : tous les joueurs du club")
    sql("UPDATE joueurs SET actif = 0 WHERE id = ?", (Q[16],))
    ok(jeu16("par15", 16, main="gaucher").status_code == 404 and a_dire16("par15") == 0, "joueur parti : plus rien à dire")
    sql("UPDATE joueurs SET actif = 1 WHERE id = ?", (Q[16],))
    sql("INSERT INTO utilisateur_joueurs (utilisateur_id, joueur_id, lien, statut) VALUES (?, ?, 'enfant', 'en_attente')", (U["seul16"]["id"], Q[9]))
    r = jeu16("seul16", 9, main="droitier")
    ok(moi16("seul16") == [(Q[9], None, None)] and a_dire16("seul16") == 0 and r.status_code == 403, f"rattachement pas encore validé : ni lu ni changé {moi16('seul16')} {r.text}")
    ok(req("DELETE", "/moi", tok("seul16"), json={"mdp": MDP}).status_code == 200, "compte retiré")
    c_ = conseil("cap15", 3, Q[9], Q[10], Q[11], Q[12]).json()
    a16 = {tuple(sorted(p_["joueurs"])): p_["accords"] for x in c_["choix"] for p_ in x["paires"]}
    ok(a16 == {(Q[9], Q[10]): [], (Q[11], Q[12]): [], (Q[9], Q[11]): ["mains"], (Q[10], Q[12]): ["mains"], (Q[9], Q[12]): ["mains"], (Q[10], Q[11]): ["mains", "defense_defense"]} and [(x["main"], x["style"]) for x in c_["joueurs"]][:2] == [("gaucher", "attaque"), ("gaucher", "defense")], f"accords de chaque paire {a16}")
    ok({tuple(sorted(p_["joueurs"])) for p_ in c_["choix"][0]["paires"]} == {(Q[9], Q[12]), (Q[10], Q[11])}, f"une main de chaque côté, les deux défenseurs ensemble {c_['choix']}")
    for chemin, qui in (("/joueurs", "bur"), ("/classement", "jou15"), (f"/joueurs/{Q[9]}", "cap15"), (f"/equipes/{eq15(3)}", "cap15"), (f"/rencontres/{renc15(3, 4)}/candidats", "cap15"), ("/championnat/joueurs", "bur"),
                        ("/championnat/brulage", "cap15"), ("/championnat/prevision", "cap15"), ("/public/joueurs", None), ("/public/equipes/doubles", None), (f"/public/joueurs/{ID16(9)}", None)):
        r = get(chemin, qui and tok(qui))
        ok(r.status_code == 200 and "gaucher" not in r.text and '"style"' not in r.text, f"main et style : seulement dans Mon compte et les doubles conseillés ({chemin} {r.status_code})")
    sql("UPDATE joueurs SET main = NULL, style = NULL")

    E16 = eq15(1, 2)
    for t_, c_ in (("rencontres", "equipe_id"), ("equipe_joueurs", "equipe_id"), ("equipes", "id")):
        sql(f"DELETE FROM {t_} WHERE {c_} = ?", (E16,))
    r = get("/championnat/prevision", tok("cap15")).json()
    ok(r["types_pour"] is not None and all(len(t["doubles"]) == 2 and {j for p_ in t["doubles"] for j in p_} == {x["joueur_id"] for x in t["titulaires"]} for t in r["types"]), f"équipes de départ : leurs doubles {r['types']}")
    d_ = get("/championnat/doubles", tok("cap15")).json()
    ok([(e["numero"], e["origine"], e["rencontre"], len(e["joueurs"])) for e in d_["equipes"]] == [(n, "depart", None, 4) for n in (1, 2, 3, 4)] and all(e["choix"] for e in d_["equipes"])
       and d_["phase"] == 2 and {e["phase"] for e in d_["equipes"]} == {1},
       f"sans calendrier : joueurs de départ de chaque équipe {[(e['numero'], e['origine']) for e in d_['equipes']]}")
    sql("DELETE FROM fftt_cache")
    d_ = get("/championnat/doubles", tok("cap15")).json()
    ok(d_["feuilles"] == {"jouees": 0, "lues": 0} and all(e["adversaires"] is None and e["raison"] != "entente" for e in d_["equipes"]), "FFTT pas encore lue : d'après les points seuls")
print(f"[{ENGINE}] Lot 16 : doubles OK")


# --- Notifications par rôle : joueur ou parent, membre, capitaine, entraîneur, bureau, administrateur
for table in ("tickets_push", "appareils", "preferences_notif"):
    sql(f"DELETE FROM {table}")
sql("DELETE FROM canal_etats")
push.reinitialiser()
H15[0] = datetime(2029, 11, 5, 10, 0, tzinfo=PARIS)
with TestClient(api.app) as anon:
    nouveau_compte("tre16", "Thierry", "Seize", "bureau")
    nouveau_compte("coa16", "Coralie", "Seize", "entraineur")
    nouveau_compte("boc16", "Boris", "Seize", "bureau")
    lier("tre16", Q[11], "moi")
    req("PUT", f"/equipes/{eq15(3)}/joueurs", tok("bur"), json={"joueurs": [{"joueur_id": Q[i]} for i in (9, 10, 11, 12)]})
    G16_ = sql("SELECT id FROM groupes ORDER BY id LIMIT 1")[0][0]
    sql("INSERT INTO creneaux (club_id, groupe_id, jour_semaine, heure_debut, heure_fin, entraineur_id, saison, actif) VALUES (1, ?, 1, '18:00', '20:00', ?, ?, 1)",
        (G16_, U["boc16"]["id"], S15))
    sql("INSERT INTO creneaux (club_id, groupe_id, jour_semaine, heure_debut, heure_fin, entraineur_id, saison, actif) VALUES (1, ?, 2, '18:00', '20:00', ?, ?, 1)",
        (G16_, U["lib15"]["id"], S15))
    reg16 = lambda qui: get("/moi/notifications/roles", tok(qui)).json()
    roles16 = lambda qui: [x["code"] for x in reg16(qui)["roles"]]
    actives16 = lambda qui: {x["categorie"] for x in reg16(qui)["categories"] if x["active"]}
    couper16 = lambda qui, code, active=False: req("PUT", f"/moi/notifications/roles/{code}", tok(qui), json={"active": active})
    ok([roles16(k) for k in ("jou15", "cap15", "coa16", "tre16", "boc16", "chef")]
       == [["joueur", "membre"], ["joueur", "membre", "capitaine"], ["joueur", "membre", "entraineur"], ["joueur", "membre", "bureau"],
           ["joueur", "membre", "entraineur", "bureau"], ["joueur", "membre", "bureau", "admin"]] and roles16("lib15") == ["joueur", "membre"],
       "rôles de chacun : capitaine d'une équipe de la saison, entraîneur par son rôle ou par un créneau (bureau seulement)")
    TOUS16 = {"annonces", "entrainements", "championnat", "tournois", "agenda", "sondages", "messages", "prives"}
    ok([actives16(k) - TOUS16 for k in ("jou15", "cap15", "coa16", "tre16", "chef")]
       == [set(), {"organisation"}, {"materiel"}, {"organisation", "affiliations", "materiel"}, {"organisation", "affiliations", "materiel", "securite"}]
       and all(TOUS16 <= actives16(k) for k in ("jou15", "tre16")), "catégories de chaque rôle, actives au départ")
    ok([x["categorie"] for x in get("/moi/notifications", tok("jou15")).json()] == [x["categorie"] for x in reg16("jou15")["categories"]]
       and req("PUT", "/moi/notifications/affiliations", tok("jou15"), json={"active": True}).status_code == 404
       and req("PUT", "/moi/notifications/organisation", tok("cap15"), json={"active": True}).status_code == 200, "une catégorie d'un rôle qu'on n'a pas : ni listée, ni réglable")
    ok([couper16("tre16", *x).status_code for x in (("admin",), ("capitaine",), ("x",), ("bureau", "oui"))] == [404, 404, 404, 422]
       and sql("SELECT COUNT(*) FROM preferences_notif WHERE utilisateur_id = ?", (U["tre16"]["id"],)) == [(0,)], "rôle qu'il n'a pas, valeur non booléenne : refusés")

    # Le trésorier ne garde que le bureau
    c16 = lambda qui: {c["type"] if c["type"] != "equipe" else c["nom"]: c["suivi"] for c in reg16(qui)["canaux"]}
    ok(c16("tre16") == {"general": False, "Club Test 1": False, "Club Test 2": False, "Club Test 3": True, "Club Test 4": False, "parents": False, "entraineurs": False, "bureau": True},
       f"canaux suivis au départ : son équipe et le bureau {c16('tre16')}")
    r = couper16("tre16", "joueur")
    ok(r.status_code == 200 and {x["code"]: x["active"] for x in r.json()["roles"]} == {"joueur": False, "membre": True, "bureau": True}, f"réponse : les réglages à jour {r.text[:300]}")
    couper16("tre16", "membre")
    ok(actives16("tre16") == {"organisation", "affiliations", "materiel", "messages", "prives"} and [k for k, v in c16("tre16").items() if v] == ["bureau"],
       f"bureau seulement : ses catégories, son canal, et les messages privés {actives16('tre16')} {c16('tre16')}")
    TOK16 = {appareil(k, f"{k}-16")[1]: k for k in ("tre16", "coa16", "boc16", "chef", "bur", "cap15", "jou15", "lib15", "par15")}
    qui16 = lambda msgs: sorted(TOK16[m["to"]] for m in msgs if m["to"] in TOK16)

    def envoi16(categorie):
        expo.appels.clear()
        push.diffuser(1, categorie, "Titre", "Corps", "/")
        return qui16(expo.messages())
    ok([("tre16" in envoi16(c_), "jou15" in envoi16(c_)) for c_ in ("annonces", "championnat", "sondages", "entrainements", "organisation", "affiliations")]
       == [(False, True)] * 4 + [(True, False)] * 2 and "tre16" in envoi16("prives"), "envois : le même tri")
    ok(envoi16("materiel") == ["boc16", "bur", "chef", "coa16", "tre16"] and envoi16("organisation") == ["boc16", "bur", "cap15", "chef", "tre16"] and envoi16("securite") == ["chef"],
       "chaque catégorie à ses rôles, même sans destinataires désignés")
    ok({(m["channelId"], m["data"]["categorie"]) for c_ in ("organisation", "prives") for m in (envoi16(c_), expo.messages())[1]} == {("general", "organisation"), ("messages", "prives")},
       "canal Android connu des versions précédentes")
    JL16 = next(k for k, v in TOK16.items() if v == "lib15")
    canaux_l16 = lambda: [m["channelId"] for c_ in ("messages", "prives", "organisation", "annonces") for m in (envoi16(c_), expo.messages())[1] if m["to"] == JL16]
    for corps_, attendus_ in (({"bandeau": True}, ["conversations", "conversations", "annonces"]), ({"bandeau": "oui"}, ["messages", "messages", "annonces"]),
                              ({"bandeau": True}, ["conversations", "conversations", "annonces"]), ({}, ["messages", "messages", "annonces"])):
        r = post("/moi/appareils", tok("lib15"), json={"token": JL16, "plateforme": "android", **corps_})
        ok(r.status_code == 200 and canaux_l16() == attendus_, f"messages en haut de l'écran, si l'app a créé leur canal {corps_} {canaux_l16()}")
    # Un choix précis passe devant ; rétablir un rôle l'efface
    req("PUT", "/moi/notifications/annonces", tok("tre16"), json={"active": True})
    ok("tre16" in envoi16("annonces") and "tre16" not in envoi16("sondages"), "rôle coupé, une catégorie gardée")
    couper16("tre16", "membre", True)
    req("PUT", "/moi/notifications/sondages", tok("tre16"), json={"active": False})
    ok({"annonces", "agenda"} <= actives16("tre16") and "sondages" not in actives16("tre16"), "rôle rétabli, un sondage coupé")
    couper16("tre16", "membre", False)
    ok(sql("SELECT categorie, active FROM preferences_notif WHERE utilisateur_id = ? ORDER BY categorie", (U["tre16"]["id"],)) == [("role:joueur", 0), ("role:membre", 0)],
       "couper ou rétablir un rôle efface les choix précis de ses catégories")
    couper16("coa16", "entraineur")
    couper16("boc16", "bureau")
    ok(envoi16("materiel") == ["boc16", "bur", "chef", "tre16"], "deux rôles pour une catégorie : elle arrive tant que l'un reste")
    couper16("boc16", "entraineur")
    ok(envoi16("materiel") == ["bur", "chef", "tre16"], "les deux coupés : plus rien")
    ids_ = {c["type"] if c["type"] != "equipe" else c["nom"]: c["id"] for c in reg16("chef")["canaux"]}
    req("PUT", f"/canaux/{ids_['Club Test 3']}/suivi", tok("tre16"), json={"suivi": True})
    couper16("tre16", "bureau")
    ok(c16("tre16")["Club Test 3"] and not c16("tre16")["bureau"], "canal choisi à la main : gardé tant qu'on ne touche pas au rôle qui le concerne")
    couper16("tre16", "joueur")
    couper16("tre16", "bureau", True)
    ok(not c16("tre16")["Club Test 3"] and c16("tre16")["bureau"], "rôle touché : ses canaux aussi")

    # Même règle pour la liste d'un compte et pour l'envoi à tous
    conn_ = database.get_db_connection()
    ecarts16, vus16_ = [], 0
    for k in ("tre16", "coa16", "boc16", "chef", "bur", "cap15", "jou15", "lib15", "par15", "tit15"):
        compte_ = database.one((lambda c_: (c_.execute("SELECT * FROM utilisateurs WHERE id = ?", (U[k]["id"],)), c_)[1])(conn_.cursor()))
        siens_ = canaux.visibles(conn_.cursor(), compte_) + canaux.du_moment(conn_.cursor(), compte_)
        suivis_ = canaux.suivis(conn_.cursor(), compte_, siens_)
        vus16_ += len(siens_)
        ecarts16 += [(k, c_["code"]) for c_ in siens_ if suivis_[c_["id"]] != (compte_["id"] in canaux.abonnes(conn_.cursor(), 1, c_, [compte_["id"]]))
                     or compte_["id"] not in {m["id"] for m in canaux.membres(conn_.cursor(), 1, c_)}]
    conn_.commit()
    conn_.close()
    ok(vus16_ > 30 and ecarts16 == [], f"canal suivi : la même réponse à l'écran et à l'envoi {ecarts16}")
    for k in ("coa16", "boc16", "tre16"):
        sql("DELETE FROM preferences_notif WHERE utilisateur_id = ?", (U[k]["id"],))

    # Affiliations : rattachement demandé, puis validé
    sql("DELETE FROM utilisateur_joueurs WHERE utilisateur_id = ?", (U["lib15"]["id"],))
    r, msgs = envoi4("lib15", "POST", "/moi/joueurs", {"joueurs": [{"joueur_id": Q[12], "lien": "moi"}, {"joueur_id": Q[13], "lien": "enfant"}]})
    ok(r.status_code == 200 and qui16(msgs) == ["boc16", "bur", "chef", "tre16"] and (msgs[0]["title"], msgs[0]["body"], msgs[0]["data"]["lien"])
       == ("Rattachement à valider", "Libre Q. demande à être relié à 2 licenciés.", "/admin"), f"le bureau est prévenu d'une demande {r.text[:200]} {msgs[:1]}")
    r, msgs = envoi4("lib15", "POST", "/moi/joueurs", {"joueurs": [{"joueur_id": Q[14], "lien": "enfant"}]})
    ok(r.status_code == 200 and msgs == [], "autre demande dans les 10 minutes : pas de deuxième notification")
    r, msgs = envoi4("tre16", "POST", "/moi/joueurs", {"joueurs": [{"joueur_id": Q[14], "lien": "enfant"}]})
    ok(r.status_code == 200 and msgs == [], "demande d'un membre du bureau : déjà validée")
    liens_ = {x["joueur_id"]: x["id"] for x in get("/moi", tok("lib15")).json()["joueurs"]}
    r, msgs = envoi4("tre16", "POST", f"/admin/rattachements/{liens_[Q[12]]}/valider", {"accepte": True})
    ok(qui16(msgs) == ["lib15"] and (msgs[0]["title"], msgs[0]["body"], msgs[0]["data"]["lien"]) == ("Rattachement validé", "Ton compte est relié à Lise Q.", "/compte"), f"le demandeur le sait {msgs}")
    ok(envoi4("tre16", "POST", f"/admin/rattachements/{liens_[Q[12]]}/valider", {"accepte": True})[1] == []
       and envoi4("tre16", "POST", f"/admin/rattachements/{liens_[Q[13]]}/valider", {"accepte": False})[1] == [], "déjà validé, ou refusé : rien")

    # Matériel signalé : l'encadrement, sans le texte
    r, msgs = envoi4("coa16", "POST", "/signalements", {"categorie": "eclairage", "detail": "Le néon de Jean clignote"})
    ok(qui16(msgs) == ["boc16", "bur", "chef", "tre16"] and (msgs[0]["title"], msgs[0]["body"], msgs[0]["data"]["lien"]) == ("Matériel signalé : éclairage", "Par Coralie S., à prendre en charge.", "/signalements"),
       f"signalement : entraîneurs et bureau, sauf son auteur {msgs[:1]}")
    ok(envoi4("jou15", "POST", "/signalements", {"categorie": "table", "objet": "Table 3", "detail": "x"})[1][0]["title"] == "Matériel signalé : Table 3", "objet précisé")

    # Refus d'un convoqué : son capitaine et le bureau
    R16 = renc15(3, 4)
    H15[0] = datetime(2029, 11, 5, 10, 0, tzinfo=PARIS)
    sql("DELETE FROM fftt_cache")
    faux_fftt.equipes.clear()
    sql("UPDATE rencontres SET statut = 'prevue' WHERE id = ?", (R16,))
    compo5("cap15", R16, [Q[9], Q[10], Q[11], Q[12]], True)
    r, msgs = envoi4("jou15", "POST", f"/rencontres/{R16}/reponse", {"joueur_id": Q[9], "statut": "decline"})
    ok(qui16(msgs) == ["boc16", "bur", "cap15", "chef", "tre16"] and {m["data"]["categorie"] for m in msgs} == {"organisation"} and msgs[0]["title"] == "Refus : Club Test 3", f"refus {r.text} {qui16(msgs)}")
    ok(envoi4("jou15", "POST", f"/rencontres/{R16}/reponse", {"joueur_id": Q[9], "statut": "decline"})[1] == [], "refus répété : une seule notification")

    # Deux jours avant : équipes à compléter ; une équipe qui ne publie jamais dans l'application n'est pas relancée
    sql("UPDATE rencontres SET compo_publiee_le = NULL WHERE equipe_id <> ?", (eq15(3),))
    sql("UPDATE rencontres SET compo_publiee_le = '2029-10-01T10:00:00Z' WHERE id = ?", (renc15(1, 1),))
    H15[0] = datetime(2029, 11, 14, 10, 0, tzinfo=PARIS)
    expo.appels.clear()
    ok(tache(TASKS).json()["rappels_equipes"] == 0, "trois jours avant : rien")
    H15[0] = datetime(2029, 11, 15, 10, 0, tzinfo=PARIS)
    expo.appels.clear()
    r = tache(TASKS).json()
    msgs = [m for m in expo.messages() if m["data"]["categorie"] == "organisation"]
    ok(r["rappels_equipes"] == 1 and qui16([m for m in msgs if m["title"].startswith("J4")]) == ["boc16", "bur", "chef", "tre16"]
       and {(m["title"], m["body"]) for m in msgs if m["title"].startswith("J4")} == {("J4 : 2 équipes à compléter", "Club Test 1 : composition à publier. Club Test 3 : il manque 1 joueur.")},
       f"deux jours avant : le bureau {r['rappels_equipes']} {msgs[:1]}")
    ok([(TOK16[m["to"]], m["title"], m["body"], m["data"]["lien"]) for m in msgs if not m["title"].startswith("J4")]
       == [("cap15", "À compléter : Club Test 3", "J4 contre ADV 34 1, sam. 17/11 à 14:00 : il manque 1 joueur.", f"/rencontre/{R16}")], f"et le capitaine, pour son équipe {msgs}")
    ok(tache(TASKS).json()["rappels_equipes"] == 0, "une seule fois par journée")
    H15[0] = datetime(2029, 11, 5, 10, 0, tzinfo=PARIS)

    # Calendrier de la FFTT : rencontres déplacées, rencontres ajoutées
    faux_fftt.equipes[NUMERO] = [equipe11(str(300 + n), f"CLUB TEST {n} - Phase 1", div_, d1, f"80{n}") for n, (div_, d1) in DIV15.items()]
    poules15(3)
    oublier_fftt()
    synchro(False)
    tour_ = faux_fftt.poules[("913", "803")]["tour"][3]
    tour_.update(heurereelle="18:00")
    oublier_fftt()
    expo.appels.clear()
    ok(synchro(False, "tre16").status_code == 200, "synchronisation par le trésorier")
    msgs = expo.messages()
    par_cat = {c_: qui16([m for m in msgs if m["data"]["categorie"] == c_]) for c_ in ("championnat", "organisation")}
    ok(par_cat == {"championnat": ["cap15", "jou15", "lib15"], "organisation": ["boc16", "bur", "chef"]} or par_cat == {"championnat": ["cap15", "lib15"], "organisation": ["boc16", "bur", "chef"]},
       f"rencontre déplacée : les convoqués, puis le bureau sauf celui qui agit {par_cat}")
    m_ = next(m for m in msgs if m["data"]["categorie"] == "organisation")
    ok((m_["title"], m_["body"], m_["data"]["lien"]) == ("Calendrier modifié : Club Test 3", "J4 contre ADV 34 1 : sam. 17/11 à 18:00.", f"/rencontre/{R16}"), f"texte {m_}")
    for d1 in ("911", "912", "914"):
        for t_ in faux_fftt.poules[(d1, "80" + d1[-1])]["tour"][3:]:
            t_.update(heurereelle="20:00")
    oublier_fftt()
    expo.appels.clear()
    synchro(False)
    msgs = [m for m in expo.messages() if m["data"]["categorie"] == "organisation"]
    ok({(m["title"], m["body"]) for m in msgs} == {("Calendrier modifié", "La FFTT a déplacé 6 rencontres.")} and "cap15" in qui16(msgs), f"beaucoup d'un coup : une seule notification {msgs[:1]}")
    faux_fftt.equipes[NUMERO].append(equipe11("321", "CLUB TEST 1 - Phase 2", "L99_REGIONALE 3 Phase 2 Poule 1", "921", "821"))
    oublier_fftt()
    expo.appels.clear()
    ok(tache(TASKS).status_code == 200, "tâche du jour : calendrier de la phase 2")
    msgs = [m for m in expo.messages() if m["title"] == "Calendrier du championnat"]
    ok(qui16(msgs) == ["boc16", "bur", "cap15", "chef", "tre16"] and msgs[0]["body"] == "2 rencontres à venir, à partir du sam. 19/01 : prépare les équipes.", f"calendrier publié : capitaines et bureau {msgs[:1]}")

    # Licences validées à la FFTT
    sql("DELETE FROM reglages WHERE cle = 'licences'")

    def licences16():
        oublier_fftt()
        expo.appels.clear()
        n_ = suivi_fftt.quotidien()["fftt_licences"]
        return n_, [(m["title"], m["body"], TOK16[m["to"]]) for m in expo.messages() if m["data"]["categorie"] == "affiliations"]
    ok(licences16() == (0, []) and licences16() == (0, []), "première lecture de la saison : rien à annoncer")
    licence_fftt("7990001", "SEIZE", "Nadia", 500)
    n_, envois_ = licences16()
    ok(n_ == 1 and {x[:2] for x in envois_} == {("Licence validée", "Nadia S. : à jour à la FFTT pour 2029-2030.")} and sorted(x[2] for x in envois_) == ["boc16", "bur", "chef", "tre16"],
       f"une licence validée : le bureau {envois_[:1]}")
    for i, prenom in enumerate(("Aline", "Bilal", "Chloé", "Denis"), 2):
        licence_fftt(f"799000{i}", "SEIZE", prenom, 500)
    licence_fftt("7990009", "SEIZE", "Attente", 500, valide=False)
    ok({x[:2] for x in licences16()[1]} == {("4 licences validées", "Aline S., Bilal S., Chloé S. et 1 autre : à jour à la FFTT pour 2029-2030.")}, "plusieurs : trois noms au plus ; pas celles qui attendent")
    del faux_fftt.licences["7990002"]
    licences16()
    licence_fftt("7990002", "SEIZE", "Aline", 500)
    ok(licences16() == (0, []) and "SEIZE" not in sql("SELECT valeur FROM reglages WHERE cle = 'licences'")[0][0] and "7990001" not in sql("SELECT valeur FROM reglages WHERE cle = 'licences'")[0][0],
       "réponse incomplète un jour : pas annoncée deux fois ; ni nom ni licence gardés")
    H15[0] = datetime(2030, 7, 2, 10, 0, tzinfo=PARIS)
    ok(licences16() == (0, []), "nouvelle saison : nouveau départ")
    H15[0] = datetime(2029, 11, 5, 10, 0, tzinfo=PARIS)

    # Migration 16 : le choix fait pour les canaux vaut pour les messages privés
    sql("DELETE FROM preferences_notif")
    pref("jou15", "messages", 0)
    pref("cap15", "messages", 0)
    pref("cap15", "prives", 1)
    conn_ = database.get_db_connection()
    database._lectures(conn_.cursor())
    conn_.commit()
    conn_.close()
    ok(sql("SELECT utilisateur_id, active FROM preferences_notif WHERE categorie = 'prives' ORDER BY active") == [(U["jou15"]["id"], 0), (U["cap15"]["id"], 1)], "migration 16 : messages privés")
    sql("DELETE FROM preferences_notif")
print(f"[{ENGINE}] Lot 16 : notifications par rôle OK")


# --- Messages : envoyé, reçu, lu
with TestClient(api.app) as anon:
    canal16 = lambda qui, nom: next(c["id"] for c in get("/canaux", tok(qui)).json() if c["nom"] == nom)
    lire16 = lambda qui, cid, **kw: get(f"/canaux/{cid}/messages", tok(qui), params={"si": "", **kw}).json()["messages"]

    def ecrire16(qui, cid, texte, jour_="2029-11-03"):
        mid = post(f"/canaux/{cid}/messages", tok(qui), json={"contenu": texte}).json()["id"]
        sql("UPDATE messages SET date = ? WHERE id = ?", (f"{jour_} 10:00:00", mid))
        return mid
    E3 = canal16("cap15", "Club Test 3")
    sql("UPDATE utilisateurs SET cree_le = '2029-10-01 10:00:00' WHERE club_id = 1")
    M16 = ecrire16("cap15", E3, "Rendez-vous à 13 h 15", "2029-11-01")
    etat16 = lambda qui="cap15", cid=E3, mid=M16: next(m for m in lire16(qui, cid) if m["id"] == mid)["etat"]
    noms16 = lambda mid=M16, qui="cap15": {k: [x["prenom"] for x in v] for k, v in get(f"/messages/{mid}/lectures", tok(qui)).json().items()}
    ok(etat16() == {"lus": 0, "recus": 0, "sur": 3} and noms16() == {"lus": [], "recus": [], "envoyes": ["Igor", "Libre", "Thierry"]},
       f"envoyé : aux trois autres de l'équipe, sans le bureau qui peut le lire {etat16()} {noms16()}")
    get("/accueil", tok("jou15"))
    ok(etat16() == {"lus": 0, "recus": 1, "sur": 3} and noms16()["recus"] == ["Igor"], "reçu : son application s'est ouverte depuis")
    get("/canaux", tok("lib15"))
    get("/prives", tok("tre16"))
    ok(etat16() == {"lus": 0, "recus": 3, "sur": 3}, "reçu aussi par la liste des canaux, ou celle des messages privés")
    lire16("bur", E3)
    lire16("tre16", E3)
    ok(etat16() == {"lus": 1, "recus": 2, "sur": 3} and noms16() == {"lus": ["Thierry"], "recus": ["Igor", "Libre"], "envoyes": []}, f"lu : la conversation a été ouverte {noms16()}")
    ok(set(get(f"/messages/{M16}/lectures", tok("cap15")).json()["lus"][0]) == {"id", "prenom", "nom"}, "qui a lu : prénom et nom seulement")
    ok([get(f"/messages/{x}/lectures", tok(k)).status_code for x, k in ((M16, "tre16"), (M16, "chef"), (M16, "par15"), (999999, "cap15"))] == [403, 403, 404, 404]
       and get(f"/messages/{M16}/lectures").status_code == 401, "réservé à l'auteur, même pour un administrateur")
    M17 = ecrire16("tre16", E3, "J'emmène les maillots")
    vus_ = {m["id"]: m for m in lire16("tre16", E3)}
    ok("etat" not in vus_[M16] and vus_[M17]["etat"] == {"lus": 0, "recus": 0, "sur": 3}, "seulement sous mes messages")
    ok(etat16() == {"lus": 1, "recus": 2, "sur": 3} and etat16("tre16", mid=M17) == {"lus": 1, "recus": 0, "sur": 3}, "chaque message a son état")

    # Confirmations de lecture coupées, d'un côté ou de l'autre : lu ne se voit que reçu
    ok(get("/moi", tok("tre16")).json()["lecture"] is True and patch("/moi", tok("tre16"), json={"lecture": False}).json()["lecture"] is False, "confirmations de lecture : actives au départ, réglables")
    ok(etat16() == {"lus": 0, "recus": 3, "sur": 3} and etat16("tre16", mid=M17) == {"lus": 0, "recus": 1, "sur": 3} and noms16(M17, "tre16")["recus"] == ["Jeanne"], "coupées : dans les deux sens")
    ok(patch("/moi", tok("tre16"), json={"lecture": "oui"}).status_code == 422 and patch("/moi", tok("tre16"), json={"lecture": True}).status_code == 200 and etat16()["lus"] == 1, "rétablies")

    # Comptes arrivés après, désactivés, rattachés ailleurs
    nouveau_compte("nou16", "Nouveau", "Seize")
    sql("UPDATE utilisateurs SET cree_le = '2029-11-02 08:00:00' WHERE id = ?", (U["nou16"]["id"],))
    lier("nou16", Q[9], "enfant")
    lire16("nou16", E3)
    ok((etat16()["sur"], etat16("tre16", mid=M17)["sur"]) == (3, 4), "un compte créé après le message n'en est pas un destinataire")
    sql("UPDATE utilisateurs SET actif = 0 WHERE id = ?", (U["nou16"]["id"],))
    sql("UPDATE utilisateurs SET actif = 0 WHERE id = ?", (U["lib15"]["id"],))
    ok(etat16() == {"lus": 1, "recus": 1, "sur": 2}, "ni un compte désactivé")
    sql("UPDATE utilisateurs SET actif = 1 WHERE id = ?", (U["lib15"]["id"],))

    # Général, privé, match, anciens messages
    G17 = canal16("cap15", "Général")
    MG = ecrire16("cap15", G17, "Bonne année à tous")
    n_ = sql("SELECT COUNT(*) FROM utilisateurs WHERE club_id = 1 AND actif = 1")[0][0]
    ok(etat16(cid=G17, mid=MG) == {"lus": 0, "recus": 0, "sur": n_ - 1}, f"Général : tous les comptes actifs, sauf moi {etat16(cid=G17, mid=MG)} {n_}")
    CP = post(f"/prives/{U['tre16']['id']}", tok("cap15")).json()["id"]
    MP = ecrire16("cap15", CP, "Tu viens samedi ?")
    etapes_ = [etat16(cid=CP, mid=MP)]
    get("/accueil", tok("tre16"))
    etapes_.append(etat16(cid=CP, mid=MP))
    lire16("tre16", CP)
    etapes_.append(etat16(cid=CP, mid=MP))
    ok(etapes_ == [{"lus": 0, "recus": 0, "sur": 1}, {"lus": 0, "recus": 1, "sur": 1}, {"lus": 1, "recus": 0, "sur": 1}], f"en privé : envoyé, reçu, lu {etapes_}")
    D16 = next(c for c in get(f"/rencontres/{renc15(3, 4)}/discussions", tok("cap15")).json() if c["type"] == "match")
    MM = ecrire16("cap15", D16["id"], "Covoiturage à 13 h")
    ok(etat16(cid=D16["id"], mid=MM) == {"lus": 0, "recus": 0, "sur": 3}, f"discussion d'un match {etat16(cid=D16['id'], mid=MM)}")
    ok([m.get("etat") for m in lire16("cap15", E3, avant=M17)] == [{"lus": 1, "recus": 2, "sur": 3}], "aussi en remontant la conversation")
    recu_ = lambda qui: sql("SELECT messages_recus FROM utilisateurs WHERE id = ?", (U[qui]["id"],))[0][0]
    get("/accueil", tok("jou15"))
    haut_ = recu_("jou15")
    sql("DELETE FROM messages WHERE id = ?", (MM,))
    get("/accueil", tok("jou15"))
    ok(haut_ == MM and recu_("jou15") == MM, "dernier message reçu : jamais en arrière")
    ok(req("DELETE", f"/messages/{MP}", tok("cap15")).status_code == 200 and get(f"/messages/{MP}/lectures", tok("cap15")).status_code == 404, "message supprimé : plus d'état")
print(f"[{ENGINE}] Lot 16 : messages envoyés, reçus, lus OK")


# --- Messagerie complète : réponses, réactions, modification, transfert, photos, recherche, direct, groupes des membres
import direct  # noqa: E402
import images  # noqa: E402

T16 = [1000.0]
direct.horloge = lambda: T16[0]
faux = FauxNuage()
nuage.envoyer, nuage.supprimer = faux.envoyer, faux.supprimer
os.environ["CLOUDINARY_URL"] = "cloudinary://123456789:secret-de-test@demo"
with TestClient(api.app) as anon:
    nouveau_compte("min16", "Paul", "Seize")
    lier("min16", Q[16], "moi")
    sql("UPDATE utilisateurs SET cree_le = '2029-10-01 10:00:00' WHERE club_id = 1")
    ids16 = {k: U[k]["id"] for k in ("cap15", "tre16", "lib15", "jou15", "par15", "min16", "coa16", "chef", "bur", "nou16")}
    vue16 = lambda qui, cid, mid: next(m for m in lire16(qui, cid) if m["id"] == mid)

    # Répondre
    R1 = ecrire16("jou15", E3, "Qui a les clés de la salle ? " + "x" * 200)
    r = post(f"/canaux/{E3}/messages", tok("cap15"), json={"contenu": "Moi", "reponse_a": R1})
    R2 = r.json()["id"]
    v_ = vue16("tre16", E3, R2)
    ok(r.status_code == 200 and v_["reponse"] == {"id": R1, "auteur": "Igor Quinze", "auteur_id": ids16["jou15"], "contenu": ("Qui a les clés de la salle ? " + "x" * 200)[:120], "photo": None}
       and "reponse" not in vue16("tre16", E3, R1), f"réponse : auteur et début du message cité {v_}")
    ok([post(f"/canaux/{E3}/messages", tok("cap15"), json={"contenu": "x", "reponse_a": x}).status_code for x in (MG, 0, "a")] == [400, 422, 422], "réponse à un message d'une autre conversation : refusée")
    req("DELETE", f"/messages/{R1}", tok("jou15"))
    ok(vue16("tre16", E3, R2)["reponse"] == {"id": R1, "auteur": None, "auteur_id": None, "contenu": "Message supprimé", "photo": None}, "message cité supprimé")
    ok(post(f"/canaux/{E3}/messages", tok("cap15"), json={"contenu": "Trop tard", "reponse_a": R1}).status_code == 200, "réponse à un message supprimé entre-temps : elle part quand même")
    for k in ("tre16", "jou15", "lib15"):
        pref(k, "mentions", 1)
    push.reinitialiser()
    T16[0] += 60
    r, msgs = envoi4("cap15", "POST", f"/canaux/{E3}/messages", {"contenu": "@Libre Quinze oui", "reponse_a": M17, "mentions": [ids16["lib15"], ids16["tre16"]]})
    ok({(TOK16[m["to"]], m["body"]) for m in msgs if m["to"] in TOK16} == {("tre16", "Jeanne Q. t'a répondu"), ("lib15", "Jeanne Q. t'a mentionné"), ("jou15", "Nouveau message de Jeanne Q.")},
       f"notifications : à qui l'on répond, puis les mentions, puis les autres, une seule chacun {[(TOK16.get(m['to']), m['body']) for m in msgs]}")

    # Envoi répété après une coupure : un seul message
    n_ = nb("messages", "1 = 1", ())
    c_ = {"contenu": "Une seule fois", "cle": "abcd-1234-efgh"}
    r1, r2 = (post(f"/canaux/{E3}/messages", tok("cap15"), json=c_) for _ in range(2))
    ok(r1.json() == r2.json() and nb("messages", "1 = 1", ()) == n_ + 1 and post(f"/canaux/{E3}/messages", tok("tre16"), json=c_).json()["id"] != r1.json()["id"]
       and post(f"/canaux/{E3}/messages", tok("cap15"), json={**c_, "cle": "court"}).status_code == 422, "même clé : une seule fois par auteur")
    expo.appels.clear()
    post(f"/canaux/{E3}/messages", tok("cap15"), json=c_)
    ok(expo.appels == [], "envoi répété : personne n'est notifié deux fois")

    # Réagir
    emoji16 = lambda qui, mid, e: req("PUT", f"/messages/{mid}/reaction", tok(qui), json={"emoji": e})
    ok(emoji16("jou15", R2, "👍").json() == {"reactions": [{"emoji": "👍", "n": 1, "moi": True}]} and emoji16("tre16", R2, "🏓").status_code == 200 and emoji16("lib15", R2, "🏓").status_code == 200, "réactions")
    ok(vue16("cap15", E3, R2)["reactions"] == [{"emoji": "🏓", "n": 2, "moi": False}, {"emoji": "👍", "n": 1, "moi": False}], "les plus choisies d'abord")
    ok(emoji16("jou15", R2, "🏓").json()["reactions"] == [{"emoji": "🏓", "n": 3, "moi": True}], "une par personne : la nouvelle remplace l'ancienne")
    ok({(x["emoji"], x["prenom"]) for x in get(f"/messages/{R2}/reactions", tok("cap15")).json()} == {("🏓", "Igor"), ("🏓", "Thierry"), ("🏓", "Libre")}, "qui a réagi")
    ok(req("DELETE", f"/messages/{R2}/reaction", tok("jou15")).json()["reactions"] == [{"emoji": "🏓", "n": 2, "moi": False}] and req("DELETE", f"/messages/{R2}/reaction", tok("jou15")).status_code == 200, "réaction retirée (deux fois sans erreur)")
    ok([emoji16("jou15", R2, e).status_code for e in ("bonjour", "<b>", "", "👍👍")] == [422] * 4 and emoji16("par15", R2, "👍").status_code == 404 and get(f"/messages/{R2}/reactions", tok("par15")).status_code == 404
       and emoji16("jou15", 999999, "👍").status_code == 404, "emoji hors liste, canal invisible, message inconnu")

    # Modifier
    il_y_a = lambda minutes_: (push.maintenant() - timedelta(minutes=minutes_)).strftime("%Y-%m-%d %H:%M:%S")
    M20 = ecrire16("cap15", E3, "Rendez-vous a 13h")
    sql("UPDATE messages SET date = ? WHERE id = ?", (il_y_a(14), M20))
    expo.appels.clear()
    r = patch(f"/messages/{M20}", tok("cap15"), json={"contenu": " Rendez-vous à 14 h ", "mentions": [ids16["jou15"], ids16["par15"]]})
    v_ = vue16("jou15", E3, M20)
    ok(r.status_code == 200 and (v_["contenu"], v_["modifie"], v_["mentions"]) == ("Rendez-vous à 14 h", True, [ids16["jou15"]]) and expo.appels == [], f"message modifié, sans prévenir {v_}")
    ok("modifie" not in vue16("jou15", E3, R2) and patch(f"/messages/{M20}", tok("jou15"), json={"contenu": "x"}).status_code == 403 and patch(f"/messages/{M20}", tok("chef"), json={"contenu": "x"}).status_code == 403
       and patch(f"/messages/{M20}", tok("cap15"), json={"contenu": "  "}).status_code == 422, "par son auteur seulement, pas même un admin")
    sql("UPDATE messages SET date = ? WHERE id = ?", (il_y_a(16), M20))
    ok(patch(f"/messages/{M20}", tok("cap15"), json={"contenu": "x"}).status_code == 409 and vue16("jou15", E3, M20)["contenu"] == "Rendez-vous à 14 h", "plus après un quart d'heure")

    # Photos dans la conversation
    def photo16(qui, cid, contenu=JPEG, accord="true", **kw):
        return post("/photos", tok(qui), data={"cible": "canal", "cible_id": str(cid), "accord": accord, **kw}, files={"fichier": ("photo.jpg", contenu, "image/jpeg")})
    r, r2 = photo16("jou15", E3, legende="La table 3 ", reponse_a=str(M20), cle="photo-1234567"), photo16("jou15", E3, cle="photo-1234567")
    PH1 = r.json()["id"]
    v_ = vue16("cap15", E3, PH1)
    ok(r.status_code == 200 and r2.json()["id"] == PH1 and len(faux.envois) == 1 and (v_["contenu"], v_["reponse"]["id"], v_["photo"]["largeur"], v_["photo"]["retirer"]) == ("La table 3", M20, 1600, False)
       and v_["photo"]["mini"].startswith("https://res.cloudinary.com/"), f"photo et légende : un message, une seule fois {r.text} {v_}")
    PH2 = photo16("jou15", E3).json()["id"]
    v_ = vue16("cap15", E3, PH2)
    ok((v_["contenu"], v_["muet"]) == ("📷 Photo", True) and next(c for c in get("/canaux", tok("cap15")).json() if c["id"] == E3)["dernier"]["contenu"] == "📷 Photo"
       and post(f"/canaux/{E3}/messages", tok("cap15"), json={"contenu": "Bien vu", "reponse_a": PH2}).status_code == 200 and lire16("cap15", E3)[-1]["reponse"]["photo"] == v_["photo"]["mini"], "photo sans texte ; citée, avec sa miniature")
    ok([photo16(*x).status_code for x in (("jou15", E3, JPEG, "false"), ("jou15", E3, b"GIF89a"), ("par15", E3), ("jou15", 999999))] == [400, 415, 404, 404] and photo16("jou15", E3, cle="x").status_code == 422, "accord, format, canal invisible")
    ok([p_["id"] for p_ in get(f"/canaux/{E3}/photos", tok("cap15")).json()] == [vue16("cap15", E3, m_)["photo"]["id"] for m_ in (PH2, PH1)] and get(f"/canaux/{E3}/photos", tok("par15")).status_code == 404, "photos de la conversation")
    ok(req("DELETE", f"/photos/{v_['photo']['id']}", tok("chef")).status_code == 404, "une photo de conversation ne se retire pas seule")
    ok(get(f"/canaux/{E3}/messages", tok("cap15")).json()["canal"]["photos"] is True, "envoi de photos proposé : stockage configuré")

    # Transférer
    r = post(f"/messages/{PH1}/transfert", tok("tre16"), json={"canaux": [G17, CP, G17]})
    ok(r.status_code == 200 and len(r.json()["ids"]) == 2, f"transfert dans deux conversations {r.text}")
    T1, T2 = r.json()["ids"]
    v_ = vue16("jou15", G17, T1)
    ok((v_["contenu"], v_["transfere"], v_["auteur"], "reponse" in v_) == ("La table 3", True, "Thierry Seize", False) and v_["photo"]["url"] == vue16("cap15", E3, PH1)["photo"]["url"], f"texte et photo, sans la réponse {v_}")
    ok([post(f"/messages/{PH1}/transfert", tok("tre16"), json={"canaux": x}).status_code for x in ([999999], [], [1, 2, 3, 4, 5, 6])] == [404, 422, 422] and post(f"/messages/{PH1}/transfert", tok("par15"), json={"canaux": [G17]}).status_code == 404,
       "conversation invisible, aucune, trop ; message qu'on ne voit pas")
    faux.retraits.clear()
    req("DELETE", f"/messages/{PH1}", tok("jou15"))
    ok(faux.retraits == [] and vue16("jou15", G17, T1)["photo"]["url"], "original supprimé : la photo transférée reste")
    req("DELETE", f"/messages/{T1}", tok("chef"))
    ok(faux.retraits == [], "encore montrée en privé")
    req("DELETE", f"/messages/{T2}", tok("tre16"))
    ok(faux.retraits == ["pingmaster/club1/photo1"] and nb("photos", "public_id = ?", ("pingmaster/club1/photo1",)) == 0, f"dernière copie supprimée : le fichier aussi {faux.retraits}")

    # En direct : version déjà reçue, qui écrit, qui regarde
    d_ = get(f"/canaux/{E3}/messages", tok("cap15")).json()
    suite16 = lambda qui, v, cid=E3: get(f"/canaux/{cid}/messages", tok(qui), params={"si": v}).json()
    ok(suite16("cap15", d_["version"]) == {"inchange": True, "version": d_["version"], "ecrivent": []}, "rien de neuf : réponse courte")
    d2_ = get(f"/canaux/{E3}/messages", tok("jou15")).json()
    ok("messages" in suite16("cap15", d_["version"]) and suite16("jou15", d2_["version"])["inchange"], "quelqu'un vient de lire : l'état de mes messages change ; sa propre lecture ne le fait pas relire")
    d_ = get(f"/canaux/{E3}/messages", tok("cap15")).json()
    for quoi_, faire_ in (("message", lambda: ecrire16("tre16", E3, "Encore")), ("réaction", lambda: emoji16("tre16", R2, "🔥")), ("épingle", lambda: post(f"/messages/{R2}/epingle", tok("cap15"), json={"epingle": True})),
                          ("suppression", lambda: req("DELETE", f"/messages/{PH2}", tok("jou15")))):
        v0_ = suite16("cap15", d_["version"]).get("version")
        faire_()
        d_ = suite16("cap15", v0_)
        ok("messages" in d_, f"nouvelle version après : {quoi_}")
    ok("messages" in suite16("cap15", "abcdef012345.1") and "messages" in suite16("cap15", "x") and get(f"/canaux/{E3}/messages", tok("par15"), params={"si": "x.1"}).status_code == 404, "version inconnue : tout est relu, et l'accès vérifié")
    ecrit16 = lambda qui, v, cid=E3: post(f"/canaux/{cid}/ecrit", tok(qui), json={"version": v})
    ok(ecrit16("jou15", d_["version"]).status_code == 204 and suite16("cap15", d_["version"])["ecrivent"] == ["Igor"] and suite16("jou15", d_["version"])["ecrivent"] == [], "« Igor écrit… », sauf pour lui")
    ok(ecrit16("par15", "abcdef012345.1").status_code == 204 and suite16("cap15", d_["version"])["ecrivent"] == ["Igor"] and ecrit16("par15", d_["version"], G17).status_code == 204
       and get(f"/canaux/{G17}/messages", tok("cap15")).json()["ecrivent"] == [], "sans avoir lu ce canal : ignoré")
    T16[0] += 8
    ok(suite16("cap15", d_["version"])["ecrivent"] == [], "il s'est arrêté")
    T16[0] += direct.ACCES
    ok(ecrit16("jou15", d_["version"]).status_code == 204 and get(f"/canaux/{E3}/messages", tok("cap15")).json()["ecrivent"] == [] and "messages" in suite16("jou15", d_["version"]),
       "accès contrôlé il y a trop longtemps : rien n'est dit avant de tout relire")
    ecrit16("jou15", d_["version"])
    ecrire16("jou15", E3, "Fini")
    ok(get(f"/canaux/{E3}/messages", tok("cap15")).json()["ecrivent"] == [], "message envoyé : il n'écrit plus")
    for k in ("tre16", "jou15", "lib15"):
        pref(k, "mentions", 0)
    push.reinitialiser()
    T16[0] += 60
    lire16("jou15", E3)
    vers16 = lambda msgs: sorted(TOK16[m["to"]] for m in msgs if m["to"] in TOK16)
    env16 = lambda texte: vers16(envoi4("cap15", "POST", f"/canaux/{E3}/messages", {"contenu": texte})[1])
    ok(env16("Un") == ["lib15", "tre16"], "qui a la conversation à l'écran n'est pas notifié")
    ok(env16("Deux") == [], "tant qu'ils ne l'ont pas lue : une seule notification")
    lire16("tre16", E3)
    T16[0] += 60
    ok(env16("Trois") == ["jou15", "tre16"], "lue depuis : de nouveau prévenu, sans attendre 10 minutes")

    # Où j'en étais, et remonter d'un coup à un message
    vu16 = lambda: get(f"/canaux/{E3}/messages", tok("lib15")).json()["vu"]
    ok(vu16() is None, "première lecture : aucun repère")
    avant_, neuf_ = vu16(), ecrire16("cap15", E3, "Nouveau")
    ok(vu16() == avant_ and vu16() == neuf_, "vu : dernier message lu avant cette lecture")
    longue_ = [ecrire16("cap15", E3, f"Ligne {i}") for i in range(130)]
    d_ = get(f"/canaux/{E3}/messages", tok("cap15")).json()
    r = get(f"/canaux/{E3}/messages", tok("cap15"), params={"avant": d_["messages"][0]["id"], "jusqua": longue_[5]}).json()
    ids_ = [m["id"] for m in r["messages"]]
    ok(ids_[-1] == d_["messages"][0]["id"] - 1 and longue_[5] in ids_ and ids_.index(longue_[5]) == 10 and r["plus"] is True and ids_ == sorted(ids_), f"jusqu'au message, et les dix qui le précèdent {len(ids_)}")
    r = get(f"/canaux/{E3}/messages", tok("cap15"), params={"avant": d_["messages"][0]["id"], "jusqua": 1}).json()
    ok(r["plus"] is False and r["messages"][0]["id"] == sql("SELECT MIN(id) FROM messages WHERE canal_id = ?", (E3,))[0][0], "jusqu'au tout premier")

    # Rechercher
    ecrire16("cap15", E3, "Réunion des capitaines jeudi, à la salle Élan")
    cherche16 = lambda qui, q, **kw: get("/messages/recherche", tok(qui), params={"q": q, **kw})
    r = cherche16("jou15", "REUNION elan")
    ok(r.status_code == 200 and [(x["canal"], x["auteur"]) for x in r.json()] == [({"id": E3, "nom": "Club Test 3", "type": "equipe"}, "Jeanne Quinze")], f"sans accents ni majuscules, tous les mots {r.text}")
    ok(cherche16("par15", "reunion elan").json() == [] and cherche16("chef", "reunion elan").json() != [] and cherche16("cap15", "reunion", canal=G17).json() == [] and cherche16("cap15", "reunion", canal=E3).json() != [], "dans mes conversations seulement, ou une seule")
    ok([cherche16("cap15", q).status_code for q in ("a", "", "x" * 81)] == [422] * 3 and cherche16("par15", "xx", canal=E3).status_code == 404 and len(cherche16("cap15", "ligne").json()) == 40, "bornes")
    x_ = ecrire16("cap15", E3, "blabla " * 60 + "aiguille " + "blabla " * 60)
    ok("aiguille" in cherche16("cap15", "aiguille").json()[0]["contenu"] and cherche16("cap15", "aiguille").json()[0]["contenu"].startswith("…") and len(cherche16("cap15", "aiguille").json()[0]["contenu"]) == 122, "passage autour du mot")

    # Groupes des membres : entre adultes, vus d'eux seuls
    push.reinitialiser()
    r, msgs = envoi4("cap15", "POST", "/salons", {"nom": " Repas de fin d'année ", "membres": [ids16["tre16"], ids16["coa16"], ids16["tre16"], ids16["cap15"]]})
    S1 = r.json()["id"]
    ok(r.status_code == 200 and sorted((TOK16[m["to"]], m["title"], m["body"], m["data"]["lien"], m["data"]["categorie"]) for m in msgs)
       == [(k, "Repas de fin d'année", "Jeanne Q. t'a ajouté au groupe.", f"/canal/{S1}", "prives") for k in ("coa16", "tre16")], f"groupe créé, ses membres prévenus {r.text} {msgs}")
    salons16 = lambda qui: [(x["id"], x["nom"], x["membres"], x["gere"], x["non_lus"]) for x in get("/prives", tok(qui)).json()["salons"]]
    ok(salons16("cap15") == [(S1, "Repas de fin d'année", 3, True, 0)] and salons16("tre16") == [(S1, "Repas de fin d'année", 3, False, 1)], f"liste des groupes {salons16('cap15')} {salons16('tre16')}")
    ok(all(S1 not in {c["id"] for c in get("/canaux", tok(k)).json()} for k in ("cap15", "chef")) and S1 not in {c["id"] for c in reg16("cap15")["canaux"]}, "pas dans la liste des canaux, que les versions précédentes affichent")
    ok([get(f"/canaux/{S1}/{x}", tok(k)).status_code for k in ("chef", "jou15") for x in ("messages", "membres", "photos")] == [404] * 6 and post(f"/canaux/{S1}/messages", tok("chef"), json={"contenu": "x"}).status_code == 404, "invisible des autres, même d'un administrateur")
    m_ = lire16("tre16", S1)[0]
    ok((m_["contenu"], m_["systeme"], m_["auteur_id"]) == ("Jeanne Q. a créé le groupe avec Thierry S. et Coralie S.", True, None) and emoji16("tre16", m_["id"], "👍").status_code == 400
       and post(f"/messages/{m_['id']}/transfert", tok("tre16"), json={"canaux": [S1]}).status_code == 400
       and req("DELETE", f"/messages/{m_['id']}", tok("cap15")).status_code == 403, f"annonce au milieu de la conversation {m_}")
    r = get(f"/canaux/{S1}/messages", tok("cap15"))
    ok(r.status_code == 426 and "jour" in r.json()["detail"], "version précédente de l'app : un message clair, plutôt qu'un type de canal inconnu")
    d_ = get(f"/canaux/{S1}/messages", tok("cap15"), params={"si": ""}).json()["canal"]
    ok({k: d_[k] for k in ("type", "suivi", "epingler", "moderer", "gere", "membres")} == {"type": "salon", "suivi": True, "epingler": True, "moderer": True, "gere": True, "membres": 3}, f"en-tête du groupe {d_}")
    ok([(m["prenom"], m["gere"]) for m in get(f"/canaux/{S1}/membres", tok("tre16")).json()] == [("Coralie", False), ("Jeanne", True), ("Thierry", False)], "membres, et qui le gère")
    push.reinitialiser()
    T16[0] += 60
    r, msgs = envoi4("tre16", "POST", f"/canaux/{S1}/messages", {"contenu": "Qui apporte quoi ?"})
    MS = r.json()["id"]
    sql("UPDATE messages SET date = '2029-11-04 10:00:00' WHERE id = ?", (MS,))
    ok(sorted((TOK16.get(m["to"]), m["title"], m["body"]) for m in msgs) == [("cap15", "Repas de fin d'année", "Nouveau message de Thierry S."), ("coa16", "Repas de fin d'année", "Nouveau message de Thierry S.")] and etat16("tre16", S1, MS) == {"lus": 0, "recus": 0, "sur": 2},
       f"message du groupe : notifié, suivi « envoyé, reçu, lu » {msgs}")
    lire16("cap15", S1)
    ok(etat16("tre16", S1, MS)["lus"] == 1 and get("/accueil", tok("coa16")).json()["non_lus"]["messages"] >= 2 and cherche16("coa16", "apporte").json()[0]["canal"]["type"] == "salon" and cherche16("chef", "apporte").json() == [], "lu, compté à l'accueil, trouvé par ses membres")
    ok(req("DELETE", f"/messages/{MS}", tok("coa16")).status_code == 403 and req("DELETE", f"/messages/{MS}", tok("cap15")).status_code == 200, "message d'un autre : supprimé par qui gère le groupe")

    refus16 = [("min16", "/salons", {"nom": "x", "membres": [ids16["cap15"]]}, 403), ("cap15", "/salons", {"nom": "x", "membres": [ids16["min16"]]}, 404), ("cap15", "/salons", {"nom": "x", "membres": [ids16["cap15"]]}, 404),
               ("cap15", "/salons", {"nom": " ", "membres": [ids16["tre16"]]}, 422), ("cap15", "/salons", {"nom": "x", "membres": []}, 422), ("tre16", f"/salons/{S1}/membres", {"membres": [ids16["lib15"]]}, 403),
               ("jou15", f"/salons/{S1}/membres", {"membres": [ids16["lib15"]]}, 404), ("cap15", f"/salons/{E3}/membres", {"membres": [ids16["lib15"]]}, 404), ("cap15", f"/salons/{S1}/membres", {"membres": [ids16["min16"]]}, 404)]
    ok([post(ch, tok(k), json=c_).status_code for k, ch, c_, _ in refus16] == [x[-1] for x in refus16], f"mineurs, groupe vide, sans nom, ajout par un simple membre, canal du club {[post(ch, tok(k), json=c_).status_code for k, ch, c_, _ in refus16]}")
    patch("/moi", tok("lib15"), json={"prive": False})
    ok(post(f"/salons/{S1}/membres", tok("cap15"), json={"membres": [ids16["lib15"]]}).status_code == 404 and post("/salons", tok("lib15"), json={"nom": "x", "membres": [ids16["cap15"]]}).status_code == 403, "messages privés coupés : ni ajouté, ni créateur")
    patch("/moi", tok("lib15"), json={"prive": True})
    ok(post(f"/salons/{S1}/membres", tok("cap15"), json={"membres": [ids16["lib15"], ids16["tre16"]]}).json() == {"membres": 4} and salons16("lib15") == [(S1, "Repas de fin d'année", 4, False, 1)] and lire16("cap15", S1)[-1]["contenu"] == "Jeanne Q. a ajouté Libre Q.", "membre ajouté ; celui qui y est déjà, ignoré")
    DEB = lire16("cap15", S1)[0]["id"]
    ok([m["contenu"] for m in lire16("lib15", S1)] == ["Jeanne Q. a ajouté Libre Q."] and get(f"/canaux/{S1}/messages", tok("lib15"), params={"avant": 10 ** 9, "jusqua": 1}).json()["plus"] is False
       and get(f"/messages/{DEB}/reactions", tok("lib15")).status_code == 404 and get(f"/messages/{DEB}/reactions", tok("cap15")).status_code == 200, "un nouveau membre ne voit que ce qui s'écrit depuis son arrivée")
    ok(patch(f"/salons/{S1}", tok("tre16"), json={"nom": "Y"}).status_code == 403 and patch(f"/salons/{S1}", tok("cap15"), json={"nom": "Repas du club"}).json() == {"nom": "Repas du club"} and salons16("tre16")[0][1] == "Repas du club"
       and lire16("cap15", S1)[-1]["contenu"] == "Jeanne Q. a renommé le groupe « Repas du club »", "renommé par qui le gère")
    gerer16 = lambda qui, uid, oui: req("PUT", f"/salons/{S1}/membres/{uid}", tok(qui), json={"gere": oui}).status_code
    ok((gerer16("cap15", ids16["cap15"], False), gerer16("tre16", ids16["tre16"], True), gerer16("cap15", ids16["jou15"], True), gerer16("cap15", ids16["coa16"], True), gerer16("cap15", ids16["cap15"], False), gerer16("coa16", ids16["cap15"], True)) == (409, 403, 404, 200, 200, 200),
       "gestion confiée, reprise ; jamais personne")
    partir16 = lambda qui, uid: req("DELETE", f"/salons/{S1}/membres/{uid}", tok(qui)).status_code
    ok((partir16("tre16", ids16["lib15"]), partir16("cap15", ids16["jou15"]), partir16("cap15", ids16["lib15"])) == (403, 404, 200) and salons16("lib15") == [] and get(f"/canaux/{S1}/messages", tok("lib15")).status_code == 404
       and lire16("cap15", S1)[-1]["contenu"] == "Jeanne Q. a retiré Libre Q.", "membre retiré : il ne voit plus rien")
    ok(partir16("cap15", ids16["cap15"]) == partir16("coa16", ids16["coa16"]) == 200 and salons16("tre16") == [(S1, "Repas du club", 1, True, 5)] and lire16("tre16", S1)[-1]["contenu"] == "Coralie S. a quitté le groupe", f"les gérants partis : le plus ancien membre gère {salons16('tre16')}")
    PS = photo16("tre16", S1).json()["id"]
    emoji16("tre16", PS, "🎉")
    faux.retraits.clear()
    ok(partir16("tre16", ids16["tre16"]) == 200 and nb("canaux", "id = ?", (S1,)) == nb("messages", "canal_id = ?", (S1,)) == nb("salon_membres", "canal_id = ?", (S1,)) == nb("canal_etats", "canal_id = ?", (S1,)) == nb("reactions", "message_id = ?", (PS,)) == 0
       and len(faux.retraits) == 1, "le dernier parti : tout s'efface, photo comprise")

    # Un an, sauvegarde, suppression d'un groupe et d'un compte
    S2 = post("/salons", tok("nou16"), json={"nom": "Loto", "membres": [ids16["tre16"], ids16["cap15"]]})
    ok(S2.status_code == 401, "compte désactivé : rien")
    sql("UPDATE utilisateurs SET actif = 1 WHERE id = ?", (ids16["nou16"],))
    U["nou16"]["tok"] = connexion("nou16@test.fr").json()["jeton"]
    S2 = post("/salons", tok("nou16"), json={"nom": "Loto", "membres": [ids16["tre16"], ids16["cap15"]]}).json()["id"]
    vieux_, neuf_ = ecrire16("nou16", S2, "Lots à trouver", "2028-01-01"), ecrire16("nou16", S2, "Salle réservée")
    PV = photo16("nou16", S2).json()["id"]
    sql("UPDATE messages SET date = '2028-01-01 10:00:00' WHERE id = ?", (PV,))
    emoji16("cap15", vieux_, "👍")
    emoji16("cap15", R2, "👍")
    PC = photo16("cap15", E3).json()["id"]
    sau_ = sauvegarde.exporter(1)
    ok(S2 not in {x["id"] for x in lignes_de(sau_, "canaux")} and not {vieux_, neuf_, PV} & {x["id"] for x in lignes_de(sau_, "messages")} and {x["message_id"] for x in lignes_de(sau_, "reactions")} >= {R2} and vieux_ not in {x["message_id"] for x in lignes_de(sau_, "reactions")}
       and PC in {x["cible_id"] for x in lignes_de(sau_, "photos") if x["cible"] == "message"} and PV not in {x["cible_id"] for x in lignes_de(sau_, "photos") if x["cible"] == "message"} and "salon_membres" not in sau_["tables"], "sauvegarde : rien des groupes")
    faux.retraits.clear()
    ok(vie.purger_messages() >= 2 and nb("messages", "id IN (?, ?)", (vieux_, PV)) == 0 and nb("messages", "id = ?", (neuf_,)) == 1 and nb("reactions", "message_id = ?", (vieux_,)) == 0 and len(faux.retraits) == 1, "messages de plus d'un an effacés, avec réactions et photos")
    emoji16("nou16", neuf_, "🎉")
    ok(req("DELETE", "/moi", tok("nou16"), json={"mdp": MDP}).status_code == 200 and nb("reactions", "utilisateur_id = ?", (ids16["nou16"],)) == nb("salon_membres", "utilisateur_id = ?", (ids16["nou16"],)) == 0
       and [(m["auteur"], m["auteur_id"]) for m in lire16("cap15", S2) if m["id"] == neuf_] == [("Ancien membre", None)] and {x[2:4] for k in ("tre16", "cap15") for x in salons16(k)} == {(2, True), (2, False)}, "compte supprimé : ses réactions et sa place disparaissent, le groupe reste géré")
    gerant_ = next(k for k in ("tre16", "cap15") if salons16(k)[0][3])
    autre_ = "cap15" if gerant_ == "tre16" else "tre16"
    ok(req("DELETE", f"/salons/{S2}", tok(autre_)).status_code == 403 and req("DELETE", f"/salons/{S2}", tok(gerant_)).status_code == 200 and salons16(autre_) == [] and nb("messages", "canal_id = ?", (S2,)) == 0, "groupe supprimé par qui le gère")

    # Conversation privée fermée : ni réaction, ni photo, ni transfert
    MP = ecrire16("cap15", CP, "Salut")
    req("PUT", f"/prives/{ids16['cap15']}/blocage", tok("tre16"), json={"bloque": True})
    ok([emoji16("cap15", MP, "👍").status_code, photo16("cap15", CP).status_code, post(f"/messages/{MP}/transfert", tok("cap15"), json={"canaux": [CP]}).status_code, patch(f"/messages/{MP}", tok("cap15"), json={"contenu": "x"}).status_code] in ([403] * 4, [403, 403, 403, 409]), "bloqué : plus rien n'entre dans la conversation")
    req("PUT", f"/prives/{ids16['cap15']}/blocage", tok("tre16"), json={"bloque": False})
    os.environ.pop("CLOUDINARY_URL", None)
    ok(photo16("jou15", E3).status_code == 503 and get(f"/canaux/{E3}/messages", tok("cap15")).json()["canal"]["photos"] is False, "stockage non configuré : l'app ne propose pas de photo")
nuage.envoyer, nuage.supprimer = envoyer_reel, supprimer_reel
direct.horloge = time.monotonic
print(f"[{ENGINE}] Lot 16 : messagerie complète OK")

# =====================================================================
# AQ. Lot 17 : horloge du serveur (éveil les jours d'entraînement, tâches du jour). Heure de Paris réglable (mardi 14/01/2031,
#     phase 2 de 2030-2031). Comptes : cap17 (capitaine de l'équipe 1), jou17 (joueur), par17 (parent d'un mineur), lib17 (sans
#     rattachement), coa17 (entraîneur). Joueurs « DIXSEPT » et contenus inventés.
# =====================================================================
import horloge as hs  # noqa: E402  (« horloge » règle déjà l'heure du lot 4)

H17 = [datetime(2031, 1, 14, 10, 0, tzinfo=PARIS)]
entrainements.maintenant = lambda: H17[0]
push.maintenant = lambda: H17[0].astimezone(timezone.utc)
entrainements._genere.clear()
sql("UPDATE joueurs SET actif = 0")
for table in ("tickets_push", "appareils", "preferences_notif", "rappels"):
    sql(f"DELETE FROM {table}")
push.reinitialiser()
expo.vider()
securite.reinitialiser_limite()


def heure17(jour, h, mi=0):
    H17[0] = datetime.combine(date.fromisoformat(jour), datetime.min.time()).replace(hour=h, minute=mi, tzinfo=PARIS)


def joueur17(prenom, categorie="S", type_licence="competition"):
    conn_ = database.get_db_connection()
    try:
        jid = database.insert(conn_.cursor(), "INSERT INTO joueurs (club_id, nom, prenom, sexe, categorie, type_licence, actif) "
                              "VALUES (1, 'DIXSEPT', ?, 'M', ?, ?, 1)", (prenom, categorie, type_licence))
        conn_.commit()
    finally:
        conn_.close()
    return jid


# --- Éveil : les jours d'entraînement jusqu'à la fin des séances, ou pour la durée demandée
appels17, faites17 = [], []
appeler_reel, quotidiennes_reelles = hs.appeler, hs.quotidiennes
hs.appeler, hs.quotidiennes = lambda: appels17.append(H17[0]), lambda jour=None: faites17.append(jour) or {"faites": 1}
dit17 = lambda: (lambda f: f and f"{f:%d %H:%M}")(hs.eveillee_jusqua())
vues17 = []
for jour_, h_, mi_ in (("2031-01-14", 5, 0), ("2031-01-14", 20, 59), ("2031-01-14", 21, 0), ("2031-01-16", 12, 0), ("2031-01-16", 20, 0), ("2031-01-15", 18, 0)):
    heure17(jour_, h_, mi_)
    vues17.append(dit17())
ok(vues17 == ["14 21:00", "14 21:00", None, "16 20:00", None, None], f"mardi jusqu'à 21 h, jeudi jusqu'à 20 h, aucun autre jour {vues17}")
heure17("2031-01-15", 18, 0)
hs.prolonger(40)
vues17 = [dit17()]
heure17("2031-01-15", 18, 40)
vues17.append(dit17())
heure17("2031-01-14", 20, 45)
hs.prolonger(30)
ok(vues17 + [dit17()] == ["15 18:40", None, "14 21:15"], f"éveil demandé pour une durée ; la plus tardive des deux fins compte {vues17}")
hs._prolonge = None

# --- Tâches du jour : une fois par soir à partir de 18 h 07, au réveil suivant sinon, jamais la nuit
ok([str(hs.soir(datetime(2031, 1, 14, *x, tzinfo=PARIS))) for x in ((0, 30), (18, 6), (18, 7), (23, 59))] == ["2031-01-13", "2031-01-13", "2031-01-14", "2031-01-14"],
   "le soir concerné : hier jusqu'à 18 h 07")
passages17 = []
for jour_, h_, mi_ in (("2031-01-14", 7, 50), ("2031-01-14", 8, 0), ("2031-01-14", 8, 10), ("2031-01-14", 18, 0), ("2031-01-14", 18, 10), ("2031-01-14", 21, 10),
                       ("2031-01-14", 22, 30), ("2031-01-15", 3, 0), ("2031-01-15", 12, 0), ("2031-01-15", 21, 0), ("2031-01-16", 9, 0)):
    heure17(jour_, h_, mi_)
    avant_ = len(appels17), len(faites17)
    hs.tic()
    passages17.append((len(appels17) - avant_[0], [str(x) for x in faites17[avant_[1]:]]))
ok(passages17 == [(1, []), (1, ["2031-01-13"]), (1, []), (1, []), (1, ["2031-01-14"]), (0, []), (0, []), (0, []), (0, []), (0, ["2031-01-15"]), (1, [])],
   f"un tour toutes les 10 minutes : éveil le mardi et le jeudi, tâches une seule fois par soir {passages17}")
hs._faites = None
ok(hs.taches_dues() == "déjà faites" and len(faites17) == 3, "serveur redémarré : la base se souvient des tâches faites")
heure17("2031-01-16", 23, 0)
ok(hs.taches_dues() == "la nuit, rien ne part", "la nuit : aucune notification")
heure17("2031-01-16", 19, 0)


def panne17(jour=None):
    faites17.append("panne")
    raise RuntimeError("secret-17")


hs.quotidiennes = panne17
for _ in range(5):
    try:
        etat17 = hs.taches_dues()
    except RuntimeError:
        etat17 = "erreur"
ok(faites17[3:] == ["panne"] * 3 and etat17 == "en échec 3 fois" and nb("rappels", "cle = 'taches:2031-01-16'") == 0, f"en panne : trois essais au plus par soir {faites17} {etat17}")
hs._echecs.clear()
hs.quotidiennes = lambda jour=None: {"faites": 1}
ok(hs.taches_dues() == {"faites": 1}, "réparées : elles partent")

with TestClient(api.app) as anon:
    tour17 = lambda jeton_=TASKS, **params: post("/taches/tour", entetes={"X-Tasks-Token": jeton_} if jeton_ else None, params=params)
    heure17("2031-01-17", 19, 0)
    ok([tour17("faux").status_code, tour17(None).status_code, tour17(minutes=721).status_code, tour17(minutes=-1).status_code] == [401, 401, 422, 422], "tour : jeton exigé, durée bornée à 12 h")
    ok(tour17().json() == {"eveillee_jusqua": None, "taches": {"faites": 1}} and tour17(minutes=90).json() == {"eveillee_jusqua": "17/01 20:30", "taches": "déjà faites"},
       "tour : ce qui est dû, puis plus rien ; éveil demandé")
    hs._prolonge, hs._faites = None, None
    sql("DELETE FROM rappels")
    hs.quotidiennes = panne17
    r, journal = journal_de(tour17)
    ok(r.status_code == 500 and r.json() == {"detail": "Échec de la tâche quotidienne."} and "RuntimeError" in journal and "secret-17" not in journal + r.text, f"tâche en panne : la classe de l'erreur seulement {journal}")
    hs._echecs.clear()
    securite.reinitialiser_limite()

# --- Le fil : seulement chez Render, et jamais arrêté par une erreur
import threading as fils17  # noqa: E402

actif17 = lambda: any(f.name == "horloge" for f in fils17.enumerate())
pas_reel, tics17, tic_reel = hs.PAS, [], hs.tic
hs.PAS, hs.tic = 0.01, lambda: tics17.append(1) or (_ for _ in ()).throw(RuntimeError("secret-17"))
hs.demarrer()
ok(not actif17(), "développement : aucun fil")
os.environ["RENDER_EXTERNAL_URL"] = "https://exemple.invalid"
journal17 = journal_de(lambda: (hs.demarrer(), time.sleep(0.3), hs.arreter(), time.sleep(0.1)))[1]
ok(len(tics17) > 3 and not actif17() and "[horloge] échec : RuntimeError" in journal17 and "secret-17" not in journal17, f"chez Render : un tour après l'autre malgré les erreurs, arrêté avec le serveur {len(tics17)}")
os.environ.pop("RENDER_EXTERNAL_URL")
hs.PAS, hs.tic, hs.appeler, hs.quotidiennes = pas_reel, tic_reel, appeler_reel, quotidiennes_reelles

# --- Rappels de la veille en retard : le matin même, sauf si c'est déjà commencé
C17, C17M = {k: joueur17(k) for k in ("Axel", "Brice", "Chloé", "Denis", "Emma")}, joueur17("Fanny", "B2")
with TestClient(api.app) as anon:
    for cle_, prenom_, role_ in (("cap17", "Axel", None), ("jou17", "Brice", None), ("par17", "Odile", None), ("lib17", "Lucie", None), ("coa17", "Yann", "entraineur")):
        nouveau_compte(cle_, prenom_, "Dixsept", role_)
    ids17 = {k: U[k]["id"] for k in ("cap17", "jou17", "par17", "lib17", "coa17", "bur")}
    TOK17 = {appareil(k, f"{k}-1")[1]: k for k in ids17}
    lier("cap17", C17["Axel"], "moi")
    lier("jou17", C17["Brice"], "moi")
    lier("par17", C17M, "enfant")

    def envois17():
        """{compte : [(titre, corps)]} depuis le dernier vidage."""
        par = defaultdict(list)
        for m_ in expo.messages():
            par[TOK17[m_["to"]]].append((m_["title"], m_["body"]))
        expo.appels.clear()
        return dict(par)

    EQ17 = {}
    for n_, capitaine_ in ((1, "cap17"), (2, None)):
        r = post("/equipes", tok("bur"), json={"numero": n_, "nom": f"Ouroux {n_}", "division": f"D{n_}", "nb_joueurs": 3, "capitaine_id": capitaine_ and ids17[capitaine_]})
        ok(r.status_code == 200, f"équipe {n_} de la phase 2 {r.text}")
        EQ17[n_] = r.json()["id"]

    def renc17(n, journee, jour, heure, domicile=True, adversaire="Chalon 1"):
        r_ = post("/rencontres", tok("bur"), json={"equipe_id": EQ17[n], "journee": journee, "date": jour, "heure": heure, "adversaire": adversaire, "domicile": domicile})
        ok(r_.status_code == 200, f"rencontre {r_.text}")
        return r_.json()["id"]

    heure17("2031-01-17", 19, 0)
    RA17, RB17 = renc17(1, 1, "2031-01-18", "16:00"), renc17(2, 1, "2031-01-18", "09:00", adversaire="Gueugnon 2")
    for rid_, js_ in ((RA17, ("Axel", "Brice")), (RB17, ("Chloé",))):
        r = req("PUT", f"/rencontres/{rid_}/composition", tok("bur"), json={"joueurs": [C17[x] for x in js_], "publier": True})
        ok(r.status_code == 200, f"composition publiée {r.text}")
    G17 = post("/evenements", tok("bur"), json={"titre": "Galette", "type": "fete", "date": "2031-01-18", "heure": "18:00", "lieu": "Salle", "reponse": True, "notifier": False})
    ok(G17.status_code == 200 and req("PUT", f"/evenements/{G17.json()['id']}/reponse", tok("jou17"), json={"statut": "oui"}).status_code == 200, f"événement {G17.text}")
    lier("coa17", C17["Chloé"], "moi")
    expo.appels.clear()
    heure17("2031-01-18", 9, 30)
    r = championnat.rappels(date(2031, 1, 17))
    partis17 = {k: x for k, v in envois17().items() for x in v if x[0].startswith("Aujourd'hui")}
    ok(r["rappels_veille"] == 1 and partis17 == {k: ("Aujourd'hui : Ouroux 1", "Contre Chalon 1, sam. 18/01 à 16:00.") for k in ("cap17", "jou17")},
       f"tâche en retard : rappel le matin même, sauf pour la rencontre déjà commencée {r} {partis17}")
    ok(vie.rappels_agenda(date(2031, 1, 17)) == 1 and envois17() == {"jou17": [("Aujourd'hui : Galette", "Sam. 18/01 à 18:00, Salle")]} and championnat.rappels(date(2031, 1, 17))["rappels_veille"] == 0,
       "agenda : de même ; une seule fois")
print(f"[{ENGINE}] Lot 17 : horloge du serveur OK")

# --- « Je viens » avant une séance : prénoms vus du groupe, compte pour l'entraîneur et le porteur de clé
with TestClient(api.app) as anon:
    heure17("2031-01-13", 10)
    r = post("/groupes", tok("bur"), json={"nom": "Adultes 17"})
    GR17 = r.json()["id"]
    ok(r.status_code == 200 and req("PUT", f"/groupes/{GR17}/joueurs", tok("bur"), json={"joueur_ids": [C17["Axel"], C17["Brice"], C17["Chloé"], C17M]}).status_code == 200, f"groupe {r.text}")
    sql("UPDATE joueur_groupes SET depuis = '2030-09-01' WHERE groupe_id = ?", (GR17,))
    r = post("/seances", tok("coa17"), json={"date": "2031-01-14", "heure_debut": "18:30", "heure_fin": "20:30", "groupe_id": GR17})
    ok(r.status_code == 200, f"séance {r.text}")
    SE17 = r.json()["id"]
    venue17 = lambda qui, jid, vient=True, sid=None: req("PUT", f"/seances/{sid or SE17}/venue", tok(qui), json={"joueur_id": jid, "vient": vient})
    ok(venue17("jou17", C17["Brice"]).json() == {"seance_id": SE17, "joueur_id": C17["Brice"], "vient": True} and venue17("par17", C17M).status_code == venue17("cap17", C17["Axel"]).status_code == 200, "je viens : pour soi, pour son enfant")
    ok([venue17("jou17", C17["Axel"]).status_code, venue17("lib17", C17["Brice"]).status_code, venue17("jou17", C17["Brice"], sid=999999).status_code,
        req("PUT", f"/seances/{SE17}/venue", tok("jou17"), json={"joueur_id": C17["Brice"], "vient": "oui"}).status_code] == [403, 403, 404, 422], "ni pour un autre, ni sans rattachement, ni une séance inconnue")
    vue17 = lambda qui: next(x for x in get("/seances", tok(qui), params={"du": "2031-01-13", "au": "2031-01-20"}).json()["seances"] if x["id"] == SE17)
    ok(vue17("jou17")["viennent"] == ["Axel", "Brice", "Fanny"] and [(m["statut"], m["vient"]) for m in vue17("jou17")["mes"]] == [(None, True)] and vue17("coa17")["viennent"] == ["Axel", "Brice", "Fanny"],
       f"prénoms de ceux qui viennent, vus du groupe et de l'entraîneur {vue17('jou17')}")
    det17 = lambda qui: get(f"/seances/{SE17}", tok(qui)).json()
    ok(det17("par17")["viennent"] == ["Axel", "Brice", "Fanny"] and "effectif" not in det17("par17") and {x["prenom"]: x["vient"] for x in det17("coa17")["effectif"]} == {"Axel": True, "Brice": True, "Chloé": False, "Fanny": True}
       and get(f"/seances/{SE17}", tok("lib17")).status_code == 404, "détail : de même ; qui n'est pas du groupe ne voit rien")

    # Changer d'avis, dans les deux sens ; une correction de l'entraîneur reste
    r = post(f"/seances/{SE17}/presences", tok("jou17"), json={"joueur_id": C17["Brice"], "statut": "absent_prevenu", "motif": "malade"})
    ok(r.status_code == 200 and vue17("jou17")["viennent"] == ["Axel", "Fanny"] and vue17("jou17")["mes"][0]["statut"] == "absent_prevenu", "absence prévenue : il ne vient plus")
    ok(venue17("jou17", C17["Brice"]).status_code == 200 and [(m["statut"], m["motif"], m["vient"]) for m in vue17("jou17")["mes"]] == [(None, None, True)], "finalement, il vient : l'absence s'efface")
    ok(venue17("jou17", C17["Brice"], False).json()["vient"] is False and vue17("jou17")["viennent"] == ["Axel", "Fanny"] and nb("presences", "seance_id = ?", (SE17,)) == 0, "réponse annulée")
    post(f"/seances/{SE17}/presences", tok("coa17"), json={"joueur_id": C17M, "statut": "absent"})
    r = venue17("par17", C17M)
    ok(r.status_code == 409 and vue17("par17")["viennent"] == ["Axel"], f"corrigé par l'entraîneur : 409 {r.text}")
    req("DELETE", f"/seances/{SE17}/presences/{C17M}", tok("coa17"))
    venue17("jou17", C17["Brice"])
    venue17("par17", C17M)

    # Le porteur de clé sait combien de joueurs viennent
    heure17("2031-01-14", 17)
    ok(accueil7("bur")["salle"] == {"etat": None, "annoncer": True, "viennent": 3} and accueil7("jou17")["salle"] == {"etat": None, "annoncer": False, "viennent": 0}, f"porteur de clé et bureau : le compte du jour {accueil7('bur')['salle']}")

    # Sur place, « Je suis là » ; le reste s'efface une fois la séance passée
    heure17("2031-01-14", 18, 20)
    ok(post(f"/seances/{SE17}/presences", tok("jou17"), json={"joueur_id": C17["Brice"], "statut": "present"}).status_code == 200 and det17("jou17")["presents"] == ["Brice"] and det17("jou17")["viennent"] == ["Axel", "Fanny"]
       and accueil7("bur")["salle"]["viennent"] == 2, "pointé présent : il passe d'une liste à l'autre")
    heure17("2031-01-14", 18, 30)
    ok(venue17("cap17", C17["Axel"], False).status_code == 403, "la séance a commencé : plus de « je viens »")
    heure17("2031-01-15", 9)
    entrainements.generer_clubs()
    ok(nb("venues") == 0 and nb("presences", "seance_id = ?", (SE17,)) == 1, "séance passée : les « je viens » s'effacent, le pointage reste")

    # Séance annulée, supprimée, groupe supprimé
    S2_17 = post("/seances", tok("coa17"), json={"date": "2031-01-16", "heure_debut": "17:00", "groupe_id": GR17}).json()["id"]
    venue17("jou17", C17["Brice"], sid=S2_17)
    post(f"/seances/{S2_17}/annulation", tok("coa17"), json={"prevenir": False})
    ok(venue17("cap17", C17["Axel"], sid=S2_17).status_code == 409 and get(f"/seances/{S2_17}", tok("jou17")).json()["viennent"] == [] and accueil7("bur")["salle"]["viennent"] == 0, "séance annulée : personne n'est attendu")
    ok(req("DELETE", f"/seances/{S2_17}", tok("coa17")).status_code == 200 and nb("venues") == 0, "séance supprimée : ses réponses aussi")
    expo.appels.clear()
print(f"[{ENGINE}] Lot 17 : qui vient ce soir OK")

# --- Qui fait quoi : une liste par jour à domicile, reprise du modèle du club, et par événement
import entraide  # noqa: E402

with TestClient(api.app) as anon:
    heure17("2031-01-15", 10)
    J17, J17B = "2031-01-18", "2031-02-08"
    RC17, RD17 = renc17(1, 2, J17B, "16:00", adversaire="Tournus 1"), renc17(1, 3, "2031-02-01", "16:00", domicile=False, adversaire="Mâcon 3")
    ok(req("PUT", f"/equipes/{EQ17[1]}/joueurs", tok("bur"), json={"joueurs": [{"joueur_id": C17[x]} for x in ("Axel", "Brice")]}).status_code == 200, "effectif de l'équipe 1")

    def listes17(qui, **params):
        r_ = get("/entraide", tok(qui), params=params)
        ok(r_.status_code == 200, f"listes de {qui} {r_.text[:200]}")
        return r_.json()

    court17 = lambda liste: [(t["libelle"], t["places"], [(i["nom"], i["mot"], i["moi"]) for i in t["inscrits"]]) for t in liste["taches"]]
    cle17 = lambda liste, libelle: next(t["cle"] for t in liste["taches"] if t["libelle"] == libelle)
    DEPART17 = [(x, n_, []) for x, n_ in database.ENTRAIDE]
    r = listes17("lib17")
    ok([x["jour"] for x in r["jours"]] == [J17, J17B] and r["modele"] is None and r["evenements"] == [] and court17(r["jours"][0]) == DEPART17 and not r["jours"][0]["gerer"]
       and [(x["id"], x["equipe"], x["heure"]) for x in r["jours"][0]["rencontres"]] == [(RB17, "Ouroux 2", "09:00"), (RA17, "Ouroux 1", "16:00")] and nb("entraide_taches", "jour IS NOT NULL") == 0,
       f"une liste par jour à domicile, toutes équipes ensemble, sans que personne la crée {r}")
    ok([x["gerer"] for x in listes17("cap17")["jours"]] == [True, True] and [m["libelle"] for m in listes17("bur")["modele"]] == [x for x, _ in database.ENTRAIDE], "capitaine qui reçoit, bureau : ils gèrent")

    prendre17 = lambda qui, cle, jour=J17, **kw: post(f"/entraide/taches/{cle}/inscrits", tok(qui), json={"jour": jour, **kw})
    L17 = listes17("jou17", jour=J17)
    ok(L17["jour"] == J17 and [t["cle"][0] for t in L17["taches"]] == ["m"] * 4, "une seule liste, pour la page du match")
    r = prendre17("jou17", cle17(L17, "Ouvrir la salle"))
    ok(r.status_code == 200 and court17(r.json())[0] == ("Ouvrir la salle", 1, [("Brice D.", None, True)]) and r.json()["taches"][0]["cle"][0] == "t" and court17(r.json())[1:] == DEPART17[1:], f"je m'en charge {r.text}")
    r = prendre17("lib17", cle17(L17, "Boissons et de quoi grignoter"), mot="  jus de fruits ")
    ok(r.status_code == 200 and court17(r.json())[2] == ("Boissons et de quoi grignoter", 2, [("Lucie D.", "jus de fruits", True)]) and court17(r.json())[0][2] == [("Brice D.", None, False)], f"un membre sans licence aussi, avec un mot {r.text}")
    L17 = listes17("cap17", jour=J17)
    ok([prendre17("cap17", cle17(L17, "Ouvrir la salle")).status_code, prendre17("lib17", cle17(L17, "Boissons et de quoi grignoter")).status_code] == [409, 409]
       and prendre17("jou17", "m999999").status_code == 404 and prendre17("jou17", "x1").status_code == 422, "complet, déjà inscrit, tâche inconnue")
    ok([prendre17("jou17", "m1", jour=j_).status_code for j_ in ("2031-01-11", "2031-01-19", "2031-02-01")] == [409, 404, 404]
       and [post("/entraide/taches/m1/inscrits", tok("jou17"), json=x).status_code for x in ({}, {"jour": J17, "evenement_id": 1})] == [422, 422], "jour passé, sans rencontre, à l'extérieur ; ni jour ni événement, ou les deux")

    I17 = listes17("lib17", jour=J17)["taches"][2]["inscrits"][0]["id"]
    ok(req("PATCH", f"/entraide/inscrits/{I17}", tok("jou17"), json={"mot": "x"}).status_code == 403 and court17(req("PATCH", f"/entraide/inscrits/{I17}", tok("lib17"), json={"mot": "deux packs d'eau"}).json())[2][2] == [("Lucie D.", "deux packs d'eau", True)]
       and court17(req("PATCH", f"/entraide/inscrits/{I17}", tok("cap17"), json={"mot": " "}).json())[2][2] == [("Lucie D.", None, False)], "préciser : soi, ou qui gère")

    # Le capitaine inscrit quelqu'un, qui est prévenu
    expo.appels.clear()
    r = prendre17("cap17", cle17(L17, "Monter les tables"), joueur_id=C17["Chloé"])
    ok(r.status_code == 200 and court17(r.json())[1][2] == [("Chloé D.", None, False)] and envois17() == {"coa17": [("Axel D. compte sur toi", "Monter les tables : rencontres à domicile, sam. 18/01 à 09:00.")]}, f"inscrit par le capitaine {r.text}")
    ok(prendre17("jou17", cle17(L17, "Ranger la salle"), joueur_id=C17["Denis"]).status_code == 403 and prendre17("cap17", cle17(L17, "Ranger la salle"), joueur_id=999999).status_code == 404, "réservé à qui gère la liste")
    inscrit17 = lambda libelle, n=0: next(t for t in listes17("cap17", jour=J17)["taches"] if t["libelle"] == libelle)["inscrits"][n]["id"]
    oter17 = lambda qui, i: req("DELETE", f"/entraide/inscrits/{i}", tok(qui))
    B17 = inscrit17("Boissons et de quoi grignoter")
    ok(oter17("jou17", B17).status_code == 403 and oter17("lib17", B17).status_code == 200 and oter17("lib17", B17).status_code == 404, "chacun retire son nom, pas celui des autres")
    prendre17("lib17", cle17(L17, "Boissons et de quoi grignoter"))
    ok(oter17("cap17", inscrit17("Monter les tables")).status_code == 200, "le capitaine peut retirer quelqu'un")

    # Changer la liste d'un jour : le modèle et les autres jours ne bougent pas
    agir17 = lambda qui, methode, cle, chemin="", **corps: req(methode, f"/entraide/taches{'/' + cle if cle else ''}{chemin}", tok(qui), json={"jour": J17, **corps})
    prendre17("cap17", cle17(L17, "Boissons et de quoi grignoter"))
    ok(agir17("jou17", "PATCH", cle17(L17, "Ranger la salle"), places=3).status_code == 403 and agir17("cap17", "PATCH", cle17(listes17("cap17", jour=J17), "Boissons et de quoi grignoter"), places=1).status_code == 409
       and court17(agir17("cap17", "PATCH", cle17(L17, "Ranger la salle"), places=3, libelle="Ranger et balayer").json())[3] == ("Ranger et balayer", 3, []), "modifier, jamais sous le nombre d'inscrits")
    r = agir17("cap17", "POST", cle17(L17, "Monter les tables"), "/retrait")
    ok([x[0] for x in court17(r.json())] == ["Ouvrir la salle", "Boissons et de quoi grignoter", "Ranger et balayer"] == [x[0] for x in court17(listes17("lib17", jour=J17))], "inutile ce jour-là : elle ne revient pas")
    ok(agir17("lib17", "POST", None, libelle="Arbitrer").status_code == 403 and [x[:2] for x in court17(agir17("cap17", "POST", None, libelle=" Arbitrer ", places=2).json())][-1] == ("Arbitrer", 2)
       and agir17("cap17", "POST", None, libelle="x").status_code == 422, "tâche en plus, à la fin")
    ok(agir17("cap17", "POST", cle17(listes17("cap17", jour=J17), "Arbitrer"), "/retrait").status_code == 200 and nb("entraide_taches", "libelle = 'Arbitrer'") == 0, "tâche en plus : effacée pour de bon")
    ok(court17(listes17("lib17", jour=J17B)) == DEPART17, "les autres jours gardent la liste habituelle")
    for i_ in range(17):
        agir17("cap17", "POST", None, libelle=f"Tâche {i_}")
    ok(agir17("cap17", "POST", None, libelle="Une de trop").status_code == 409, "vingt tâches au plus")
    sql("DELETE FROM entraide_taches WHERE libelle LIKE 'Tâche %'")

    # Le modèle, au bureau
    M17 = listes17("bur")["modele"]
    modele17 = lambda qui, *lignes: req("PUT", "/entraide/modele", tok(qui), json={"taches": [{"libelle": x, "places": n_, **({"id": i_} if i_ else {})} for i_, x, n_ in lignes]})
    ok(modele17("cap17").status_code == 403 and modele17("bur", (M17[0]["id"], "Ouvrir et chauffer la salle", 1), (None, "Tenir la buvette", 2), (M17[3]["id"], "Ranger la salle", 2)).json()[1]["libelle"] == "Tenir la buvette", "liste habituelle : bureau")
    ok([x[0] for x in court17(listes17("lib17", jour=J17B))] == ["Ouvrir et chauffer la salle", "Tenir la buvette", "Ranger la salle"]
       and [x[0] for x in court17(listes17("lib17", jour=J17))] == ["Ouvrir la salle", "Tenir la buvette", "Boissons et de quoi grignoter", "Ranger et balayer"], f"un jour déjà commencé garde ce qui y est pris {court17(listes17('lib17', jour=J17))}")
    ok(modele17("bur").json() == [] and [x["jour"] for x in listes17("lib17")["jours"]] == [J17] and [x["jour"] for x in listes17("cap17")["jours"]] == [J17, J17B], "liste vide : plus rien n'est proposé ; qui gère peut encore en faire une")
    modele17("bur", (None, "Ouvrir la salle", 1), (None, "Boissons", 2))

    # Accueil : la prochaine liste de mes équipes où il manque du monde, tant que je n'ai rien pris
    ok(accueil7("cap17")["entraide"] is None and accueil7("jou17")["entraide"] is None, "déjà inscrits : rien")
    oter17("jou17", inscrit17("Ouvrir la salle"))
    ok(accueil7("jou17")["entraide"] == {"jour": J17, "rencontre_id": RA17, "manque": 6} and accueil7("lib17")["entraide"] is None, f"une de mes équipes reçoit : il manque du monde {accueil7('jou17')['entraide']}")
    prendre17("jou17", cle17(listes17("jou17", jour=J17), "Ouvrir la salle"))

    # Événement : qui apporte quelque chose vient
    heure17("2031-01-15", 11)
    r = post("/evenements", tok("coa17"), json={"titre": "Repas", "type": "fete", "date": "2031-01-19", "heure": "12:00", "lieu": "Salle", "reponse": True, "prevenir": False})
    EV17 = r.json()["id"]
    evt17 = lambda qui, methode, cle, chemin="", **corps: req(methode, f"/entraide/taches{'/' + cle if cle else ''}{chemin}", tok(qui), json={"evenement_id": EV17, **corps})
    ok(evt17("lib17", "POST", None, libelle="Salades").status_code == 403 and court17(evt17("coa17", "POST", None, libelle="Salades", places=3).json()) == [("Salades", 3, [])] and evt17("bur", "POST", None, libelle="Desserts", places=2).status_code == 200,
       "son auteur ou le bureau fait la liste")
    ok(evt17("lib17", "POST", cle17(listes17("lib17", evenement_id=EV17), "Desserts"), "/inscrits", mot="tarte").status_code == 200
       and sql("SELECT statut, accompagnants FROM reponses_evenement WHERE evenement_id = ? AND utilisateur_id = ?", (EV17, ids17["lib17"])) == [("oui", 0)], "« je viens » suit")
    req("PUT", f"/evenements/{EV17}/reponse", tok("jou17"), json={"statut": "non"})
    evt17("jou17", "POST", cle17(listes17("jou17", evenement_id=EV17), "Desserts"), "/inscrits")
    ok(sql("SELECT statut FROM reponses_evenement WHERE evenement_id = ? AND utilisateur_id = ?", (EV17, ids17["jou17"])) == [("non",)] and [e_["titre"] for e_ in listes17("par17")["evenements"]] == ["Repas"], "une réponse déjà donnée ne change pas")
    agenda17 = {e_["id"]: e_["entraide"] for e_ in get("/evenements", tok("par17")).json()}
    ok(agenda17[EV17] == {"taches": 2, "manque": 3} and agenda17[G17.json()["id"]] is None, f"agenda : ce qui manque {agenda17}")
    ok(evt17("coa17", "POST", "m1", "/inscrits").status_code == 404, "un événement n'a pas de liste habituelle")

    # Rappels du soir : l'avant-veille ce qui manque, la veille à chacun ce qu'il a pris
    expo.appels.clear()
    r = entraide.rappels(date(2031, 1, 16))
    ok(r == 1 and envois17() == {"cap17": [("Sam. 18/01 à domicile : il manque du monde", "Personne pour : Boissons (2), Boissons et de quoi grignoter (0), Ranger et balayer (3).".replace("Boissons et de quoi grignoter (0), ", ""))]}, f"l'avant-veille, au capitaine qui reçoit {r}")
    heure17("2031-01-17", 18, 10)
    r = entraide.rappels()
    partis17 = envois17()
    ok(r == 3 and partis17 == {"jou17": [("Demain : rencontres à domicile", "Tu t'en occupes : Ouvrir la salle. Début à 09:00.")], "cap17": [("Demain : rencontres à domicile", "Tu t'en occupes : Boissons et de quoi grignoter. Début à 09:00.")],
                               "lib17": [("Demain : rencontres à domicile", "Tu t'en occupes : Boissons et de quoi grignoter. Début à 09:00.")]}, f"la veille, à chacun {r} {partis17}")
    ok(entraide.rappels() == 0, "une seule fois")
    heure17("2031-01-19", 8, 30)
    ok(entraide.rappels(date(2031, 1, 18)) == 2 and {k: v[0][0] for k, v in envois17().items()} == {"jou17": "Aujourd'hui : Repas", "lib17": "Aujourd'hui : Repas"}, "en retard : le matin même")

    # Annulé, supprimé, compte supprimé, sauvegarde
    heure17("2031-01-18", 8)
    tables_ = sauvegarde.exporter(1)["tables"]
    ok({"entraide_taches", "entraide_inscrits", "reprise_campagnes", "reprises"} <= set(tables_) and not {"venues", "essais"} & set(tables_), "sauvegarde : les listes, sans les réponses d'un soir ni les visiteurs")
    post(f"/evenements/{EV17}/annulation", tok("coa17"), json={"prevenir": False})
    ok(evt17("lib17", "POST", cle17({"taches": [{"libelle": "x", "cle": "t1"}]}, "x"), "/inscrits").status_code == 409 and [e_["titre"] for e_ in listes17("par17")["evenements"]] == [], "événement annulé : liste close")
    ok(req("DELETE", f"/evenements/{EV17}", tok("coa17")).status_code == 200 and nb("entraide_taches", "evenement_id = ?", (EV17,)) == 0 and nb("entraide_inscrits", "tache_id NOT IN (SELECT id FROM entraide_taches)") == 0, "événement supprimé : sa liste aussi")
    nouveau_compte("par17b", "Rémi", "Dixsept")
    prendre17("par17b", cle17(listes17("par17b", jour=J17), "Boissons"))
    ok(nb("entraide_inscrits", "utilisateur_id = ?", (U["par17b"]["id"],)) == 1 and req("DELETE", "/moi", tok("par17b"), json={"mdp": MDP}).status_code == 200 and nb("entraide_inscrits", "utilisateur_id = ?", (U["par17b"]["id"],)) == 0, "compte supprimé : ses inscriptions aussi")
    expo.appels.clear()
print(f"[{ENGINE}] Lot 17 : qui fait quoi OK")

# --- Saison prochaine : je reprends, j'hésite, j'arrête ; le bureau connaît ses effectifs
import routers.reprise as rreprise  # noqa: E402

with TestClient(api.app) as anon:
    ok([rreprise.visee(date(2031, *x)) for x in ((1, 1), (6, 30), (7, 1), (12, 31))] == ["2031-2032"] * 4, "saison visée : celle qui suit, puis celle qui commence")
    heure17("2031-05-05", 10)
    ok(get("/reprise", tok("jou17")).json() == {"campagne": None, "joueurs": []} and accueil7("jou17")["a_faire"]["reprise"] == 0, "rien tant que le bureau n'a rien ouvert")
    rep17 = lambda qui, jid, **c_: req("PUT", f"/reprise/{jid}", tok(qui), json=c_)
    OUI17 = {"choix": "oui", "licence": "competition", "equipe": "toujours", "mot": " un vendredi sur deux "}
    ok(rep17("jou17", C17["Brice"], **OUI17).status_code == 409 and get("/admin/reprise", tok("cap17")).status_code == 403, "réponse avant l'ouverture, bilan réservé au bureau")
    b17 = get("/admin/reprise", tok("bur")).json()
    ok((b17["campagne"], b17["saison"], b17["resume"], b17["joueurs"]) == (None, "2031-2032", None, []), f"rien d'ouvert {b17}")
    ouvrir17 = lambda qui="bur", **c_: post("/admin/reprise", tok(qui), json={"fin": "2031-06-20", **c_})
    ok([ouvrir17("cap17").status_code, ouvrir17(fin="2031-05-04").status_code, ouvrir17(fin="2032-05-04").status_code] == [403, 400, 400], "ouverture : bureau, date à venir")
    expo.appels.clear()
    r = ouvrir17(mot="Dis-nous vite !", prevenir=True)
    partis17 = envois17()
    ok(r.status_code == 200 and r.json()["campagne"]["ouverte"] and r.json()["resume"] == {"oui": 0, "hesite": 0, "non": 0, "sans": 6, "competition": 0, "loisir": 0, "toujours": 0, "parfois": 0}, f"ouverte {r.text[:300]}")
    ok(set(partis17) == {"cap17", "jou17", "par17", "coa17"} and partis17["par17"] == [("Saison 2031-2032 : tu reprends ?", "Réponds en un geste avant le 20/06, pour toi ou ton enfant.")], f"ceux qui peuvent répondre sont prévenus {partis17}")
    ok([accueil7(k)["a_faire"]["reprise"] for k in ("jou17", "par17", "lib17")] == [1, 1, 0], "accueil : une réponse à donner")

    # Adulte pour lui, parent pour son enfant mineur
    r = rep17("jou17", C17["Brice"], **OUI17)
    ok(r.status_code == 200 and {k: r.json()["reponse"][k] for k in ("choix", "licence", "equipe", "mot")} == {**OUI17, "mot": "un vendredi sur deux"} and accueil7("jou17")["a_faire"]["reprise"] == 0, f"je reprends {r.text}")
    ok(rep17("par17", C17M, choix="oui", licence="loisir", equipe="toujours").json()["reponse"]["equipe"] is None and rep17("jou17", C17["Axel"], **OUI17).status_code == 404 and rep17("jou17", C17["Brice"], choix="peut-être").status_code == 422,
       "loisir : pas d'équipe ; ni pour un autre")
    nouveau_compte("min17", "Fanny", "Dixsept")
    lier("min17", C17M, "moi")
    ok(rep17("min17", C17M, choix="non").status_code == 403 and get("/reprise", tok("min17")).json()["joueurs"][0]["repondre"] is False and accueil7("min17")["a_faire"]["reprise"] == 0, "un mineur ne répond pas lui-même")
    r = rep17("jou17", C17["Brice"], choix="non", licence="competition", equipe="toujours", mot="je déménage")
    ok([r.json()["reponse"][k] for k in ("choix", "licence", "equipe", "mot")] == ["non", None, None, "je déménage"], "il change d'avis : ni licence, ni équipe")
    rep17("cap17", C17["Axel"], **OUI17)

    # Bureau : de vive voix, relance, prolongation, clôture
    r = req("PUT", f"/admin/reprise/{C17['Denis']}", tok("bur"), json={"choix": "hesite", "licence": "competition"})
    ok(r.status_code == 200 and r.json()["resume"] == {"oui": 2, "hesite": 1, "non": 1, "sans": 2, "competition": 1, "loisir": 1, "toujours": 1, "parfois": 0} and req("PUT", "/admin/reprise/999999", tok("bur"), json={"choix": "oui"}).status_code == 404, f"effectifs prévus {r.json()['resume']}")
    ok([(j["prenom"], j["mineur"], (j["reponse"] or {}).get("choix")) for j in r.json()["joueurs"]] == [("Axel", False, "oui"), ("Brice", False, "non"), ("Chloé", False, None), ("Denis", False, "hesite"), ("Emma", False, None), ("Fanny", True, "oui")], "une ligne par licencié")
    expo.appels.clear()
    r = post("/admin/reprise/relance", tok("bur"))
    ok(r.json() == {"relances": 1, "sans_compte": 1} and set(envois17()) == {"coa17"} and post("/admin/reprise/relance", tok("bur")).json()["relances"] == 0, f"relance : une fois par jour {r.text}")
    heure17("2031-06-21", 10)
    ok(rep17("coa17", C17["Chloé"], choix="oui").status_code == 409 and get("/reprise", tok("coa17")).json()["campagne"]["ouverte"] is False and accueil7("coa17")["a_faire"]["reprise"] == 0 and post("/admin/reprise/relance", tok("bur")).status_code == 409
       and req("PUT", f"/admin/reprise/{C17['Chloé']}", tok("bur"), json={"choix": "oui"}).status_code == 200, "date passée : seul le bureau peut encore noter")
    ok(ouvrir17(fin="2031-07-15").json()["campagne"]["fin"] == "2031-07-15" and rep17("coa17", C17["Chloé"], choix="non").status_code == 200, "prolongée : les réponses restent")
    heure17("2031-07-02", 10)
    ok(get("/reprise", tok("jou17")).json()["campagne"]["saison"] == "2031-2032" and nb("reprises") == 5, "la nouvelle saison commence : même question, mêmes réponses")
    sql("UPDATE joueurs SET actif = 0 WHERE id = ?", (C17["Brice"],))
    dos17 = {j["prenom"]: j["reprise"] for j in get("/admin/dossiers", tok("bur")).json()["joueurs"]}
    ok({j["prenom"] for j in get("/admin/reprise", tok("bur")).json()["joueurs"]} >= {"Brice"} and dos17 == {"Axel": "oui", "Chloé": "non", "Denis": "hesite", "Emma": None, "Fanny": "oui"}, f"qui a répondu reste dans la liste ; le suivi administratif rappelle sa réponse {dos17}")
    sql("UPDATE joueurs SET actif = 1 WHERE id = ?", (C17["Brice"],))
    ok(post("/admin/reprise/cloture", tok("bur")).json()["campagne"] is None and post("/admin/reprise/cloture", tok("bur")).status_code == 409 and get("/reprise", tok("cap17")).json() == {"campagne": None, "joueurs": []}, "close : plus rien chez les membres")
    ok(ouvrir17(fin="2031-07-20").json()["resume"]["oui"] == 2, "rouverte : les réponses reviennent")

    # Effacées avec la saison ; compte supprimé
    ok(vie.menage(date(2032, 6, 30)) == 0 and nb("reprises") == 5 and nb("entraide_taches", "jour IS NOT NULL") > 0 and vie.menage(date(2032, 7, 1)) > 6
       and nb("reprises") == nb("reprise_campagnes") == nb("entraide_taches", "jour IS NOT NULL") == nb("entraide_inscrits") == 0, "effacées une fois la saison finie ; coups de main gardés deux saisons")
    expo.appels.clear()
print(f"[{ENGINE}] Lot 17 : saison prochaine OK")

# --- Viens essayer : page sans compte, fermée tant que le bureau ne l'ouvre pas
import routers.essais as ressais  # noqa: E402

with TestClient(api.app) as anon:
    heure17("2031-01-14", 9)
    r = post("/creneaux", tok("bur"), json={"groupe_id": GR17, "jour_semaine": 1, "heure_debut": "18:00", "heure_fin": "20:00", "entraineur_id": ids17["coa17"]})
    ok(r.status_code == 200, f"créneau {r.text}")
    vit17 = lambda: anon.get("/public/essai").json()
    ok(vit17() == {"ouvert": False, "club": {"nom": vit17()["club"]["nom"]}} and anon.post("/public/essai", json={"seance_id": 1, "prenom": "Zoé", "age": "ado"}).status_code == 409, "fermée : ni horaires, ni formulaire")
    ok(req("PUT", "/admin/essai", tok("coa17"), json={"ouvert": True}).status_code == 403 and get("/essais", tok("jou17")).status_code == 403, "réglage au bureau, visiteurs à l'encadrement")
    r = req("PUT", "/admin/essai", tok("bur"), json={"ouvert": True, "texte": " Raquettes prêtées. ", "contact": "essai@club.test"})
    p17 = vit17()
    ok(r.status_code == 200 and p17["ouvert"] and (p17["texte"], p17["contact"]) == ("Raquettes prêtées.", "essai@club.test") and set(p17["club"]) == {"nom", "ville", "salle_nom", "salle_adresse"}, f"ouverte {p17}")
    ok({(c["jour"], c["heure_debut"], c["nom"]) for c in p17["creneaux"]} >= {(1, "18:00", "Adultes 17")} and all("entraineur" not in k for c in p17["creneaux"] for k in c), f"horaires de la semaine, sans nom d'entraîneur {p17['creneaux']}")
    s17e = [s for s in p17["seances"] if s["nom"] == "Adultes 17" and s["heure_debut"] == "18:00"]
    ok(s17e and s17e[0]["date"] == "2031-01-14" and max(s["date"] for s in p17["seances"]) <= "2031-02-04", f"séances des trois semaines {s17e[:2]}")
    S17E = s17e[0]["id"]
    venir17 = lambda **c_: anon.post("/public/essai", json={"seance_id": S17E, "prenom": "Zoé", "age": "ado", **c_})
    protections.vider_debit()
    expo.appels.clear()
    r = venir17(contact="06 00 00 00 17", mot="première fois")
    ok(r.json() == {"status": "ok", "date": "2031-01-14", "heure": "18:00"}, f"visite annoncée {r.text}")
    partis17 = envois17()
    ok("coa17" in partis17 and partis17["coa17"] == [("Zoé vient essayer mar. 14/01 à 18:00", "Ado, séance Adultes 17. Pense à l'accueillir.")] and not {"jou17", "par17", "cap17"} & set(partis17), f"entraîneur du créneau prévenu, sans coordonnées {partis17}")
    ok(all(len(v) == 1 for v in partis17.values()) and "06 00" not in json.dumps(expo.appels), "une seule notification par compte")
    venir17(contact="06 00 00 00 17", mot="avec ma raquette")
    ok(nb("essais") == 1 and nb("essais", "mot = ?", ("avec ma raquette",)) == 1, "touché deux fois : un seul visiteur")
    ok([venir17(prenom=x).status_code for x in ("http://x.fr", "Zoé 06", "Z", "Anne-Lise d'Or")] == [422, 422, 422, 200] and venir17(age="bébé").status_code == 422, "un prénom, rien d'autre")
    protections.DEBIT_ACTIF = True
    protections.vider_debit()
    ok([venir17(prenom="Max").status_code for _ in range(6)] == [200] * 5 + [429], "débit limité par adresse")
    protections.DEBIT_ACTIF = False
    protections.vider_debit()
    ok(anon.post("/public/essai", json={"seance_id": 999999, "prenom": "Max", "age": "adulte"}).status_code == 409, "séance inconnue")
    sql("UPDATE seances SET statut = 'annulee' WHERE id = ?", (s17e[1]["id"],))
    ok(venir17(seance_id=s17e[1]["id"]).status_code == 409 and s17e[1]["id"] not in {s["id"] for s in vit17()["seances"]}, "séance annulée : plus proposée")
    sql("UPDATE seances SET statut = 'prevue' WHERE id = ?", (s17e[1]["id"],))
    garde17, ressais.PAR_SEANCE = ressais.PAR_SEANCE, nb("essais")
    ok(venir17(prenom="Trop").status_code == 429, "nombre borné par séance")
    ressais.PAR_SEANCE = garde17

    # Encadrement
    protections.vider_debit()
    v17 = get("/essais", tok("coa17")).json()["visites"]
    zoe17 = next(v for v in v17 if v["prenom"] == "Zoé")
    ok((zoe17["contact"], zoe17["statut"], zoe17["annulee"], zoe17["passee"], zoe17["seance"]) == ("06 00 00 00 17", "annonce", False, False, "Adultes 17"), f"visiteurs annoncés {zoe17}")
    ok(accueil7("coa17")["a_faire"]["essais"] == len(v17) and accueil7("jou17")["a_faire"]["essais"] == 0, "accueil de l'encadrement")
    ok("Zoé" in {v["prenom"] for v in get(f"/seances/{S17E}", tok("coa17")).json()["visiteurs"]} and "visiteurs" not in get(f"/seances/{S17E}", tok("jou17")).json() and "Zoé" not in get(f"/seances/{S17E}", tok("jou17")).text, "dans la séance, pour l'encadrement seulement")
    r = req("PATCH", f"/essais/{zoe17['id']}", tok("coa17"), json={"statut": "venu"})
    ok(next(v for v in r.json()["visites"] if v["id"] == zoe17["id"])["statut"] == "venu" and accueil7("coa17")["a_faire"]["essais"] == len(v17) - 1, "venu : plus à accueillir")
    autre17 = next(v["id"] for v in v17 if v["prenom"] != "Zoé")
    ok(autre17 not in {v["id"] for v in req("DELETE", f"/essais/{autre17}", tok("coa17")).json()["visites"]} and req("DELETE", f"/essais/{autre17}", tok("coa17")).status_code == 404, "effacé à la demande")
    sql("UPDATE seances SET statut = 'annulee' WHERE id = ?", (S17E,))
    ok(all(v["annulee"] for v in get("/essais", tok("bur")).json()["visites"]), "séance annulée : à prévenir")
    sql("UPDATE seances SET statut = 'prevue' WHERE id = ?", (S17E,))

    # Anonymes après 30 jours, comptés jusqu'à la fin de la saison suivante
    reste17 = nb("essais")
    ok(vie.menage(date(2031, 2, 13)) == 0 and vie.menage(date(2031, 2, 14)) == reste17 and nb("essais", "prenom = '' AND contact IS NULL AND mot IS NULL") == reste17 and nb("essais", "statut = 'venu'") == 1, "prénom et contact effacés après 30 jours, le nombre reste")
    ok(get("/essais", tok("bur")).json()["visites"] == [] and req("PATCH", f"/essais/{zoe17['id']}", tok("bur"), json={"statut": "absent"}).status_code == 404, "plus dans la liste")
    ok(req("PUT", "/admin/essai", tok("bur"), json={"ouvert": False, "texte": "Raquettes prêtées."}).json()["texte"] == "Raquettes prêtées." and vit17()["ouvert"] is False, "refermée : le texte reste pour la prochaine fois")
    expo.appels.clear()
print(f"[{ENGINE}] Lot 17 : viens essayer OK")

# --- Bilan de saison : des totaux pour l'assemblée, jamais un nom
import routers.bilan as rbilan  # noqa: E402

with TestClient(api.app) as anon:
    heure17("2031-06-15", 20)
    ok(get("/admin/bilan", tok("coa17")).status_code == 403 and get("/admin/bilan?saison=2028-2029", tok("bur")).status_code == 404, "bilan : bureau, deux saisons")
    avant17 = get("/admin/bilan", tok("bur")).json()
    connue17 = any(nb(t_, "club_id = 1 AND date BETWEEN '2029-07-01' AND '2030-06-30'") for t_ in ("seances", "rencontres", "evenements"))
    ok((avant17["saison"], avant17["saisons"], avant17["au"]) == ("2030-2031", ["2030-2031", *["2029-2030"] * connue17], "2031-06-15"),
       f"saison en cours, la précédente si l'app la connaît {avant17['saisons']}")
    # Une séance pointée, un tournoi terminé, un rendez-vous, un covoiturage, un coup de main, un visiteur venu
    heure17("2031-02-04", 18, 40)
    r = post("/seances", tok("coa17"), json={"date": "2031-02-04", "heure_debut": "18:30", "groupe_id": GR17})
    SB17 = r.json()["id"]
    ok([post(f"/seances/{SB17}/presences", tok("coa17"), json={"joueur_id": C17[x], "statut": "present"}).status_code for x in ("Axel", "Brice")] == [200, 200], "pointage")
    sql("INSERT INTO tournois (club_id, nom, status, jour) VALUES (1, 'Doubles 17', 'termine', '2031-02-01')")
    sql_many("INSERT INTO participants_tournoi (tournoi_id, joueur_id) SELECT id, ? FROM tournois WHERE nom = 'Doubles 17'", [(C17[x],) for x in ("Axel", "Brice", "Chloé")])
    r = post("/evenements", tok("bur"), json={"titre": "Repas", "type": "fete", "date": "2031-02-10", "heure": "19:00", "lieu": "Salle", "reponse": True, "notifier": False})
    req("PUT", f"/evenements/{r.json()['id']}/reponse", tok("jou17"), json={"statut": "oui", "accompagnants": 2})
    heure17("2031-06-15", 20)
    b17 = get("/admin/bilan", tok("bur")).json()
    e17, v17a, v17b = b17["entrainements"], avant17["vie"], b17["vie"]
    ok(e17["seances"] == avant17["entrainements"]["seances"] + 1 and e17["presences"] == avant17["entrainements"]["presences"] + 2 and e17["joueurs"] >= 2
       and next(g for g in e17["groupes"] if g["nom"] == "Adultes 17")["presences"] >= 2, f"entraînements {e17['groupes']}")
    ok({k: v17b[k] - v17a[k] for k in v17b} == {"tournois": 1, "participants": 3, "evenements": 1, "venus": 3, "coups_de_main": 0, "trajets": 0, "passagers": 0, "visiteurs": 0}, f"vie du club {v17a} {v17b}")
    ok(v17b["visiteurs"] == 1 and v17b["evenements"] >= 2, f"visiteurs venus, même anonymes {v17b}")
    ok(b17["licencies"]["total"] == b17["licencies"]["competition"] + b17["licencies"]["loisir"] and b17["licencies"]["jeunes"] >= 1
       and b17["licencies"]["hommes"] + b17["licencies"]["femmes"] == nb("joueurs", "club_id = 1 AND actif = 1 AND COALESCE(type_licence, '') <> 'non_licencie' AND sexe IN ('M', 'F')"),
       f"licenciés {b17['licencies']}")
    texte17 = json.dumps(b17, ensure_ascii=False)
    ok("DIXSEPT" not in texte17.upper().replace("DIX-SEPT", "") and "Axel" not in texte17, "aucun nom de joueur")
    p17 = {(p["phase"], e["nom"]): e for p in b17["championnat"] for e in p["equipes"]}
    ok(all(e["joues"] == e["victoires"] + e["nuls"] + e["defaites"] for e in p17.values()), f"équipes {list(p17)}")
    r = req("PUT", f"/rencontres/{RA17}/resultat", tok("cap17"), json={"score_pour": 8, "score_contre": 6})
    b17 = get("/admin/bilan", tok("bur")).json()
    e17 = next(e for p in b17["championnat"] if p["phase"] == 2 for e in p["equipes"] if e["nom"] == "Ouroux 1")
    ok((e17["joues"], e17["victoires"], e17["fftt"]) == (1, 1, None), f"championnat : résultats de l'app sans la FFTT {r.status_code} {e17}")
    heure17("2031-09-10", 20)
    b17 = get("/admin/bilan?saison=2030-2031", tok("bur")).json()
    ok(b17["saisons"] == ["2031-2032", "2030-2031"] and b17["au"] == "2031-06-30" and b17["licencies"] is None and b17["entrainements"]["presences"] >= 2 and b17["vie"] == v17b, f"en septembre, la saison passée {b17['vie']}")
print(f"[{ENGINE}] Lot 17 : bilan de saison OK")

# --- Programme d'une séance : exercices choisis par l'entraîneur, vus du groupe
with TestClient(api.app) as anon:
    heure17("2031-02-10", 10)
    r = post("/seances", tok("coa17"), json={"date": "2031-02-11", "heure_debut": "18:30", "heure_fin": "20:30", "groupe_id": GR17})
    SP17 = r.json()["id"]
    prog17 = lambda qui, l_, sid=None: req("PUT", f"/seances/{sid or SP17}/programme", tok(qui), json={"exercices": l_})
    EX17 = [{"cle": "le-huit", "nom": "Le huit", "minutes": 8}, {"cle": None, "nom": "Matchs libres", "minutes": 30}]
    ok(prog17("jou17", EX17).status_code == 403 and prog17("coa17", EX17, 999999).status_code == 404, "programme : entraîneur, séance du club")
    ok([prog17("coa17", l_).status_code for l_ in ([{"nom": "", "minutes": 5}], [{"nom": "X", "minutes": 0}], [{"cle": "Le Huit", "nom": "X", "minutes": 5}], [EX17[1]] * 16)] == [422] * 4, "nom, durée, quinze lignes au plus")
    expo.appels.clear()
    ok(prog17("coa17", EX17).json()["programme"] == EX17 and not envois17(), "enregistré, sans notification")
    ok(get(f"/seances/{SP17}", tok("jou17")).json()["programme"] == EX17 and "precedent" not in get(f"/seances/{SP17}", tok("jou17")).json(), "vu du groupe")
    ok(next(s for s in get("/seances", tok("jou17")).json()["seances"] if s["id"] == SP17)["programme"] == ["Le huit", "Matchs libres"], "annoncé dans la liste")
    r = post("/seances", tok("coa17"), json={"date": "2031-02-13", "heure_debut": "18:30", "groupe_id": GR17})
    d17 = get(f"/seances/{r.json()['id']}", tok("coa17")).json()
    ok(d17["programme"] == [] and d17["precedent"] == {"date": "2031-02-11", "exercices": EX17} and get(f"/seances/{SP17}", tok("coa17")).json()["precedent"] is None, f"le programme précédent du groupe peut être repris {d17['precedent']}")
    ok(prog17("coa17", []).json()["programme"] == [] and get(f"/seances/{SP17}", tok("jou17")).json()["programme"] == [] and nb("seances", "id = ? AND programme IS NULL", (SP17,)) == 1, "effacé")
print(f"[{ENGINE}] Lot 17 : programme d'une séance OK")

print(f"[{ENGINE}] {ok_count} vérifications OK")
