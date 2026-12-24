"""Données de la FFTT en pages publiques, sans compte (CGU de l'API, art. 3) : joueurs du club par points, fiche FFTT de
chacun, face-à-face, le club en chiffres ; équipes du club (toutes épreuves) et leurs rencontres, leur poule, les feuilles des
rencontres du club, le bilan de ses joueurs et de ses doubles, et le prochain adversaire ; critérium fédéral (parcours des
joueurs du club, classement et parties de leurs groupes, classement général). Limitées au club ; un joueur y est désigné par
son identifiant FFTT, jamais par son numéro de licence. Interrupteur, état et actualisation de l'accès pour l'admin."""
from typing import Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Path, Query, Request
from pydantic import BaseModel

import criterium as crit
import doubles
import entrainements as ent
import equipes_fftt as ef
import smartping
import suivi_fftt
from comptes import club_public
from database import get_db_connection
from fftt import IDENT, chiffres, cle, duel, phase_de, prenom_nom
from routers.joueurs import par_points, phase_json
from routers.licencies import aujourdhui
from securite import exiger, journaliser

router = APIRouter()

CLUB_PUBLIC = 1  # club unique : le multi-club n'est pas exposé
PUBLICS = ("id", "prenom", "nom", "points", "clt", "categorie", "sexe", "classe", "progression", "mois", "saison")
EQUIPE = r"^\d{1,9}-\d{1,9}$"
E_PUBLICS = ("cle", "libelle", "epreuve", "division", "poule", "phase", "numero")
INCONNUE = "Équipe introuvable parmi celles du club."
TOUR = ("tour", "date", "tableau", "groupe", "division", "niveau", "rang", "points")
BUDGET = 8.0  # secondes de lecture des feuilles par requête : l'app redemande tant que la réponse est incomplète


class InterrupteurModel(BaseModel):
    coupe: bool


def _actifs() -> tuple:
    """(club, licenciés dont la licence est validée cette saison, réception)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        club = club_public(cursor, CLUB_PUBLIC)["nom"]
        liste, recu = smartping.licencies(cursor, CLUB_PUBLIC)
    except smartping.Indisponible as e:
        raise HTTPException(status_code=503, detail=str(e)) from None
    finally:
        conn.close()
    return club, [o for o in liste if o["actif"]], recu


@router.get("/public/joueurs")
def joueurs_publics():
    """Licenciés du club dont la licence est validée cette saison, par points (sans points en dernier)."""
    club, actifs, recu = _actifs()
    actifs.sort(key=lambda o: (*par_points(o), o["nom"], o["prenom"]))
    return {"club": club, "source": "FFTT", "maj": recu, "phase": phase_json(phase_de(aujourdhui())),
            "joueurs": [{k: o[k] for k in PUBLICS} for o in actifs]}


@router.get("/public/club")
def club_en_chiffres():
    """Le club en chiffres : effectif de la saison, joueurs par classement, plus fortes progressions."""
    club, actifs, recu = _actifs()
    return {"club": club, "source": "FFTT", "maj": recu, "phase": phase_json(phase_de(aujourdhui())), **chiffres(actifs)}


@router.get("/public/joueurs/{ident}")
def fiche_publique(ident: str = Path(pattern=IDENT)):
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
    return {**f, "parties": [{**p, "adversaire": prenom_nom(p["adversaire"])} for p in f["parties"]], "club": club,
            "source": "FFTT", "phase": phase_json(phase_de(aujourdhui())), "criterium": tours}


@router.get("/public/duel")
def face_a_face(a: str = Query(pattern=IDENT), b: Optional[str] = Query(None, pattern=IDENT),
                points: Optional[int] = Query(None, ge=500, le=4500)):
    """Face-à-face d'un joueur du club avec un autre (b), ou avec un adversaire dont on saisit les points : forme, parties
    entre eux, adversaires communs, chances de gagner. Les points saisis ne sont ni gardés ni envoyés à la FFTT."""
    if (b is None) == (points is None) or a == b:
        raise HTTPException(status_code=422, detail="Choisis un autre joueur du club, ou les points de l'adversaire.")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        club = club_public(cursor, CLUB_PUBLIC)["nom"]
        fa = smartping.fiche(cursor, CLUB_PUBLIC, a)
        fb = smartping.fiche(cursor, CLUB_PUBLIC, b) if b else None
    except smartping.Indisponible as e:
        raise HTTPException(status_code=503, detail=str(e)) from None
    except LookupError:
        raise HTTPException(status_code=404, detail="Joueur introuvable parmi les licenciés du club.") from None
    finally:
        conn.close()

    def cote(f: dict) -> dict:
        return {**{k: f[k] for k in ("id", "nom", "prenom", "points", "clt", "categorie", "bilan")},
                **{k: f["analyse"][k] for k in ("forme", "perfs", "contres", "niveaux")}}
    return {"club": club, "source": "FFTT", "maj": fa["maj"], "incomplet": fa["incomplet"] or bool(fb and fb["incomplet"]),
            "a": cote(fa), "b": cote(fb) if fb else None, "points": points, **duel(fa, fb, points)}


def _equipes() -> tuple:
    """(club, équipes du club selon la FFTT, réception)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        club = club_public(cursor, CLUB_PUBLIC)["nom"]
        liste, recu = ef.equipes_club(cursor, CLUB_PUBLIC)
    except smartping.Indisponible as e:
        raise HTTPException(status_code=503, detail=str(e)) from None
    finally:
        conn.close()
    return club, liste, recu


