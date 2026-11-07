"""Scénario de test complet de l'API PingMaster.

Lancement (depuis src/backend) :
    pip install httpx
    python tests/test_api.py

Par défaut, les tests utilisent une base SQLite temporaire (la base pingpong.db n'est pas touchée).
Pour tester PostgreSQL, définir DATABASE_URL vers une base DÉDIÉE aux tests : elle sera remplie de données fictives.
"""
import os
import random
import sys
import tempfile

if not os.getenv("DATABASE_URL"):
    os.environ["SQLITE_PATH"] = os.path.join(tempfile.mkdtemp(), "test_pingmaster.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fastapi.testclient import TestClient  # noqa: E402

import api  # noqa: E402

ENGINE = "PostgreSQL" if os.getenv("DATABASE_URL") else "SQLite"
ok_count = 0


def ok(cond, msg):
    global ok_count
    if not cond:
        raise AssertionError(f"[{ENGINE}] ÉCHEC : {msg}")
    ok_count += 1


with TestClient(api.app) as c:
    r = c.get("/").json()
    ok(r["base"] == ENGINE, f"base annoncée {r}")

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

    # --- Chat
    club = random.randint(1000, 10**6)
    for i in range(60):
        c.post("/chat", json={"club_id": club, "auteur": "A", "contenu": f"m{i}"})
    msgs = c.get(f"/chat/{club}").json()
    ok(len(msgs) == 50 and msgs[0]["contenu"] == "m10" and msgs[-1]["contenu"] == "m59", "50 derniers messages")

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

print(f"[{ENGINE}] {ok_count} vérifications OK")
