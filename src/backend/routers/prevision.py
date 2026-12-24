"""Préparer les journées du championnat (lot 15) : tableau des disponibilités, relance des joueurs sans réponse et prévision
des équipes pour toutes les rencontres à venir. Réservé aux capitaines de la phase et au bureau.

La prévision (prevision.py) n'enregistre rien : ses compositions deviennent des brouillons sur demande, chacun pour les
équipes qu'il gère, et personne n'est convoqué avant leur publication.
"""
import datetime as dt
from collections import Counter, defaultdict
from typing import Annotated, Dict, List, Literal, Optional, Tuple

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, Field, StringConstraints

import championnat as champ
import doubles
import entrainements as ent
import equipes_fftt as ef
import prevision
import push
from database import get_db_connection, rows
from routers.championnat import (BUDGET, SAISON, Phase, _a_venir, _actifs, _creneaux, _dispo_json, _dispos, _equipe_pub,
                                 _exiger_gere, _faites, _gere, _joueurs, _peut, _phase, _phase_a_jouer, _prepare, _rencontre,
                                 _resume)
from routers.groupes import noms_comptes
from securite import utilisateur_courant

router = APIRouter(dependencies=[Depends(utilisateur_courant)])

RESERVE = "Page réservée aux capitaines et au bureau."
DEJA_DIT = (("incomplete", "alerte"), ("dispo", "info"), ("brulage", "info"))  # avertissements lisibles sur les lignes


class RelanceModel(BaseModel):
    saison: Annotated[str, StringConstraints(pattern=SAISON)]
    phase: Phase
    journee: int = Field(ge=1, le=30)


class CompoPrevue(BaseModel):
    rencontre_id: int
    joueurs: List[int] = Field(min_length=1, max_length=6)


class BrouillonsModel(BaseModel):
    compositions: List[CompoPrevue] = Field(min_length=1, max_length=80)


# ---------------------------------------------------------------------------
# Disponibilités de tous les joueurs
# ---------------------------------------------------------------------------
@router.get("/championnat/dispos")
def tableau_dispos(saison: Optional[str] = Query(None, pattern=SAISON), phase: Optional[int] = Query(None, ge=1, le=2),
                   u: dict = Depends(utilisateur_courant)):
    """Réponses de chaque joueur pour les journées de la phase, équipes où il peut encore jouer (peut). attendu : joueur d'une
    équipe, ou qui a joué dans la phase (ou la précédente) ; compte : lui ou un parent peut être relancé. places : joueurs
    qu'il faut pour toutes les rencontres de la journée ; relance : déjà envoyée aujourd'hui. Sans précision, la phase des
    prochaines rencontres."""
    jour = ent.aujourdhui()
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        s, p = _phase_a_jouer(cursor, u, saison, phase)
        if not _prepare(cursor, u, s, p):
            raise HTTPException(status_code=403, detail=RESERVE)
        ctx, _ = ef.contexte(cursor, u["club_id"], s, p, BUDGET)
        avant = ef.phase_precedente(cursor, u["club_id"], s, p, BUDGET)
        joueurs = _joueurs(cursor, u["club_id"], points=True)
        dispos = _dispos(cursor, u["club_id"], s, p)
        vals = champ.regles(cursor, u["club_id"])
        cursor.execute("SELECT DISTINCT joueur_id FROM utilisateur_joueurs WHERE statut = 'valide'")
        comptes = {r[0] for r in cursor.fetchall()}
        cursor.execute("SELECT cle FROM rappels WHERE cle LIKE ?", (f"relance:{u['club_id']}:{s}:{p}:%:{jour.isoformat()}",))
        relances = {int(r[0].split(":")[4]) for r in cursor.fetchall()}
    finally:
        conn.close()
    attendus, faites = prevision.concernes(ctx, jour, avant), _faites(ctx, jour)
    base = prevision.equipes_habituelles(ctx, "masculin", champ.participations(ctx, jour), avant)
    donnees = defaultdict(dict)
    for (j, k), d in dispos.items():
        donnees[j][k] = _dispo_json(d)
    liste = []
    for j, x in joueurs.items():
        if not x["actif"] or x["type_licence"] in ("loisir", "non_licencie") or not (j in attendus or j in donnees
                                                                                     or x["type_licence"] == "competition"):
            continue
        ps = faites[("masculin", j)]
        sienne = ctx.equipe_de(j, "masculin") or ctx.equipe_de(j, "feminin")
        liste.append({"joueur_id": j, "prenom": x["prenom"], "nom": x["nom"], "points": x["points"],
                      "equipe": base.get(j) if sienne is None or sienne["championnat"] == "masculin" else None,
                      "feminin": bool(sienne and sienne["championnat"] == "feminin"),
                      "attendu": j in attendus, "compte": j in comptes,
                      "peut": _peut(ctx, "masculin", x, ps, vals),
                      "dispos": {str(k): d for k, d in sorted(donnees[j].items())}})
    liste.sort(key=lambda x: (x["equipe"] or 99, -(x["points"] or 0), x["nom"].lower(), x["prenom"].lower()))
    places, creneaux = _places(ctx), _creneaux(ctx)
    return {"saison": s, "phase": p, "joueurs": liste,
            "journees": [{"journee": k, "date": d, "passee": d < jour.isoformat(), "creneaux": creneaux.get(k, []),
                          "places": places[k], "relance": k in relances} for k, d in ctx.journees().items()]}


