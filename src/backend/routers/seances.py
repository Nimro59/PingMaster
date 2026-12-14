"""Séances d'entraînement : liste, détail, pointage « Je suis là », absences prévenues, vue entraîneur (corrections,
notes, annulation), séances ponctuelles, statistiques de présence et export CSV.

Motifs d'absence (blessure, maladie...) : données de santé, visibles seulement de l'encadrement et des comptes
rattachés au joueur. Les membres voient les prénoms des présents des séances de leurs groupes, jamais les absences.
"""
import csv
import datetime as dt
import io
from collections import Counter, defaultdict
from typing import Annotated, Dict, List, Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field, StringConstraints

import entrainements as ent
import push
from comptes import joueurs_rattaches, regard
from database import get_db_connection, insert, one, rows
from routers.groupes import Heure, Lieu
from securite import a_le_role, exiger, utilisateur_courant

router = APIRouter(dependencies=[Depends(utilisateur_courant)])

MAX_JOURS = 120
FENETRE = "Le pointage ouvre 30 min avant la séance et ferme 2 h après son début."
CHAMPS = ("id", "date", "heure_debut", "heure_fin", "lieu", "titre", "groupe_id", "groupe", "creneau_id", "statut",
          "motif_annulation")
LIBELLES = {"present": "Présent", "absent_prevenu": "Absent prévenu", "absent": "Absent", "blesse": "Blessé",
            ent.SANS_REPONSE: "Sans réponse"}


class PointageModel(BaseModel):
    joueur_id: int
    statut: Literal["present", "absent_prevenu", "absent", "blesse"] = "present"
    motif: Optional[Literal["blessure", "malade", "ecole_travail", "indisponible", "autre"]] = None
    motif_texte: Optional[str] = Field(default=None, max_length=200)


class SeanceModel(BaseModel):
    date: dt.date
    heure_debut: Heure
    heure_fin: Optional[Heure] = None
    lieu: Lieu = None
    groupe_id: Optional[int] = None
    titre: Optional[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]] = None


class SeanceModif(BaseModel):
    notes: Optional[str] = Field(default=None, max_length=4000)
    heure_debut: Optional[Heure] = None
    heure_fin: Optional[Heure] = None
    lieu: Lieu = None


class AnnulationModel(BaseModel):
    motif: Optional[str] = Field(default=None, max_length=200)
    prevenir: bool = True


class PrevenirModel(BaseModel):
    prevenir: bool = True


def _seance(cursor, seance_id: int, club_id: int) -> dict:
    cursor.execute("SELECT s.*, g.nom AS groupe FROM seances s LEFT JOIN groupes g ON g.id = s.groupe_id "
                   "WHERE s.id = ? AND s.club_id = ?", (seance_id, club_id))
    s = one(cursor)
    if s is None:
        raise HTTPException(status_code=404, detail="Séance introuvable.")
    return s


def _public(s: dict) -> dict:
    f = ent.fenetre(s)
    return {**{k: s[k] for k in CHAMPS}, "ouvre": f[0].isoformat() if f else None, "ferme": f[1].isoformat() if f else None}


def _nom(s: dict) -> str:
    return s["titre"] or s["groupe"] or "Entraînement"


def _a_venir(s: dict, t: dt.datetime) -> bool:
    d = ent.debut(s)
    return d > t if d else s["date"] >= t.date().isoformat()


def _mes(proches: Dict[int, dict], concernes, lignes: Dict[int, dict]) -> List[dict]:
    """Pointages des joueurs du compte (soi, ses enfants) ; statut null = pas encore de réponse."""
    res = []
    for jid in sorted(concernes, key=lambda j: (proches[j]["prenom"].lower(), j)):
        p = lignes.get(jid) or {}
        res.append({"joueur_id": jid, "prenom": proches[jid]["prenom"], "nom": proches[jid]["nom"],
                    "statut": p.get("statut"), "motif": p.get("motif"), "motif_texte": p.get("motif_texte"),
                    "par_encadrement": bool(p.get("par_encadrement"))})
    return res


