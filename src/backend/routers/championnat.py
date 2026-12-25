"""Championnat par équipes : équipes d'une phase, calendrier (formulaire ou fichier), disponibilités par journée,
compositions et convocations, contrôles réglementaires, résultats, covoiturage, officiels, règles. Tableau des
disponibilités et prévision des équipes : routers/prevision.py.

Données de la FFTT (lot 11, equipes_fftt.py) : équipes et calendrier synchronisés, résultat officiel prioritaire sur
celui du capitaine, joueurs des feuilles officielles pour les contrôles, classement de poule ; lus dans le cache seul.

Droits : le bureau et l'admin gèrent tout ; le capitaine (un compte par équipe) compose, publie, saisit le résultat
et le rang de son équipe, et change la date, l'heure ou le lieu de ses rencontres ; chacun répond pour soi et ses
enfants rattachés. Visibilité (RGPD) : disponibilités et commentaires pour les capitaines de la phase, le bureau, le
joueur et ses parents ; cases étranger et muté pour le bureau et les capitaines ; covoiturage pour les convoqués, leurs
parents, les conducteurs, le capitaine et le bureau.
"""
import base64
import datetime as dt
import re
from collections import Counter, defaultdict
from types import SimpleNamespace
from typing import Annotated, Dict, List, Literal, Optional, Tuple

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile
from pydantic import AfterValidator, BaseModel, Field, StringConstraints

import canaux
import championnat as champ
import entrainements as ent
import equipes_fftt as ef
import feuille
import prevision
import push
import qualites
import smartping
from comptes import joueurs_rattaches
from database import INTEGRITY_ERRORS, get_db_connection, insert, one, rows
from fftt import cle
from import_licencies import MAX_OCTETS, FichierInvalide, cle_licence
from routers import photos
from routers.groupes import Heure, Lieu, _lieu, noms_comptes
from securite import a_le_role, exiger, utilisateur_courant

router = APIRouter(dependencies=[Depends(utilisateur_courant)])

CHEMIN_CALENDRIER = "/championnat/import"
SAISON = r"^\d{4}-\d{4}$"
RESERVE = "Action réservée : capitaine de l'équipe ou bureau."
INTROUVABLE = "Licencié introuvable."
J_CHAMPS = ("id, licence, nom, prenom, categorie, sexe, type_licence, actif, etranger, mute_saison, "
            "mutation_exceptionnelle, club_quitte, main, style")
R_CHAMPS = ("id", "equipe_id", "journee", "date", "heure", "adversaire", "lieu", "statut", "issue", "score_pour",
            "score_contre")
E_CHAMPS = ("id", "saison", "phase", "championnat", "numero", "nom", "division", "poule", "nb_joueurs", "rang")
RANG_DISPO = champ.RANG_DISPO
TENU_FFTT = "Statut tenu par la FFTT (usages internes) : il se corrige dans SPID."
BUDGET = 8.0  # secondes de lecture des feuilles qui manquent au cache, par requête : l'app redemande la suite

Court = Annotated[Optional[str], Field(max_length=60), AfterValidator(_lieu)]
Long = Annotated[Optional[str], Field(max_length=200), AfterValidator(_lieu)]
Adversaire = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80),
                       AfterValidator(lambda v: " ".join(v.split()))]
def _grade(v: str) -> str:
    v = v.strip().upper()
    if not re.fullmatch(r"[A-Z0-9]{2,5}", v):
        raise ValueError("grade de 2 à 5 lettres ou chiffres (ex. JA1, AR)")
    return v


Grade = Annotated[str, Field(max_length=10), AfterValidator(_grade)]
Phase = Literal[1, 2]


class EquipeModel(BaseModel):
    saison: Optional[Annotated[str, StringConstraints(pattern=SAISON)]] = None
    phase: Optional[Phase] = None
    championnat: Literal["masculin", "feminin"] = "masculin"
    numero: int = Field(ge=1, le=99)
    nom: Court = None
    division: Court = None
    poule: Court = None
    nb_joueurs: int = Field(default=4, ge=2, le=6)
    capitaine_id: Optional[int] = None


class EquipeModif(BaseModel):
    numero: Optional[int] = Field(default=None, ge=1, le=99)
    nom: Court = None
    division: Court = None
    poule: Court = None
    nb_joueurs: Optional[int] = Field(default=None, ge=2, le=6)
    capitaine_id: Optional[int] = None


class MembreModel(BaseModel):
    joueur_id: int
    titulaire: bool = True


class MembresModel(BaseModel):
    joueurs: List[MembreModel] = Field(max_length=40)


class CopieModel(BaseModel):
    saison: Annotated[str, StringConstraints(pattern=SAISON)]
    phase: Phase


class RangModel(BaseModel):
    rang: Optional[int] = Field(default=None, ge=1, le=20)


class RencontreModel(BaseModel):
    equipe_id: int
    journee: int = Field(ge=1, le=30)
    date: dt.date
    heure: Optional[Heure] = None
    domicile: bool = True
    adversaire: Adversaire
    lieu: Lieu = None
    adresse: Long = None
    exempt: bool = False


class RencontreModif(BaseModel):
    journee: Optional[int] = Field(default=None, ge=1, le=30)
    date: Optional[dt.date] = None
    heure: Optional[Heure] = None
    domicile: Optional[bool] = None
    adversaire: Optional[Adversaire] = None
    lieu: Lieu = None
    adresse: Long = None
    statut: Optional[Literal["prevue", "reportee"]] = None
    juge_arbitre_id: Optional[int] = None
    prevenir: bool = True


class CompoModel(BaseModel):
    joueurs: List[int] = Field(max_length=6)
    publier: bool = False


class ReponseModel(BaseModel):
    joueur_id: int
    statut: Literal["confirme", "decline"]


class ResultatModel(BaseModel):
    issue: Optional[Literal["forfait_pour", "forfait_contre", "penalite"]] = None
    score_pour: Optional[int] = Field(default=None, ge=0, le=99)
    score_contre: Optional[int] = Field(default=None, ge=0, le=99)
    compte_rendu: Optional[str] = Field(default=None, max_length=2000)
    joueurs: Optional[List[int]] = Field(default=None, max_length=6)


Statut = Literal["dispo", "reserve", "incertain", "indispo"]
Creneau = Annotated[str, StringConstraints(pattern=r"^(lun|mar|mer|jeu|ven|sam|dim)-(ma|ap|so)$")]


class DispoModel(BaseModel):
    """commentaire, sauf (créneaux où le joueur n'est pas libre) et voiture : absents, ils restent tels qu'ils étaient."""
    joueur_id: int
    saison: Annotated[str, StringConstraints(pattern=SAISON)]
    phase: Phase
    journee: int = Field(ge=1, le=30)
    statut: Optional[Statut] = None
    commentaire: Long = None
    sauf: Optional[List[Creneau]] = Field(default=None, max_length=21)
    voiture: Optional[bool] = None


class DispoPhaseModel(BaseModel):
    """La même réponse pour les journées à venir : celles sans réponse, ou toutes."""
    joueur_id: int
    saison: Annotated[str, StringConstraints(pattern=SAISON)]
    phase: Phase
    statut: Statut
    toutes: bool = False


class CovoitModel(BaseModel):
    places: int = Field(ge=1, le=8)
    depart_lieu: Lieu = None
    depart_heure: Optional[Heure] = None
    commentaire: Long = None


class CovoitModif(BaseModel):
    places: Optional[int] = Field(default=None, ge=1, le=8)
    depart_lieu: Lieu = None
    depart_heure: Optional[Heure] = None
    commentaire: Long = None


class PassagerModel(BaseModel):
    joueur_id: int


class OfficielModel(BaseModel):
    joueur_id: int
    grade: Grade


class RegleModel(BaseModel):
    code: str = Field(max_length=40)
    division: Court = None
    valeur: Optional[int] = Field(default=None, ge=0, le=5000)


class StatutModel(BaseModel):
    etranger: Optional[bool] = None
    mute: Optional[bool] = None
    mutation_exceptionnelle: Optional[bool] = None
    club_quitte: Court = None


# ---------------------------------------------------------------------------
# Outils
# ---------------------------------------------------------------------------
def _phase(saison: Optional[str], phase: Optional[int]) -> Tuple[str, int]:
    s, p = champ.phase_courante()
    s, p = saison or s, phase or p
    a, b = (int(x) for x in s.split("-"))
    if b != a + 1:
        raise HTTPException(status_code=400, detail="Saison au format 2026-2027.")
    return s, p


def _phase_a_jouer(cursor, u: dict, saison: Optional[str], phase: Optional[int]) -> Tuple[str, int]:
    """Phase demandée ; sans précision, celle des prochaines rencontres."""
    return champ.phase_a_jouer(cursor, u["club_id"]) if saison is None and phase is None else _phase(saison, phase)


def _equipe(cursor, equipe_id: int, club_id: int) -> dict:
    cursor.execute("SELECT * FROM equipes WHERE id = ? AND club_id = ?", (equipe_id, club_id))
    e = one(cursor)
    if e is None:
        raise HTTPException(status_code=404, detail="Équipe introuvable.")
    return e


def _rencontre(cursor, rencontre_id: int, club_id: int) -> Tuple[dict, dict]:
    cursor.execute("SELECT * FROM rencontres WHERE id = ? AND club_id = ?", (rencontre_id, club_id))
    r = one(cursor)
    if r is None:
        raise HTTPException(status_code=404, detail="Rencontre introuvable.")
    return r, _equipe(cursor, r["equipe_id"], club_id)


def _gere(u: dict, e: dict) -> bool:
    return a_le_role(u, "bureau") or (e["capitaine_id"] is not None and e["capitaine_id"] == u["id"])


def _exiger_gere(u: dict, e: dict):
    if not _gere(u, e):
        raise HTTPException(status_code=403, detail=RESERVE)


def _encadre(cursor, u: dict, saison: str, phase: int) -> bool:
    """Bureau, ou capitaine d'une équipe de la phase : voit les dispos et les statuts (étranger, muté)."""
    if a_le_role(u, "bureau"):
        return True
    cursor.execute("SELECT 1 FROM equipes WHERE club_id = ? AND saison = ? AND phase = ? AND capitaine_id = ?",
                   (u["club_id"], saison, phase, u["id"]))
    return cursor.fetchone() is not None


def _prepare(cursor, u: dict, saison: str, phase: int) -> bool:
    """_encadre, ou capitaine de la phase en cours qui prépare la suivante (les capitaines n'y sont pas encore tous nommés)."""
    ici = champ.phase_courante()
    return _encadre(cursor, u, saison, phase) or ((saison, phase) == champ.phase_suivante(*ici) and _encadre(cursor, u, *ici))


def _joueurs(cursor, club_id: int, points: bool = False) -> Dict[int, dict]:
    """points : ceux de la FFTT (smartping.avec_points), jamais pendant une écriture non validée (cache écrit à part)."""
    cursor.execute(f"SELECT {J_CHAMPS} FROM joueurs WHERE club_id = ?", (club_id,))
    joueurs = [{**j, "points": None} for j in rows(cursor)]
    if points:
        smartping.avec_points(cursor, club_id, joueurs)
    return {j["id"]: j for j in joueurs}


def _actifs(joueurs: Dict[int, dict], ids) -> None:
    if any(j not in joueurs or not joueurs[j]["actif"] for j in ids):
        raise HTTPException(status_code=404, detail=INTROUVABLE)


def _dispos(cursor, club_id: int, saison: str, phase: int) -> Dict[Tuple[int, int], dict]:
    cursor.execute("SELECT joueur_id, journee, statut, commentaire, sauf, voiture FROM disponibilites WHERE club_id = ? "
                   "AND saison = ? AND phase = ?", (club_id, saison, phase))
    return {(d["joueur_id"], d["journee"]): d for d in rows(cursor)}