def _equipe(liste: List[dict], cle: str) -> dict:
    e = next((x for x in liste if x["cle"] == cle), None)
    if e is None:
        raise HTTPException(status_code=404, detail=INCONNUE)
    return e


def _du_club(c: dict, e: dict) -> bool:
    return bool(e["idequipe"]) and c["idequipe"] == e["idequipe"]


def _poule(e: dict) -> tuple:
    """(rencontres, classement, réception) de la poule d'une équipe."""
    try:
        rencontres, recu = ef.poule(e)
        return rencontres, ef.classement(e, recu), recu
    except smartping.Indisponible as x:
        raise HTTPException(status_code=503, detail=str(x)) from None


def _ids(cursor) -> Dict[str, str]:
    """Identifiants FFTT des licenciés actifs du club par nom, sans homonymes ; vide si la liste est indisponible."""
    try:
        liste, _ = smartping.licencies(cursor, CLUB_PUBLIC)
    except smartping.Indisponible:
        return {}
    par_nom: Dict[str, List[str]] = {}
    for o in liste:
        if o["actif"]:
            par_nom.setdefault(cle(o["nom"] + o["prenom"]), []).append(o["id"])
    return {k: v[0] for k, v in par_nom.items() if len(v) == 1}


def _championnat() -> tuple:
    """(champs communs des bilans, rencontres jouées du championnat avec leur feuille, identifiants FFTT par nom). Les feuilles
    qui manquent au cache sont lues pendant BUDGET secondes ; incomplet tant qu'il en reste."""
    club, liste, recu = _equipes()
    eqs = sorted((e for e in liste if e["championnat"]),
                 key=lambda e: (e["championnat"] != "masculin", e["numero"] or 99, e["phase"] or 0))
    try:
        jouees = ef.jouees(eqs, BUDGET)
    except smartping.Indisponible as x:
        raise HTTPException(status_code=503, detail=str(x)) from None
    conn = get_db_connection()
    try:
        ids = _ids(conn.cursor())
    finally:
        conn.close()
    lues = sum(j.feuille is not None for j in jouees)
    return ({"club": club, "source": "FFTT", "maj": recu, "feuilles": len(jouees), "lues": lues, "incomplet": lues < len(jouees),
             "equipes": [{k: e[k] for k in (*E_PUBLICS, "championnat")} for e in eqs]}, jouees, ids)


@router.get("/public/equipes")
def equipes_publiques():
    """Équipes du club de la saison (championnat par équipes d'abord, puis les autres épreuves) : leur place et leurs
    rencontres."""
    club, liste, recu = _equipes()
    try:
        poules = ef.poules(liste) if liste else {}
    except smartping.Indisponible:
        poules = {}
    res = []
    for e in sorted(liste, key=lambda x: (x["championnat"] is None, x["championnat"] or "", x["epreuve"], x["numero"] or 99,
                                         x["division"])):
        rencontres, classement, _ = poules.get(e["cle"], ([], [], recu))
        ligne = next((c for c in classement if _du_club(c, e)), None)
        siennes = sorted((x for x in rencontres if ef.cote(x, e)), key=lambda x: (x["journee"], x["date"] or ""))
        res.append({**{k: e[k] for k in E_PUBLICS}, "championnat": e["championnat"],
                    **ef.place_de(classement, ligne, ef.egalites(classement, rencontres)),
                    "rencontres": [ef.match_de(x, ef.cote(x, e)) for x in siennes]})
    return {"club": club, "source": "FFTT", "maj": min([recu, *(p[2] for p in poules.values())]), "equipes": res}


