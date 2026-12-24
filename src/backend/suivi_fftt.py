"""Suites de la liste des licenciés de la FFTT : notification quand les points du mois d'un joueur changent, carte « Mes
points » de l'accueil, rappel de la fin de l'habilitation, actualisation demandée par l'admin (lot 13) ; licences validées
annoncées au bureau (lot 16).

Ni point ni licence n'est gardé (CGU, art. 4.2). Pour reconnaître du nouveau, seules des empreintes (HMAC avec la clé du
serveur, réglages « situation » et « licences ») sont comparées d'un jour à l'autre ; celles des points, pour les seuls
joueurs rattachés à un compte.
"""
import hashlib
import hmac
import json
from datetime import date, timedelta
from typing import List

import championnat as champ
import criterium
import entrainements as ent
import equipes_fftt
import push
import qualites
import securite
import smartping
from comptes import joueurs_rattaches
from database import get_db_connection, rows
from import_licencies import cle_licence

MAX_NOMS = 3  # dans une notification
SEUILS_FIN = (7, 30, 90)  # jours avant la fin de l'habilitation : un rappel aux admins à chaque seuil
ACTUALISATION = push.Compteur(1, timedelta(hours=1))


def _empreinte(texte: str) -> str:
    return hmac.new(securite.JWT_SECRET.encode(), f"situation:{texte}".encode(), hashlib.sha256).hexdigest()[:16]


def _decimal(v: float, signe: bool = False) -> str:
    return f"{v:+g}".replace(".", ",").replace("-", "−") if signe else f"{v:g}".replace(".", ",")


def _reglage(cursor, cle: str) -> dict:
    """Empreintes gardées ; vide après un changement de clé du serveur, qui les rend illisibles."""
    cursor.execute("SELECT valeur FROM reglages WHERE cle = ?", (cle,))
    r = cursor.fetchone()
    try:
        v = json.loads(r[0]) if r else {}
    except ValueError:
        return {}
    return v if isinstance(v, dict) and v.get("cle") == _empreinte("") else {}


def _regler(cursor, cle: str, valeur: dict):
    cursor.execute("INSERT INTO reglages (cle, valeur) VALUES (?, ?) ON CONFLICT (cle) DO UPDATE SET valeur = excluded.valeur",
                   (cle, json.dumps(valeur)))


def annoncer(club_id: int) -> int:
    """Nouvelle situation mensuelle : chaque joueur classé (et ses parents) reçoit ses points et son écart du mois. Rien à
    la première lecture, ni après un changement de clé du serveur, ni pour un joueur dont les points n'ont pas bougé."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        licences, _ = smartping.licencies(cursor, club_id)
        par_licence = {cle_licence(o["licence"]): o for o in licences if o["actif"] and o["classe"] and o["mois"] is not None}
        cursor.execute("SELECT DISTINCT j.id, j.prenom, j.licence FROM joueurs j JOIN utilisateur_joueurs uj ON uj.joueur_id = j.id "
                       "AND uj.statut = 'valide' WHERE j.club_id = ? AND j.actif = 1 AND j.licence IS NOT NULL", (club_id,))
        joueurs = rows(cursor)
        avant = _reglage(cursor, "situation")
        apres, envois = {"cle": _empreinte("")}, []
        for j in joueurs:
            o = par_licence.get(cle_licence(j["licence"]))
            if o is None:
                continue
            k = str(j["id"])
            apres[k] = _empreinte(f"{o['licence']}:{o['points']}:{o['mois']}")
            if o["mois"] and avant.get(k) not in (None, apres[k]):
                envois.append((champ.comptes_de(cursor, [j["id"]]), f"{j['prenom']} : {_decimal(o['points'])} points "
                               f"({_decimal(o['mois'], True)} sur le mois).", j["id"]))
        if apres != avant:
            _regler(cursor, "situation", apres)
        conn.commit()
    finally:
        conn.close()
    for comptes, corps, jid in envois:
        push.diffuser(club_id, "championnat", "Points FFTT du mois", corps, f"/joueur/{jid}", comptes, (), f"points-{jid}")
    return len(envois)


def annoncer_licences(club_id: int) -> int:
    """Licences validées à la FFTT depuis la dernière lecture : le bureau est prévenu. Rien à la première lecture de la saison."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        licences, _ = smartping.licencies(cursor, club_id)
        validees = {_empreinte(f"licence:{o['licence']}"): o for o in licences if o["actif"]}
        saison, avant = ent.saison(ent.aujourdhui()), _reglage(cursor, "licences")
        connues = set(avant["vues"]) if avant.get("saison") == saison else None
        nouvelles = [] if connues is None else [o for k, o in validees.items() if k not in connues]
        if nouvelles or connues is None:
            _regler(cursor, "licences", {"cle": _empreinte(""), "saison": saison, "vues": sorted({*(connues or ()), *validees})})
        bureau = qualites.comptes(cursor, club_id, "bureau") if nouvelles else []
        conn.commit()
    finally:
        conn.close()
    if bureau:
        noms = sorted(push.nom_court(o["prenom"], o["nom"]) for o in nouvelles)
        reste = len(noms) - MAX_NOMS
        suite = f" et {reste} autre{'s' if reste > 1 else ''}" if reste > 0 else ""
        push.diffuser(club_id, "affiliations", "Licence validée" if len(noms) == 1 else f"{len(noms)} licences validées",
                      f"{', '.join(noms[:MAX_NOMS])}{suite} : à jour à la FFTT pour {saison}.", "/admin", bureau, (), "licences")
    return len(nouvelles)


