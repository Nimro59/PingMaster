"""Doubles conseillés (lot 16) aux capitaines de la phase et au bureau : pour la prochaine rencontre de chaque équipe, ou pour
les joueurs de leur choix. Les règles sont dans doubles.py ; rien n'est enregistré, que la main et le style de jeu de chacun."""
from datetime import date
from typing import Dict, List, Literal, Optional, Sequence, Tuple

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

import championnat as champ
import doubles
import entrainements as ent
import equipes_fftt as ef
import prevision
from comptes import joueurs_rattaches
from database import get_db_connection
from routers.championnat import BUDGET, _actifs, _dispos, _equipe, _equipe_pub, _gere, _joueurs, _prepare, _resume
from routers.groupes import noms_comptes
from routers.prevision import RESERVE, _choisir_phase, _fiche, phase_preparee
from securite import utilisateur_courant

router = APIRouter(dependencies=[Depends(utilisateur_courant)])

MAX_JOUEURS = 6


class JeuModel(BaseModel):
    """null : réponse effacée."""
    main: Optional[Literal["droitier", "gaucher"]] = None
    style: Optional[Literal["attaque", "bloc", "defense", "tout"]] = None


def _conseil(d: doubles.Doubles, e: dict, joueurs: Dict[int, dict], js: Sequence[int]) -> dict:
    """Façons de former les doubles, la meilleure d'abord : paires, chance de chacune (%), leurs doubles déjà joués ensemble,
    doubles gagnés en moyenne. accords : ce qui va bien ensemble, simple repère ; ni ce que cela vaut dans le calcul, ni ce qui va
    moins bien. adversaires : ceux qui servent au calcul ; None : une équipe du même niveau."""
    faces, qui = doubles.adversaires(d, e), doubles.joueurs(joueurs, js)
    choix, raison = doubles.conseiller(qui, d, faces)
    return {"choix": [{"gagnes": round(c.gagnes, 2),
                       "paires": [{"joueurs": list(p), "chance": round(100 * x), "accords": doubles.reperes(*(qui[j] for j in p)),
                                   **doubles.compte(d.paires.get(frozenset(p), ()))}
                                  for p, x in zip(c.paires, c.chances)]} for c in choix],
            "raison": raison,
            "adversaires": {"points": round(sum(faces) / len(faces)), "paires": len(faces), "division": e["division"]}
            if faces else None}


def _lignes(d: doubles.Doubles, joueurs: Dict[int, dict], js: Sequence[int]) -> List[dict]:
    """Joueurs, avec leur main, leur style et leurs doubles de la saison (tous partenaires)."""
    res = []
    for j in js:
        n = doubles.compte(d.joueurs.get(j, ()))
        res.append({**_fiche(joueurs, j), **{k: joueurs[j][k] for k in ("main", "style")},
                    "victoires": n["victoires"], "defaites": n["defaites"]})
    return res


Alignes = Dict[int, Tuple[List[int], str]]  # équipe -> (joueurs, origine)


def _prochaines(ctx: champ.Contexte, joueurs: Dict[int, dict], vals: champ.Regles, dispos: Dict[Tuple[int, int], dict],
                jour: date, avant: List[champ.Participation]) -> Tuple[Dict[int, dict], Alignes]:
    """Prochaine rencontre de chaque équipe, et ses joueurs : composition publiée, brouillon ou proposition ; sans rencontre à
    venir, les joueurs de départ (« depart »)."""
    suivantes: Dict[int, dict] = {}
    for r in sorted(ctx.rencontres.values(), key=lambda r: (r["date"], r["journee"])):
        if prevision.a_prevoir(r, jour):
            suivantes.setdefault(r["equipe_id"], r)
    if not suivantes:
        return {}, {x["equipe_id"]: (x["titulaires"], "depart") for c in champ.CHAMPIONNATS
                    for x in prevision.equipes_types(ctx, c, joueurs, vals, jour, avant=avant)}
    pv = prevision.prevoir(ctx, joueurs, vals, dispos, jour, avant=avant, journees={r["journee"] for r in suivantes.values()})
    par_rencontre = {x.rencontre_id: x for x in pv.prevues}
    return suivantes, {e_id: (par_rencontre[r["id"]].joueurs, par_rencontre[r["id"]].gardee or "proposee")
                       for e_id, r in suivantes.items() if r["id"] in par_rencontre}