def _places(ctx: champ.Contexte) -> Counter:
    """Joueurs qu'il faut à chaque journée, toutes équipes ensemble."""
    res: Counter = Counter()
    for r in ctx.rencontres.values():
        if r["issue"] not in champ.ISSUES:
            res[r["journee"]] += ctx.equipes[r["equipe_id"]]["nb_joueurs"]
    return res


@router.post("/championnat/dispos/relance")
def relancer(data: RelanceModel, taches: BackgroundTasks, u: dict = Depends(utilisateur_courant)):
    """Notification à ceux qui n'ont pas répondu pour une journée à venir : une fois par jour et par journée, tous capitaines
    confondus. sans_compte : joueurs à prévenir autrement."""
    _phase(data.saison, data.phase)
    jour = ent.aujourdhui()
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        if not _prepare(cursor, u, data.saison, data.phase):
            raise HTTPException(status_code=403, detail=RESERVE)
        premiere = champ.Contexte(cursor, u["club_id"], data.saison, data.phase).journees().get(data.journee)
        if premiere is None or premiere < jour.isoformat():
            raise HTTPException(status_code=409, detail="Pas de rencontre à venir pour cette journée.")
        ids = prevision.sans_reponse(cursor, u["club_id"], data.saison, data.phase, data.journee, jour, BUDGET)
        if not ids:
            raise HTTPException(status_code=409, detail="Tout le monde a répondu.")
        comptes = champ.comptes_de(cursor, ids)
        cursor.execute(f"SELECT COUNT(DISTINCT joueur_id) FROM utilisateur_joueurs WHERE statut = 'valide' AND joueur_id IN "
                       f"({', '.join('?' * len(ids))})", tuple(ids))
        joints = cursor.fetchone()[0]
        if comptes and not champ._marquer(cursor, f"relance:{u['club_id']}:{data.saison}:{data.phase}:{data.journee}:"
                                                  f"{jour.isoformat()}"):
            raise HTTPException(status_code=409, detail="Déjà relancés aujourd'hui pour cette journée.")
        conn.commit()
    finally:
        conn.close()
    if comptes:
        quand = push.quand(dt.date.fromisoformat(premiere))
        push.notifier(taches, u["club_id"], "championnat", f"Dispo pour la J{data.journee} ?",
                      f"Les capitaines préparent les équipes ({quand}) : réponds dans l'app.",
                      "/dispos", comptes=comptes, sauf=(), tag=f"dispos-{data.journee}")
    return {"relances": joints, "sans_compte": len(ids) - joints}


# ---------------------------------------------------------------------------
# Prévision des équipes
# ---------------------------------------------------------------------------
def _choisir_phase(cursor, u: dict, saison: Optional[str], phase: Optional[int], jour: dt.date) -> Tuple[champ.Contexte, int]:
    """Contexte de la phase demandée ; sinon de la phase en cours ou, quand elle est finie, de la suivante si ses équipes
    existent. Renvoie aussi le nombre de rencontres à prévoir."""
    demandes = [_phase(saison, phase)]
    if saison is None and phase is None:
        demandes.append(champ.phase_suivante(*demandes[0]))
    choix = None
    for s, p in demandes:
        ctx, _ = ef.contexte(cursor, u["club_id"], s, p, BUDGET)
        a_faire = sum(1 for r in ctx.rencontres.values() if prevision.a_prevoir(r, jour))
        if a_faire or choix is None or ctx.equipes:
            choix = (ctx, a_faire)
        if a_faire:
            break
    return choix


def phase_preparee(ctx: champ.Contexte) -> Tuple[str, int]:
    """Phase que préparent les équipes de départ, faute de rencontre à venir : la suivante si celle-ci s'est jouée."""
    jouee = any(r["statut"] == "jouee" for r in ctx.rencontres.values())
    return champ.phase_suivante(ctx.saison, ctx.phase) if jouee else (ctx.saison, ctx.phase)