@router.get("/public/equipes/bilan")
def bilan_public():
    """Bilan individuel des joueurs du club au championnat par équipes, d'après les feuilles officielles : au total et par
    équipe."""
    base, jouees, ids = _championnat()
    bilans = ef.bilans((j.equipe["cle"], j.feuille, j.libelle) for j in jouees if j.feuille)
    return {**base, "joueurs": [{"id": ids.get(cle(b["nom"])), "nom": prenom_nom(b["nom"]), **b["total"],
                                 "equipes": [{"cle": k, **v} for k, v in b["equipes"].items()]} for b in bilans]}


@router.get("/public/equipes/doubles")
def doubles_publics():
    """Bilan des doubles du club au championnat par équipes, d'après les feuilles officielles : par équipe (doubles et simples,
    rencontres jouées à un double près) et par paire (doubles gagnés, manches, manches qu'annonçaient les points)."""
    base, jouees, ids = _championnat()
    par_equipe, paires = doubles.bilan(jouees)
    return {**base, "equipes": [{**e, **par_equipe[e["cle"]]} for e in base["equipes"]],
            "paires": [{"joueurs": [{"id": ids.get(k), "nom": prenom_nom(nom)} for k, nom in p["joueurs"].items()],
                        "equipes": [{"cle": k, **v} for k, v in p["equipes"].items()]} for p in paires]}


@router.get("/public/equipes/{cle}")
def equipe_publique(cle: str = Path(pattern=EQUIPE)):
    """Poule d'une équipe du club : classement (goal-average, règle qui départage les ex æquo) et rencontres (feuille pour
    celles du club qui sont jouées)."""
    club, liste, recu = _equipes()
    e = _equipe(liste, cle)
    rencontres, classement, recu_p = _poule(e)
    return {"club": club, "source": "FFTT", "maj": min(recu, recu_p), **{k: e[k] for k in E_PUBLICS},
            "classement": [{**{k: c[k] for k in ef.POULE}, "club": _du_club(c, e)} for c in classement],
            "egalites": ef.egalites(classement, rencontres),
            "rencontres": [{"id": x["id"] if x["jouee"] and ef.lisible(x, e) else None, "journee": x["journee"],
                            "date": x["date"], "heure": x["heure"], "a": x["a"], "b": x["b"],
                            "score_a": x["score_a"] if x["jouee"] else None, "score_b": x["score_b"] if x["jouee"] else None,
                            "club": ef.cote(x, e)} for x in sorted(rencontres, key=lambda x: (x["journee"], x["date"] or ""))]}


@router.get("/public/equipes/{cle}/adversaire/{journee}")
def adversaire_public(cle: str = Path(pattern=EQUIPE), journee: int = Path(ge=1, le=30)):
    """Adversaire d'une rencontre à venir de l'équipe : place et résultats dans la poule (sans appel de plus) ; joueurs de
    ses feuilles précédentes avec FFTT_ADVERSAIRES=1."""
    club, liste, _ = _equipes()
    e = _equipe(liste, cle)
    rencontres, classement, recu = _poule(e)
    try:
        a = ef.adversaire(e, rencontres, classement, journee, BUDGET)
    except smartping.Indisponible as x:
        raise HTTPException(status_code=503, detail=str(x)) from None
    if a is None:
        raise HTTPException(status_code=404, detail="Pas d'adversaire à venir pour cette journée.")
    nous = next((c for c in classement if _du_club(c, e)), None)
    return {"club": club, "source": "FFTT", "maj": recu, "equipe": {k: e[k] for k in E_PUBLICS}, **a,
            "rang": {k: a["rang"][k] for k in ef.POULE} if a["rang"] else None, "equipes": len(classement),
            "nous": {k: nous[k] for k in ("rang", "pts", "ga")} if nous else None}