def _proches(cursor, u: dict) -> Dict[int, dict]:
    ids = joueurs_rattaches(cursor, u["id"])
    if not ids:
        return {}
    cursor.execute(f"SELECT id, prenom, nom FROM joueurs WHERE club_id = ? AND actif = 1 "
                   f"AND id IN ({', '.join('?' * len(ids))})", (u["club_id"], *ids))
    return {r["id"]: r for r in rows(cursor)}


def _concernes(s: dict, proches: Dict[int, dict], attendus: set, lignes: Dict[int, dict]) -> set:
    mes = set(proches)
    return (mes if s["groupe_id"] is None else mes & attendus) | (mes & set(lignes))


@router.get("/seances")
def lire_seances(du: Optional[dt.date] = None, au: Optional[dt.date] = None, u: dict = Depends(utilisateur_courant)):
    """Séances de `du` (aujourd'hui) à `au` (4 semaines plus tard). Membre : celles de ses joueurs (ses groupes et les
    séances ouvertes à tout le club) ; encadrement : toutes, avec les compteurs. `inscrit` : un des joueurs du compte
    est dans un groupe."""
    du = du or ent.aujourdhui()
    au = au or du + dt.timedelta(days=27)
    if au < du or (au - du).days > MAX_JOURS:
        raise HTTPException(status_code=400, detail=f"Période de {MAX_JOURS} jours au plus.")
    encadrant = a_le_role(u, "entraineur")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        ent.assurer(conn, u["club_id"])
        cursor.execute("SELECT s.*, g.nom AS groupe FROM seances s LEFT JOIN groupes g ON g.id = s.groupe_id "
                       "WHERE s.club_id = ? AND s.date >= ? AND s.date <= ? ORDER BY s.date, s.heure_debut, s.id",
                       (u["club_id"], du.isoformat(), au.isoformat()))
        seances = rows(cursor)
        cursor.execute("SELECT p.seance_id, p.joueur_id, p.statut, p.motif, p.motif_texte, p.par_encadrement "
                       "FROM presences p JOIN seances s ON s.id = p.seance_id JOIN joueurs j ON j.id = p.joueur_id "
                       "WHERE s.club_id = ? AND s.date >= ? AND s.date <= ? AND j.actif = 1",
                       (u["club_id"], du.isoformat(), au.isoformat()))
        lignes: Dict[int, Dict[int, dict]] = defaultdict(dict)
        for p in rows(cursor):
            lignes[p["seance_id"]][p["joueur_id"]] = p
        groupes = ent.membres(cursor, u["club_id"])
        proches = _proches(cursor, u)
    finally:
        conn.close()
    res = []
    for s in seances:
        faites = lignes.get(s["id"], {})
        attendus = ent.attendus(s, groupes)
        concernes = _concernes(s, proches, attendus, faites)
        if not (encadrant or concernes):
            continue
        statuts = Counter(p["statut"] for p in faites.values())
        item = {**_public(s), "mes": _mes(proches, concernes, faites), "nb_presents": statuts["present"]}
        if encadrant:
            item |= {"nb_prevenus": statuts["absent_prevenu"] + statuts["blesse"], "nb_attendus": len(attendus | set(faites))}
        res.append(item)
    return {"seances": res, "inscrit": any(set(proches) & set(m) for m in groupes.values())}