def rappel_fin(club_id: int) -> int:
    """Fin de l'habilitation proche : les admins sont prévenus, une fois par seuil."""
    fin = date.fromisoformat(smartping.FIN)
    reste = (fin - ent.aujourdhui()).days
    seuil = next((s for s in SEUILS_FIN if 0 <= reste <= s), None)
    if seuil is None:
        return 0
    conn = get_db_connection()
    try:
        nouveau = champ._marquer(conn.cursor(), f"fftt-fin:{smartping.FIN}:{seuil}")
        conn.commit()
    finally:
        conn.close()
    if nouveau:
        push.diffuser(club_id, "securite", "Accès aux données FFTT", f"L'habilitation de l'application prend fin le {fin:%d/%m/%Y} : "
                      "demande son renouvellement à la FFTT.", "/admin")
    return int(nouveau)


def quotidien(club_id: int = 1) -> dict:
    if smartping.identifiants() is None:
        return {}
    try:
        n, licences = annoncer(club_id), annoncer_licences(club_id)
    except smartping.Indisponible:
        return {"fftt_points": "indisponible"}
    rappel_fin(club_id)
    return {"fftt_points": n, "fftt_licences": licences}


def relire(club_id: int):
    """Tâche de fond de l'actualisation : les mêmes lectures que la tâche quotidienne, réponses périmées d'abord."""
    try:
        smartping.perimer()
        equipes_fftt.quotidien(club_id)
        criterium.quotidien(club_id)
        quotidien(club_id)
    except Exception as e:
        print(f"[fftt] échec de l'actualisation : {type(e).__name__}")


def mes_points(cursor, u: dict) -> List[dict]:
    """Joueurs classés du compte (lui, ses enfants), d'après le cache seul : points du mois, classement, écarts."""
    proches = joueurs_rattaches(cursor, u["id"])
    licences = {cle_licence(o["licence"]): o for o in smartping.licencies_lus(cursor, u["club_id"]) if o["actif"] and o["classe"]} \
        if proches else {}
    if not licences:
        return []
    cursor.execute(f"SELECT id, prenom, licence FROM joueurs WHERE actif = 1 AND licence IS NOT NULL "
                   f"AND id IN ({', '.join('?' * len(proches))}) ORDER BY LOWER(prenom), id", tuple(sorted(proches)))
    joueurs = [(j, licences.get(cle_licence(j["licence"]))) for j in rows(cursor)]
    return [{"joueur_id": j["id"], "prenom": j["prenom"], **{k: o[k] for k in ("id", "points", "clt", "mois", "progression")}}
            for j, o in joueurs if o]