@router.get("/championnat/prevision")
def prevoir(saison: Optional[str] = Query(None, pattern=SAISON), phase: Optional[int] = Query(None, ge=1, le=2),
            mode: Literal["equilibre", "niveau"] = "equilibre", garder: bool = True,
            u: dict = Depends(utilisateur_courant)):
    """Composition proposée pour chaque rencontre à venir de la phase, toutes équipes ensemble : disponibilités, brûlage d'une
    journée sur l'autre, équipes habituelles, niveau, temps de jeu (prevision.py). mode « niveau » : les plus forts d'abord ;
    garder : les brouillons des capitaines sont conservés (une composition publiée l'est toujours). Sans rencontre à venir,
    types donne les équipes de départ de la phase `types_pour`. Rien n'est enregistré."""
    jour = ent.aujourdhui()
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        ctx, a_faire = _choisir_phase(cursor, u, saison, phase, jour)
        s, p = ctx.saison, ctx.phase
        if not _prepare(cursor, u, s, p):
            raise HTTPException(status_code=403, detail=RESERVE)
        avant = ef.phase_precedente(cursor, u["club_id"], s, p, BUDGET)
        joueurs = _joueurs(cursor, u["club_id"], points=True)
        dispos = _dispos(cursor, u["club_id"], s, p)
        vals = champ.regles(cursor, u["club_id"])
        noms = noms_comptes(cursor, [e["capitaine_id"] for e in ctx.equipes.values()])
        d = doubles.du_club(cursor, u["club_id"])
    finally:
        conn.close()
    pv = prevision.prevoir(ctx, joueurs, vals, dispos, jour, mode, garder, avant)
    pour = phase_preparee(ctx)
    return {"saison": s, "phase": p, "mode": mode, "garder": garder, "seuil": vals("brulage"),
            "equipes": [{**_equipe_pub(e, noms), "gere": _gere(u, e)} for e in ctx.equipes.values()],
            "journees": _journees(pv, joueurs, vals, dispos, jour, u, d) if a_faire else [],
            "joueurs": _bilan_joueurs(ctx, pv, joueurs, vals, jour) if a_faire else [],
            "types": [] if a_faire else _types(ctx, joueurs, vals, jour, mode, avant, d),
            "types_pour": None if a_faire else {"saison": pour[0], "phase": pour[1]}}


def _fiche(joueurs: Dict[int, dict], j: int) -> dict:
    return {"joueur_id": j, **{k: joueurs[j][k] for k in ("prenom", "nom", "sexe", "points")}}


def _paires(joueurs: Dict[int, dict], js: List[int], d: doubles.Doubles, e: dict) -> List[List[int]]:
    return doubles.paires({j: joueurs[j]["points"] for j in js}, d, e)


def _journees(pv: prevision.Prevision, joueurs: Dict[int, dict], vals: champ.Regles, dispos: Dict[Tuple[int, int], dict],
              jour: dt.date, u: dict, d: doubles.Doubles) -> List[dict]:
    """Journées à venir : leurs rencontres, la composition proposée, ses avertissements et ses doubles conseillés (paires de
    joueurs). brule : équipe où cette rencontre brûle le joueur, s'il ne peut plus ensuite jouer dans la sienne."""
    ctx, seuil = pv.ctx, vals("brulage")
    parts = defaultdict(list)
    for x in champ.participations(ctx, jour):
        parts[(x.championnat, x.joueur_id)].append(x)

    def ligne(j: int, r: dict, e: dict) -> dict:
        b = pv.base[e["championnat"]].get(j)
        d = dispos.get((j, r["journee"]))
        avant = [x.numero for x in parts[(e["championnat"], j)] if x.journee < r["journee"]]
        apres, deja = champ.brule_en(avant + [e["numero"]], seuil), champ.brule_en(avant, seuil)
        ferme = b is not None and apres is not None and apres < b and (deja is None or deja >= b)
        return {**_fiche(joueurs, j), "equipe": b, "dispo": d["statut"] if d else None, "voiture": bool(d and d["voiture"]),
                "brule": apres if ferme else None}

    def rang(x: prevision.Prevue):
        r = ctx.rencontres[x.rencontre_id]
        e = ctx.equipes[r["equipe_id"]]
        return r["journee"], e["championnat"] != "masculin", e["numero"]

    res: Dict[int, dict] = {}
    for x in sorted(pv.prevues, key=rang):
        r = ctx.rencontres[x.rencontre_id]
        e = ctx.equipes[r["equipe_id"]]
        k = res.setdefault(r["journee"], {"journee": r["journee"], "date": r["date"], "rencontres": []})
        k["date"] = min(k["date"], r["date"])
        k["rencontres"].append({**_resume(r), "publiee": x.gardee == "publiee", "gardee": x.gardee, "gere": _gere(u, e),
                                "joueurs": [ligne(j, r, e) for j in x.joueurs],
                                "manque": max(0, e["nb_joueurs"] - len(x.joueurs)),
                                "remplacants": [ligne(j, r, e) for j in x.remplacants],
                                "doubles": _paires(joueurs, x.joueurs, d, e),
                                "alertes": [a for a in champ.controler(ctx, r, x.joueurs, joueurs, vals, dispos, jour)
                                            if (a["code"], a["niveau"]) not in DEJA_DIT]})
    return list(res.values())