@router.get("/seances/{seance_id}")
def lire_seance(seance_id: int, u: dict = Depends(utilisateur_courant)):
    """Membre : ses pointages et les prénoms des présents. Encadrement : tout l'effectif (joueurs du groupe et joueurs
    pointés), motifs et notes."""
    encadrant = a_le_role(u, "entraineur")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        s = _seance(cursor, seance_id, u["club_id"])
        cursor.execute("SELECT p.*, j.prenom, j.nom, j.categorie FROM presences p JOIN joueurs j ON j.id = p.joueur_id "
                       "WHERE p.seance_id = ? AND j.actif = 1", (seance_id,))
        lignes = {p["joueur_id"]: p for p in rows(cursor)}
        attendus = ent.attendus(s, ent.membres(cursor, u["club_id"]))
        proches = _proches(cursor, u)
        concernes = _concernes(s, proches, attendus, lignes)
        if not (encadrant or concernes):
            raise HTTPException(status_code=404, detail="Séance introuvable.")
        joueurs = {}
        if encadrant and attendus | set(lignes):
            ids = attendus | set(lignes)
            cursor.execute(f"SELECT id, prenom, nom, categorie FROM joueurs WHERE id IN ({', '.join('?' * len(ids))})",
                           tuple(ids))
            joueurs = {j["id"]: j for j in rows(cursor)}
    finally:
        conn.close()
    item = {**_public(s), "mes": _mes(proches, concernes, lignes)}
    if encadrant:
        item["notes"] = s["notes"]
        item["effectif"] = sorted(({
            "joueur_id": jid, "prenom": j["prenom"], "nom": j["nom"], "categorie": j["categorie"],
            "attendu": jid in attendus, "statut": lignes.get(jid, {}).get("statut"),
            "motif": lignes.get(jid, {}).get("motif"), "motif_texte": lignes.get(jid, {}).get("motif_texte"),
            "par_encadrement": bool(lignes.get(jid, {}).get("par_encadrement")),
        } for jid, j in joueurs.items()), key=lambda x: (x["nom"].lower(), x["prenom"].lower(), x["joueur_id"]))
    else:
        presents = sorted((p for p in lignes.values() if p["statut"] == "present"),
                          key=lambda p: (p["prenom"].lower(), p["nom"].lower()))
        doublons = Counter(p["prenom"].lower() for p in presents)
        item["presents"] = [push.nom_court(p["prenom"], p["nom"]) if doublons[p["prenom"].lower()] > 1
                            else p["prenom"] for p in presents]
    return item


def _normaliser(data: PointageModel):
    statut, motif = data.statut, data.motif
    texte = " ".join((data.motif_texte or "").split()) or None
    if statut == "absent_prevenu" and motif == "blessure":
        statut = "blesse"
    if statut == "blesse":
        motif = "blessure"
    if statut in ("present", "absent"):
        motif = None
    return statut, motif, texte if motif == "autre" else None