def _dispo_json(d: dict) -> dict:
    return {"statut": d["statut"], "commentaire": d["commentaire"], "sauf": champ.sauf(d), "voiture": bool(d["voiture"])}


def _creneaux(ctx: champ.Contexte) -> Dict[int, List[dict]]:
    """Moments où le club joue, par journée : {code, date, heure, equipes: [nom]} (hors exempts)."""
    res: Dict[int, Dict[str, dict]] = defaultdict(dict)
    for r in sorted(ctx.rencontres.values(), key=lambda x: (x["date"], x["heure"] or "", ctx.equipes[x["equipe_id"]]["numero"])):
        if r["issue"] == "exempt":
            continue
        code = champ.creneau(r["date"], r["heure"])
        c = res[r["journee"]].setdefault(code, {"code": code, "date": r["date"], "heure": r["heure"], "equipes": []})
        c["equipes"].append(ctx.equipes[r["equipe_id"]]["nom"])
    return {k: list(v.values()) for k, v in res.items()}


def _equipe_pub(e: dict, noms: Dict[int, str]) -> dict:
    cap = e["capitaine_id"]
    return {**{k: e[k] for k in E_CHAMPS}, "capitaine": {"id": cap, "nom": noms.get(cap, "")} if cap else None}


def _resume(r: dict) -> dict:
    return {**{k: r[k] for k in R_CHAMPS}, "domicile": bool(r["domicile"]), "resultat": champ.issue_de(r),
            "publiee": bool(r["compo_publiee_le"]), "officiel": bool(r.get("officiel"))}


def _off_rencontre(cursor, club_id: int, r: dict, e: dict) -> Tuple[Optional[dict], Optional[dict]]:
    """(rencontre officielle, équipe FFTT avec sa poule) du cache, pour une seule rencontre."""
    mini = SimpleNamespace(saison=e["saison"], phase=e["phase"], equipes={e["id"]: e},
                           par_journee={(e["id"], r["journee"]): r})
    off = ef.officiel(cursor, club_id, mini)
    return off.rencontres.get(r["id"]), off.equipes.get(e["id"])


def _rang(eq: Optional[dict]) -> Optional[dict]:
    """Place de l'équipe dans sa poule (classement FFTT du cache)."""
    if not eq or not eq["classement"]:
        return None
    ligne = next((c for c in eq["classement"] if eq["idequipe"] and c["idequipe"] == eq["idequipe"]), None)
    return {"cle": eq["cle"], **ef.place_de(eq["classement"], ligne, eq["egalites"])}


def _adverse(eq: Optional[dict], adversaire: str) -> Optional[dict]:
    """Place de l'adversaire dans la même poule."""
    ligne = next((c for c in (eq or {}).get("classement") or [] if cle(c["equipe"]) == cle(adversaire)), None)
    return {k: ligne[k] for k in ("rang", "pts", "ga")} if ligne else None


def _statuts(j: dict, saison: str) -> dict:
    return {"etranger": bool(j["etranger"]), "mute": j["mute_saison"] == saison,
            "mutation_exceptionnelle": bool(j["mutation_exceptionnelle"]), "club_quitte": j["club_quitte"]}


def _quand(r: dict) -> str:
    return push.quand(dt.date.fromisoformat(r["date"]), r["heure"])


def _prevenir(taches: BackgroundTasks, cursor, u: dict, r: dict, joueur_ids, titre: str, corps: str):
    comptes = champ.comptes_de(cursor, joueur_ids)
    if comptes:
        push.notifier(taches, u["club_id"], "championnat", titre, corps, f"/rencontre/{r['id']}", comptes=comptes,
                      sauf=(u["id"],), tag=f"rencontre-{r['id']}")


def _a_venir(r: dict) -> bool:
    return r["date"] >= ent.aujourdhui().isoformat() and r["statut"] != "jouee"


def _effacer_rencontres(cursor, ids: List[int]):
    if not ids:
        return
    m = ", ".join("?" * len(ids))
    cursor.execute(f"DELETE FROM passagers WHERE covoiturage_id IN (SELECT id FROM covoiturages WHERE rencontre_id IN ({m}))",
                   tuple(ids))
    cursor.execute(f"DELETE FROM covoiturages WHERE rencontre_id IN ({m})", tuple(ids))
    cursor.execute(f"DELETE FROM compositions WHERE rencontre_id IN ({m})", tuple(ids))
    photos.effacer(cursor, "rencontre", ids)
    canaux.effacer_matchs(cursor, ids)
    cursor.execute(f"DELETE FROM rencontres WHERE id IN ({m})", tuple(ids))


def _capitaine_valide(cursor, capitaine_id: Optional[int], club_id: int):
    if capitaine_id is None:
        return
    cursor.execute("SELECT id FROM utilisateurs WHERE id = ? AND club_id = ? AND actif = 1", (capitaine_id, club_id))
    if not cursor.fetchone():
        raise HTTPException(status_code=400, detail="Capitaine introuvable (compte actif du club).")


def _detail(cursor, u: dict, r: dict, e: dict) -> dict:
    """Une rencontre : la composition publiée (le brouillon pour le capitaine et le bureau), mes convocations,
    le covoiturage si je suis concerné, le juge-arbitre désigné."""
    gere = _gere(u, e)
    proches = joueurs_rattaches(cursor, u["id"])
    off, eq = _off_rencontre(cursor, u["club_id"], r, e)
    if off and off["score_pour"] is not None:
        r = {**r, **ef.resultat(r, off), "officiel": True}
    cursor.execute("SELECT c.joueur_id, c.position, c.statut, j.prenom, j.nom, j.licence FROM compositions c "
                   "JOIN joueurs j ON j.id = c.joueur_id WHERE c.rencontre_id = ? ORDER BY c.position", (r["id"],))
    compo = rows(cursor)
    smartping.avec_points(cursor, u["club_id"], compo)
    publiee = bool(r["compo_publiee_le"]) or r["statut"] == "jouee"
    cursor.execute("SELECT * FROM covoiturages WHERE rencontre_id = ? ORDER BY id", (r["id"],))
    covs = rows(cursor)
    convoque = publiee and any(c["joueur_id"] in proches and c["statut"] != "decline" for c in compo)
    voit_covoit = gere or convoque or any(c["conducteur_id"] == u["id"] for c in covs)
    noms = noms_comptes(cursor, [e["capitaine_id"]] + [c["conducteur_id"] for c in covs])
    tels = {}
    if covs and voit_covoit:
        cursor.execute(f"SELECT id, telephone FROM utilisateurs WHERE annuaire = 1 AND telephone IS NOT NULL "
                       f"AND id IN ({', '.join('?' * len(covs))})", tuple(c["conducteur_id"] for c in covs))
        tels = {r[0]: r[1] for r in cursor.fetchall()}
    passagers = defaultdict(list)
    if covs and voit_covoit:
        cursor.execute(f"SELECT p.covoiturage_id, p.joueur_id, j.prenom, j.nom FROM passagers p JOIN joueurs j "
                       f"ON j.id = p.joueur_id WHERE p.covoiturage_id IN ({', '.join('?' * len(covs))}) ORDER BY j.prenom",
                       tuple(c["id"] for c in covs))
        for p in rows(cursor):
            passagers[p["covoiturage_id"]].append({"joueur_id": p["joueur_id"], "nom": push.nom_court(p["prenom"], p["nom"]),
                                                   "mien": p["joueur_id"] in proches})
    ajout = photos.ajout_rencontre(cursor, u, r, e)
    # Feuille officielle connue : ce sont ses joueurs qui ont joué, pas ceux qu'avait prévus le capitaine
    joue = _feuille(cursor, u["club_id"], off["joueurs"]) if off and off["joueurs"] and r["statut"] == "jouee" else None
    ja = None
    if r["juge_arbitre_id"]:
        cursor.execute("SELECT prenom, nom FROM joueurs WHERE id = ?", (r["juge_arbitre_id"],))
        x = one(cursor)
        ja = {"joueur_id": r["juge_arbitre_id"], "nom": f"{x['prenom']} {x['nom']}"} if x else None
    return {
        **_resume(r), "adresse": r["adresse"], "compte_rendu": r["compte_rendu"], "equipe": _equipe_pub(e, noms),
        "gere": gere, "bureau": a_le_role(u, "bureau"), "juge_arbitre": ja,
        "fftt": {"equipe": off["equipe"], "rencontre": off["renc"] if off["score_pour"] is not None else None,
                 "feuille": off["feuille"]} if off else None,
        "places": {"nous": _rang(eq), "eux": _adverse(eq, r["adversaire"])},
        "compo": joue or ([{"joueur_id": c["joueur_id"], "prenom": c["prenom"], "nom": c["nom"], "points": c["points"],
                            "position": c["position"], **({"statut": c["statut"]} if gere or c["joueur_id"] in proches else {})}
                           for c in compo] if publiee or gere else []),
        "compo_officielle": bool(joue),
        "mes": [{"joueur_id": c["joueur_id"], "prenom": c["prenom"], "statut": c["statut"]}
                for c in compo if c["joueur_id"] in proches] if publiee else [],
        "photos": photos.photos_de(cursor, u, "rencontre", [r["id"]])[r["id"]],
        "photos_ajout": ajout,
        **({"sans_accord": photos.sans_accord(cursor, [c["joueur_id"] for c in joue or compo])} if ajout else {}),
        "covoiturage": voit_covoit,
        "covoiturages": [{"id": c["id"], "conducteur": noms.get(c["conducteur_id"], ""), "moi": c["conducteur_id"] == u["id"],
                          "telephone": tels.get(c["conducteur_id"]),
                          "places": c["places"], "libres": c["places"] - len(passagers[c["id"]]),
                          "depart_lieu": c["depart_lieu"], "depart_heure": c["depart_heure"],
                          "commentaire": c["commentaire"], "passagers": passagers[c["id"]]}
                         for c in covs] if voit_covoit else [],
    }


def _feuille(cursor, club_id: int, ids: List[int]) -> List[dict]:
    """Joueurs d'une feuille officielle, dans son ordre."""
    marques = ", ".join("?" * len(ids))
    cursor.execute(f"SELECT id AS joueur_id, prenom, nom, licence FROM joueurs WHERE id IN ({marques})", tuple(ids))
    js = {j["joueur_id"]: j for j in rows(cursor)}
    liste = [js[i] for i in ids if i in js]
    smartping.avec_points(cursor, club_id, liste)
    return [{**{k: j[k] for k in ("joueur_id", "prenom", "nom", "points")}, "position": i + 1} for i, j in enumerate(liste)]


def _controle(cursor, u: dict, r: dict, e: dict, alignes: List[int]) -> List[dict]:
    ctx, _ = ef.contexte(cursor, u["club_id"], e["saison"], e["phase"])
    return champ.controler(ctx, ctx.rencontres[r["id"]], alignes, _joueurs(cursor, u["club_id"], points=True),
                           champ.regles(cursor, u["club_id"]), _dispos(cursor, u["club_id"], e["saison"], e["phase"]),
                           ent.aujourdhui())


