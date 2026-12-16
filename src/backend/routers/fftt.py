"""Données de la FFTT en pages publiques, sans compte (CGU de l'API, art. 3) : joueurs du club par points et fiche FFTT
de chacun ; équipes du club (toutes épreuves), leur poule (classement, rencontres) et les feuilles des rencontres du
club ; critérium fédéral (parcours des joueurs du club, classement et parties de leurs groupes). Limitées au club ; un
joueur y est désigné par son identifiant FFTT, jamais par son numéro de licence.
Interrupteur et état de l'accès pour l'admin."""
from typing import Dict, List

from fastapi import APIRouter, Depends, HTTPException, Path, Request
from pydantic import BaseModel

import criterium as crit
import entrainements as ent
import equipes_fftt as ef
import smartping
from comptes import club_public
from database import get_db_connection
from fftt import cle, phase_de
from routers.joueurs import par_points, phase_json
from routers.licencies import aujourdhui
from securite import exiger, journaliser

router = APIRouter()

CLUB_PUBLIC = 1  # club unique : le multi-club n'est pas exposé
PUBLICS = ("id", "prenom", "nom", "points", "clt", "categorie", "sexe", "classe", "progression")
EQUIPE = r"^\d{1,9}-\d{1,9}$"
E_PUBLICS = ("cle", "libelle", "epreuve", "division", "poule", "phase", "numero")
POULE = ("rang", "equipe", "joue", "pts", "vic", "nul", "def", "pf", "pg", "pp")
INCONNUE = "Équipe introuvable parmi celles du club."
TOUR = ("tour", "date", "tableau", "groupe", "division", "niveau", "rang", "points")


class InterrupteurModel(BaseModel):
    coupe: bool