@router.post("/seances/{seance_id}/presences")
def pointer(seance_id: int, data: PointageModel, u: dict = Depends(utilisateur_courant)):
    """Membre, pour lui et ses enfants rattachés, aux séances de leurs groupes : « présent » de 30 min avant à 2 h
    après le début ; absence prévenue (avec motif) ou blessure avant le début ; jamais par-dessus une correction de
    l'encadrement. Encadrement : tout statut, tout licencié actif, à toute date (séance non annulée)."""
    encadrant = a_le_role(u, "entraineur")
    statut, motif, texte = _normaliser(data)
    t = ent.maintenant()
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        s = _seance(cursor, seance_id, u["club_id"])
        if not encadrant and data.joueur_id not in joueurs_rattaches(cursor, u["id"]):
            raise HTTPException(status_code=403, detail="Tu ne peux pointer que pour toi ou tes enfants rattachés.")
        cursor.execute("SELECT id FROM joueurs WHERE id = ? AND club_id = ? AND actif = 1", (data.joueur_id, u["club_id"]))
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="Licencié introuvable.")
        if s["statut"] == "annulee":
            raise HTTPException(status_code=409, detail="Séance annulée.")
        cursor.execute("SELECT par_encadrement FROM presences WHERE seance_id = ? AND joueur_id = ?",
                       (seance_id, data.joueur_id))
        existe = cursor.fetchone()
        if not encadrant:
            if s["groupe_id"]:
                cursor.execute("SELECT depuis FROM joueur_groupes WHERE joueur_id = ? AND groupe_id = ?",
                               (data.joueur_id, s["groupe_id"]))
                r = cursor.fetchone()
                if not r or r[0] > s["date"]:
                    raise HTTPException(status_code=403, detail="Cette séance n'est pas celle de son groupe.")
            if existe and existe[0]:
                raise HTTPException(status_code=409, detail="Ce pointage a déjà été corrigé par l'encadrement.")
            if statut == "absent":
                raise HTTPException(status_code=403, detail="Seul l'encadrement note une absence non prévenue.")
            if statut == "present":
                f = ent.fenetre(s)
                if not f or not f[0] <= t <= f[1]:
                    raise HTTPException(status_code=403, detail=FENETRE)
            else:
                d = ent.debut(s)
                if not d or t >= d:
                    raise HTTPException(status_code=403, detail="Une absence se signale avant le début de la séance.")
                if not motif:
                    raise HTTPException(status_code=400, detail="Indique le motif de l'absence.")
                if motif == "autre" and not texte:
                    raise HTTPException(status_code=400, detail="Précise le motif de l'absence.")
        cursor.execute(
            "INSERT INTO presences (club_id, seance_id, joueur_id, date, statut, motif, motif_texte, pointe_par, "
            "par_encadrement, pointe_le) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (seance_id, joueur_id) "
            "DO UPDATE SET statut = excluded.statut, motif = excluded.motif, motif_texte = excluded.motif_texte, "
            "pointe_par = excluded.pointe_par, par_encadrement = excluded.par_encadrement, pointe_le = excluded.pointe_le",
            (u["club_id"], seance_id, data.joueur_id, s["date"], statut, motif, texte, u["id"], int(encadrant),
             push.horodatage()))
        conn.commit()
    finally:
        conn.close()
    return {"seance_id": seance_id, "joueur_id": data.joueur_id, "statut": statut, "motif": motif,
            "motif_texte": texte, "par_encadrement": encadrant}


@router.delete("/seances/{seance_id}/presences/{joueur_id}")
def effacer_pointage(seance_id: int, joueur_id: int, u: dict = Depends(utilisateur_courant)):
    """Retour à « sans réponse ». Membre : son propre pointage (pas une correction), jusqu'à la fermeture du pointage."""
    encadrant = a_le_role(u, "entraineur")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        s = _seance(cursor, seance_id, u["club_id"])
        if not encadrant:
            if joueur_id not in joueurs_rattaches(cursor, u["id"]):
                raise HTTPException(status_code=403, detail="Tu ne peux pointer que pour toi ou tes enfants rattachés.")
            cursor.execute("SELECT par_encadrement FROM presences WHERE seance_id = ? AND joueur_id = ?",
                           (seance_id, joueur_id))
            r = cursor.fetchone()
            if r and r[0]:
                raise HTTPException(status_code=409, detail="Ce pointage a déjà été corrigé par l'encadrement.")
            f = ent.fenetre(s)
            if r and (not f or ent.maintenant() > f[1]):
                raise HTTPException(status_code=403, detail="Le pointage de cette séance est fermé.")
        cursor.execute("DELETE FROM presences WHERE seance_id = ? AND joueur_id = ?", (seance_id, joueur_id))
        conn.commit()
    finally:
        conn.close()
    return {"status": "effacé"}


@router.post("/seances")
def creer_seance(data: SeanceModel, u: dict = Depends(exiger("entraineur"))):
    """Séance ponctuelle (stage, séance en plus) d'un groupe, ou de tout le club sans groupe."""
    if data.heure_fin and data.heure_fin <= data.heure_debut:
        raise HTTPException(status_code=400, detail="L'heure de fin doit suivre l'heure de début.")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        if data.groupe_id is not None:
            cursor.execute("SELECT id FROM groupes WHERE id = ? AND club_id = ?", (data.groupe_id, u["club_id"]))
            if not cursor.fetchone():
                raise HTTPException(status_code=404, detail="Groupe introuvable.")
        sid = insert(cursor, "INSERT INTO seances (club_id, groupe_id, titre, date, heure_debut, heure_fin, lieu, statut, "
                             "maj_le) VALUES (?, ?, ?, ?, ?, ?, ?, 'prevue', ?)",
                     (u["club_id"], data.groupe_id, data.titre, data.date.isoformat(), data.heure_debut, data.heure_fin,
                      data.lieu, push.horodatage()))
        conn.commit()
        s = _seance(cursor, sid, u["club_id"])
    finally:
        conn.close()
    return _public(s)