# ---------------------------------------------------------------------------
# Lecture : vue d'ensemble, équipe, rencontre
# ---------------------------------------------------------------------------
@router.get("/championnat")
def vue_championnat(saison: Optional[str] = Query(None, pattern=SAISON), phase: Optional[int] = Query(None, ge=1, le=2),
                    u: dict = Depends(utilisateur_courant)):
    """Équipes de la phase (bilan, prochaine et dernière rencontre), mes convocations à venir, nombre de dispos à
    donner pour mes joueurs des équipes, journées du calendrier. courante : phase des prochaines rencontres, celle que l'on
    renvoie sans précision ; en_cours est faux si elle ne commence qu'en janvier (ou en juillet)."""
    jour = ent.aujourdhui()
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cs, cp = champ.phase_a_jouer(cursor, u["club_id"], jour)
        s, p = _phase_a_jouer(cursor, u, saison, phase)
        ctx, off = ef.contexte(cursor, u["club_id"], s, p)
        avant = ef.phase_precedente(cursor, u["club_id"], s, p)
        proches = joueurs_rattaches(cursor, u["id"])
        joueurs = _joueurs(cursor, u["club_id"])
        dispos = _dispos(cursor, u["club_id"], s, p)
        noms = noms_comptes(cursor, [e["capitaine_id"] for e in ctx.equipes.values()])
    finally:
        conn.close()
    miennes = prevision.equipes_de(ctx, jour, avant, proches)
    return {"saison": s, "phase": p, "courante": {"saison": cs, "phase": cp, "en_cours": (cs, cp) == champ.phase_courante(jour)},
            "equipes": [{**_equipe_pub(e, noms), "bilan": champ.bilan(rs), "capitaine_moi": e["capitaine_id"] == u["id"], **vue}
                        for e, rs, vue in _apercu(ctx, off, miennes)],
            "convocations": _convocations(ctx, proches, joueurs),
            "dispos_a_donner": _a_donner(ctx, proches, joueurs, dispos, avant),
            "capitaine": any(e["capitaine_id"] == u["id"] for e in ctx.equipes.values()),
            "journees": [{"journee": k, "date": d} for k, d in ctx.journees().items()]}


def _apercu(ctx: champ.Contexte, off: ef.Officiel, miennes: Dict[int, set]):
    """(équipe, ses rencontres, place dans la poule, prochaine et dernière rencontre) de chaque équipe de la phase ; miennes :
    prevision.equipes_de pour les joueurs du compte."""
    for e in ctx.equipes.values():
        rs = [r for r in ctx.rencontres.values() if r["equipe_id"] == e["id"]]
        prochaine = next((r for r in sorted(rs, key=lambda x: (x["date"], x["journee"])) if _a_venir(r)), None)
        jouees = [r for r in rs if r["statut"] == "jouee"]
        eq = off.equipes.get(e["id"])
        yield e, rs, {"mienne": e["id"] in miennes, "fftt": _rang(eq),
                      "prochaine": {**_resume(prochaine), "adverse": _adverse(eq, prochaine["adversaire"])} if prochaine else None,
                      "derniere": _resume(jouees[-1]) if jouees else None}


def _convocations(ctx: champ.Contexte, proches: set, joueurs: Dict[int, dict]) -> List[dict]:
    """Rencontres à venir, composition publiée, où sont convoqués des joueurs du compte (lui, ses enfants)."""
    res = []
    for r in sorted(ctx.rencontres.values(), key=lambda x: (x["date"], x["heure"] or "", x["id"])):
        mes = [c for c in ctx.compos[r["id"]] if c["joueur_id"] in proches]
        if r["compo_publiee_le"] and _a_venir(r) and mes:
            res.append({**_resume(r), "equipe": ctx.equipes[r["equipe_id"]]["nom"],
                        "mes": [{"joueur_id": c["joueur_id"], "prenom": joueurs[c["joueur_id"]]["prenom"],
                                 "statut": c["statut"]} for c in mes]})
    return res


def _a_donner(ctx: champ.Contexte, proches: set, joueurs: Dict[int, dict], dispos: Dict[Tuple[int, int], dict],
              avant: List[champ.Participation]) -> int:
    """Dispos manquantes des joueurs du compte qui jouent le championnat, pour les journées à venir."""
    auj = ent.aujourdhui()
    concernes = {j for j in prevision.concernes(ctx, auj, avant) & proches if joueurs.get(j, {}).get("actif")}
    return sum(1 for j in concernes for k, d in ctx.journees().items() if d >= auj.isoformat() and (j, k) not in dispos)


def accueil(cursor, u: dict) -> dict:
    """Championnat pour l'accueil, d'après le cache seul de la FFTT. Équipes du club dans la phase en cours (place, dernier
    résultat, prochaine rencontre) ; et, dans la phase des prochaines rencontres : dispos à donner, convocations à confirmer,
    prochaine convocation, prochaine rencontre des équipes du compte (ses joueurs et leur dispo pour la journée). siennes : ces
    équipes, pour « Qui fait quoi »."""
    jour = ent.aujourdhui()
    s, p = champ.phase_courante(jour)
    ctx, off = ef.contexte(cursor, u["club_id"], s, p)
    proches = joueurs_rattaches(cursor, u["id"])
    avant = ef.phase_precedente(cursor, u["club_id"], s, p)
    equipes = [{**{k: e[k] for k in ("id", "nom", "numero", "championnat", "division")}, **vue}
               for e, _, vue in _apercu(ctx, off, prevision.equipes_de(ctx, jour, avant, proches))]
    a_jouer = champ.phase_a_jouer(cursor, u["club_id"], jour)
    if a_jouer != (s, p):
        avant = champ.participations(ctx, jour) if a_jouer[1] == 2 else []
        s, p = a_jouer
        ctx, off = ef.contexte(cursor, u["club_id"], s, p)
        suites = {(e["championnat"], e["numero"]): vue["prochaine"] for e, _, vue in _apercu(ctx, off, {})}
        for e in equipes:
            e["prochaine"] = e["prochaine"] or suites.get((e["championnat"], e["numero"]))
    vide = {"dispos": 0, "convocations": 0, "convocation": None, "rencontre": None, "equipes": equipes, "siennes": set()}
    capitaine = {e["id"] for e in ctx.equipes.values() if e["capitaine_id"] == u["id"]}
    if not ctx.equipes or not (proches or capitaine):
        return vide
    joueurs = _joueurs(cursor, u["club_id"])
    dispos = _dispos(cursor, u["club_id"], s, p)
    convocations = _convocations(ctx, proches, joueurs)
    siens = prevision.equipes_de(ctx, jour, avant, proches)
    prochaines = sorted((r for r in ctx.rencontres.values() if r["equipe_id"] in capitaine | set(siens) and _a_venir(r)
                         and r["issue"] != "exempt"), key=lambda x: (x["date"], x["heure"] or "", x["id"]))
    rencontre = None
    if prochaines:
        r = prochaines[0]
        mes = sorted((j for j in siens.get(r["equipe_id"], ()) if joueurs.get(j, {}).get("actif")),
                     key=lambda j: joueurs[j]["prenom"].lower())
        rencontre = {**_resume(r), "equipe": ctx.equipes[r["equipe_id"]]["nom"], "saison": s, "phase": p,
                     "mes": [{"joueur_id": j, "prenom": joueurs[j]["prenom"],
                              "dispo": (dispos.get((j, r["journee"])) or {}).get("statut")} for j in mes]}
    return {**vide, "dispos": _a_donner(ctx, proches, joueurs, dispos, avant),
            "convocations": sum(1 for c in convocations for m in c["mes"] if m["statut"] == "convoque"),
            "convocation": convocations[0] if convocations else None, "rencontre": rencontre, "siennes": capitaine | set(siens)}


@router.get("/equipes/{equipe_id}")
def lire_equipe(equipe_id: int, u: dict = Depends(utilisateur_courant)):
    """Effectif (rencontres jouées dans l'équipe), calendrier et bilan ; pour l'encadrement, statuts étranger et muté, brûlage
    et équipes où chacun peut encore jouer (null tant qu'une feuille de la phase manque au cache). effectif_saisi : faux tant
    que le bureau ne l'a pas choisi, joueurs donne alors ceux qui y jouent d'habitude."""
    jour = ent.aujourdhui()
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        e = _equipe(cursor, equipe_id, u["club_id"])
        ctx, off = ef.contexte(cursor, u["club_id"], e["saison"], e["phase"])
        eq = off.equipes.get(e["id"])
        saisi = ctx.membres[e["id"]]
        avant = [] if saisi else ef.phase_precedente(cursor, u["club_id"], e["saison"], e["phase"])
        joueurs = _joueurs(cursor, u["club_id"], points=True)
        voit = _encadre(cursor, u, e["saison"], e["phase"])
        noms = noms_comptes(cursor, [e["capitaine_id"]])
        vals = champ.regles(cursor, u["club_id"]) if voit else None
    finally:
        conn.close()
    jouees = Counter(p.joueur_id for p in champ.participations(ctx, jour) if p.equipe_id == e["id"])
    faites = _faites(ctx, jour)

    def encadrement(j: int) -> dict:
        ps = faites[(e["championnat"], j)]
        return {**_statuts(joueurs[j], e["saison"]), "sexe": joueurs[j]["sexe"],
                "brule_en": champ.brule_en([p.numero for p in ps], vals("brulage")) if off.complet else None,
                "peut": _peut(ctx, e["championnat"], joueurs[j], ps, vals) if off.complet else None}

    membres = saisi or dict.fromkeys(prevision.effectifs(ctx, jour, avant)[e["id"]], 1)
    effectif = [{"joueur_id": j, "prenom": joueurs[j]["prenom"], "nom": joueurs[j]["nom"], "points": joueurs[j]["points"],
                 "categorie": joueurs[j]["categorie"], "titulaire": bool(t), "rencontres": jouees[j],
                 **(encadrement(j) if voit else {})}
                for j, t in membres.items() if j in joueurs and joueurs[j]["actif"]]
    effectif.sort(key=lambda x: (not x["titulaire"], -(x["points"] or 0), x["nom"].lower(), x["prenom"].lower()))
    rs = [r for r in ctx.rencontres.values() if r["equipe_id"] == e["id"]]
    poule = [{k: c[k] for k in ef.POULE} | {"club": bool(eq["idequipe"]) and c["idequipe"] == eq["idequipe"]}
             for c in eq["classement"] or []] if eq else []
    return {**_equipe_pub(e, noms), "bilan": champ.bilan(rs), "gere": _gere(u, e), "joueurs": effectif,
            "effectif_saisi": bool(saisi), "rencontres": [_resume(r) for r in sorted(rs, key=lambda x: (x["journee"], x["date"]))],
            "fftt": {**_rang(eq), "classement": poule, "egalites": eq["egalites"]} if eq and eq["classement"]
            else ({"cle": eq["cle"]} if eq else None)}


