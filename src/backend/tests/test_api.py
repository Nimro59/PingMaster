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
import csv
import io
import json
import os
import random
import re
import struct
import sys
import tempfile
import time
import tracemalloc
import zipfile
from collections import deque
from datetime import date, datetime, timedelta, timezone

ADMIN = "chef@test.fr"
SECRET = "secret-de-test-pingmaster-0123456789abcdef"
os.environ["ADMIN_EMAIL"] = ADMIN
os.environ["JWT_SECRET"] = SECRET
os.environ["BCRYPT_ROUNDS"] = "4"
if not os.getenv("DATABASE_URL"):
    os.environ["SQLITE_PATH"] = os.path.join(tempfile.mkdtemp(), "test_pingmaster.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import jwt  # noqa: E402
import openpyxl  # noqa: E402
from fastapi.routing import APIRoute  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import api  # noqa: E402
import database  # noqa: E402
import fftt  # noqa: E402
import import_licencies  # noqa: E402
import securite  # noqa: E402

ENGINE = "PostgreSQL" if os.getenv("DATABASE_URL") else "SQLite"
ok_count = 0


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
        ok(versions() == [1, 2, 3], f"schema_version = [1, 2, 3] (passage {passage})")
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
MDP = "motdepasse1"
AUJ = datetime.now(timezone.utc).date().isoformat()  # date envoyée par l'application (UTC)
CODE = "Ouroux-2026"
U = {}  # comptes de test : clé -> {id, tok, email, nom}
anon = None  # TestClient sans en-tête (défini plus bas)
CHAMPS_MOI = {"id", "email", "prenom", "nom", "role", "doit_changer_mdp", "club", "joueurs", "equipes"}
CHAMPS_CLUB = {"id", "nom", "numero_affiliation", "ville", "salle_nom", "salle_adresse"}
CHAMPS_LIEN = {"id", "joueur_id", "nom", "prenom", "lien", "statut"}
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


PUBLIQUES = {("GET", "/"), ("POST", "/auth/inscription"), ("POST", "/auth/connexion")}
PROTEGEES = sorted(
    {(m, re.sub(r"\{[^}]+\}", "1", r.path)) for r in api.app.routes if isinstance(r, APIRoute) for m in r.methods}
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
    ok(r["base"] == ENGINE and r["version"] == "1.3.1", f"base annoncée {r}")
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
    ok(set(s) == {"jeton", "utilisateur"} and set(moi) == CHAMPS_MOI, f"forme Session {s}")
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
    ok(r.json()["code_defini"] is True and set(r.json()) == CHAMPS_CLUB | {"code_defini"}, f"code_defini {r.text}")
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
    ok(r.status_code == 200 and set(r.json()) == {"jeton", "utilisateur"}, f"connexion {r.text}")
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
            r = c.post("/joueur/ajouter", json={"licence": f"T{i}{random.randint(0, 10**9)}", "nom": f"Nom{i}",
                                               "prenom": f"P{i}", "points": 500 + i * 37, "club": "Test"})
            ok(r.status_code == 200 and isinstance(r.json()["id"], int), f"ajout joueur {r.text}")
            ids.append(r.json()["id"])
        lic = c.get("/joueurs").json()[0].get("licence")
        if lic:
            r = c.post("/joueur/ajouter", json={"licence": lic, "nom": "X", "prenom": "Y", "points": 1, "club": "c"})
            ok(r.status_code == 400, "licence en double refusée")
            r = c.get("/joueurs")
            ok(r.status_code == 200, "connexion utilisable après erreur d'intégrité")
        js = c.get("/joueurs").json()
        ok(isinstance(js[0], dict) and "nom" in js[0], "joueurs renvoyés en objets JSON")
        ok(all(js[i]["points"] >= js[i + 1]["points"] for i in range(len(js) - 1)), "joueurs triés par points")
        ok(len(js) == base_n + 14, "nombre de joueurs")
        ok(c.get("/joueur/nom1").status_code == 200, "recherche insensible à la casse")

        # --- Match libre : P0 (500) bat P13 (981) => écart 481 => perf +28 / contre -20
        r = c.post("/match", json={"nom_gagnant": "Nom0", "prenom_gagnant": "P0", "nom_perdant": "nom13", "prenom_perdant": "p13"})
        ok(r.status_code == 200, f"match libre {r.text}")
        d = r.json()["details"]
        ok(d["points_echanges"] == 28 and d["points_perdus"] == 20, f"barème perf {d}")
        r = c.post("/match", json={"nom_gagnant": "Nom13", "prenom_gagnant": "P13", "nom_perdant": "Nom0", "prenom_perdant": "P0"})
        d = r.json()["details"]  # 961 vs 528 : écart 433 => normale +0.5 / -0
        ok(d["points_echanges"] == 0.5 and d["points_perdus"] == 0, f"barème normal {d}")
        ok(c.post("/match", json={"nom_gagnant": "Inconnu", "prenom_gagnant": "Z", "nom_perdant": "Nom0", "prenom_perdant": "P0"}).status_code == 404, "joueur inconnu")
        h = c.get(f"/joueur/{ids[0]}/historique").json()
        ok(h["stats"]["total_matchs"] == 2 and h["stats"]["victoires"] == 1, f"historique {h['stats']}")
        ok(h["courbe"][0]["points"] == 500 and h["courbe"][-1]["points"] == 528, f"courbe {h['courbe']}")
        ok(h["stats"]["best_perf"] == 28 and h["stats"]["worst_contre"] == 0, "best/worst")

        # --- Présences
        for j in ids[:3]:
            c.post("/presences", json={"joueur_id": j, "date": "2026-10-20", "statut": "present"})
        c.post("/presences", json={"joueur_id": ids[0], "date": "2026-10-20", "statut": "absent"})  # mise à jour
        c.post("/presences", json={"joueur_id": ids[0], "date": "2026-10-27", "statut": "present"})
        a = {x["nom"]: x for x in c.get("/stats/assiduite").json()}
        ok(a["P0 Nom0"]["total"] == 2 and a["P0 Nom0"]["pourcentage"] == 50, f"assiduité {a.get('P0 Nom0')}")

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
        ok(set(msgs[0]) == {"id", "club_id", "auteur", "auteur_id", "contenu", "date"}, f"forme d'un message {msgs[0]}")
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
        ("POST", "/match", {"nom_gagnant": "Nom0", "prenom_gagnant": "P0", "nom_perdant": "Nom1", "prenom_perdant": "P1"}),
        ("POST", "/vestiaire", {"titre": "T", "contenu": "C"}),
        ("POST", "/evenements", {"titre": "E", "date": "2026-12-01"}),
        ("POST", "/tournois", {"nom": "Interdit"}),
        ("POST", f"/tournois/{t2}/generation", None),
        ("POST", f"/tournois/{t2}/cloture-poules", None),
        ("POST", "/tournois/match", {"match_id": 1, "score1": 3, "score2": 0}),
    ]
    BUREAU = [("POST", "/joueur/ajouter", {"nom": "Interdit", "prenom": "Y"}),
              ("POST", "/admin/licencies/import", None),
              ("GET", "/admin/licencies", None),
              ("POST", "/admin/licencies", {"nom": "Interdit", "prenom": "Y"}),
              ("PATCH", "/admin/licencies/1", {"actif": False})]
    RATTACHEMENTS = [("GET", "/admin/rattachements", None), ("POST", "/admin/rattachements/1/valider", {"accepte": True})]
    ADMIN_SEUL = [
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
    ok(get("/club", tok("mem")).json()["nom"] == "Club Test", "réglages du club inchangés")
    ok(get("/moi", tok("mem")).json()["role"] == "membre", "rôle inchangé")
    for path in ("/joueurs", "/vestiaire", "/evenements", "/tournois", "/stats/assiduite", "/club", "/lives", "/chat",
                 f"/tournois/{t2}/participants", f"/tournois/{t2}/poules", f"/joueur/{ids[0]}/historique", "/moi"):
        ok(get(path, tok("mem")).status_code == 200, f"lecture membre {path}")
    r = get("/club", tok("mem"))
    ok(set(r.json()) == CHAMPS_CLUB and "code_defini" not in r.json(), "GET /club pour un membre")

    # =================================================================
    # G. Licenciés : champs, club par défaut, licenciés inactifs
    # =================================================================
    def joueur(nom, prenom, **extra):
        rr = post("/joueur/ajouter", tok("bur"), json={"nom": nom, "prenom": prenom, "points": 600, **extra})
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
    r = post("/presences", tok("par"), json={"joueur_id": E1, "date": AUJ, "statut": "present"})
    ok(r.status_code == 403 and r.json()["detail"] == "Tu ne peux pointer que pour toi ou tes enfants rattachés.",
       f"lien en attente : pointage refusé {r.text}")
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
    for j in (E1, E2):
        r = post("/presences", tok("par"), json={"joueur_id": j, "date": AUJ, "statut": "present"})
        ok(r.status_code == 200, f"parent pointe pour son enfant {j} {r.text}")
    r = post("/presences", tok("par"), json={"joueur_id": X, "date": AUJ, "statut": "present"})
    ok(r.status_code == 403, "parent ne pointe pas pour un licencié non rattaché")
    ok(post("/presences", tok("ent"), json={"joueur_id": X, "date": AUJ, "statut": "present"}).status_code == 200,
       "entraîneur pointe pour n'importe quel licencié")
    ok(post("/presences", tok("ent"), json={"joueur_id": 999999, "date": AUJ}).status_code == 404,
       "pointage d'un licencié inexistant")
    ok(sql("SELECT club_id FROM presences WHERE date = ? AND joueur_id IN (?, ?, ?)", (AUJ, E1, E2, X)) == [(1,)] * 3,
       "présences club_id = 1")

    # Un membre ne pointe que la présence du jour ; corriger reste à l'encadrement
    il_y_a_2j = (datetime.now(timezone.utc).date() - timedelta(days=2)).isoformat()
    r = post("/presences", tok("par"), json={"joueur_id": E1, "date": il_y_a_2j, "statut": "present"})
    ok(r.status_code == 403 and r.json()["detail"] == "Tu ne peux pointer que ta présence du jour : l'encadrement corrige le reste.",
       f"membre : autre jour refusé {r.text}")
    ok(post("/presences", tok("par"), json={"joueur_id": E1, "date": AUJ, "statut": "absent"}).status_code == 403,
       "membre : statut « absent » réservé à l'encadrement")
    ok(post("/presences", tok("ent"), json={"joueur_id": E2, "date": AUJ, "statut": "absent"}).status_code == 200,
       "entraîneur corrige un pointage")
    r = post("/presences", tok("par"), json={"joueur_id": E2, "date": AUJ, "statut": "present"})
    ok(r.status_code == 409 and r.json()["detail"] == "Ce pointage a déjà été corrigé par l'encadrement.",
       f"membre : correction de l'encadrement non écrasée {r.text}")
    ok(sql("SELECT statut FROM presences WHERE joueur_id = ? AND date = ?", (E2, AUJ)) == [("absent",)], "correction conservée")
    ok(post("/presences", tok("par"), json={"joueur_id": E1, "date": AUJ}).status_code == 200, "membre : nouveau pointage du jour")
    ok(sql("SELECT COUNT(*) FROM presences WHERE joueur_id = ? AND date = ?", (E1, AUJ))[0][0] == 1, "un seul pointage par jour")
    ok(post("/presences", tok("ent"), json={"joueur_id": E1, "date": il_y_a_2j, "statut": "absent"}).status_code == 200,
       "entraîneur : toute date")
    for corps in ({"date": "02-11-2026"}, {"date": "2026-13-01"}, {"date": "x" * 5000}, {"date": AUJ, "statut": "excuse"},
                  {"date": AUJ, "statut": "p" * 5000}):
        ok(post("/presences", tok("ent"), json={"joueur_id": E1, **corps}).status_code == 422, f"pointage invalide {corps}")

    # Refus puis nouvelle demande
    rattacher("par", (X, "enfant"))
    lx = liens_de("par")[X]
    ok(valider(lx["id"], accepte=False).json() == {"statut": "refuse"}, "bureau refuse")
    ok(liens_de("par")[X]["statut"] == "refuse", "lien refusé visible dans /moi")
    ok(any(x["id"] == lx["id"] for x in get("/admin/rattachements?statut=refuse", tok("bur")).json()), "filtre statut=refuse")
    ok(post("/presences", tok("par"), json={"joueur_id": X, "date": AUJ}).status_code == 403,
       "lien refusé : pointage refusé")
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
    ok(post("/presences", tok("mem"), json={"joueur_id": M, "date": AUJ}).status_code == 200,
       "membre pointe pour lui-même")
    adm = {u["id"]: u for u in get("/admin/utilisateurs", tok("chef")).json()}
    ok({x["joueur_id"] for x in adm[U["par"]["id"]]["joueurs"]} == {E1, E2, Z}, "liens dans la liste des comptes")

    # =================================================================
    # I. Inscription d'un membre à un tournoi
    # =================================================================
    def inscription(qui, **corps):
        return post("/tournois/inscription", tok(qui), json={"tournoi_id": t2, "points": 600, **corps})

    ok(inscription("mem", joueur_id=M, points=99999).status_code == 200, "membre s'inscrit lui-même")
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
    ok(pts["Lea Membre"] == 600 and pts["Xavier Horsjeu"] == 600, f"licencié : points de départ lus sur sa fiche {pts}")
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
    ok(r.status_code == 200 and set(r.json()) == {"mdp_temporaire"}, f"mot de passe temporaire {r.text}")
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
    ok(V in {j["id"] for j in get("/joueurs", tok("mem")).json()}, "le licencié reste dans le club")
    ok(eid not in {u["id"] for u in get("/admin/utilisateurs", tok("chef")).json()}, "compte absent de l'administration")
    ok(inscrire("eph@test.fr", "Emma", "Ephemere", code=CODE).status_code == 200, "e-mail réutilisable après suppression")

    # =================================================================
    # R. Limitation des tentatives : 10 échecs en 15 minutes par adresse IP, et par compte
    # =================================================================
    TROP = "Trop de tentatives. Réessaie dans quelques minutes."
    securite.reinitialiser_limite()
    ip1, ip2, ip3 = "203.0.113.7", "203.0.113.8", "203.0.113.9"
    for i in range(10):
        ok(connexion(f"inconnu{i}@test.fr", "mauvais", ip=ip1).status_code == 401, f"échec de connexion n°{i + 1}")
    r = connexion("mem@test.fr", ip=ip1)
    ok(r.status_code == 429 and r.json()["detail"] == TROP, f"11e tentative de la même adresse bloquée avant vérification ({r.status_code})")
    ok(inscrire("bloque@test.fr", ip=ip1).status_code == 429, "inscription bloquée aussi")
    ok(connexion("mem@test.fr", ip=ip2).status_code == 200, "autre adresse non bloquée")
    for i in range(5):
        ok(connexion("mem@test.fr", ip=ip1, entetes={"X-Forwarded-For": f"10.{i}.0.1"}).status_code == 429,
           "X-Forwarded-For fourni par le client ignoré quand True-Client-IP est présent")
    ok(connexion("mem@test.fr", entetes={"CF-Connecting-IP": ip1}).status_code == 429, "CF-Connecting-IP à défaut de True-Client-IP")
    ok(connexion("mem@test.fr", ip=ip2, entetes={"CF-Connecting-IP": ip1}).status_code == 200, "True-Client-IP prioritaire")
    ok(connexion("mem@test.fr", entetes={"X-Forwarded-For": f"{ip1}, 10.0.0.1"}).status_code == 429,
       "sans en-tête du proxy : première adresse de X-Forwarded-For")
    ok(connexion("mem@test.fr").status_code == 200, "sans aucun en-tête : adresse du client")
    for i in range(10):
        ok(inscrire(f"x{i}@test.fr", code="faux-code", ip=ip3).status_code == 400, "mauvais code club")
    ok(inscrire("bloque@test.fr", ip=ip3).status_code == 429, "10 mauvais codes club : bloqué")
    ok(connexion("mem@test.fr", ip=ip3).status_code == 429, "connexion bloquée pour cette adresse")

    # Par compte : l'adresse peut changer, l'e-mail (normalisé) reste compté
    securite.reinitialiser_limite()
    for i in range(9):
        ok(connexion("par@test.fr", "mauvais", ip=f"198.51.100.{i}").status_code == 401, "échec depuis une nouvelle adresse")
    ok(connexion("par@test.fr", ip="198.51.100.100").status_code == 200, "9 échecs sur le compte : pas encore bloqué")
    ok(connexion(" PAR@test.fr ", "mauvais", ip="198.51.100.9").status_code == 401, "10e échec (e-mail normalisé)")
    r = connexion("par@test.fr", ip="198.51.100.101")
    ok(r.status_code == 429 and r.json()["detail"] == TROP, f"compte bloqué quelle que soit l'adresse ({r.status_code})")
    ok(connexion("mem@test.fr", ip="198.51.100.101").status_code == 200, "autre compte, même adresse : non bloqué")
    ok(inscrire("nouveau-r@test.fr", code=CODE, ip="198.51.100.101").status_code == 200,
       "inscription non concernée par le blocage d'un compte")

    # Mémoire bornée : compteurs expirés retirés d'abord, puis les plus anciens
    securite.reinitialiser_limite()
    max_cles, securite.MAX_CLES = securite.MAX_CLES, 6
    connexion("vive@test.fr", "mauvais", ip="192.0.2.1")
    securite._echecs["ip:ancienne"] = deque([time.monotonic() - securite.FENETRE - 1])
    connexion("flot1@test.fr", "mauvais", ip="192.0.2.2")
    connexion("flot2@test.fr", "mauvais", ip="192.0.2.3")
    ok("ip:ancienne" not in securite._echecs and "ip:192.0.2.1" in securite._echecs, "compteur expiré retiré en premier")
    for i in range(10):
        connexion(f"flot-{i}@test.fr", "mauvais", ip=f"192.0.2.{10 + i}")
    ok(len(securite._echecs) == 6 and "email:flot-9@test.fr" in securite._echecs and "ip:192.0.2.1" not in securite._echecs,
       f"au plus MAX_CLES compteurs ({len(securite._echecs)})")
    securite.MAX_CLES = max_cles
    securite.reinitialiser_limite()
    ok(connexion("mem@test.fr", ip=ip1).status_code == 200 and not securite._echecs, "limite réinitialisée")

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
ATTENDU = [(str(r[2]), r[1], r[0], "MF"[i % 2], CODES[i], ("competition", "loisir")[i % 4 == 3], float(r[3]))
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
    return [(x.licence, x.nom, x.prenom, x.sexe, x.categorie, x.type_licence, x.points) for x in lecture.lignes]


# --- Fichier du club : PRÉNOM / NOM / NUMÉRO / POINTS / SEXE / CATÉGORIE / TYPE
x = lu(en_xlsx([CLUB] + FICTIFS))
ok(x.format == "xlsx" and x.ligne_entete == 1 and x.total == 13 and champs(x) == ATTENDU,
   "XLSX du club : numéros Excel en texte, libellés longs de catégorie, H/F, Compétition/Loisir")
ok(x.colonnes == {"licence": "NUMÉRO", "nom": "NOM", "prenom": "PRÉNOM", "sexe": "SEXE", "categorie": "CATÉGORIE",
                  "points": "POINTS", "type_licence": "TYPE"} and x.ignorees == [], f"colonnes du club reconnues {x.colonnes}")
ok(not x.erreurs and not x.avertissements and [n.ligne for n in x.lignes] == list(range(2, 15)),
   "aucune erreur ni avertissement ; numéros de ligne d'Excel")
ok(x.licences == {str(r[2]) for r in FICTIFS} and not any(n.estime for n in x.lignes), "licences lues")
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
ok(all(n.points is None and not n.estime and n.categorie is None for n in c.lignes)
   and [a["motif"].split(" :")[0] for a in c.avertissements] == ["Pas de colonne de points", "Pas de colonne de catégorie"],
   "sans colonne de points : aucun point inventé (jamais 500), signalé")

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
ok([(n.points, n.sexe, n.categorie, n.type_licence) for n in c.lignes]
   == [(None, None, None, None), (None, "F", "S", "loisir"), (1234.5, "F", "V40", "competition"), (None, "M", "V45", None),
       (1234.5, "M", "B2", "loisir"), (None, None, None, "loisir")], "valeurs normalisées ; « 1 234,5 » ; NC")
ok([a["ligne"] for a in c.avertissements] == [2, 2, 2, 2, 3, 7, 7], f"avertissements par ligne {c.avertissements}")
ok(MARQUE not in json.dumps([c.erreurs, c.avertissements]), "aucune valeur du fichier dans les messages")
c = lu(en_csv([["Nom", "Prénom", "N° licence", "Clt"], ["NOM01", "Prénom01", "1234567", "12"],
               ["NOM02", "Prénom02", "2345678", "NC"]]))
ok([(n.points, n.estime) for n in c.lignes] == [(1200.0, True), (None, False)]
   and any("estimés" in a["motif"] for a in c.avertissements), "classement seul : points estimés (× 100), signalés")
x = lu(en_xlsx([["Nom", "Prénom", "Licence", "Date de naissance", "Catégorie"],
                ["NOM01", "Prénom01", 1234567, datetime(2012, 3, 4), None], ["NOM02", "Prénom02", 2345678, "04/03/1980", ""],
                ["NOM03", "Prénom03", 3456789, datetime(2012, 3, 4), "Senior"], ["NOM04", "Prénom04", 4567890, "4 mars", None]]))
ok([n.categorie for n in x.lignes] == ["C2", "V45", "S", None] and [a["ligne"] for a in x.avertissements] == [None, 5],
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

# --- Règles FFTT : catégories, sexe, types, mineurs, phases, classement, progression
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
h = [("2026-05-02", 600.0), ("2026-06-15", 620.0), ("2026-09-01", 650.0)]
debut = fftt.phase_de(JOUR).debut
ok(fftt.progression(700, h, debut) == (80.0, "2026-06-15"), "progression depuis la dernière valeur avant la phase")
ok(fftt.progression(700, h[2:], debut) == (50.0, "2026-09-01"), "premier import en cours de phase : depuis cette date")
ok(fftt.progression(700, [], debut) is None and fftt.progression(None, h, debut) is None, "progression inconnue")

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


ZERO = dict.fromkeys(("nouveaux", "modifies", "rapproches", "reactives", "absents", "historique"), 0)

# --- Classement seul (sans base) : estimation gardée si le classement concorde, jamais dans l'historique
c = lu(en_csv([["Nom", "Prénom", "Licence", "Clt"], ["NOM01", "Prénom01", "1111111", "12"],
               ["NOM02", "Prénom02", "2222222", "13"], ["NOM03", "Prénom03", "3333333", "9"]]))
base = [{"id": i, "licence": lic_, "nom": f"NOM0{i}", "prenom": f"Prénom0{i}", "points": 1234.0, "sexe": None,
         "categorie": None, "type_licence": None, "actif": 1} for i, lic_ in ((1, "1111111"), (2, "2222222"))]
p = import_licencies.planifier(c, base, {1, 2})
ok(p.inchanges == 1 and [(m.id, m.changements()) for m in p.modifies] == [(2, {"points": [1234.0, 1300.0]})]
   and [n.points for n in p.nouveaux] == [900.0] and p.resume()["historique"] == 0,
   "classement seul : points gardés si le classement concorde, sinon estimés ; jamais dans l'historique")

# --- Licence saisie avant l'import, qui n'est pas un numéro FFTT : rapprochement par le nom ; homonymes jamais désactivés
c = lu(en_csv([CLUB[:3], ["Prénom01", "NOMÉ01", "1234567"], ["Prénom02", "NOMÉ02", "2345678"]]))
anciens = [{"id": i, "licence": f"T{i}2345678901", "nom": nom, "prenom": prenom, "points": None, "sexe": None,
            "categorie": None, "type_licence": None, "actif": 1}
           for i, nom, prenom in ((1, "Nomé01", "prénom01"), (2, "NOMÉ02", "Prénom02"), (3, "NOMÉ02", "Prénom02"))]
p = import_licencies.planifier(c, anciens, set())
ok([(m.id, m.changements()["licence"]) for m in p.rapproches] == [(1, ["T12345678901", "1234567"])] and not p.nouveaux
   and p.absents == [] and [x["motif"] for x in p.erreurs] == [import_licencies.HOMONYME],
   "ancienne licence : rapprochée par le nom, numéro FFTT reçu, pas absente ; homonymes en erreur, jamais désactivés")
p = import_licencies.planifier(c, anciens, set(), refuser=[1])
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

    ERR = licencie("Erreur", "Ligne", "0700001", points=900)
    REV = licencie("Revenant", "Rémi", "0700002", points=700)
    GAR = licencie("Garde", "Gilles", "0700003", points=800, sexe="M", categorie="S", type_licence="competition")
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
    ok(a["resume"] == {"nouveaux": 20, "modifies": 2, "rapproches": 2, "reactives": 1, "absents": len(ABSENTS),
                       "inchanges": 0, "erreurs": 4, "historique": 23}, f"résumé {a['resume']}")
    ok(a["fichier"] == {"format": "xlsx", "encodage": None, "separateur": None, "ligne_entete": 1, "lignes": 28,
                        "colonnes": {"licence": "NUMÉRO", "nom": "NOM", "prenom": "PRÉNOM", "sexe": "SEXE",
                                     "categorie": "CATÉGORIE", "points": "POINTS", "type_licence": "TYPE"},
                        "ignorees": []}, f"fichier du club reconnu {a['fichier']}")
    ok(a["nouveaux"][:2] == [
        {"ligne": 10, "licence": "7200000", "nom": "NOMÉU00", "prenom": "Prénom00", "sexe": "M", "categorie": "P",
         "type_licence": "competition", "points": 612.37},
        {"ligne": 11, "licence": "7200001", "nom": "NOMÉU01", "prenom": "Prénom01", "sexe": "F", "categorie": "B1",
         "type_licence": "competition", "points": None}], f"nouveaux {a['nouveaux'][:2]}")
    rap = {x["id"]: x for x in a["rapproches"]}
    ok(set(rap) == {E1, W} and rap[E1]["ligne"] == 2 and (rap[E1]["nom"], rap[E1]["prenom"]) == ("FAMILLE", "Enfant1"),
       f"rapprochés par le nom {rap}")
    ok(rap[E1]["changements"] == {"licence": [None, "7100001"], "nom": ["Famille", "FAMILLE"], "sexe": [None, "F"],
                                  "categorie": [None, "B2"], "type_licence": [None, "competition"], "points": [600, 640]},
       f"rapprochement : avant -> après {rap[E1]['changements']}")
    ok({x["id"]: x["changements"] for x in a["modifies"]} == {
        REV: {"nom": ["Revenant", "REVENANT"], "sexe": [None, "M"], "categorie": [None, "S"],
              "type_licence": [None, "competition"], "actif": [False, True]},
        GAR: {"points": [800, 850]}}, f"modifiés : réactivation ; case vide sans effet {a['modifies']}")
    ok({x["id"] for x in a["absents"]} == ABSENTS and all(set(x) == {"id", "nom", "prenom", "licence"} for x in a["absents"]),
       "absents : licenciés actifs hors du fichier (ni la ligne en erreur, ni les non-licenciés)")
    ok([(x["ligne"], x["motif"]) for x in a["erreurs"]]
       == [(n, import_licencies.HOMONYME) for n in (4, 5, 6)] + [(7, "Nom ou prénom manquant.")],
       f"erreurs : homonymes (base et fichier), nom manquant {a['erreurs']}")
    ok(len(a["avertissements"]) == 1 and a["avertissements"][0]["ligne"] is None
       and a["avertissements"][0]["motif"].startswith(f"{len(ABSENTS)} licenciés passeraient inactifs ("),
       f"plus de 30 % de désactivations : avertissement {a['avertissements']}")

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
    ok(fiche_db(E1) == {"licence": "7100001", "nom": "FAMILLE", "prenom": "Enfant1", "points": 640, "sexe": "F",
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
    ok((fiche_db(GAR)["points"], fiche_db(GAR)["categorie"]) == (850, "S"), "case vide : catégorie conservée")
    ok(all(fiche_db(j)["actif"] == 1 and fiche_db(j)["licence"] is None for j in (H1, H2, D1, M)),
       "homonymes et non-licenciés jamais touchés")
    ok(sql("SELECT points FROM joueurs WHERE licence = ?", ("7200001",)) == [(None,)], "case de points vide : pas de points")
    ok(round(sql("SELECT points FROM joueurs WHERE licence = ?", ("7200000",))[0][0], 2) == 612.37, "points décimaux")
    ok(sql("SELECT DISTINCT club_id, club, actif, maj_le FROM joueurs WHERE licence LIKE ?", ("72000%",))
       == [(1, "Club Test", 1, J1.isoformat())], "nouveaux joueurs du club")
    histo = sql("SELECT joueur_id, date, points, source FROM points_historique ORDER BY joueur_id")
    ok(len(histo) == 23 and {(d, s) for _, d, _, s in histo} == {(J1.isoformat(), "import")}, f"historique {len(histo)}")
    ok(sql("SELECT h.points FROM points_historique h JOIN joueurs j ON j.id = h.joueur_id WHERE j.licence = ?",
           ("7200000",)) == [(612.37,)], "historique en double précision")
    ok({E1, REV, GAR} <= {jid for jid, *_ in histo} and not {ERR, W} & {jid for jid, *_ in histo},
       "historique : nouveaux points, points changés, premier historique ; pas pour une ligne en erreur")
    ok(sql("SELECT utilisateur_id, date, lignes, nouveaux, modifies, rapproches, reactives, desactives, erreurs "
           "FROM imports WHERE id = ?", (b["import_id"],))
       == [(U["bur"]["id"], J1.isoformat(), 28, 21, 2, 1, 1, len(ABSENTS), 4)], "journal de l'import (chiffres seulement)")

    # --- Liste du bureau
    sql("INSERT INTO joueurs (club_id, licence, nom, prenom) VALUES (2, '7300000', 'AUTRECLUB', 'Zed')")
    AUTRE = sql("SELECT id FROM joueurs WHERE club_id = 2")[0][0]
    r = get("/admin/licencies", tok("bur"))
    liste = r.json()
    ok(r.status_code == 200 and set(liste) == {"dernier_import", "sans_categorie", "licencies"}, f"liste {r.text[:200]}")
    ok(liste["dernier_import"] == {"id": b["import_id"], "date": J1.isoformat(), "lignes": 28, "nouveaux": 21, "modifies": 2,
                                   "rapproches": 1, "reactives": 1, "desactives": len(ABSENTS), "erreurs": 4,
                                   "par": "Bea Bureau"}, f"dernier import {liste['dernier_import']}")
    ok({j["id"] for j in liste["licencies"]} == {r_[0] for r_ in sql("SELECT id FROM joueurs WHERE club_id = 1")}
       and all(set(j) == CHAMPS_LICENCIE and isinstance(j["actif"], bool) for j in liste["licencies"]),
       "liste : tous les joueurs du club, inactifs compris, pas ceux d'un autre club")
    ok(liste["sans_categorie"] == sql("SELECT COUNT(*) FROM joueurs WHERE club_id = 1 AND actif = 1 AND "
                                      "(categorie IS NULL OR categorie = '')")[0][0] > 0, "nombre d'actifs sans catégorie")

    # --- Ré-import du même fichier : aucun changement, aucune ligne d'historique ; compte supprimé ensuite
    nouveau_compte("imp", "Ivan", "Import", "bureau")
    c_ = importer(F1, "imp").json()
    ok(calme(c_["resume"]) == ZERO and c_["resume"]["inchanges"] == 24 and c_["resume"]["erreurs"] == 4
       and c_["modifies"] == [] and c_["avertissements"] == [], f"ré-import : rien à changer {c_['resume']}")
    avant = etat()
    r = importer(F1, "imp", simulation=False, empreinte=c_["empreinte"])
    ok(r.status_code == 200 and etat()[:2] == avant[:2] and etat()[2] == [(avant[2][0][0] + 1,)],
       "ré-import appliqué : joueurs et historique identiques, import journalisé")
    imp_id = r.json()["import_id"]
    ok(req("DELETE", "/moi", tok("imp"), json={"mdp": MDP}).status_code == 200, "suppression du compte qui a importé")
    ok(sql("SELECT utilisateur_id FROM imports WHERE id = ?", (imp_id,)) == [(None,)]
       and get("/admin/licencies", tok("bur")).json()["dernier_import"]["par"] is None, "journal : auteur effacé (RGPD)")

    # --- Historique : une ligne par jour (mise à jour le même jour), une nouvelle le lendemain
    for jour, pts, attendu in ((J1, 860, [(J1.isoformat(), 860)]), (J2, 870, [(J1.isoformat(), 860), (J2.isoformat(), 870)])):
        rl.aujourdhui = lambda jour=jour: jour
        # Un seul fichier : openpyxl y inscrit l'heure, deux fichiers fabriqués à une seconde d'écart diffèrent
        f = en_xlsx([CLUB] + lignes_u(gar=pts))
        e = importer(f).json()
        ok([(m["id"], m["changements"]) for m in e["modifies"]] == [(GAR, {"points": [pts - 10, pts]})],
           f"points changés {e['modifies']}")
        r = importer(f, simulation=False, empreinte=e["empreinte"])
        ok(r.status_code == 200, f"import du {jour} appliqué {r.text[:200]}")
        ok(sql("SELECT date, points FROM points_historique WHERE joueur_id = ? ORDER BY date", (GAR,)) == attendu,
           f"historique de points le {jour}")
    F3 = en_xlsx([CLUB] + lignes_u(gar=870))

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
    ok(calme(e["resume"]) == {**ZERO, "rapproches": 1, "historique": 1} and [x["id"] for x in e["rapproches"]] == [H2],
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

    # --- Fichier sans colonne de points (CSV) : nouveaux sans points, points existants intacts
    sans = en_csv([CLUB[:3] + CLUB[4:]] + [r[:3] + r[4:] for r in lignes_u(gar=870, extra=SANS_POINTS)])
    e = importer(sans).json()
    ok(calme(e["resume"]) == {**ZERO, "nouveaux": 2} and [n["points"] for n in e["nouveaux"]] == [None, None]
       and any(x["motif"].startswith("Pas de colonne de points") for x in e["avertissements"]), f"sans points {e['resume']}")
    ok(importer(sans, simulation=False, empreinte=e["empreinte"]).status_code == 200
       and sql("SELECT points FROM joueurs WHERE licence IN (?, ?)", ("7400000", "7400001")) == [(None,), (None,)]
       and fiche_db(GAR)["points"] == 870, "fichier sans points : jamais 500 inventés")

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
        """Envoi ASGI direct à l'API, sans connexion : (statuts renvoyés, octets lus par l'API)."""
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
    statuts, lus = brut([(b"content-length", b"100")], gros)
    ok(statuts == [413] and lus <= rl.MAX_ENVOI + 65536, f"Content-Length mensonger : 413 dès 1 Mio reçu ({statuts}, {lus})")
    ok(brut([(b"content-length", b"100")], [debut, b"abc", b"\r\n--XyZ--\r\n"])[0] == [401],
       "petit envoi : transmis à l'API (vérification du compte)")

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
    ANC = licencie("Format", "Ancien", "T12345678901", points=600)
    F61 = en_xlsx([CLUB] + lignes_u(gar=870, extra=SANS_POINTS + EN_PLUS + [["Ancien", "FORMAT", 7700000, 640, "H",
                                                                            "Senior", "Compétition"]]))
    e = importer(F61).json()
    ok(calme(e["resume"]) == {**ZERO, "rapproches": 1, "historique": 1} and [x["id"] for x in e["rapproches"]] == [ANC]
       and e["rapproches"][0]["changements"]["licence"] == ["T12345678901", "7700000"] and e["absents"] == [],
       f"ancienne licence : rapprochée par le nom, pas absente {e['resume']}")
    ok(importer(F61, simulation=False, empreinte=e["empreinte"]).status_code == 200
       and (fiche_db(ANC)["licence"], fiche_db(ANC)["actif"], fiche_db(ANC)["points"]) == ("7700000", 1, 640),
       "ancienne licence remplacée par le numéro FFTT, fiche active (même id)")
rl.aujourdhui = jour_reel

# =====================================================================
# V. Classement, fiche joueur et visibilité (licences, assiduité des mineurs, inactifs). Joueurs « VUE » inventés,
#    créés ici : la section U a désactivé les licenciés des sections précédentes.
# =====================================================================
FEVRIER, DECEMBRE = date(2027, 2, 10), date(2026, 12, 31)
rl.aujourdhui = lambda: FEVRIER
SPORTIF = {"clt", "rang", "classe", "progression", "depuis", "phase", "phases", "historique", "tournois", "equipes"}
LIGNE_CLASSEMENT = {"id", "nom", "prenom", "points", "clt", "categorie", "sexe", "classe", "progression", "depuis"}


def joueur_v(prenom, licence, points, categorie, type_, sexe="M", histo=(), pointages=()):
    sql("INSERT INTO joueurs (club_id, club, licence, nom, prenom, points, sexe, categorie, type_licence, actif) "
        "VALUES (1, 'Club Test', ?, 'VUE', ?, ?, ?, ?, ?, 1)", (licence, prenom, points, sexe, categorie, type_))
    jid = sql("SELECT id FROM joueurs WHERE nom = 'VUE' AND prenom = ?", (prenom,))[0][0]
    for jour, pts in histo:
        sql("INSERT INTO points_historique (club_id, joueur_id, date, points) VALUES (1, ?, ?, ?)", (jid, jour, pts))
    for jour, statut in pointages:
        sql("INSERT INTO presences (club_id, joueur_id, date, statut) VALUES (1, ?, ?, ?)", (jid, jour, statut))
    return jid


VA = joueur_v("Ana", "7600001", 3000.0, "S", "competition", "F",
              histo=[("2026-06-20", 2800), ("2026-09-15", 2900), ("2026-12-01", 2950), ("2027-01-20", 3000)],
              pointages=[("2027-01-05", "present"), ("2027-01-12", "present"), ("2027-01-19", "absent")])
VL = joueur_v("Luc", "7600004", 3100.0, "S", "loisir", histo=[("2026-06-01", 3000)])
VB = joueur_v("Bruno", "7600002", 980.5, "V45", "competition", histo=[("2027-01-15", 950)])
VB2 = joueur_v("Basile", "7600009", 980.5, "S", "competition")
VC = joueur_v("Chloé", "7600003", 712.37, "M1", "competition", "F",
              pointages=[("2027-01-05", "present"), ("2027-01-12", "absent")])
VE = joueur_v("Eve", None, None, "S", "non_licencie", "F")
VF = joueur_v("Fanny", "7600006", None, "J2", "competition", "F", pointages=[("2027-01-05", "present")])
VH = joueur_v("Hugo", "7600008", 1000.0, "V50", "competition",
              histo=[(f"{2022 + k // 2}-09-01" if k % 2 == 0 else f"{2023 + k // 2}-02-01", 800 + 20 * k) for k in range(10)])
VI = joueur_v("Ian", "7600007", 1600.0, "C2", "competition", pointages=[("2027-01-05", "present")])
sql("INSERT INTO joueurs (club_id, licence, nom, prenom, points, actif) VALUES (2, '7600099', 'VUE', 'Zoé', 900, 1)")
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

    # --- Classement : forme, phase, dernier import, ordre (sans points en dernier), joueurs classés
    cl = classement("mem")
    ok(set(cl) == {"phase", "maj", "joueurs"}
       and cl["phase"] == {"saison": 2026, "numero": 2, "debut": "2027-01-01", "fin": "2027-06-30"}, f"phase {cl['phase']}")
    ok(cl["maj"] == sql("SELECT date FROM imports ORDER BY id DESC LIMIT 1")[0][0] == J2.isoformat(), f"maj {cl['maj']}")
    ids_cl = [x["id"] for x in cl["joueurs"]]
    ok(len(ids_cl) == len(set(ids_cl)) and set(ids_cl) == ACTIFS and VI not in ids_cl and VZ not in ids_cl,
       "classement : tous les actifs du club, ni inactif ni autre club")
    pts = [x["points"] for x in cl["joueurs"]]
    avec = [p for p in pts if p is not None]
    ok(pts == avec + [None] * (len(pts) - len(avec)) and avec == sorted(avec, reverse=True) and len(avec) < len(pts),
       "classement trié par points, joueurs sans points en dernier")
    ok(all(x["classe"] == (TYPES[x["id"]] not in ("loisir", "non_licencie") and x["points"] is not None)
           and x["clt"] == (max(5, int(x["points"] // 100)) if x["classe"] else None) for x in cl["joueurs"]),
       "classés : ni loisir ni non-licencié, points connus ; clt seulement pour eux")
    ok(ligne(cl, VA) == {"id": VA, "nom": "VUE", "prenom": "Ana", "points": 3000.0, "clt": 30, "categorie": "S",
                         "sexe": "F", "classe": True, "progression": 50.0, "depuis": "2026-12-01",
                         "assiduite": {"total": 3, "present": 2, "pourcentage": 67}}, f"ligne VA {ligne(cl, VA)}")
    ok((ligne(cl, VB)["progression"], ligne(cl, VB)["depuis"]) == (30.5, "2027-01-15") and ligne(cl, VB)["assiduite"] is None,
       "premier historique dans la phase : progression depuis cette date ; adulte jamais pointé : assiduité vide")
    ok((ligne(cl, VH)["progression"], ligne(cl, VH)["depuis"]) == (40.0, "2026-09-01"), "progression : dernière valeur avant la phase")
    ok(ids_cl.index(VL) < ids_cl.index(VA) and (ligne(cl, VL)["classe"], ligne(cl, VL)["clt"], ligne(cl, VL)["progression"])
       == (False, None, None), "licence loisir : dans la liste, hors classement et sans progression")
    ok(ligne(cl, VC)["points"] == 712.37 and ligne(cl, VC)["clt"] == 7, "points arrondis à 2 décimales")
    ok((ligne(cl, VE)["points"], ligne(cl, VE)["classe"]) == (None, False) and ids_cl.index(VE) > ids_cl.index(VC),
       "non-licencié sans points : en fin de liste, non classé")
    ok(ligne(cl, VF)["classe"] is False and ligne(cl, VF)["progression"] is None, "licencié sans points : non classé")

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
    ok((fa["points"], fa["clt"], fa["rang"], fa["classe"], fa["progression"], fa["depuis"]) == (3000.0, 30, 1, True, 50.0, "2026-12-01")
       and fa["phase"] == cl["phase"] and fa["equipes"] == [], f"fiche VA {fa}")
    ok(fa["phases"] == [{"saison": 2025, "numero": 2, "points": 2800.0, "delta": None},
                        {"saison": 2026, "numero": 1, "points": 2950.0, "delta": 150.0},
                        {"saison": 2026, "numero": 2, "points": 3000.0, "delta": 50.0}], f"une valeur par phase {fa['phases']}")
    ok(fa["historique"] == [{"date": d, "points": float(p)} for d, p in
                            (("2026-06-20", 2800), ("2026-09-15", 2900), ("2026-12-01", 2950), ("2027-01-20", 3000))],
       "historique des points")
    ok(fa["assiduite"] == {"total": 3, "present": 2, "pourcentage": 67}, "assiduité d'un adulte visible de tous")
    ok(len(fa["tournois"]) == 1 and {k: v for k, v in fa["tournois"][0].items() if k != "date"}
       == {"id": t_v, "nom": "Open VUE", "status": "inscription"} and isinstance(fa["tournois"][0]["date"], str),
       f"tournois joués {fa['tournois']}")
    plus_haut = sum(1 for x in cl["joueurs"] if x["classe"] and x["points"] > 980.5)
    fb, fb2 = fiche_v("mem", VB), fiche_v("mem", VB2)
    ok(fb["rang"] == fb2["rang"] == plus_haut + 1 and fb["tournois"] == [] and fb["assiduite"] is None,
       f"rang parmi les classés, ex aequo au même rang ({fb['rang']}, {fb2['rang']})")
    fl = fiche_v("mem", VL)
    ok((fl["rang"], fl["clt"], fl["classe"], fl["progression"]) == (None, None, False, None) and len(fl["historique"]) == 1,
       "licence loisir : ni rang ni classement, historique conservé")
    fh = fiche_v("mem", VH)
    ok(len(fh["historique"]) == 10 and len(fh["phases"]) == 8
       and fh["phases"][0] == {"saison": 2023, "numero": 1, "points": 840.0, "delta": 20.0}
       and fh["phases"][-1] == {"saison": 2026, "numero": 2, "points": 980.0, "delta": 20.0}, f"8 phases au plus {fh['phases']}")
    fe = fiche_v("mem", VE)
    ok((fe["points"], fe["rang"], fe["phases"], fe["historique"], fe["tournois"]) == (None, None, [], [], []),
       "non-licencié : fiche sans points ni historique")

    fc = {qui: fiche_v(qui, VC) for qui in ("mem", "par", "ent", "bur", "chef")}
    ok(not {"licence", "type_licence", "assiduite"} & set(fc["mem"]), "mineure, membre : ni licence ni assiduité")
    ok((fc["par"]["licence"], fc["par"]["type_licence"], fc["par"]["assiduite"]) == ("7600003", "competition",
       {"total": 2, "present": 1, "pourcentage": 50}), "parent : licence et assiduité de son enfant")
    ok("assiduite" in fc["ent"] and "licence" not in fc["ent"], "entraîneur : assiduité, pas de licence")
    ok(all(set(fc[q]) == CHAMPS_JOUEUR | SPORTIF | {"assiduite"} for q in ("bur", "chef")), "bureau et admin : tout")
    fm = fiche_v("mem", M)
    ok(fm["type_licence"] == "loisir" and "licence" in fm, "membre : sa propre fiche avec son type de licence")

    for qui, statut in (("mem", 404), ("ent", 404), ("autre", 404), ("bur", 200), ("chef", 200), ("par", 200)):
        f_ = fiche_v(qui, VI, statut)
        ok(get(f"/joueur/{VI}/historique", tok(qui)).status_code == statut, f"{qui} : historique d'un inactif -> {statut}")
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
       and (ligne(cl, VA)["progression"], ligne(cl, VA)["depuis"]) == (200.0, "2026-06-20")
       and fiche_v("mem", VA)["progression"] == 200.0, "31/12 : phase 1, progression depuis la dernière valeur de juin")

    # --- Match libre (conservé jusqu'au lot 7) : mêmes points que l'import, repris par le classement
    r = post("/match", tok("ent"), json={"nom_gagnant": "VUE", "prenom_gagnant": "Bruno", "nom_perdant": "vue", "prenom_perdant": "ana"})
    ok(r.status_code == 200 and (r.json()["details"]["points_echanges"], r.json()["details"]["points_perdus"]) == (40, 29),
       f"match libre {r.text}")
    ok((ligne(classement("mem"), VB)["points"], fiche_v("mem", VA)["points"]) == (1020.5, 2971.0)
       and get(f"/joueur/{VB}/historique", tok("mem")).json()["stats"]["victoires"] == 1, "points du match repris partout")
    for g, p_ in (("Fanny", "Ana"), ("Ana", "Fanny")):
        r = post("/match", tok("ent"), json={"nom_gagnant": "VUE", "prenom_gagnant": g, "nom_perdant": "VUE", "prenom_perdant": p_})
        ok(r.status_code == 409 and r.json()["detail"] == api.joueurs.NON_CLASSE
           and (fiche_db(VF)["points"], fiche_db(VA)["points"]) == (None, 2971.0)
           and sql("SELECT COUNT(*) FROM matchs WHERE gagnant_id = ? OR perdant_id = ?", (VF, VF)) == [(0,)],
           f"match d'un joueur sans points ({g} contre {p_}) : refusé, points intacts")
    sql("DELETE FROM joueurs WHERE id = ?", (VZ,))
rl.aujourdhui = jour_reel

print(f"[{ENGINE}] {ok_count} vérifications OK")