@router.patch("/seances/{seance_id}")
def modifier_seance(seance_id: int, data: SeanceModif, u: dict = Depends(exiger("entraineur"))):
    """Notes de séance (contenu travaillé), horaire ou lieu de cette séance seulement. Personne n'est prévenu."""
    champs = data.model_dump(exclude_unset=True)
    if "heure_debut" in champs and champs["heure_debut"] is None:
        del champs["heure_debut"]
    if "notes" in champs:
        champs["notes"] = (champs["notes"] or "").strip() or None
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        s = _seance(cursor, seance_id, u["club_id"])
        apres = {**s, **champs}
        if apres["heure_fin"] and apres["heure_fin"] <= apres["heure_debut"]:
            raise HTTPException(status_code=400, detail="L'heure de fin doit suivre l'heure de début.")
        if champs:
            champs["maj_le"] = push.horodatage()
            cursor.execute(f"UPDATE seances SET {', '.join(f'{k} = ?' for k in champs)} WHERE id = ?",
                           (*champs.values(), seance_id))
            conn.commit()
    finally:
        conn.close()
    return {**_public(apres), "notes": apres["notes"]}


def _prevenir_groupe(taches: BackgroundTasks, cursor, u: dict, s: dict, titre: str, corps: str):
    comptes = ent.comptes_a_prevenir(cursor, u["club_id"], [s["groupe_id"]] if s["groupe_id"] else None)
    push.notifier(taches, u["club_id"], "entrainements", titre, corps, f"/seance/{s['id']}", comptes=comptes,
                  sauf=(u["id"],), tag=f"seance-{s['id']}")


@router.post("/seances/{seance_id}/annulation")
def annuler_seance(seance_id: int, taches: BackgroundTasks, data: Optional[AnnulationModel] = None,
                   u: dict = Depends(exiger("entraineur"))):
    """Prévient le groupe (comptes rattachés à ses joueurs) si la séance n'a pas commencé. Le motif s'affiche dans
    l'app, jamais dans la notification : il peut être personnel."""
    data = data or AnnulationModel()
    motif = (data.motif or "").strip() or None
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        s = _seance(cursor, seance_id, u["club_id"])
        cursor.execute("UPDATE seances SET statut = 'annulee', motif_annulation = ?, fermeture_id = NULL, maj_le = ? "
                       "WHERE id = ? AND statut = 'prevue'", (motif, push.horodatage(), seance_id))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=409, detail="Séance déjà annulée.")
        conn.commit()
        if data.prevenir and _a_venir(s, ent.maintenant()):
            _prevenir_groupe(taches, cursor, u, s, f"Entraînement annulé : {_nom(s)}",
                             f"Prévu {push.quand(dt.date.fromisoformat(s['date']), s['heure_debut'])}."
                             + (" Motif dans l'app." if motif else ""))
    finally:
        conn.close()
    return _public({**s, "statut": "annulee", "motif_annulation": motif})


@router.post("/seances/{seance_id}/retablissement")
def retablir_seance(seance_id: int, taches: BackgroundTasks, data: Optional[PrevenirModel] = None,
                    u: dict = Depends(exiger("entraineur"))):
    data = data or PrevenirModel()
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        s = _seance(cursor, seance_id, u["club_id"])
        cursor.execute("UPDATE seances SET statut = 'prevue', motif_annulation = NULL, fermeture_id = NULL, maj_le = ? "
                       "WHERE id = ? AND statut = 'annulee'", (push.horodatage(), seance_id))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=409, detail="Cette séance n'est pas annulée.")
        conn.commit()
        if data.prevenir and _a_venir(s, ent.maintenant()):
            q = push.quand(dt.date.fromisoformat(s["date"]), s["heure_debut"], s["lieu"])
            _prevenir_groupe(taches, cursor, u, s, f"Entraînement maintenu : {_nom(s)}", q[0].upper() + q[1:])
    finally:
        conn.close()
    return _public({**s, "statut": "prevue", "motif_annulation": None})