@router.get("/rencontres/{rencontre_id}")
def lire_rencontre(rencontre_id: int, u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        r, e = _rencontre(cursor, rencontre_id, u["club_id"])
        d = _detail(cursor, u, r, e)
        off = _off_rencontre(cursor, u["club_id"], r, e)[0] if not (r["domicile"] or r["lieu"] or r["adresse"]) else None
        numero = smartping.numero_club(cursor, u["club_id"])
    finally:
        conn.close()
    # Salle de l'adversaire (à la demande) : hors connexion, l'appel peut attendre la FFTT
    d["salle"] = ef.salle(off["adversaire"]["club"], off["adversaire"]["equipe"], numero) if off and _a_venir(r) else None
    return d


@router.get("/rencontres/{rencontre_id}/feuille")
def feuille_xlsx(rencontre_id: int, u: dict = Depends(utilisateur_courant)):
    """Feuille de la rencontre à remplir (.xlsx, en base64) : capitaine et bureau, avec la composition enregistrée. Les
    numéros de licence, que seul le bureau voit, ne sont écrits que pour lui."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        r, e = _rencontre(cursor, rencontre_id, u["club_id"])
        _exiger_gere(u, e)
        cursor.execute("SELECT j.nom, j.prenom, j.licence FROM compositions c JOIN joueurs j ON j.id = c.joueur_id "
                       "WHERE c.rencontre_id = ? AND c.statut <> 'decline' ORDER BY c.position", (r["id"],))
        joueurs = rows(cursor)
        ctx = SimpleNamespace(saison=e["saison"], phase=e["phase"], equipes={e["id"]: e}, par_journee={})
        eq = ef.officiel(cursor, u["club_id"], ctx).equipes.get(e["id"])
    finally:
        conn.close()
    if not a_le_role(u, "bureau"):
        joueurs = [{**j, "licence": None} for j in joueurs]
    contenu = feuille.classeur(r, e, joueurs, eq["parties"] if eq else None)
    return {"nom": f"feuille-j{r['journee']}-{cle(e['nom'])}.xlsx", "contenu": base64.b64encode(contenu).decode()}


# ---------------------------------------------------------------------------
# Disponibilités par journée
# ---------------------------------------------------------------------------
@router.get("/dispos")
def lire_dispos(saison: Optional[str] = Query(None, pattern=SAISON), phase: Optional[int] = Query(None, ge=1, le=2),
                u: dict = Depends(utilisateur_courant)):
    """Journées de la phase (et moments où le club joue), dispos de mes joueurs (soi, ses enfants rattachés) et équipes où
    chacun peut encore jouer (peut ; null tant qu'une feuille de la phase manque au cache). encadre : capitaine ou bureau.
    Sans précision, la phase des prochaines rencontres."""
    jour = ent.aujourdhui()
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        s, p = _phase_a_jouer(cursor, u, saison, phase)
        ctx, off = ef.contexte(cursor, u["club_id"], s, p)
        joueurs = _joueurs(cursor, u["club_id"], points=True)
        proches = [j for j in joueurs_rattaches(cursor, u["id"]) if j in joueurs and joueurs[j]["actif"]]
        dispos = _dispos(cursor, u["club_id"], s, p)
        vals = champ.regles(cursor, u["club_id"])
        encadre = _prepare(cursor, u, s, p)
    finally:
        conn.close()
    journees, creneaux = ctx.journees(), _creneaux(ctx)
    faites = _faites(ctx, jour)
    res = []
    for j in sorted(proches, key=lambda x: (joueurs[x]["prenom"].lower(), x)):
        sienne = ctx.equipe_de(j, "masculin") or ctx.equipe_de(j, "feminin")
        ps = faites[("masculin", j)]
        res.append({"joueur_id": j, "prenom": joueurs[j]["prenom"], "nom": joueurs[j]["nom"], "sexe": joueurs[j]["sexe"],
                    "equipe": sienne["nom"] if sienne else None,
                    "brule_en": champ.brule_en([x.numero for x in ps], vals("brulage")) if off.complet else None,
                    "peut": _peut(ctx, "masculin", joueurs[j], ps, vals) if off.complet else None,
                    "dispos": [{"journee": k, **_dispo_json(dispos[(j, k)])} for k in journees if (j, k) in dispos]})
    return {"saison": s, "phase": p, "encadre": encadre, "joueurs": res,
            "journees": [{"journee": k, "date": d, "passee": d < jour.isoformat(), "creneaux": creneaux.get(k, [])}
                         for k, d in journees.items()]}


def _peut_repondre(cursor, u: dict, saison: str, phase: int, joueur_id: int) -> bool:
    """Vrai pour l'encadrement (tout joueur, à tout moment) ; 403 si ce n'est ni soi, ni son enfant."""
    encadre = _prepare(cursor, u, saison, phase)
    if not encadre and joueur_id not in joueurs_rattaches(cursor, u["id"]):
        raise HTTPException(status_code=403, detail="Tu ne peux répondre que pour toi ou tes enfants rattachés.")
    _actifs(_joueurs(cursor, u["club_id"]), [joueur_id])
    return encadre


def _ecrire_dispo(cursor, u: dict, joueur_id: int, saison: str, phase: int, journee: int, statut: str,
                  commentaire: Optional[str], sauf: List[str], voiture: bool):
    cursor.execute(
        "INSERT INTO disponibilites (club_id, joueur_id, saison, phase, journee, statut, commentaire, sauf, voiture, maj_par, "
        "maj_le) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (joueur_id, saison, phase, journee) DO UPDATE "
        "SET statut = excluded.statut, commentaire = excluded.commentaire, sauf = excluded.sauf, voiture = excluded.voiture, "
        "maj_par = excluded.maj_par, maj_le = excluded.maj_le",
        (u["club_id"], joueur_id, saison, phase, journee, statut, commentaire, ",".join(dict.fromkeys(sauf)) or None,
         int(voiture), u["id"], push.horodatage()))


@router.put("/dispos")
def donner_dispo(data: DispoModel, u: dict = Depends(utilisateur_courant)):
    """Pour soi et ses enfants, jusqu'au jour de la journée ; un capitaine de la phase ou le bureau, pour tout joueur et
    à tout moment (réponse reçue de vive voix). statut null : retour à « pas de réponse »."""
    _phase(data.saison, data.phase)
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        if not _peut_repondre(cursor, u, data.saison, data.phase, data.joueur_id):
            date_j = champ.Contexte(cursor, u["club_id"], data.saison, data.phase).journees().get(data.journee)
            if date_j and date_j < ent.aujourdhui().isoformat():
                raise HTTPException(status_code=409, detail="Journée passée.")
        if data.statut is None:
            cursor.execute("DELETE FROM disponibilites WHERE joueur_id = ? AND saison = ? AND phase = ? AND journee = ?",
                           (data.joueur_id, data.saison, data.phase, data.journee))
            d = {"statut": None, "commentaire": None, "sauf": [], "voiture": False}
        else:
            avant = _dispos(cursor, u["club_id"], data.saison, data.phase).get((data.joueur_id, data.journee))
            mot = data.commentaire if "commentaire" in data.model_fields_set or not avant else avant["commentaire"]
            d = {"statut": data.statut, "commentaire": mot,
                 "sauf": champ.sauf(avant) if data.sauf is None else list(dict.fromkeys(data.sauf)),
                 "voiture": bool(avant and avant["voiture"]) if data.voiture is None else data.voiture}
            if data.statut == "indispo":
                d.update(sauf=[], voiture=False)
            _ecrire_dispo(cursor, u, data.joueur_id, data.saison, data.phase, data.journee, **d)
        conn.commit()
    finally:
        conn.close()
    return {"joueur_id": data.joueur_id, "journee": data.journee, **d}


@router.put("/dispos/phase")
def donner_dispo_phase(data: DispoPhaseModel, u: dict = Depends(utilisateur_courant)):
    """La même réponse pour toutes les journées à venir de la phase, ou seulement pour celles sans réponse. Un mot déjà
    écrit, des créneaux et une voiture sont gardés. Renvoie les dispos du joueur."""
    _phase(data.saison, data.phase)
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        _peut_repondre(cursor, u, data.saison, data.phase, data.joueur_id)
        journees = champ.Contexte(cursor, u["club_id"], data.saison, data.phase).journees()
        dispos = _dispos(cursor, u["club_id"], data.saison, data.phase)
        for k, d in journees.items():
            avant = dispos.get((data.joueur_id, k))
            if d < ent.aujourdhui().isoformat() or (avant and not data.toutes):
                continue
            non = data.statut == "indispo"
            _ecrire_dispo(cursor, u, data.joueur_id, data.saison, data.phase, k, data.statut,
                          avant["commentaire"] if avant else None, [] if non else champ.sauf(avant),
                          bool(avant and avant["voiture"] and not non))
        conn.commit()
        dispos = _dispos(cursor, u["club_id"], data.saison, data.phase)
    finally:
        conn.close()
    return {"joueur_id": data.joueur_id, "dispos": [{"journee": k, **_dispo_json(dispos[(data.joueur_id, k)])}
                                                    for k in journees if (data.joueur_id, k) in dispos]}


def _peut(ctx: champ.Contexte, championnat: str, j: dict, ps: List[champ.Participation], vals: champ.Regles) -> List[int]:
    """Équipes où le joueur peut encore jouer après ses participations ps."""
    return [o["numero"] for o in champ.ouvertures(ctx, championnat, j, ps, vals) if o["motif"] is None]


def _faites(ctx: champ.Contexte, jour: dt.date) -> Dict[Tuple[str, int], List[champ.Participation]]:
    """Participations déjà acquises de chaque joueur, par championnat : sans les compositions des rencontres à venir."""
    res: Dict[Tuple[str, int], List[champ.Participation]] = defaultdict(list)
    for x in champ.participations(ctx, jour):
        if not _prevu(ctx, x, jour):
            res[(x.championnat, x.joueur_id)].append(x)
    return res


def _prevu(ctx: champ.Contexte, x: champ.Participation, jour: dt.date) -> bool:
    r = ctx.rencontres[x.rencontre_id]
    return x.origine == "feuille" and r["statut"] != "jouee" and r["date"] >= jour.isoformat()


@router.get("/championnat/brulage")
def tableau_brulage(saison: Optional[str] = Query(None, pattern=SAISON), phase: Optional[int] = Query(None, ge=1, le=2),
                    u: dict = Depends(utilisateur_courant)):
    """Pour les capitaines et le bureau : chaque joueur de compétition, les équipes où il peut encore jouer (equipes : motif
    null) et ce qui le brûlerait, ses rencontres de la phase (feuilles officielles d'abord). type d'une rencontre : « feuille »
    (il a joué), « forfait » ou « exempt » (inscrit sur la feuille sans jouer), « reconduite » (équipe exempte sans feuille :
    joueurs de la journée précédente) ; prevu : composition publiée d'une rencontre à venir, pas encore comptée. reconduites :
    rencontres dont le capitaine peut encore saisir la feuille. feuilles : rencontres jouées et feuilles lues ; tant qu'il en
    manque, l'app redemande."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        s, p = _phase_a_jouer(cursor, u, saison, phase)
        if not _prepare(cursor, u, s, p):
            raise HTTPException(status_code=403, detail="Tableau réservé aux capitaines et au bureau.")
        ctx, off = ef.contexte(cursor, u["club_id"], s, p, BUDGET)
        avant = ef.phase_precedente(cursor, u["club_id"], s, p)
        joueurs = _joueurs(cursor, u["club_id"], points=True)
        vals = champ.regles(cursor, u["club_id"])
    finally:
        conn.close()
    jour = ent.aujourdhui()
    par_joueur: Dict[Tuple[str, int], List[champ.Participation]] = defaultdict(list)
    for x in champ.participations(ctx, jour):
        par_joueur[(x.championnat, x.joueur_id)].append(x)
    championnats = {e["championnat"] for e in ctx.equipes.values()}
    lignes = set(par_joueur) | {(c, j) for c in championnats for j, x in joueurs.items() if x["actif"]
                                and x["type_licence"] == "competition" and (c == "masculin" or x["sexe"] == "F")}
    toutes = [x for xs in par_joueur.values() for x in xs]
    habituelles = {c: prevision.equipes_habituelles(ctx, c, toutes, avant) for c in championnats}
    seuil, res = vals("brulage"), []
    for championnat, j in lignes:
        xs = sorted(par_joueur.get((championnat, j), []), key=lambda x: (x.journee, x.numero))
        faits = [x for x in xs if not _prevu(ctx, x, jour)]
        res.append({"joueur_id": j, "prenom": joueurs[j]["prenom"], "nom": joueurs[j]["nom"], "points": joueurs[j]["points"],
                    "sexe": joueurs[j]["sexe"], "championnat": championnat, "equipe": habituelles[championnat].get(j),
                    "brule_en": champ.brule_en([x.numero for x in faits], seuil),
                    "reste": max(0, seuil - len(faits)) if seuil else None,
                    "equipes": champ.ouvertures(ctx, championnat, joueurs[j], faits, vals),
                    "matchs": [{"journee": x.journee, "numero": x.numero, "prevu": _prevu(ctx, x, jour), "type": x.origine}
                               for x in xs]})
    res.sort(key=lambda x: (x["championnat"] != "masculin", x["brule_en"] or 99, -(x["points"] or 0), x["nom"], x["prenom"]))
    reconduites = {x.rencontre_id for xs in par_joueur.values() for x in xs if x.origine == "reconduite"}
    return {"saison": s, "phase": p, "seuil": seuil, "joueurs": res, "feuilles": {"jouees": off.jouees, "lues": off.lues},
            "reconduites": [{"rencontre_id": i, "journee": ctx.rencontres[i]["journee"], "issue": ctx.rencontres[i]["issue"],
                             "numero": ctx.equipes[ctx.rencontres[i]["equipe_id"]]["numero"],
                             "gere": _gere(u, ctx.equipes[ctx.rencontres[i]["equipe_id"]])} for i in sorted(reconduites)],
            "equipes": [{**{k: e[k] for k in ("id", "championnat", "numero", "nom", "division")},
                         "points_min": vals("points_min", e["division"]), "points_max": vals("points_max", e["division"])}
                        for e in ctx.equipes.values()],
            "journees": [{"journee": k, "date": d, "passee": d < jour.isoformat()} for k, d in ctx.journees().items()]}


# ---------------------------------------------------------------------------
# Composition, convocations, contrôles
# ---------------------------------------------------------------------------
@router.get("/rencontres/{rencontre_id}/candidats")
def candidats(rencontre_id: int, u: dict = Depends(utilisateur_courant)):
    """Tableau du capitaine : joueurs de l'équipe d'abord (habituelle : son effectif, sinon celle où il joue le plus), puis tous
    les licenciés (dispo, équipes où chacun peut encore jouer, déjà alignés ailleurs pour la journée), composition actuelle et
    ses avertissements."""
    jour = ent.aujourdhui()
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        r, e = _rencontre(cursor, rencontre_id, u["club_id"])
        _exiger_gere(u, e)
        ctx, _ = ef.contexte(cursor, u["club_id"], e["saison"], e["phase"], BUDGET)
        phase_1 = ef.phase_precedente(cursor, u["club_id"], e["saison"], e["phase"], BUDGET)
        joueurs = _joueurs(cursor, u["club_id"], points=True)
        dispos = _dispos(cursor, u["club_id"], e["saison"], e["phase"])
        vals = champ.regles(cursor, u["club_id"])
    finally:
        conn.close()
    r = ctx.rencontres[r["id"]]
    avant, ailleurs = champ.anterieures(ctx, r, jour), champ.deja_alignes(ctx, r)
    habituelles = prevision.equipes_habituelles(ctx, e["championnat"], champ.participations(ctx, jour), phase_1)
    liste = []
    for j in joueurs.values():
        if not j["actif"] or j["type_licence"] == "non_licencie":
            continue
        sienne = ctx.equipe_de(j["id"], e["championnat"])
        ps = sorted(avant.get(j["id"], []), key=lambda x: (x.journee, x.numero))
        d = dispos.get((j["id"], r["journee"]))
        deja = next((ctx.equipes[x["equipe_id"]]["nom"] for x in ailleurs.get(j["id"], [])
                     if x["journee"] == r["journee"]), None)
        liste.append({"joueur_id": j["id"], "prenom": j["prenom"], "nom": j["nom"], "points": j["points"],
                      "sexe": j["sexe"], "categorie": j["categorie"], "type_licence": j["type_licence"],
                      "equipe": {"id": sienne["id"], "numero": sienne["numero"], "nom": sienne["nom"]} if sienne else None,
                      "titulaire": bool(sienne and ctx.membres[sienne["id"]][j["id"]]), "habituelle": habituelles.get(j["id"]),
                      "dispo": d["statut"] if d else None, "commentaire": d["commentaire"] if d else None,
                      "libre": champ.libre(d, r), "voiture": bool(d and d["voiture"]),
                      "brule_en": champ.brule_en([x.numero for x in ps], vals("brulage")),
                      "equipes": champ.ouvertures(ctx, e["championnat"], j, ps, vals),
                      "matchs": [{"journee": x.journee, "numero": x.numero, "type": x.origine} for x in ps], "deja": deja,
                      **_statuts(j, e["saison"])})
    liste.sort(key=lambda x: (x["habituelle"] != e["numero"], not x["titulaire"], RANG_DISPO[x["dispo"]],
                              -(x["points"] or 0), x["nom"].lower(), x["prenom"].lower()))
    return {"joueurs": liste, "compo": [{"joueur_id": c["joueur_id"], "statut": c["statut"]} for c in ctx.compos[r["id"]]],
            "alertes": champ.controler(ctx, r, ctx.alignes(r["id"]), joueurs, vals, dispos, jour)}


@router.get("/rencontres/{rencontre_id}/suggestion")
def suggestion(rencontre_id: int, u: dict = Depends(utilisateur_courant)):
    """Composition proposée (rien n'est enregistré) et ses avertissements, avec les autres équipes de la journée : leurs
    compositions déjà faites sont gardées (prevision.py)."""
    jour = ent.aujourdhui()
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        r, e = _rencontre(cursor, rencontre_id, u["club_id"])
        _exiger_gere(u, e)
        ctx, _ = ef.contexte(cursor, u["club_id"], e["saison"], e["phase"], BUDGET)
        joueurs = _joueurs(cursor, u["club_id"], points=True)
        dispos = _dispos(cursor, u["club_id"], e["saison"], e["phase"])
        vals = champ.regles(cursor, u["club_id"])
        avant = ef.phase_precedente(cursor, u["club_id"], e["saison"], e["phase"], BUDGET)
    finally:
        conn.close()
    r = ctx.rencontres[r["id"]]
    choisis = prevision.proposer(ctx, r, joueurs, vals, dispos, jour, avant)
    return {"joueurs": choisis, "alertes": champ.controler(ctx, r, choisis, joueurs, vals, dispos, jour)}


@router.post("/rencontres/{rencontre_id}/controle")
def controler(rencontre_id: int, data: CompoModel, u: dict = Depends(utilisateur_courant)):
    """Avertissements d'une composition envisagée, sans rien enregistrer."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        r, e = _rencontre(cursor, rencontre_id, u["club_id"])
        _exiger_gere(u, e)
        return {"alertes": _controle(cursor, u, r, e, list(dict.fromkeys(data.joueurs)))}
    finally:
        conn.close()


@router.put("/rencontres/{rencontre_id}/composition")
def composer(rencontre_id: int, data: CompoModel, taches: BackgroundTasks, u: dict = Depends(utilisateur_courant)):
    """Brouillon, ou publication (publier, ou composition déjà publiée) : convocation des joueurs ajoutés, message aux
    joueurs retirés ; une réponse déjà donnée est gardée. Équipe exempte : la feuille envoyée, personne n'est convoqué."""
    if len(set(data.joueurs)) != len(data.joueurs):
        raise HTTPException(status_code=400, detail="Un joueur figure deux fois.")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        r, e = _rencontre(cursor, rencontre_id, u["club_id"])
        _exiger_gere(u, e)
        if r["statut"] == "jouee":
            raise HTTPException(status_code=409, detail="Rencontre jouée : la feuille se corrige avec le résultat.")
        if len(data.joueurs) > e["nb_joueurs"]:
            raise HTTPException(status_code=400, detail=f"{e['nb_joueurs']} joueurs au plus dans cette équipe.")
        joueurs = _joueurs(cursor, u["club_id"])
        _actifs(joueurs, data.joueurs)
        cursor.execute("SELECT joueur_id, statut, repondu_le FROM compositions WHERE rencontre_id = ?", (r["id"],))
        avant = {c["joueur_id"]: c for c in rows(cursor)}
        cursor.execute("DELETE FROM compositions WHERE rencontre_id = ?", (r["id"],))
        cursor.executemany("INSERT INTO compositions (rencontre_id, joueur_id, position, statut, repondu_le) "
                           "VALUES (?, ?, ?, ?, ?)",
                           [(r["id"], j, i + 1, avant[j]["statut"] if j in avant else "convoque",
                             avant[j]["repondu_le"] if j in avant else None) for i, j in enumerate(data.joueurs)])
        deja = bool(r["compo_publiee_le"])
        publier = data.publier or deja
        if publier and not deja:
            r["compo_publiee_le"] = push.horodatage()
            cursor.execute("UPDATE rencontres SET compo_publiee_le = ?, maj_le = ? WHERE id = ?",
                           (r["compo_publiee_le"], r["compo_publiee_le"], r["id"]))
        conn.commit()
        if publier and _a_venir(r) and r["issue"] != "exempt":
            lieu = "domicile" if r["domicile"] else "extérieur"
            ajoutes = [j for j in data.joueurs if not deja or j not in avant]
            retires = [j for j in avant if j not in data.joueurs and avant[j]["statut"] != "decline"] if deja else []
            _prevenir(taches, cursor, u, r, ajoutes, f"Convocation : {e['nom']}",
                      f"J{r['journee']} contre {r['adversaire']} ({lieu}), {_quand(r)}. Confirme dans l'app.")
            _prevenir(taches, cursor, u, r, retires, f"Composition modifiée : {e['nom']}",
                      f"J{r['journee']} contre {r['adversaire']} : plus dans la composition.")
        return {**_detail(cursor, u, r, e), "alertes": _controle(cursor, u, r, e, [j for j in data.joueurs
                if (avant.get(j) or {}).get("statut") != "decline"])}
    finally:
        conn.close()


@router.post("/rencontres/{rencontre_id}/reponse")
def repondre(rencontre_id: int, data: ReponseModel, taches: BackgroundTasks, u: dict = Depends(utilisateur_courant)):
    """Le convoqué (ou son parent) confirme ou décline ; un refus prévient le capitaine et le bureau."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        r, e = _rencontre(cursor, rencontre_id, u["club_id"])
        if not _gere(u, e) and data.joueur_id not in joueurs_rattaches(cursor, u["id"]):
            raise HTTPException(status_code=403, detail="Tu ne peux répondre que pour toi ou tes enfants rattachés.")
        if not r["compo_publiee_le"] or r["statut"] == "jouee":
            raise HTTPException(status_code=409, detail="Pas de convocation en cours pour cette rencontre.")
        cursor.execute("SELECT c.statut, j.prenom, j.nom FROM compositions c JOIN joueurs j ON j.id = c.joueur_id "
                       "WHERE c.rencontre_id = ? AND c.joueur_id = ?", (r["id"], data.joueur_id))
        c = one(cursor)
        if c is None:
            raise HTTPException(status_code=404, detail="Ce joueur n'est pas convoqué.")
        cursor.execute("UPDATE compositions SET statut = ?, repondu_le = ? WHERE rencontre_id = ? AND joueur_id = ?",
                       (data.statut, push.horodatage(), r["id"], data.joueur_id))
        conn.commit()
        if data.statut == "decline" and c["statut"] != "decline":
            comptes = {*qualites.comptes(cursor, u["club_id"], "bureau"), e["capitaine_id"]} - {None}
            push.notifier(taches, u["club_id"], "organisation", f"Refus : {e['nom']}",
                          f"{push.nom_court(c['prenom'], c['nom'])} ne pourra pas jouer la J{r['journee']} contre "
                          f"{r['adversaire']}.", f"/rencontre/{r['id']}", comptes=comptes, sauf=(u["id"],),
                          tag=f"rencontre-{r['id']}")
    finally:
        conn.close()
    return {"joueur_id": data.joueur_id, "statut": data.statut}


# ---------------------------------------------------------------------------
# Résultat et rang
# ---------------------------------------------------------------------------
@router.put("/rencontres/{rencontre_id}/resultat")
def saisir_resultat(rencontre_id: int, data: ResultatModel, u: dict = Depends(utilisateur_courant)):
    """Score (ou forfait, pénalité), compte rendu et, si elle diffère de la composition, la feuille de rencontre.
    Toutes les rencontres de la journée saisies : annonce « Résultats du week-end »."""
    if data.issue is None and (data.score_pour is None or data.score_contre is None):
        raise HTTPException(status_code=400, detail="Indique le score.")
    if data.joueurs is not None and len(set(data.joueurs)) != len(data.joueurs):
        raise HTTPException(status_code=400, detail="Un joueur figure deux fois.")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        r, e = _rencontre(cursor, rencontre_id, u["club_id"])
        _exiger_gere(u, e)
        if r["issue"] == "exempt":
            raise HTTPException(status_code=409, detail="Équipe exempte : pas de résultat (la feuille se saisit dans la "
                                                        "composition).")
        if data.issue not in ("forfait_pour", "forfait_contre") and r["date"] > ent.aujourdhui().isoformat():
            raise HTTPException(status_code=400, detail="La rencontre n'a pas encore eu lieu.")
        if data.joueurs is not None:
            if len(data.joueurs) > e["nb_joueurs"]:
                raise HTTPException(status_code=400, detail=f"{e['nb_joueurs']} joueurs au plus dans cette équipe.")
            _actifs(_joueurs(cursor, u["club_id"]), data.joueurs)
            cursor.execute("DELETE FROM compositions WHERE rencontre_id = ?", (r["id"],))
            cursor.executemany("INSERT INTO compositions (rencontre_id, joueur_id, position, statut) VALUES (?, ?, ?, "
                               "'confirme')", [(r["id"], j, i + 1) for i, j in enumerate(data.joueurs)])
        texte = (data.compte_rendu or "").strip() or None
        cursor.execute("UPDATE rencontres SET statut = 'jouee', issue = ?, score_pour = ?, score_contre = ?, "
                       "compte_rendu = ?, maj_le = ? WHERE id = ?",
                       (data.issue, data.score_pour, data.score_contre, texte, push.horodatage(), r["id"]))
        champ.annoncer_resultats(cursor, u["club_id"], e["saison"], e["phase"], r["journee"])
        conn.commit()
        r, e = _rencontre(cursor, rencontre_id, u["club_id"])
        return _detail(cursor, u, r, e)
    finally:
        conn.close()


@router.delete("/rencontres/{rencontre_id}/resultat")
def effacer_resultat(rencontre_id: int, u: dict = Depends(utilisateur_courant)):
    """Retour à « prévue » (erreur de saisie) ; l'annonce de la journée est mise à jour à la prochaine saisie."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        r, e = _rencontre(cursor, rencontre_id, u["club_id"])
        _exiger_gere(u, e)
        if r["statut"] != "jouee":
            raise HTTPException(status_code=409, detail="Pas de résultat à effacer.")
        cursor.execute("UPDATE rencontres SET statut = 'prevue', issue = NULL, score_pour = NULL, score_contre = NULL, "
                       "maj_le = ? WHERE id = ?", (push.horodatage(), r["id"]))
        conn.commit()
        r, e = _rencontre(cursor, rencontre_id, u["club_id"])
        return _detail(cursor, u, r, e)
    finally:
        conn.close()


@router.put("/equipes/{equipe_id}/rang")
def fixer_rang(equipe_id: int, data: RangModel, u: dict = Depends(utilisateur_courant)):
    """Classement de poule saisi à la main (en attendant les données FFTT)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        e = _equipe(cursor, equipe_id, u["club_id"])
        _exiger_gere(u, e)
        cursor.execute("UPDATE equipes SET rang = ?, maj_le = ? WHERE id = ?", (data.rang, push.horodatage(), equipe_id))
        conn.commit()
    finally:
        conn.close()
    return {"id": equipe_id, "rang": data.rang}


# ---------------------------------------------------------------------------
# Gestion (bureau) : équipes, joueurs des équipes, rencontres
# ---------------------------------------------------------------------------
@router.post("/equipes")
def creer_equipe(data: EquipeModel, u: dict = Depends(exiger("bureau"))):
    s, p = _phase(data.saison, data.phase)
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        _capitaine_valide(cursor, data.capitaine_id, u["club_id"])
        cursor.execute("SELECT nom FROM club WHERE id = ?", (u["club_id"],))
        nom = data.nom or f"{(cursor.fetchone() or [''])[0] or 'Équipe'} {data.numero}"
        eid = insert(cursor, "INSERT INTO equipes (club_id, saison, phase, championnat, numero, nom, division, poule, "
                             "nb_joueurs, capitaine_id, maj_le) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     (u["club_id"], s, p, data.championnat, data.numero, nom, data.division, data.poule, data.nb_joueurs,
                      data.capitaine_id, push.horodatage()))
        conn.commit()
        e = _equipe(cursor, eid, u["club_id"])
        return _equipe_pub(e, noms_comptes(cursor, [e["capitaine_id"]]))
    except INTEGRITY_ERRORS:
        conn.rollback()
        raise HTTPException(status_code=409, detail="Ce numéro d'équipe existe déjà pour cette phase.") from None
    finally:
        conn.close()


@router.patch("/equipes/{equipe_id}")
def modifier_equipe(equipe_id: int, data: EquipeModif, u: dict = Depends(exiger("bureau"))):
    champs = data.model_dump(exclude_unset=True)
    for k in ("numero", "nb_joueurs", "nom"):
        if k in champs and champs[k] is None:
            del champs[k]
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        e = _equipe(cursor, equipe_id, u["club_id"])
        if "capitaine_id" in champs:
            _capitaine_valide(cursor, champs["capitaine_id"], u["club_id"])
        if champs:
            champs["maj_le"] = push.horodatage()
            cursor.execute(f"UPDATE equipes SET {', '.join(f'{k} = ?' for k in champs)} WHERE id = ?",
                           (*champs.values(), equipe_id))
            conn.commit()
        e = _equipe(cursor, equipe_id, u["club_id"])
        return _equipe_pub(e, noms_comptes(cursor, [e["capitaine_id"]]))
    except INTEGRITY_ERRORS:
        conn.rollback()
        raise HTTPException(status_code=409, detail="Ce numéro d'équipe existe déjà pour cette phase.") from None
    finally:
        conn.close()


@router.delete("/equipes/{equipe_id}")
def supprimer_equipe(equipe_id: int, u: dict = Depends(exiger("bureau"))):
    """Seulement sans rencontre jouée (elles comptent pour le brûlage) ; ses rencontres prévues partent avec elle."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        _equipe(cursor, equipe_id, u["club_id"])
        cursor.execute("SELECT id, statut FROM rencontres WHERE equipe_id = ?", (equipe_id,))
        rs = rows(cursor)
        if any(r["statut"] == "jouee" for r in rs):
            raise HTTPException(status_code=409, detail="Équipe avec des rencontres jouées : gardée.")
        _effacer_rencontres(cursor, [r["id"] for r in rs])
        cursor.execute("DELETE FROM equipe_joueurs WHERE equipe_id = ?", (equipe_id,))
        cursor.execute("DELETE FROM equipes WHERE id = ?", (equipe_id,))
        conn.commit()
    finally:
        conn.close()
    return {"status": "supprimé"}


@router.put("/equipes/{equipe_id}/joueurs")
def fixer_effectif(equipe_id: int, data: MembresModel, u: dict = Depends(exiger("bureau"))):
    """Effectif de l'équipe ; un joueur ajouté quitte son ancienne équipe de la phase (même championnat)."""
    ids = [m.joueur_id for m in data.joueurs]
    if len(set(ids)) != len(ids):
        raise HTTPException(status_code=400, detail="Un joueur figure deux fois.")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        e = _equipe(cursor, equipe_id, u["club_id"])
        _actifs(_joueurs(cursor, u["club_id"]), ids)
        if ids:
            cursor.execute(f"DELETE FROM equipe_joueurs WHERE joueur_id IN ({', '.join('?' * len(ids))}) AND equipe_id IN "
                           "(SELECT id FROM equipes WHERE club_id = ? AND saison = ? AND phase = ? AND championnat = ?)",
                           (*ids, u["club_id"], e["saison"], e["phase"], e["championnat"]))
        cursor.execute("DELETE FROM equipe_joueurs WHERE equipe_id = ?", (equipe_id,))
        cursor.executemany("INSERT INTO equipe_joueurs (equipe_id, joueur_id, titulaire) VALUES (?, ?, ?)",
                           [(equipe_id, m.joueur_id, int(m.titulaire)) for m in data.joueurs])
        conn.commit()
    finally:
        conn.close()
    return {"id": equipe_id, "joueurs": [{"joueur_id": m.joueur_id, "titulaire": m.titulaire} for m in data.joueurs]}


@router.post("/championnat/copie")
def copier_phase(data: CopieModel, u: dict = Depends(exiger("bureau"))):
    """Équipes de la phase précédente (numéros, divisions, capitaines, effectifs) recopiées dans une phase vide."""
    s, p = _phase(data.saison, data.phase)
    a = int(s[:4])
    source = (s, 1) if p == 2 else (f"{a - 1}-{a}", 2)
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT COUNT(*) FROM equipes WHERE club_id = ? AND saison = ? AND phase = ?", (u["club_id"], s, p))
        if cursor.fetchone()[0]:
            raise HTTPException(status_code=409, detail="Cette phase a déjà des équipes.")
        cursor.execute("SELECT * FROM equipes WHERE club_id = ? AND saison = ? AND phase = ?", (u["club_id"], *source))
        anciennes = rows(cursor)
        for e in anciennes:
            eid = insert(cursor, "INSERT INTO equipes (club_id, saison, phase, championnat, numero, nom, division, poule, "
                                 "nb_joueurs, capitaine_id, maj_le) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (u["club_id"], s, p, e["championnat"], e["numero"], e["nom"], e["division"], e["poule"],
                          e["nb_joueurs"], e["capitaine_id"], push.horodatage()))
            cursor.execute("INSERT INTO equipe_joueurs (equipe_id, joueur_id, titulaire) SELECT ?, ej.joueur_id, "
                           "ej.titulaire FROM equipe_joueurs ej JOIN joueurs j ON j.id = ej.joueur_id "
                           "WHERE ej.equipe_id = ? AND j.actif = 1", (eid, e["id"]))
        conn.commit()
    finally:
        conn.close()
    return {"saison": s, "phase": p, "equipes": len(anciennes)}


def _officiels_fftt(cursor, club_id: int) -> List[dict]:
    """Grades d'arbitre et de juge-arbitre des licenciés actifs, d'après la FFTT (usages internes seulement)."""
    if not smartping.interne():
        return []
    par_licence, _ = smartping.officiels(cursor, club_id)
    cursor.execute("SELECT id, licence, prenom, nom FROM joueurs WHERE club_id = ? AND actif = 1 AND licence IS NOT NULL",
                   (club_id,))
    res = []
    for j in rows(cursor):
        o = par_licence.get(cle_licence(j["licence"]))
        for g in ((o or {}).get("interne") or {}).get("grades", []):
            res.append({"id": None, "joueur_id": j["id"], "grade": g, "prenom": j["prenom"], "nom": j["nom"], "fftt": True})
    return res


def _valider_ja(cursor, joueur_id: Optional[int], club_id: int):
    if joueur_id is None:
        return
    if any(o["joueur_id"] == joueur_id and o["grade"].startswith("JA") for o in _officiels_fftt(cursor, club_id)):
        return
    cursor.execute("SELECT 1 FROM officiels WHERE joueur_id = ? AND grade LIKE 'JA%'", (joueur_id,))
    if not cursor.fetchone():
        raise HTTPException(status_code=400, detail="Ce joueur n'est pas juge-arbitre du club (liste des officiels).")


@router.post("/rencontres")
def creer_rencontre(data: RencontreModel, u: dict = Depends(exiger("bureau"))):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        e = _equipe(cursor, data.equipe_id, u["club_id"])
        exempt = data.exempt or cle(data.adversaire) == "exempt"
        rid = insert(cursor, "INSERT INTO rencontres (club_id, equipe_id, journee, date, heure, domicile, adversaire, lieu, "
                             "adresse, issue, maj_le) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     (u["club_id"], e["id"], data.journee, data.date.isoformat(), data.heure, int(data.domicile),
                      data.adversaire, data.lieu, data.adresse, "exempt" if exempt else None, push.horodatage()))
        conn.commit()
        r, e = _rencontre(cursor, rid, u["club_id"])
        return _detail(cursor, u, r, e)
    except INTEGRITY_ERRORS:
        conn.rollback()
        raise HTTPException(status_code=409, detail="Cette journée existe déjà pour cette équipe.") from None
    finally:
        conn.close()


@router.patch("/rencontres/{rencontre_id}")
def modifier_rencontre(rencontre_id: int, data: RencontreModif, taches: BackgroundTasks,
                       u: dict = Depends(utilisateur_courant)):
    """Bureau : tout ; capitaine : date, heure, lieu, adresse, report. Composition publiée : les convoqués sont
    prévenus d'un changement de date, d'heure, de lieu ou d'un report (prevenir)."""
    champs = data.model_dump(exclude_unset=True)
    prevenir = champs.pop("prevenir", True)
    for k in ("journee", "date", "domicile", "adversaire", "statut"):
        if k in champs and champs[k] is None:
            del champs[k]
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        r, e = _rencontre(cursor, rencontre_id, u["club_id"])
        _exiger_gere(u, e)
        if not a_le_role(u, "bureau") and set(champs) - {"date", "heure", "lieu", "adresse", "statut"}:
            raise HTTPException(status_code=403, detail="Action réservée : bureau.")
        if r["statut"] == "jouee" and set(champs) - {"juge_arbitre_id", "lieu", "adresse"}:
            raise HTTPException(status_code=409, detail="Rencontre jouée : efface d'abord le résultat.")
        if "juge_arbitre_id" in champs:
            _valider_ja(cursor, champs["juge_arbitre_id"], u["club_id"])
        if "date" in champs:
            champs["date"] = champs["date"].isoformat()
        if "domicile" in champs:
            champs["domicile"] = int(champs["domicile"])
        if "adversaire" in champs and cle(champs["adversaire"]) == "exempt":
            champs["issue"] = "exempt"
        elif "adversaire" in champs and r["issue"] == "exempt":
            champs["issue"] = None
        change = {k for k in ("date", "heure", "lieu", "adresse", "statut") if k in champs and champs[k] != r[k]}
        if champs:
            champs["maj_le"] = push.horodatage()
            cursor.execute(f"UPDATE rencontres SET {', '.join(f'{k} = ?' for k in champs)} WHERE id = ?",
                           (*champs.values(), r["id"]))
            conn.commit()
        apres, e = _rencontre(cursor, rencontre_id, u["club_id"])
        if prevenir and change and apres["compo_publiee_le"] and (_a_venir(r) or _a_venir(apres)):
            cursor.execute("SELECT joueur_id FROM compositions WHERE rencontre_id = ? AND statut <> 'decline'", (r["id"],))
            alignes = [x[0] for x in cursor.fetchall()]
            if apres["statut"] == "reportee":
                _prevenir(taches, cursor, u, apres, alignes, f"Rencontre reportée : {e['nom']}",
                          f"J{apres['journee']} contre {apres['adversaire']} : nouvelle date à venir.")
            else:
                _prevenir(taches, cursor, u, apres, alignes, f"Rencontre modifiée : {e['nom']}",
                          f"J{apres['journee']} contre {apres['adversaire']}, {_quand(apres)}"
                          + (f", {apres['lieu']}" if apres["lieu"] else "") + ".")
        return _detail(cursor, u, apres, e)
    except INTEGRITY_ERRORS:
        conn.rollback()
        raise HTTPException(status_code=409, detail="Cette journée existe déjà pour cette équipe.") from None
    finally:
        conn.close()


@router.delete("/rencontres/{rencontre_id}")
def supprimer_rencontre(rencontre_id: int, u: dict = Depends(exiger("bureau"))):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        r, _ = _rencontre(cursor, rencontre_id, u["club_id"])
        if r["statut"] == "jouee":
            raise HTTPException(status_code=409, detail="Rencontre jouée : gardée (elle compte pour le brûlage).")
        _effacer_rencontres(cursor, [r["id"]])
        conn.commit()
    finally:
        conn.close()
    return {"status": "supprimé"}


@router.post(CHEMIN_CALENDRIER)
def importer_calendrier(fichier: UploadFile = File(...), saison: Optional[str] = Query(None, pattern=SAISON),
                        phase: Optional[int] = Query(None, ge=1, le=2), simulation: bool = True,
                        u: dict = Depends(exiger("bureau"))):
    """Calendrier d'une phase (CSV ou Excel, une ligne par rencontre) : aperçu, puis application. Les équipes
    existent déjà (numéro) ; une rencontre est retrouvée par équipe et journée ; une rencontre jouée n'est pas modifiée."""
    s, p = _phase(saison, phase)
    try:
        lignes, erreurs = champ.lire_fichier(fichier.file.read(MAX_OCTETS + 1))
    except FichierInvalide as e:
        raise HTTPException(status_code=e.statut, detail=e.motif) from None
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        ctx = champ.Contexte(cursor, u["club_id"], s, p)
        par_numero = defaultdict(list)
        for e in ctx.equipes.values():
            par_numero[e["numero"]].append(e)
        nouvelles, modifiees, inchangees, vues = [], [], 0, set()
        for ligne in lignes:
            candidates = [e for e in par_numero[ligne.equipe] if ligne.championnat in (None, e["championnat"])]
            if len(candidates) != 1:
                erreurs.append({"ligne": ligne.ligne, "motif": "équipe inconnue pour cette phase" if not candidates
                                else "deux championnats : ajoute la colonne championnat"})
                continue
            e = candidates[0]
            if (e["id"], ligne.journee) in vues:
                erreurs.append({"ligne": ligne.ligne, "motif": "journée en double pour cette équipe"})
                continue
            vues.add((e["id"], ligne.journee))
            valeurs = {"date": ligne.date, "heure": ligne.heure, "domicile": int(ligne.domicile),
                       "adversaire": ligne.adversaire, "lieu": ligne.lieu, "adresse": ligne.adresse,
                       "issue": "exempt" if cle(ligne.adversaire) == "exempt" else None}
            item = {"ligne": ligne.ligne, "equipe": e["nom"], "journee": ligne.journee, **valeurs,
                    "domicile": ligne.domicile}
            x = ctx.par_journee.get((e["id"], ligne.journee))
            if x is None:
                nouvelles.append((e, ligne.journee, valeurs, item))
            elif x["statut"] == "jouee":
                erreurs.append({"ligne": ligne.ligne, "motif": "rencontre déjà jouée : inchangée"})
            elif any(x[k] != v for k, v in valeurs.items()):
                modifiees.append((x, valeurs, item))
            else:
                inchangees += 1
        if not simulation:
            maj = push.horodatage()
            for e, journee, v, _ in nouvelles:
                cursor.execute("INSERT INTO rencontres (club_id, equipe_id, journee, date, heure, domicile, adversaire, "
                               "lieu, adresse, issue, maj_le) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                               (u["club_id"], e["id"], journee, v["date"], v["heure"], v["domicile"], v["adversaire"],
                                v["lieu"], v["adresse"], v["issue"], maj))
            for x, v, _ in modifiees:
                cursor.execute("UPDATE rencontres SET date = ?, heure = ?, domicile = ?, adversaire = ?, lieu = ?, "
                               "adresse = ?, issue = ?, maj_le = ? WHERE id = ?",
                               (v["date"], v["heure"], v["domicile"], v["adversaire"], v["lieu"], v["adresse"],
                                v["issue"], maj, x["id"]))
            conn.commit()
    finally:
        conn.close()
    return {"simulation": simulation, "saison": s, "phase": p, "nouvelles": [n[3] for n in nouvelles],
            "modifiees": [m[2] for m in modifiees], "inchangees": inchangees,
            "erreurs": sorted(erreurs, key=lambda x: x["ligne"])}