@router.get("/championnat/doubles")
def lire_doubles(u: dict = Depends(utilisateur_courant)):
    """Chaque équipe : les joueurs de sa prochaine rencontre (origine : publiee, brouillon, proposee ; depart si aucun
    calendrier, pour la phase que donne la réponse) et ses doubles conseillés. joueurs : licenciés à choisir à leur place, avec
    leurs doubles."""
    jour = ent.aujourdhui()
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        ctx, _ = _choisir_phase(cursor, u, None, None, jour)
        if not _prepare(cursor, u, ctx.saison, ctx.phase):
            raise HTTPException(status_code=403, detail=RESERVE)
        avant = ef.phase_precedente(cursor, u["club_id"], ctx.saison, ctx.phase, BUDGET)
        joueurs = _joueurs(cursor, u["club_id"], points=True)
        dispos = _dispos(cursor, u["club_id"], ctx.saison, ctx.phase)
        vals = champ.regles(cursor, u["club_id"])
        d = doubles.du_club(cursor, u["club_id"], BUDGET)
        noms = noms_comptes(cursor, [e["capitaine_id"] for e in ctx.equipes.values()])
    finally:
        conn.close()
    suivantes, alignes = _prochaines(ctx, joueurs, vals, dispos, jour, avant)
    equipes = []
    for e in ctx.equipes.values():
        js, origine = alignes.get(e["id"], ([], None))
        r = suivantes.get(e["id"])
        equipes.append({**_equipe_pub(e, noms), "gere": _gere(u, e), "rencontre": _resume(r) if r else None, "origine": origine,
                        "joueurs": js, **_conseil(d, e, joueurs, js)})
    choisis = {j for e in equipes for j in e["joueurs"]}
    offerts = [j for j, x in joueurs.items()
               if x["actif"] and (j in choisis or x["type_licence"] not in ("loisir", "non_licencie"))]
    offerts.sort(key=lambda j: (-(joueurs[j]["points"] or 0), joueurs[j]["nom"].lower(), joueurs[j]["prenom"].lower()))
    saison, phase = (ctx.saison, ctx.phase) if suivantes else phase_preparee(ctx)
    return {"saison": saison, "phase": phase, "feuilles": {"jouees": d.jouees, "lues": d.lues}, "equipes": equipes,
            "joueurs": _lignes(d, joueurs, offerts)}


@router.get("/championnat/doubles/conseil")
def conseiller(equipe: int, joueurs: List[int] = Query(min_length=2, max_length=MAX_JOUEURS),
               u: dict = Depends(utilisateur_courant)):
    """Doubles conseillés à une équipe pour 2 à 6 joueurs."""
    if len(set(joueurs)) != len(joueurs):
        raise HTTPException(status_code=400, detail="Un joueur figure deux fois.")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        e = _equipe(cursor, equipe, u["club_id"])
        if not _prepare(cursor, u, e["saison"], e["phase"]):
            raise HTTPException(status_code=403, detail=RESERVE)
        tous = _joueurs(cursor, u["club_id"], points=True)
        _actifs(tous, joueurs)
        d = doubles.du_club(cursor, u["club_id"], BUDGET)
    finally:
        conn.close()
    return {**_conseil(d, e, tous, joueurs), "joueurs": _lignes(d, tous, joueurs)}


@router.put("/joueurs/{joueur_id}/jeu")
def annoncer_jeu(joueur_id: int, data: JeuModel, u: dict = Depends(utilisateur_courant)):
    """Main et style de jeu d'un licencié, pour les doubles conseillés : annoncés par lui ou un parent rattaché, ou complétés par un
    capitaine ou le bureau. Seuls les champs envoyés changent."""
    champs = data.model_dump(exclude_unset=True)
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        if joueur_id not in joueurs_rattaches(cursor, u["id"]) and not _prepare(cursor, u, *champ.phase_suivante(*champ.phase_courante())):
            raise HTTPException(status_code=403, detail=RESERVE)
        tous = _joueurs(cursor, u["club_id"])
        _actifs(tous, [joueur_id])
        if champs:
            cursor.execute(f"UPDATE joueurs SET {', '.join(f'{k} = ?' for k in champs)} WHERE id = ?", (*champs.values(), joueur_id))
            conn.commit()
        return {"joueur_id": joueur_id, **{k: tous[joueur_id][k] for k in ("main", "style")}, **champs}
    finally:
        conn.close()