@router.get("/public/joueurs")
def joueurs_publics():
    """Licenciés du club dont la licence est validée cette saison, par points (sans points en dernier)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        club = club_public(cursor, CLUB_PUBLIC)["nom"]
        liste, recu = smartping.licencies(cursor, CLUB_PUBLIC)
    except smartping.Indisponible as e:
        raise HTTPException(status_code=503, detail=str(e)) from None
    finally:
        conn.close()
    actifs = sorted((o for o in liste if o["actif"]), key=lambda o: (*par_points(o), o["nom"], o["prenom"]))
    return {"club": club, "source": "FFTT", "maj": recu, "phase": phase_json(phase_de(aujourdhui())),
            "joueurs": [{k: o[k] for k in PUBLICS} for o in actifs]}


@router.get("/public/joueurs/{ident}")
def fiche_publique(ident: str = Path(pattern=r"^\d{1,12}$")):
    """Fiche FFTT : points (mensuels, officiels, début de saison), classement, rangs, points par phase, parties ; tours
    du critérium fédéral de la saison (None si le critérium n'est pas encore lu ou indisponible)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        club = club_public(cursor, CLUB_PUBLIC)["nom"]
        f = smartping.fiche(cursor, CLUB_PUBLIC, ident)
        rep = crit.reperes(cursor)
    except smartping.Indisponible as e:
        raise HTTPException(status_code=503, detail=str(e)) from None
    except LookupError:
        raise HTTPException(status_code=404, detail="Joueur introuvable parmi les licenciés du club.") from None
    finally:
        conn.close()
    jour = ent.aujourdhui()
    tours = None
    if rep and rep.get("epreuve") and rep.get("saison") == ent.saison(jour):
        classements, erreur = crit.classements_lus(rep, jour, lambda div, t: crit.classement(rep, div, t)[0])
        tours = None if erreur else [{k: t[k] for k in TOUR} for t in crit.du_joueur(rep, classements, f["nom"], f["prenom"])]
    return {**f, "club": club, "source": "FFTT", "phase": phase_json(phase_de(aujourdhui())), "criterium": tours}


def _equipes(cursor) -> tuple:
    try:
        club = club_public(cursor, CLUB_PUBLIC)["nom"]
        liste, recu = ef.equipes_club(cursor, CLUB_PUBLIC)
    except smartping.Indisponible as e:
        raise HTTPException(status_code=503, detail=str(e)) from None
    return club, liste, recu


def _equipe(liste: List[dict], cle: str) -> dict:
    e = next((x for x in liste if x["cle"] == cle), None)
    if e is None:
        raise HTTPException(status_code=404, detail=INCONNUE)
    return e


def _du_club(c: dict, e: dict) -> bool:
    return bool(e["idequipe"]) and c["idequipe"] == e["idequipe"]


@router.get("/public/equipes")
def equipes_publiques():
    """Équipes du club de la saison (championnat par équipes d'abord, puis les autres épreuves) et leur place."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        club, liste, recu = _equipes(cursor)
    finally:
        conn.close()
    res = []
    for e in sorted(liste, key=lambda x: (x["championnat"] is None, x["championnat"] or "", x["epreuve"], x["numero"] or 99,
                                         x["division"])):
        try:
            ligne = next((c for c in ef.classement(e) if _du_club(c, e)), None)
        except smartping.Indisponible:
            ligne = None
        res.append({**{k: e[k] for k in E_PUBLICS}, "championnat": e["championnat"],
                    "rang": ligne["rang"] if ligne else None, "pts": ligne["pts"] if ligne else None})
    return {"club": club, "source": "FFTT", "maj": recu, "equipes": res}


@router.get("/public/equipes/{cle}")
def equipe_publique(cle: str = Path(pattern=EQUIPE)):
    """Poule d'une équipe du club : classement et rencontres (feuille pour celles du club qui sont jouées)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        club, liste, recu = _equipes(cursor)
    finally:
        conn.close()
    e = _equipe(liste, cle)
    try:
        rencontres, recu_p = ef.poule(e)
        classement = ef.classement(e)
    except smartping.Indisponible as x:
        raise HTTPException(status_code=503, detail=str(x)) from None
    return {"club": club, "source": "FFTT", "maj": min(recu, recu_p), **{k: e[k] for k in E_PUBLICS},
            "classement": [{**{k: c[k] for k in POULE}, "club": _du_club(c, e)} for c in classement],
            "rencontres": [{"id": x["id"] if x["jouee"] and ef.cote(x, e) else None, "journee": x["journee"],
                            "date": x["date"], "heure": x["heure"], "a": x["a"], "b": x["b"],
                            "score_a": x["score_a"] if x["jouee"] else None, "score_b": x["score_b"] if x["jouee"] else None,
                            "club": ef.cote(x, e)} for x in sorted(rencontres, key=lambda x: (x["journee"], x["date"] or ""))]}


@router.get("/public/equipes/{cle}/rencontres/{renc}")
def feuille_publique(cle: str = Path(pattern=EQUIPE), renc: str = Path(pattern=r"^\d{1,12}$")):
    """Feuille d'une rencontre jouée de l'équipe : joueurs face à face (points), parties et manches. Seules les
    rencontres du club ; les paramètres de l'appel viennent du calendrier de la FFTT, jamais de la requête."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        club, liste, _ = _equipes(cursor)
    finally:
        conn.close()
    e = _equipe(liste, cle)
    try:
        rencontres, _ = ef.poule(e)
        x = next((x for x in rencontres if x["id"] == renc and x["jouee"] and ef.cote(x, e)), None)
        if x is None:
            raise HTTPException(status_code=404, detail="Rencontre introuvable parmi celles jouées par l'équipe.")
        recs, recu = smartping.lire("xml_chp_renc", **x["lien"])
    except smartping.Indisponible as err:
        raise HTTPException(status_code=503, detail=str(err)) from None
    f = ef.feuille_de(recs)
    return {"club": club, "source": "FFTT", "maj": recu, "equipe": {k: e[k] for k in E_PUBLICS},
            "journee": x["journee"], "date": x["date"], **f}


def _criterium() -> tuple:
    """(club, repères, identifiants FFTT des licenciés actifs du club par nom, sans homonymes)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        club = club_public(cursor, CLUB_PUBLIC)["nom"]
        try:
            liste, _ = smartping.licencies(cursor, CLUB_PUBLIC)
        except smartping.Indisponible:
            liste = []
    finally:
        conn.close()
    try:
        rep = crit.a_jour(CLUB_PUBLIC)
    except smartping.Indisponible as e:
        raise HTTPException(status_code=503, detail=str(e)) from None
    par_nom: Dict[str, List[str]] = {}
    for o in liste:
        if o["actif"]:
            par_nom.setdefault(cle(o["nom"] + o["prenom"]), []).append(o["id"])
    return club, rep, {k: v[0] for k, v in par_nom.items() if len(v) == 1}


@router.get("/public/criterium")
def criterium_public():
    """Joueurs du club au critérium fédéral de la saison, tour par tour (division, place, points du critérium), et
    prochain tour. Classements lus dans le cache, ou à la FFTT au besoin ; un tour indisponible est omis (incomplet), 503
    si aucun ne l'est."""
    club, rep, ids = _criterium()
    jour = ent.aujourdhui()
    recus: List[str] = []

    def lire(div: dict, t: dict) -> List[dict]:
        lignes, recu = crit.classement(rep, div, t)
        recus.append(recu)
        return lignes
    classements, erreur = crit.classements_lus(rep, jour, lire) if rep.get("epreuve") else ({}, None)
    if erreur and not classements:
        raise HTTPException(status_code=503, detail=erreur)
    joueurs = [{"id": ids.get(cle(j["nom"] + j["prenom"])), "nom": j["nom"], "prenom": j["prenom"],
                "tours": [{k: t[k] for k in TOUR} for t in j["tours"]]} for j in crit.parcours(rep, classements)]
    return {"club": club, "source": "FFTT", "maj": min(recus) if recus else None, "saison": rep["saison"],
            "prochain": crit.prochain(rep, jour) if rep.get("epreuve") else None, "incomplet": bool(erreur),
            "joueurs": joueurs}


@router.get("/public/criterium/{tableau}")
def tour_public(tableau: str = Path(pattern=r"^\d{1,9}$")):
    """Un tour joué d'une division du club : classement complet du groupe (joueurs du club signalés) et parties des
    joueurs du club. Seuls les tableaux des repères ; les paramètres de l'appel n'en viennent jamais de la requête."""
    club, rep, ids = _criterium()
    trouve = crit.tableau(rep, tableau) if rep.get("epreuve") else None
    if trouve is None or not trouve[1]["date"] or trouve[1]["date"] > ent.aujourdhui().isoformat():
        raise HTTPException(status_code=404, detail="Tour introuvable parmi ceux joués par les joueurs du club.")
    div, t = trouve
    try:
        lignes, recu = crit.classement(rep, div, t)
        script, params = crit.demande(rep, div, t, "partie")
        recs, recu_p = smartping.lire(script, **params)
    except smartping.Indisponible as e:
        raise HTTPException(status_code=503, detail=str(e)) from None
    siens = {cle(x["nom"] + x["prenom"]) for x in lignes if crit.du_club(rep, x)}
    parties = [p for p in (crit.partie_de(r) for r in recs if r.get("_") == "partie")
               if cle(p["vainqueur"]) in siens or cle(p["perdant"]) in siens]
    return {"club": club, "source": "FFTT", "maj": min(recu, recu_p), "tour": t["tour"], "groupe": t["groupe"],
            "date": t["date"], "division": div["libelle"], "niveau": crit.NIVEAUX[div["niveau"]],
            "classement": [{**{k: x[k] for k in ("rang", "nom", "prenom", "clt", "club", "points")},
                            "du_club": crit.du_club(rep, x),
                            "id": ids.get(cle(x["nom"] + x["prenom"])) if crit.du_club(rep, x) else None} for x in lignes],
            "parties": [{**p, "club": "vainqueur" if cle(p["vainqueur"]) in siens else "perdant"} for p in parties]}


@router.get("/admin/fftt")
def etat_fftt(u: dict = Depends(exiger("admin"))):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        return {**smartping.etat(cursor), "numero": smartping.numero_club(cursor, u["club_id"]) is not None}
    finally:
        conn.close()


@router.put("/admin/fftt")
def interrupteur(data: InterrupteurModel, request: Request, u: dict = Depends(exiger("admin"))):
    """Coupé : plus aucun appel à la FFTT et cache vidé sur-le-champ, sans redéploiement (dossier, §8.2)."""
    smartping.couper(data.coupe)
    journaliser("fftt_coupe", request, utilisateur_id=u["id"], detail="coupées" if data.coupe else "rétablies")
    return etat_fftt(u)
