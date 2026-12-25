"""Droit à l'image et suivi administratif des licenciés (lot 7) : des statuts, jamais de document ni de détail médical.

Droit à l'image (décision de Gabriel du 12/11/2026) : une seule autorisation, pour les photos du club dans l'application
et sur ses supports publics ; sans réponse, c'est un refus. L'adulte répond pour lui (rattachement « moi »), le parent
pour son enfant mineur (rattachement « enfant ») ; le bureau enregistre un formulaire papier.

Licence (lot 13) : validée à la FFTT pour la saison en cours, elle est fournie sans que le bureau la coche ; d'après le
cache seul, rien n'est enregistré.
"""
from typing import Dict, List, Optional, Set

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, Field, StrictBool

import entrainements as ent
import push
import smartping
from championnat import _marquer
from database import get_db_connection, one, rows
from fftt import est_mineur
from import_licencies import cle_licence
from securite import exiger, utilisateur_courant

router = APIRouter()

SAISON = r"^\d{4}-\d{4}$"
PIECES = ("licence", "cotisation", "sante", "autorisation")
LIBELLES = {"licence": "licence", "cotisation": "cotisation", "sante": "attestation santé",
            "autorisation": "autorisation parentale"}
INTROUVABLE = "Licencié introuvable."


class ImageModel(BaseModel):
    autorise: StrictBool


class PapierModel(BaseModel):
    """null : réponse effacée (le licencié n'a plus répondu)."""
    autorise: Optional[StrictBool] = None


class DossierModel(BaseModel):
    saison: Optional[str] = Field(default=None, pattern=SAISON)
    licence: Optional[StrictBool] = None
    cotisation: Optional[StrictBool] = None
    sante: Optional[StrictBool] = None
    autorisation: Optional[StrictBool] = None


class RelanceModel(BaseModel):
    joueur_ids: List[int] = Field(min_length=1, max_length=500)


def peut_repondre(lien: str, categorie: Optional[str]) -> bool:
    return lien == ("enfant" if est_mineur(categorie) else "moi")


def _valides(cursor, club_id: int, saison: str) -> Set[str]:
    """Licences validées à la FFTT cette saison (clés) ; vide pour une autre saison, ou si rien n'est en cache."""
    if saison != ent.saison(ent.aujourdhui()):
        return set()
    return {cle_licence(o["licence"]) for o in smartping.licencies_lus(cursor, club_id) if o["actif"]}


def _dossier(r: dict, mineur: bool, valides: Set[str]) -> dict:
    """Pièces de la saison (autorisation parentale : mineurs seulement), complet, ce qui manque ; licence_fftt : licence
    validée à la FFTT."""
    fftt = bool(r["numero"]) and cle_licence(r["numero"]) in valides
    d = {**{k: bool(r.get(k)) for k in PIECES}, **({"licence": True} if fftt else {})}
    utiles = [k for k in PIECES if k != "autorisation" or mineur]
    return {**d, "autorisation": d["autorisation"] if mineur else None, "complet": all(d[k] for k in utiles),
            "manque": [LIBELLES[k] for k in utiles if not d[k]], "licence_fftt": fftt}


def suivi_ouvert(cursor, club_id: int, saison: str) -> bool:
    """Le bureau a commencé le suivi de la saison (au moins un dossier) : avant, rien n'est réclamé aux familles."""
    cursor.execute("SELECT 1 FROM dossiers WHERE club_id = ? AND saison = ? LIMIT 1", (club_id, saison))
    return cursor.fetchone() is not None


def _image(r: dict) -> dict:
    return {"image": None if r["autorise"] is None else bool(r["autorise"]), "image_source": r["source"],
            "image_le": r["image_le"]}


def mes_licencies(cursor, u: dict) -> List[dict]:
    """Licenciés actifs rattachés au compte : droit à l'image (et qui peut répondre), dossier de la saison."""
    saison = ent.saison(ent.aujourdhui())
    cursor.execute("""SELECT uj.joueur_id, uj.lien, j.prenom, j.nom, j.categorie, j.type_licence, j.licence AS numero,
            di.autorise, di.source, di.maj_le AS image_le, d.licence, d.cotisation, d.sante, d.autorisation
        FROM utilisateur_joueurs uj JOIN joueurs j ON j.id = uj.joueur_id
        LEFT JOIN droit_image di ON di.joueur_id = j.id
        LEFT JOIN dossiers d ON d.joueur_id = j.id AND d.saison = ?
        WHERE uj.utilisateur_id = ? AND uj.statut = 'valide' AND j.actif = 1 ORDER BY uj.id""", (saison, u["id"]))
    lignes = rows(cursor)
    ouvert = suivi_ouvert(cursor, u["club_id"], saison)
    valides = _valides(cursor, u["club_id"], saison) if ouvert and lignes else set()
    res = []
    for r in lignes:
        mineur = est_mineur(r["categorie"])
        res.append({"joueur_id": r["joueur_id"], "prenom": r["prenom"], "nom": r["nom"], "lien": r["lien"],
                    "mineur": mineur, **_image(r), "repondre": peut_repondre(r["lien"], r["categorie"]),
                    "dossier": _dossier(r, mineur, valides) if ouvert and r["type_licence"] != "non_licencie" else None})
    return res