@router.post("/championnat/fftt")
def synchroniser_fftt(taches: BackgroundTasks, simulation: bool = True, u: dict = Depends(exiger("bureau"))):
    """Équipes et calendrier de la saison d'après la FFTT (equipes_fftt.synchroniser) : aperçu, puis application ; la
    tâche quotidienne fait de même chaque soir. Convoqués prévenus d'un changement de date ou d'heure ; capitaines et bureau,
    des rencontres ajoutées ou déplacées."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        try:
            res = ef.synchroniser(cursor, u["club_id"], not simulation)
        except smartping.Indisponible as e:
            conn.rollback()
            raise HTTPException(status_code=503, detail=str(e)) from None
        if not simulation:
            conn.commit()
            for comptes, titre, corps, rid in ef.prevenir(cursor, u["club_id"], res["changees"]):
                push.notifier(taches, u["club_id"], "championnat", titre, corps, f"/rencontre/{rid}", comptes=comptes,
                              sauf=(u["id"],), tag=f"rencontre-{rid}")
            for a in ef.avis_calendrier(cursor, u["club_id"], res):
                push.notifier(taches, u["club_id"], "organisation", a.titre, a.corps, a.lien, comptes=a.comptes,
                              sauf=(u["id"],), tag=a.tag)
    finally:
        conn.close()
    return {"simulation": simulation, **{k: v for k, v in res.items() if k not in ("changees", "deplacees")}}


# ---------------------------------------------------------------------------
# Règles, statuts des joueurs, officiels
# ---------------------------------------------------------------------------
@router.get("/championnat/regles")
def lire_regles(u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT code, division, valeur FROM regles WHERE club_id = ? ORDER BY division", (u["club_id"],))
        lignes = rows(cursor)
    finally:
        conn.close()
    vals = champ.Regles((x["code"], x["division"], x["valeur"]) for x in lignes)
    return [{"code": r.code, "libelle": r.libelle, "article": r.article, "nombre": r.nombre, "defaut": r.defaut,
             **({"divisions": [{"division": x["division"], "valeur": x["valeur"]} for x in lignes if x["code"] == r.code]}
                if r.par_division else {"valeur": vals(r.code)})} for r in champ.REGLES]


@router.put("/championnat/regles")
def fixer_regle(data: RegleModel, u: dict = Depends(exiger("bureau"))):
    """Valeur d'une règle ; règles par division (points minimum ou maximum) : une ligne par division."""
    r = champ.PAR_CODE.get(data.code)
    if r is None:
        raise HTTPException(status_code=404, detail="Règle inconnue.")
    division = data.division or ""
    if r.par_division and not division:
        raise HTTPException(status_code=400, detail="Indique la division (ex. D4).")
    if not r.par_division:
        division = ""
        if not r.nombre and data.valeur not in (0, 1):
            raise HTTPException(status_code=400, detail="Valeur 1 (active) ou 0 (coupée).")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("DELETE FROM regles WHERE club_id = ? AND code = ?" + (" AND division = ?" if division else ""),
                       (u["club_id"], data.code, *((division,) if division else ())))
        if r.par_division:
            cursor.execute("SELECT division FROM regles WHERE club_id = ? AND code = ?", (u["club_id"], data.code))
            for (d,) in cursor.fetchall():
                if cle(d) == cle(division):
                    cursor.execute("DELETE FROM regles WHERE club_id = ? AND code = ? AND division = ?",
                                   (u["club_id"], data.code, d))
        cursor.execute("INSERT INTO regles (club_id, code, division, valeur) VALUES (?, ?, ?, ?)",
                       (u["club_id"], data.code, division, data.valeur))
        conn.commit()
    finally:
        conn.close()
    return {"code": data.code, "division": division, "valeur": data.valeur}