def _bilan_joueurs(ctx: champ.Contexte, pv: prevision.Prevision, joueurs: Dict[int, dict], vals: champ.Regles,
                   jour: dt.date) -> List[dict]:
    """Chaque joueur prévu au moins une fois, ou qui a déjà joué : son équipe à chaque journée à venir, son brûlage maintenant
    et à la fin de la phase si la prévision se réalise."""
    seuil, faites = vals("brulage"), _faites(ctx, jour)
    plan: Dict[Tuple[str, int], Dict[str, int]] = defaultdict(dict)
    for x in pv.prevues:
        r = pv.ctx.rencontres[x.rencontre_id]
        e = pv.ctx.equipes[r["equipe_id"]]
        for j in x.joueurs:
            plan[(e["championnat"], j)][str(r["journee"])] = e["numero"]
    res = []
    for c, j in {*plan, *(x for x in faites if faites[x])}:
        joues = [x.numero for x in faites.get((c, j), [])]
        res.append({**_fiche(joueurs, j), "championnat": c, "equipe": pv.base[c].get(j), "joues": len(joues),
                    "brule_en": champ.brule_en(joues, seuil), "plan": plan.get((c, j), {}),
                    "brule_fin": champ.brule_en(joues + list(plan.get((c, j), {}).values()), seuil)})
    res.sort(key=lambda x: (x["championnat"] != "masculin", x["equipe"] or 99, -(x["points"] or 0), x["nom"].lower()))
    return res


def _types(ctx: champ.Contexte, joueurs: Dict[int, dict], vals: champ.Regles, jour: dt.date, mode: str,
           avant: List[champ.Participation], d: doubles.Doubles) -> List[dict]:
    res = []
    for c in champ.CHAMPIONNATS:
        base = prevision.equipes_habituelles(ctx, c, champ.participations(ctx, jour), avant)
        for x in prevision.equipes_types(ctx, c, joueurs, vals, jour, mode, avant):
            res.append({"equipe_id": x["equipe_id"],
                        **{k: [{**_fiche(joueurs, j), "equipe": base.get(j)} for j in x[k]] for k in ("titulaires", "remplacants")},
                        "doubles": _paires(joueurs, x["titulaires"], d, ctx.equipes[x["equipe_id"]])})
    return res


@router.post("/championnat/prevision/brouillons")
def garder_brouillons(data: BrouillonsModel, u: dict = Depends(utilisateur_courant)):
    """Compositions enregistrées en brouillons, toutes ou aucune : rencontres à venir, non publiées, des équipes que je gère.
    Personne n'est prévenu."""
    ids = [c.rencontre_id for c in data.compositions]
    if len(set(ids)) != len(ids) or any(len(set(c.joueurs)) != len(c.joueurs) for c in data.compositions):
        raise HTTPException(status_code=400, detail="Une rencontre ou un joueur figure deux fois.")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        joueurs = _joueurs(cursor, u["club_id"])
        for c in data.compositions:
            r, e = _rencontre(cursor, c.rencontre_id, u["club_id"])
            _exiger_gere(u, e)
            if r["compo_publiee_le"] or not _a_venir(r):
                raise HTTPException(status_code=409, detail=f"{e['nom']}, J{r['journee']} : composition déjà publiée ou rencontre "
                                                            "passée. Recharge la page.")
            if len(c.joueurs) > e["nb_joueurs"]:
                raise HTTPException(status_code=400, detail=f"{e['nb_joueurs']} joueurs au plus pour {e['nom']}.")
            _actifs(joueurs, c.joueurs)
            cursor.execute("DELETE FROM compositions WHERE rencontre_id = ?", (r["id"],))
            cursor.executemany("INSERT INTO compositions (rencontre_id, joueur_id, position, statut) VALUES (?, ?, ?, 'convoque')",
                               [(r["id"], j, i + 1) for i, j in enumerate(c.joueurs)])
        conn.commit()
    finally:
        conn.close()
    return {"enregistrees": len(ids)}