def _ecrire_image(cursor, joueur_id: int, autorise: Optional[bool], source: str, par: int):
    if autorise is None:
        cursor.execute("DELETE FROM droit_image WHERE joueur_id = ?", (joueur_id,))
        return
    cursor.execute("INSERT INTO droit_image (joueur_id, autorise, source, par, maj_le) VALUES (?, ?, ?, ?, ?) "
                   "ON CONFLICT (joueur_id) DO UPDATE SET autorise = excluded.autorise, source = excluded.source, "
                   "par = excluded.par, maj_le = excluded.maj_le",
                   (joueur_id, int(autorise), source, par, push.horodatage()))


# ---------------------------------------------------------------------------
# Membre : ses licenciés (lui, ses enfants)
# ---------------------------------------------------------------------------
@router.get("/moi/suivi")
def lire_mon_suivi(u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    try:
        return {"saison": ent.saison(ent.aujourdhui()), "licencies": mes_licencies(conn.cursor(), u)}
    finally:
        conn.close()


@router.put("/moi/droit-image/{joueur_id}")
def repondre_image(joueur_id: int, data: ImageModel, u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""SELECT uj.lien, j.categorie FROM utilisateur_joueurs uj JOIN joueurs j ON j.id = uj.joueur_id
            WHERE uj.utilisateur_id = ? AND uj.joueur_id = ? AND uj.statut = 'valide' AND j.actif = 1""", (u["id"], joueur_id))
        lien = one(cursor)
        if lien is None:
            raise HTTPException(status_code=404, detail=INTROUVABLE)
        if not peut_repondre(lien["lien"], lien["categorie"]):
            raise HTTPException(status_code=403, detail="Pour un mineur, c'est un parent rattaché qui répond ; "
                                                        "un adulte répond pour lui-même.")
        _ecrire_image(cursor, joueur_id, data.autorise, "app", u["id"])
        conn.commit()
        return next(x for x in mes_licencies(cursor, u) if x["joueur_id"] == joueur_id)
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Bureau : suivi de la saison, formulaires papier, relances
# ---------------------------------------------------------------------------
def _joueur(cursor, joueur_id: int, club_id: int) -> dict:
    cursor.execute("SELECT id, prenom, nom, categorie, type_licence FROM joueurs WHERE id = ? AND club_id = ? AND actif = 1",
                   (joueur_id, club_id))
    j = one(cursor)
    if j is None:
        raise HTTPException(status_code=404, detail=INTROUVABLE)
    return j


def _lignes(cursor, club_id: int, saison: str, ids: Optional[List[int]] = None) -> List[dict]:
    filtre = f" AND j.id IN ({', '.join('?' * len(ids))})" if ids else ""
    cursor.execute(f"""SELECT j.id AS joueur_id, j.prenom, j.nom, j.categorie, j.type_licence, j.licence AS numero,
            di.autorise, di.source, di.maj_le AS image_le, d.licence, d.cotisation, d.sante, d.autorisation, re.choix AS reprise,
            (SELECT COUNT(*) FROM utilisateur_joueurs uj WHERE uj.joueur_id = j.id AND uj.statut = 'valide') AS comptes
        FROM joueurs j LEFT JOIN droit_image di ON di.joueur_id = j.id
        LEFT JOIN dossiers d ON d.joueur_id = j.id AND d.saison = ?
        LEFT JOIN reprises re ON re.joueur_id = j.id AND re.saison = ?
        WHERE j.club_id = ? AND j.actif = 1{filtre} ORDER BY LOWER(j.nom), LOWER(j.prenom), j.id""",
                   (saison, saison, club_id, *(ids or ())))
    lignes, valides = rows(cursor), _valides(cursor, club_id, saison)
    res = []
    for r in lignes:
        mineur = est_mineur(r["categorie"])
        res.append({"joueur_id": r["joueur_id"], "prenom": r["prenom"], "nom": r["nom"], "categorie": r["categorie"],
                    "mineur": mineur, "type_licence": r["type_licence"], "comptes": r["comptes"], "reprise": r["reprise"],
                    **_image(r),
                    "dossier": _dossier(r, mineur, valides) if r["type_licence"] != "non_licencie" else None})
    return res


@router.get("/admin/dossiers")
def lister_dossiers(saison: Optional[str] = Query(None, pattern=SAISON), u: dict = Depends(exiger("bureau"))):
    """Licenciés actifs : pièces du dossier de la saison (pas pour les non-licenciés) et droit à l'image. reprise : ce qu'il avait
    répondu pour cette saison (reprise.py)."""
    s = saison or ent.saison(ent.aujourdhui())
    conn = get_db_connection()
    try:
        joueurs = _lignes(conn.cursor(), u["club_id"], s)
    finally:
        conn.close()
    suivis = [j for j in joueurs if j["dossier"]]
    return {"saison": s, "joueurs": joueurs,
            "resume": {"dossiers": len(suivis), "complets": sum(1 for j in suivis if j["dossier"]["complet"]),
                       "image_oui": sum(1 for j in joueurs if j["image"] is True),
                       "image_non": sum(1 for j in joueurs if j["image"] is False),
                       "image_sans": sum(1 for j in joueurs if j["image"] is None)}}


@router.put("/admin/dossiers/{joueur_id}")
def modifier_dossier(joueur_id: int, data: DossierModel, u: dict = Depends(exiger("bureau"))):
    """Pièces envoyées seulement ; les autres gardent leur valeur (aucune : non fournie)."""
    s = data.saison or ent.saison(ent.aujourdhui())
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        j = _joueur(cursor, joueur_id, u["club_id"])
        if j["type_licence"] == "non_licencie":
            raise HTTPException(status_code=409, detail="Pas de dossier d'inscription pour une personne sans licence.")
        cursor.execute("SELECT * FROM dossiers WHERE joueur_id = ? AND saison = ?", (joueur_id, s))
        avant: Dict[str, object] = one(cursor) or {}
        valeurs = {k: int(getattr(data, k)) if getattr(data, k) is not None else int(bool(avant.get(k))) for k in PIECES}
        cursor.execute(
            "INSERT INTO dossiers (club_id, joueur_id, saison, licence, cotisation, sante, autorisation, maj_par, maj_le) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (joueur_id, saison) DO UPDATE SET licence = excluded.licence, "
            "cotisation = excluded.cotisation, sante = excluded.sante, autorisation = excluded.autorisation, "
            "maj_par = excluded.maj_par, maj_le = excluded.maj_le",
            (u["club_id"], joueur_id, s, *valeurs.values(), u["id"], push.horodatage()))
        conn.commit()
        return _lignes(cursor, u["club_id"], s, [joueur_id])[0]
    finally:
        conn.close()


@router.get("/droit-image/sans-accord")
def sans_accord(u: dict = Depends(exiger("entraineur"))):
    """Pour qui publie des photos : licenciés actifs sans autorisation (refus ou pas de réponse), par nom."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""SELECT j.id AS joueur_id, j.prenom, j.nom, j.categorie, d.autorise FROM joueurs j
            LEFT JOIN droit_image d ON d.joueur_id = j.id
            WHERE j.club_id = ? AND j.actif = 1 AND (d.autorise IS NULL OR d.autorise = 0)
            ORDER BY LOWER(j.nom), LOWER(j.prenom), j.id""", (u["club_id"],))
        return [{**{k: v for k, v in x.items() if k != "autorise"}, "refus": x["autorise"] == 0} for x in rows(cursor)]
    finally:
        conn.close()


@router.put("/admin/droit-image/{joueur_id}")
def image_papier(joueur_id: int, data: PapierModel, u: dict = Depends(exiger("bureau"))):
    """Réponse donnée sur papier (formulaire d'inscription), enregistrée par le bureau."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        _joueur(cursor, joueur_id, u["club_id"])
        _ecrire_image(cursor, joueur_id, data.autorise, "papier", u["id"])
        conn.commit()
        return _lignes(cursor, u["club_id"], ent.saison(ent.aujourdhui()), [joueur_id])[0]
    finally:
        conn.close()


@router.post("/admin/dossiers/relance")
def relancer(data: RelanceModel, taches: BackgroundTasks, u: dict = Depends(exiger("bureau"))):
    """Notification (catégorie « annonces ») aux comptes rattachés des licenciés dont le dossier de la saison est
    incomplet : ce qui manque, sans autre détail. Une relance par licencié et par jour au plus."""
    jour = ent.aujourdhui()
    s = ent.saison(jour)
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        incomplets = [j for j in _lignes(cursor, u["club_id"], s, sorted(set(data.joueur_ids)))
                      if j["dossier"] and not j["dossier"]["complet"]]
        envois = []
        for j in incomplets:
            cursor.execute("SELECT utilisateur_id FROM utilisateur_joueurs WHERE joueur_id = ? AND statut = 'valide'",
                           (j["joueur_id"],))
            comptes = [r[0] for r in cursor.fetchall()]
            if comptes and _marquer(cursor, f"dossier:{j['joueur_id']}:{jour.isoformat()}"):
                envois.append((j, comptes))
        conn.commit()
    finally:
        conn.close()
    for j, comptes in envois:
        push.notifier(taches, u["club_id"], "annonces", "Dossier d'inscription",
                      f"{j['prenom']} : il manque {', '.join(j['dossier']['manque'])}.", "/compte", comptes=comptes,
                      tag=f"dossier-{j['joueur_id']}")
    return {"relances": len(envois), "sans_compte": sum(1 for j in incomplets if not j["comptes"])}