@router.delete("/championnat/regles")
def effacer_regle(code: str = Query(max_length=40), division: str = Query("", max_length=60),
                  u: dict = Depends(exiger("bureau"))):
    """Ligne d'une division retirée ; règle générale : retour à la valeur FFTT."""
    if code not in champ.PAR_CODE:
        raise HTTPException(status_code=404, detail="Règle inconnue.")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT division FROM regles WHERE club_id = ? AND code = ?", (u["club_id"], code))
        for (d,) in cursor.fetchall():
            if cle(d) == cle(division):
                cursor.execute("DELETE FROM regles WHERE club_id = ? AND code = ? AND division = ?", (u["club_id"], code, d))
        conn.commit()
    finally:
        conn.close()
    return {"status": "effacé"}


@router.get("/championnat/comptes")
def comptes_actifs(u: dict = Depends(exiger("bureau"))):
    """Comptes actifs du club (prénom, nom), pour désigner les capitaines."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT id, prenom, nom FROM utilisateurs WHERE club_id = ? AND actif = 1 "
                       "ORDER BY LOWER(nom), LOWER(prenom), id", (u["club_id"],))
        return rows(cursor)
    finally:
        conn.close()


@router.get("/championnat/joueurs")
def lire_statuts(u: dict = Depends(exiger("bureau"))):
    """Licenciés actifs avec leurs statuts de la saison (étranger au sens de RG II.609, muté, mutation exceptionnelle) ;
    fftt : étranger et muté tenus par la FFTT (usages internes)."""
    s, _ = champ.phase_courante()
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        joueurs = _joueurs(cursor, u["club_id"], points=True)
    finally:
        conn.close()
    fftt_ = smartping.interne()
    liste = [{"joueur_id": j["id"], "prenom": j["prenom"], "nom": j["nom"], "points": j["points"], **_statuts(j, s),
              "fftt": fftt_} for j in joueurs.values() if j["actif"] and j["type_licence"] != "non_licencie"]
    return sorted(liste, key=lambda x: (x["nom"].lower(), x["prenom"].lower(), x["joueur_id"]))


@router.patch("/championnat/joueurs/{joueur_id}")
def modifier_statut(joueur_id: int, data: StatutModel, u: dict = Depends(exiger("bureau"))):
    """Muté : pour la saison en cours seulement. Aucune nationalité n'est enregistrée."""
    s, _ = champ.phase_courante()
    champs = data.model_dump(exclude_unset=True)
    if smartping.interne() and (champs.get("etranger") is not None or champs.get("mute") is not None):
        raise HTTPException(status_code=409, detail=TENU_FFTT)
    valeurs = {}
    if champs.get("etranger") is not None:
        valeurs["etranger"] = int(champs["etranger"])
    if champs.get("mute") is not None:
        valeurs["mute_saison"] = s if champs["mute"] else None
    if champs.get("mutation_exceptionnelle") is not None:
        valeurs["mutation_exceptionnelle"] = int(champs["mutation_exceptionnelle"])
    if "club_quitte" in champs:
        valeurs["club_quitte"] = champs["club_quitte"]
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        joueurs = _joueurs(cursor, u["club_id"])
        if joueur_id not in joueurs:
            raise HTTPException(status_code=404, detail=INTROUVABLE)
        if valeurs:
            cursor.execute(f"UPDATE joueurs SET {', '.join(f'{k} = ?' for k in valeurs)} WHERE id = ?",
                           (*valeurs.values(), joueur_id))
            conn.commit()
        j = _joueurs(cursor, u["club_id"], points=True)[joueur_id]
    finally:
        conn.close()
    return {"joueur_id": joueur_id, **_statuts(j, s)}