@router.delete("/seances/{seance_id}")
def supprimer_seance(seance_id: int, u: dict = Depends(exiger("entraineur"))):
    """Séance ponctuelle seulement (avec ses pointages) ; celle d'un créneau s'annule."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        s = _seance(cursor, seance_id, u["club_id"])
        if s["creneau_id"] is not None:
            raise HTTPException(status_code=409, detail="Séance d'un créneau : annule-la plutôt.")
        cursor.execute("DELETE FROM presences WHERE seance_id = ?", (seance_id,))
        cursor.execute("DELETE FROM seances WHERE id = ?", (seance_id,))
        conn.commit()
    finally:
        conn.close()
    return {"status": "supprimé"}


# ---------------------------------------------------------------------------
# Statistiques
# ---------------------------------------------------------------------------
def _bilan(u: dict, periode: str, groupe_id: Optional[int], export: bool = False) -> dict:
    """export : taux des joueurs avec les blessures comptées comme des absences prévenues (export_presences)."""
    t = ent.maintenant()
    jour = t.date()
    j30 = jour - dt.timedelta(days=30)
    du = ent.bornes(ent.saison(jour))[0] if periode == "saison" else j30
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT id, nom FROM groupes WHERE club_id = ? ORDER BY LOWER(nom), id", (u["club_id"],))
        noms = {g["id"]: g["nom"] for g in rows(cursor)}
        if groupe_id is not None and groupe_id not in noms:
            raise HTTPException(status_code=404, detail="Groupe introuvable.")
        lignes = [p for p in ent.pointages(cursor, u["club_id"], min(du, j30), t)
                  if groupe_id is None or p.groupe_id == groupe_id]
        vue = regard(cursor, u)
        cursor.execute("SELECT id, nom, prenom, categorie, actif FROM joueurs WHERE club_id = ?", (u["club_id"],))
        joueurs = {j["id"]: j for j in rows(cursor) if vue.voit_fiche(j) and vue.voit_assiduite(j)}
        groupes_de = defaultdict(list)
        for g, ms in ent.membres(cursor, u["club_id"]).items():
            for jid in ms:
                groupes_de[jid].append(noms[g])
    finally:
        conn.close()
    lignes = [p for p in lignes if p.joueur_id in joueurs]
    dans = [p for p in lignes if p.date >= du.isoformat()]
    liste = []
    for jid, ps in ent.par_joueur(dans).items():
        j, c = joueurs[jid], Counter(p.statut for p in ps)
        recents = [p for p in lignes if p.joueur_id == jid and p.date >= j30.isoformat()]
        liste.append({"joueur_id": jid, "nom": j["nom"], "prenom": j["prenom"], "categorie": j["categorie"],
                      "groupes": sorted(groupes_de.get(jid, [])), "seances": len(ps),
                      **{k: c[k] for k in (*ent.STATUTS, ent.SANS_REPONSE)},
                      "pourcentage": (ent.taux(ps, export) or {}).get("pourcentage"),
                      "pourcentage_30j": (ent.taux(recents, export) or {}).get("pourcentage")})
    liste.sort(key=lambda x: (-(x["pourcentage"] if x["pourcentage"] is not None else -1), x["nom"].lower(),
                              x["prenom"].lower(), x["joueur_id"]))
    par_mois, par_groupe = defaultdict(list), defaultdict(list)
    for p in dans:
        par_mois[p.date[:7]].append(p)
        if p.groupe_id:
            par_groupe[p.groupe_id].append(p)
    return {
        "du": du.isoformat(), "au": jour.isoformat(), "seances": len({p.seance_id for p in dans}),
        "pourcentage": (ent.taux(dans) or {}).get("pourcentage"),
        "joueurs": liste,
        "groupes": [{"groupe_id": g, "nom": noms[g], "seances": len({p.seance_id for p in par_groupe[g]}),
                     "pourcentage": (ent.taux(par_groupe[g]) or {}).get("pourcentage")}
                    for g in noms if par_groupe[g]],
        "mois": [{"mois": m, "seances": len({p.seance_id for p in ps}), "pourcentage": (ent.taux(ps) or {}).get("pourcentage")}
                 for m, ps in sorted(par_mois.items())],
        "motifs": dict(Counter(p.motif for p in dans if p.motif and p.statut in ("absent_prevenu", "blesse"))),
    }


Periode = Literal["saison", "30j"]


@router.get("/stats/presences")
def stats_presences(periode: Periode = "saison", groupe_id: Optional[int] = None,
                    u: dict = Depends(exiger("entraineur"))):
    """Taux par joueur (période et 30 derniers jours), par groupe, par mois, répartition des motifs."""
    return _bilan(u, periode, groupe_id)


# Une blessure est une donnée de santé : comptée avec les absences prévenues, jamais nommée dans l'export, taux compris
# (un taux qui l'écarte la redonnerait : blessures = séances − présents × 100 / taux)
EXPORT = ("present", "absent_prevenu", "absent", ent.SANS_REPONSE)


def _cellule(v) -> str:
    """Pas de formule dans un tableur (injection CSV)."""
    texte = "" if v is None else str(v)
    return "'" + texte if texte[:1] in ("=", "+", "-", "@", "\t", "\r") else texte


@router.get("/stats/presences.csv")
def export_presences(periode: Periode = "saison", groupe_id: Optional[int] = None,
                     u: dict = Depends(exiger("bureau"))):
    """Export pour le bureau : une ligne par joueur, séparateur « ; », UTF-8 avec BOM (Excel). Sans motif."""
    b = _bilan(u, periode, groupe_id, export=True)
    sortie = io.StringIO()
    w = csv.writer(sortie, delimiter=";", lineterminator="\r\n")
    w.writerow(["Nom", "Prénom", "Catégorie", "Groupes", "Séances", *(LIBELLES[k] for k in EXPORT), "Taux (%)",
                "Taux 30 jours (%)"])
    for j in b["joueurs"]:
        n = {**{k: j[k] for k in EXPORT}, "absent_prevenu": j["absent_prevenu"] + j["blesse"]}
        w.writerow([_cellule(v) for v in (j["nom"], j["prenom"], j["categorie"], ", ".join(j["groupes"]), j["seances"],
                                          *(n[k] for k in EXPORT), j["pourcentage"], j["pourcentage_30j"])])
    nom = f"presences-{b['du']}-{b['au']}.csv"
    return Response("﻿" + sortie.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{nom}"'})


@router.get("/stats/assiduite")
def get_assiduite(u: dict = Depends(utilisateur_courant)):
    """Ancienne route (plus appelée par l'app) : taux de la saison en cours, mêmes règles de visibilité que les fiches."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        vue = regard(cursor, u)
        stats = ent.assiduites(cursor, u["club_id"])
        cursor.execute("SELECT id, nom, prenom, categorie, actif FROM joueurs WHERE club_id = ?", (u["club_id"],))
        joueurs = [j for j in rows(cursor) if j["id"] in stats and vue.voit_fiche(j) and vue.voit_assiduite(j)]
    finally:
        conn.close()
    joueurs.sort(key=lambda j: (-stats[j["id"]]["present"], j["id"]))
    return [{"joueur_id": j["id"], "nom": f"{j['prenom']} {j['nom']}", **stats[j["id"]]} for j in joueurs]


@router.post("/presences", status_code=410)
def ancien_pointage():
    """Pointage par date de l'app d'avant le lot 4."""
    raise HTTPException(status_code=410, detail="Mets l'application à jour : ferme-la complètement puis rouvre-la.")
