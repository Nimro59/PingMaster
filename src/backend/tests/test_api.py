"""Scénario de test complet de l'API PingMaster.

Lancement (depuis src/backend) :
    python tests/test_api.py

Par défaut, les tests utilisent une base SQLite temporaire (la base pingpong.db n'est pas touchée).
Pour tester PostgreSQL, définir DATABASE_URL vers une base NEUVE et DÉDIÉE aux tests : elle sera remplie de données
fictives. Le test crée d'abord le schéma d'avant le lot 1 (avec quelques lignes) pour vérifier la mise à niveau.
Il s'arrête sans rien écrire si la base contient déjà des comptes.
"""
import base64
import json
import os
import random
import re
import sys
import tempfile
import time
from collections import deque
from datetime import datetime, timedelta, timezone

ADMIN = "chef@test.fr"
SECRET = "secret-de-test-pingmaster-0123456789abcdef"
os.environ["ADMIN_EMAIL"] = ADMIN
os.environ["JWT_SECRET"] = SECRET
os.environ["BCRYPT_ROUNDS"] = "4"
if not os.getenv("DATABASE_URL"):
    os.environ["SQLITE_PATH"] = os.path.join(tempfile.mkdtemp(), "test_pingmaster.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import jwt  # noqa: E402
from fastapi.routing import APIRoute  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import api  # noqa: E402
import database  # noqa: E402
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
if vierge:
    avant = {t: sql(f"SELECT COUNT(*) FROM {t}")[0][0] for t in ANCIENNES}
    for passage in (1, 2):
        database.initialiser_db()
        ok([r[0] for r in sql("SELECT version FROM schema_version ORDER BY version")] == [1, 2],
           f"schema_version = [1, 2] (passage {passage})")
        ok({t: sql(f"SELECT COUNT(*) FROM {t}")[0][0] for t in ANCIENNES} == avant, "lignes conservées")
        ok(sorted(sql("SELECT licence, club_id, actif FROM joueurs")) == [("OLD-1", 1, 1), ("OLD-2", 1, 1)],
           "joueurs existants : club_id = 1, actif = 1")
        for t in ("posts", "evenements", "presences", "tournois", "matchs", "messages"):
            ok(sql(f"SELECT DISTINCT club_id FROM {t}") == [(1,)], f"{t}.club_id = 1")
        ok(sql("SELECT id, nom, code_invitation_hash FROM club") == [(1, "Mon club", None)], "club n°1 créé, sans code")
        ok(sql("SELECT COUNT(*) FROM utilisateurs")[0][0] == 0, "table utilisateurs vide")
        ok(sql("SELECT COUNT(*) FROM utilisateur_joueurs")[0][0] == 0, "table utilisateur_joueurs vide")
        ok({"sexe", "categorie", "type_licence"} <= cols("joueurs"), "nouvelles colonnes joueurs")
        ok("auteur_id" in cols("posts") and "auteur_id" in cols("messages"), "colonnes auteur_id")
        ok(sql("SELECT auteur_id, club_id FROM messages") == [(None, 1)] * 4,
           "anciens messages (clubs de démonstration compris) rattachés au club 1, sans auteur_id")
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
CHAMPS_ADMIN_U = {"id", "email", "prenom", "nom", "role", "actif", "cree_le", "derniere_connexion", "joueurs"}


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
    ok(r["base"] == ENGINE and r["version"] == "1.2.0", f"base annoncée {r}")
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
    BUREAU = [("POST", "/joueur/ajouter", {"nom": "Interdit", "prenom": "Y"})]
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
    js = get("/joueurs", tok("mem")).json()
    fiche = next(j for j in js if j["id"] == M)
    ok(set(fiche) == CHAMPS_JOUEUR and fiche["actif"] is True, f"champs d'un licencié {fiche}")
    ok(fiche["type_licence"] == "loisir" and fiche["sexe"] == "F" and fiche["club"] == "Club Test", "club par défaut = nom du club")
    ok(PARTI not in {j["id"] for j in js}, "licencié inactif masqué")
    ok(get("/joueur/Parti", tok("mem")).status_code == 404, "licencié inactif introuvable par nom")
    ok(post("/joueur/ajouter", tok("bur"), json={"nom": "A", "prenom": "B", "type_licence": "autre"}).status_code == 422,
       "type de licence inconnu")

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
    ok(all(not conn.closed for _, conn in database._libres), "aucune connexion fermée dans la réserve")
    ok(sql("SELECT 1") == [(1,)], "base toujours utilisable")

print(f"[{ENGINE}] {ok_count} vérifications OK")