@router.get("/officiels")
def lire_officiels(u: dict = Depends(exiger("bureau"))):
    """Réservée au bureau : usage interne des grades déclaré à la FFTT (dossier de demande, §6)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT o.id, o.joueur_id, o.grade, j.prenom, j.nom FROM officiels o JOIN joueurs j "
                       "ON j.id = o.joueur_id WHERE o.club_id = ? AND j.actif = 1", (u["club_id"],))
        saisis = [{**o, "fftt": False} for o in rows(cursor)]
        fftt_ = _officiels_fftt(cursor, u["club_id"])
    finally:
        conn.close()
    vus = {(o["joueur_id"], o["grade"]) for o in fftt_}
    liste = fftt_ + [o for o in saisis if (o["joueur_id"], o["grade"]) not in vus]
    return sorted(liste, key=lambda o: (o["grade"], o["nom"].lower(), o["prenom"].lower(), o["joueur_id"]))


@router.post("/officiels")
def ajouter_officiel(data: OfficielModel, u: dict = Depends(exiger("bureau"))):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        _actifs(_joueurs(cursor, u["club_id"]), [data.joueur_id])
        oid = insert(cursor, "INSERT INTO officiels (club_id, joueur_id, grade) VALUES (?, ?, ?)",
                     (u["club_id"], data.joueur_id, data.grade))
        conn.commit()
    except INTEGRITY_ERRORS:
        conn.rollback()
        raise HTTPException(status_code=409, detail="Déjà dans la liste avec ce grade.") from None
    finally:
        conn.close()
    return {"id": oid, "joueur_id": data.joueur_id, "grade": data.grade}


@router.delete("/officiels/{officiel_id}")
def retirer_officiel(officiel_id: int, u: dict = Depends(exiger("bureau"))):
    """Sans autre grade de JA, le joueur n'est plus désigné sur les rencontres à venir."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT joueur_id FROM officiels WHERE id = ? AND club_id = ?", (officiel_id, u["club_id"]))
        o = one(cursor)
        if o is None:
            raise HTTPException(status_code=404, detail="Officiel introuvable.")
        cursor.execute("DELETE FROM officiels WHERE id = ?", (officiel_id,))
        cursor.execute("SELECT 1 FROM officiels WHERE joueur_id = ? AND grade LIKE 'JA%'", (o["joueur_id"],))
        if not cursor.fetchone():
            cursor.execute("UPDATE rencontres SET juge_arbitre_id = NULL WHERE juge_arbitre_id = ? AND statut <> 'jouee'",
                           (o["joueur_id"],))
        conn.commit()
    finally:
        conn.close()
    return {"status": "retiré"}