@router.get("/public/equipes/{cle}/rencontres/{renc}")
def feuille_publique(cle: str = Path(pattern=EQUIPE), renc: str = Path(pattern=r"^\d{1,12}$")):
    """Feuille d'une rencontre jouée de l'équipe : joueurs face à face (points), parties et manches. Seules les rencontres
    consultables ; les paramètres de l'appel viennent du calendrier de la FFTT, jamais de la requête."""
    club, liste, _ = _equipes()
    e = _equipe(liste, cle)
    try:
        rencontres, _ = ef.poule(e)
        x = next((x for x in rencontres if x["id"] == renc and x["jouee"] and ef.lisible(x, e)), None)
        if x is None:
            raise HTTPException(status_code=404, detail="Rencontre introuvable parmi celles jouées par l'équipe.")
        recs, recu = smartping.lire("xml_chp_renc", **x["lien"])
    except smartping.Indisponible as err:
        raise HTTPException(status_code=503, detail=str(err)) from None
    f = ef.feuille_de(recs)

    def noms(lignes: List[dict]) -> List[dict]:
        return [{**y, "a": prenom_nom(y["a"]), "b": prenom_nom(y["b"])} for y in lignes]
    return {"club": club, "source": "FFTT", "maj": recu, "equipe": {k: e[k] for k in E_PUBLICS},
            "journee": x["journee"], "date": x["date"], **f, "joueurs": noms(f["joueurs"]), "parties": noms(f["parties"])}


def _criterium() -> tuple:
    """(club, repères, identifiants FFTT des licenciés actifs du club par nom, sans homonymes)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        club = club_public(cursor, CLUB_PUBLIC)["nom"]
        ids = _ids(cursor)
    finally:
        conn.close()
    try:
        return club, crit.a_jour(CLUB_PUBLIC), ids
    except smartping.Indisponible as e:
        raise HTTPException(status_code=503, detail=str(e)) from None


def _generaux(rep: dict) -> List[tuple]:
    try:
        return crit.generaux(rep, ent.aujourdhui()) if rep.get("epreuve") else []
    except smartping.Indisponible:
        return []


@router.get("/public/criterium")
def criterium_public():
    """Joueurs du club au critérium fédéral de la saison, tour par tour (division, place, points du critérium), place au
    classement général des divisions où la FFTT le publie, et prochain tour. Classements lus dans le cache, ou à la FFTT au
    besoin ; un tour indisponible est omis (incomplet), 503 si aucun ne l'est."""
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
            "joueurs": joueurs,
            "generaux": [{"division": d["id"], "libelle": d["libelle"], "niveau": crit.NIVEAUX[d["niveau"]],
                          "joueurs": [{"rang": x["rang"], "nom": f"{x['prenom']} {x['nom']}".strip(), "points": x["points"]}
                                      for x in lignes if crit.du_club(rep, x)]}
                         for d, lignes, _ in _generaux(rep)]}


@router.get("/public/criterium/divisions/{ident}")
def general_public(ident: str = Path(pattern=r"^\d{1,9}$")):
    """Classement général d'une division du club, si la FFTT le publie. Seules les divisions des repères."""
    club, rep, ids = _criterium()
    trouve = next((g for g in _generaux(rep) if g[0]["id"] == ident), None)
    if trouve is None:
        raise HTTPException(status_code=404, detail="Classement général non publié par la FFTT pour cette division.")
    div, lignes, recu = trouve
    return {"club": club, "source": "FFTT", "maj": recu, "division": div["libelle"], "niveau": crit.NIVEAUX[div["niveau"]],
            "classement": [{**{k: x[k] for k in ("rang", "nom", "prenom", "clt", "club", "points")}, "du_club": crit.du_club(rep, x),
                            "id": ids.get(cle(x["nom"] + x["prenom"])) if crit.du_club(rep, x) else None} for x in lignes]}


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
            "parties": [{**p, "vainqueur": prenom_nom(p["vainqueur"]), "perdant": prenom_nom(p["perdant"]),
                         "club": "vainqueur" if cle(p["vainqueur"]) in siens else "perdant"} for p in parties]}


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


@router.post("/admin/fftt/actualiser")
def actualiser(taches: BackgroundTasks, u: dict = Depends(exiger("admin"))):
    """Relit tout de suite licenciés, équipes, calendriers, classements et critérium, sans attendre la tâche du soir : en
    tâche de fond, une fois par heure au plus."""
    etat = etat_fftt(u)
    if etat["coupe"] or not etat["configure"] or not etat["numero"]:
        raise HTTPException(status_code=409, detail="Accès à la FFTT coupé ou non configuré.")
    if not suivi_fftt.ACTUALISATION.prendre(u["club_id"]):
        raise HTTPException(status_code=429, detail="Déjà actualisé il y a moins d'une heure.")
    taches.add_task(suivi_fftt.relire, u["club_id"])
    return etat