# ---------------------------------------------------------------------------
# Covoiturage
# ---------------------------------------------------------------------------
def _covoiturage(cursor, covoiturage_id: int, u: dict) -> Tuple[dict, dict, dict]:
    cursor.execute("SELECT * FROM covoiturages WHERE id = ?", (covoiturage_id,))
    c = one(cursor)
    if c is None:
        raise HTTPException(status_code=404, detail="Covoiturage introuvable.")
    r, e = _rencontre(cursor, c["rencontre_id"], u["club_id"])
    return c, r, e


def _ouvert(cursor, u: dict, r: dict, e: dict):
    """Rencontre à venir dont la composition est publiée, et compte concerné (convoqué, parent, capitaine, bureau)."""
    if not _a_venir(r):
        raise HTTPException(status_code=409, detail="Rencontre passée ou déjà jouée.")
    if not _detail(cursor, u, r, e)["covoiturage"]:
        raise HTTPException(status_code=403, detail="Covoiturage réservé aux convoqués, à leurs parents et au capitaine.")


@router.post("/rencontres/{rencontre_id}/covoiturages")
def proposer_covoiturage(rencontre_id: int, data: CovoitModel, u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        r, e = _rencontre(cursor, rencontre_id, u["club_id"])
        _ouvert(cursor, u, r, e)
        cursor.execute("SELECT 1 FROM covoiturages WHERE rencontre_id = ? AND conducteur_id = ?", (r["id"], u["id"]))
        if cursor.fetchone():
            raise HTTPException(status_code=409, detail="Tu proposes déjà une voiture pour cette rencontre.")
        insert(cursor, "INSERT INTO covoiturages (rencontre_id, conducteur_id, places, depart_lieu, depart_heure, "
                       "commentaire, cree_le) VALUES (?, ?, ?, ?, ?, ?, ?)",
               (r["id"], u["id"], data.places, data.depart_lieu, data.depart_heure, data.commentaire, push.horodatage()))
        conn.commit()
        return _detail(cursor, u, r, e)
    finally:
        conn.close()


@router.patch("/covoiturages/{covoiturage_id}")
def modifier_covoiturage(covoiturage_id: int, data: CovoitModif, u: dict = Depends(utilisateur_courant)):
    champs = data.model_dump(exclude_unset=True)
    if "places" in champs and champs["places"] is None:
        del champs["places"]
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        c, r, e = _covoiturage(cursor, covoiturage_id, u)
        if c["conducteur_id"] != u["id"]:
            raise HTTPException(status_code=403, detail="Action réservée : conducteur.")
        cursor.execute("SELECT COUNT(*) FROM passagers WHERE covoiturage_id = ?", (c["id"],))
        if champs.get("places") is not None and champs["places"] < cursor.fetchone()[0]:
            raise HTTPException(status_code=400, detail="Moins de places que de passagers inscrits.")
        if champs:
            cursor.execute(f"UPDATE covoiturages SET {', '.join(f'{k} = ?' for k in champs)} WHERE id = ?",
                           (*champs.values(), c["id"]))
            conn.commit()
        return _detail(cursor, u, r, e)
    finally:
        conn.close()


@router.delete("/covoiturages/{covoiturage_id}")
def retirer_covoiturage(covoiturage_id: int, u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        c, r, e = _covoiturage(cursor, covoiturage_id, u)
        if c["conducteur_id"] != u["id"] and not _gere(u, e):
            raise HTTPException(status_code=403, detail="Action réservée : conducteur, capitaine ou bureau.")
        cursor.execute("DELETE FROM passagers WHERE covoiturage_id = ?", (c["id"],))
        cursor.execute("DELETE FROM covoiturages WHERE id = ?", (c["id"],))
        conn.commit()
        return _detail(cursor, u, r, e)
    finally:
        conn.close()


@router.post("/covoiturages/{covoiturage_id}/passagers")
def monter(covoiturage_id: int, data: PassagerModel, u: dict = Depends(utilisateur_courant)):
    """Soi ou son enfant (le conducteur, le capitaine et le bureau : tout convoqué) ; une seule voiture par joueur."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        c, r, e = _covoiturage(cursor, covoiturage_id, u)
        _ouvert(cursor, u, r, e)
        if data.joueur_id not in joueurs_rattaches(cursor, u["id"]) and c["conducteur_id"] != u["id"] and not _gere(u, e):
            raise HTTPException(status_code=403, detail="Tu ne peux inscrire que toi ou tes enfants rattachés.")
        _actifs(_joueurs(cursor, u["club_id"]), [data.joueur_id])
        cursor.execute("SELECT p.covoiturage_id FROM passagers p JOIN covoiturages c ON c.id = p.covoiturage_id "
                       "WHERE c.rencontre_id = ? AND p.joueur_id = ?", (r["id"], data.joueur_id))
        if cursor.fetchone():
            raise HTTPException(status_code=409, detail="Déjà inscrit dans une voiture pour cette rencontre.")
        cursor.execute("SELECT COUNT(*) FROM passagers WHERE covoiturage_id = ?", (c["id"],))
        if cursor.fetchone()[0] >= c["places"]:
            raise HTTPException(status_code=409, detail="Plus de place dans cette voiture.")
        cursor.execute("INSERT INTO passagers (covoiturage_id, joueur_id, inscrit_par) VALUES (?, ?, ?)",
                       (c["id"], data.joueur_id, u["id"]))
        conn.commit()
        return _detail(cursor, u, r, e)
    finally:
        conn.close()


@router.delete("/covoiturages/{covoiturage_id}/passagers/{joueur_id}")
def descendre(covoiturage_id: int, joueur_id: int, u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        c, r, e = _covoiturage(cursor, covoiturage_id, u)
        if joueur_id not in joueurs_rattaches(cursor, u["id"]) and c["conducteur_id"] != u["id"] and not _gere(u, e):
            raise HTTPException(status_code=403, detail="Tu ne peux retirer que toi ou tes enfants rattachés.")
        cursor.execute("DELETE FROM passagers WHERE covoiturage_id = ? AND joueur_id = ?", (c["id"], joueur_id))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Passager introuvable.")
        conn.commit()
        return _detail(cursor, u, r, e)
    finally:
        conn.close()
