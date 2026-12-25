"""Structure des entraînements : groupes et leurs joueurs, créneaux hebdomadaires, fermetures (vacances, salle
indisponible). Lecture : tout le club ; écriture : bureau et admin."""
import datetime as dt
from typing import Annotated, List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import AfterValidator, BaseModel, Field, StringConstraints

import entrainements as ent
import push
from comptes import joueurs_rattaches
from database import get_db_connection, insert, one, rows
from securite import a_le_role, exiger, utilisateur_courant

router = APIRouter(dependencies=[Depends(utilisateur_courant)])

Nom = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Heure = Annotated[str, StringConstraints(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]


def _lieu(v: Optional[str]) -> Optional[str]:
    return " ".join(v.split()) or None if v is not None else None


Lieu = Annotated[Optional[str], Field(max_length=120), AfterValidator(_lieu)]


class GroupeModel(BaseModel):
    nom: Nom


class MembresModel(BaseModel):
    joueur_ids: List[int] = Field(max_length=500)


class CreneauModel(BaseModel):
    groupe_id: int
    jour_semaine: int = Field(ge=0, le=6)  # 0 = lundi
    heure_debut: Heure
    heure_fin: Heure
    lieu: Lieu = None
    entraineur_id: Optional[int] = None
    saison: Optional[Annotated[str, StringConstraints(pattern=r"^\d{4}-\d{4}$")]] = None


class CreneauModif(BaseModel):
    groupe_id: Optional[int] = None
    jour_semaine: Optional[int] = Field(default=None, ge=0, le=6)
    heure_debut: Optional[Heure] = None
    heure_fin: Optional[Heure] = None
    lieu: Lieu = None
    entraineur_id: Optional[int] = None
    actif: Optional[bool] = None


class FermetureModel(BaseModel):
    du: dt.date
    au: dt.date
    groupe_id: Optional[int] = None
    motif: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    prevenir: bool = True


def _groupe(cursor, groupe_id: Optional[int], club_id: int) -> Optional[dict]:
    if groupe_id is None:
        return None
    cursor.execute("SELECT * FROM groupes WHERE id = ? AND club_id = ?", (groupe_id, club_id))
    g = one(cursor)
    if g is None:
        raise HTTPException(status_code=404, detail="Groupe introuvable.")
    return g


def _nom_libre(cursor, club_id: int, nom: str, sauf: int = 0):
    cursor.execute("SELECT id FROM groupes WHERE club_id = ? AND LOWER(nom) = LOWER(?) AND id <> ?", (club_id, nom, sauf))
    if cursor.fetchone():
        raise HTTPException(status_code=409, detail="Un groupe porte déjà ce nom.")


def _entraineur(cursor, utilisateur_id: Optional[int], club_id: int):
    if utilisateur_id is None:
        return
    cursor.execute("SELECT role, actif FROM utilisateurs WHERE id = ? AND club_id = ?", (utilisateur_id, club_id))
    r = one(cursor)
    if not r or not r["actif"] or not a_le_role(r, "entraineur"):
        raise HTTPException(status_code=400, detail="L'entraîneur doit être un compte actif de l'encadrement.")


def _creneau(cursor, creneau_id: int, club_id: int) -> dict:
    cursor.execute("SELECT * FROM creneaux WHERE id = ? AND club_id = ?", (creneau_id, club_id))
    c = one(cursor)
    if c is None:
        raise HTTPException(status_code=404, detail="Créneau introuvable.")
    return c


def _verifier_horaire(c: dict):
    if c["heure_fin"] <= c["heure_debut"]:
        raise HTTPException(status_code=400, detail="L'heure de fin doit suivre l'heure de début.")


def noms_comptes(cursor, ids) -> dict:
    ids = [i for i in set(ids) if i]
    if not ids:
        return {}
    cursor.execute(f"SELECT id, prenom, nom FROM utilisateurs WHERE id IN ({', '.join('?' * len(ids))})", tuple(ids))
    return {r["id"]: push.nom_court(r["prenom"], r["nom"]) for r in rows(cursor)}


@router.get("/groupes")
def lire_groupes(u: dict = Depends(utilisateur_courant)):
    """Groupes et créneaux actifs ; liste des joueurs pour l'encadrement seulement, `mien` pour tous."""
    encadrant = a_le_role(u, "entraineur")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT id, nom FROM groupes WHERE club_id = ? ORDER BY LOWER(nom), id", (u["club_id"],))
        groupes = rows(cursor)
        cursor.execute("SELECT * FROM creneaux WHERE club_id = ? AND actif = 1 ORDER BY jour_semaine, heure_debut, id",
                       (u["club_id"],))
        creneaux = rows(cursor)
        noms = noms_comptes(cursor, [c["entraineur_id"] for c in creneaux])
        membres = ent.membres(cursor, u["club_id"])
        proches = joueurs_rattaches(cursor, u["id"])
    finally:
        conn.close()
    res = []
    for g in groupes:
        ids = sorted(membres.get(g["id"], {}))
        res.append({
            **g,
            "nb_joueurs": len(ids),
            "mien": bool(proches & set(ids)),
            "creneaux": [{k: c[k] for k in ("id", "jour_semaine", "heure_debut", "heure_fin", "lieu", "entraineur_id",
                                             "saison")} | {"entraineur": noms.get(c["entraineur_id"])}
                         for c in creneaux if c["groupe_id"] == g["id"]],
            **({"joueurs": ids} if encadrant else {}),
        })
    return res


@router.post("/groupes")
def creer_groupe(data: GroupeModel, u: dict = Depends(exiger("bureau"))):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        _nom_libre(cursor, u["club_id"], data.nom)
        gid = insert(cursor, "INSERT INTO groupes (club_id, nom, cree_le) VALUES (?, ?, ?)",
                     (u["club_id"], data.nom, push.horodatage()))
        conn.commit()
    finally:
        conn.close()
    return {"id": gid, "nom": data.nom}


@router.patch("/groupes/{groupe_id}")
def renommer_groupe(groupe_id: int, data: GroupeModel, u: dict = Depends(exiger("bureau"))):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        _groupe(cursor, groupe_id, u["club_id"])
        _nom_libre(cursor, u["club_id"], data.nom, groupe_id)
        cursor.execute("UPDATE groupes SET nom = ? WHERE id = ?", (data.nom, groupe_id))
        conn.commit()
    finally:
        conn.close()
    return {"id": groupe_id, "nom": data.nom}


@router.delete("/groupes/{groupe_id}")
def supprimer_groupe(groupe_id: int, u: dict = Depends(exiger("bureau"))):
    """Seulement sans aucun pointage : l'historique des présences ne se perd pas."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        _groupe(cursor, groupe_id, u["club_id"])
        cursor.execute("SELECT COUNT(*) FROM presences p JOIN seances s ON s.id = p.seance_id WHERE s.groupe_id = ?",
                       (groupe_id,))
        if cursor.fetchone()[0]:
            raise HTTPException(status_code=409, detail="Ce groupe a déjà des présences : il ne peut plus être supprimé.")
        cursor.execute("DELETE FROM venues WHERE seance_id IN (SELECT id FROM seances WHERE groupe_id = ?)", (groupe_id,))
        cursor.execute("DELETE FROM seances WHERE groupe_id = ?", (groupe_id,))
        for table in ("fermetures", "creneaux", "joueur_groupes"):
            cursor.execute(f"DELETE FROM {table} WHERE groupe_id = ?", (groupe_id,))
        cursor.execute("DELETE FROM groupes WHERE id = ?", (groupe_id,))
        conn.commit()
    finally:
        conn.close()
    return {"status": "supprimé"}


@router.put("/groupes/{groupe_id}/joueurs")
def fixer_joueurs(groupe_id: int, data: MembresModel, u: dict = Depends(exiger("bureau"))):
    """Liste complète des joueurs du groupe ; un nouveau venu compte à partir d'aujourd'hui."""
    voulus = set(data.joueur_ids)
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        _groupe(cursor, groupe_id, u["club_id"])
        if voulus:
            cursor.execute(f"SELECT id FROM joueurs WHERE club_id = ? AND actif = 1 AND id IN ({', '.join('?' * len(voulus))})",
                           (u["club_id"], *voulus))
            if len(cursor.fetchall()) != len(voulus):
                raise HTTPException(status_code=404, detail="Licencié introuvable.")
        cursor.execute("SELECT joueur_id FROM joueur_groupes WHERE groupe_id = ?", (groupe_id,))
        presents = {r[0] for r in cursor.fetchall()}
        cursor.executemany("DELETE FROM joueur_groupes WHERE groupe_id = ? AND joueur_id = ?",
                           [(groupe_id, j) for j in presents - voulus])
        jour = ent.aujourdhui().isoformat()
        cursor.executemany("INSERT INTO joueur_groupes (joueur_id, groupe_id, depuis) VALUES (?, ?, ?)",
                           [(j, groupe_id, jour) for j in sorted(voulus - presents)])
        conn.commit()
    finally:
        conn.close()
    return {"id": groupe_id, "joueurs": sorted(voulus)}


@router.get("/entraineurs")
def lire_entraineurs(u: dict = Depends(exiger("bureau"))):
    """Comptes actifs de l'encadrement, pour choisir l'entraîneur d'un créneau."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT id, prenom, nom, role FROM utilisateurs WHERE club_id = ? AND actif = 1 "
                       "AND role IN ('entraineur', 'bureau', 'admin') ORDER BY LOWER(prenom), LOWER(nom), id",
                       (u["club_id"],))
        return rows(cursor)
    finally:
        conn.close()


@router.post("/creneaux")
def creer_creneau(data: CreneauModel, u: dict = Depends(exiger("bureau"))):
    """Saison par défaut : celle d'aujourd'hui. Les séances des 8 prochaines semaines sont créées aussitôt."""
    jour = ent.aujourdhui()
    c = data.model_dump()
    c["saison"] = c["saison"] or ent.saison(jour)
    _verifier_horaire(c)
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        _groupe(cursor, data.groupe_id, u["club_id"])
        _entraineur(cursor, data.entraineur_id, u["club_id"])
        cid = insert(cursor, "INSERT INTO creneaux (club_id, groupe_id, jour_semaine, heure_debut, heure_fin, lieu, "
                             "entraineur_id, saison, actif, maj_le) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?)",
                     (u["club_id"], c["groupe_id"], c["jour_semaine"], c["heure_debut"], c["heure_fin"], c["lieu"],
                      c["entraineur_id"], c["saison"], push.horodatage()))
        n = ent.generer(cursor, u["club_id"], jour)
        conn.commit()
    finally:
        conn.close()
    return {"id": cid, **c, "actif": True, "seances_creees": n}


@router.patch("/creneaux/{creneau_id}")
def modifier_creneau(creneau_id: int, data: CreneauModif, u: dict = Depends(exiger("bureau"))):
    """Champs absents inchangés ; `entraineur_id` à null retire l'entraîneur. Les séances déjà passées, celles
    d'aujourd'hui et celles retouchées à la main ne changent pas."""
    champs = data.model_dump(exclude_unset=True)
    jour = ent.aujourdhui()
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        avant = _creneau(cursor, creneau_id, u["club_id"])
        if "groupe_id" in champs:
            if champs["groupe_id"] is None:
                raise HTTPException(status_code=400, detail="Un créneau appartient toujours à un groupe.")
            _groupe(cursor, champs["groupe_id"], u["club_id"])
        if champs.get("entraineur_id") is not None:
            _entraineur(cursor, champs["entraineur_id"], u["club_id"])
        for cle in ("jour_semaine", "heure_debut", "heure_fin", "actif"):
            if cle in champs and champs[cle] is None:
                del champs[cle]
        if "actif" in champs:
            champs["actif"] = int(champs["actif"])
        apres = {**avant, **champs}
        _verifier_horaire(apres)
        champs["maj_le"] = push.horodatage()
        cursor.execute(f"UPDATE creneaux SET {', '.join(f'{k} = ?' for k in champs)} WHERE id = ?",
                       (*champs.values(), creneau_id))
        ent.replanifier(cursor, apres, avant, jour)
        conn.commit()
    finally:
        conn.close()
    return {k: v for k, v in {**apres, "actif": bool(apres["actif"])}.items() if k not in ("club_id", "maj_le")}


@router.delete("/creneaux/{creneau_id}")
def supprimer_creneau(creneau_id: int, u: dict = Depends(exiger("bureau"))):
    """Désactivé, ses séances à venir jamais retouchées effacées ; effacé tout à fait s'il ne garde aucune séance."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        avant = _creneau(cursor, creneau_id, u["club_id"])
        cursor.execute("UPDATE creneaux SET actif = 0, maj_le = ? WHERE id = ?", (push.horodatage(), creneau_id))
        ent.replanifier(cursor, {**avant, "actif": 0}, avant, ent.aujourdhui())
        cursor.execute("SELECT COUNT(*) FROM seances WHERE creneau_id = ?", (creneau_id,))
        if cursor.fetchone()[0] == 0:
            cursor.execute("DELETE FROM creneaux WHERE id = ?", (creneau_id,))
        conn.commit()
    finally:
        conn.close()
    return {"status": "supprimé"}


@router.get("/fermetures")
def lire_fermetures(u: dict = Depends(utilisateur_courant)):
    """Fermetures de la saison en cours, à venir d'abord par date."""
    debut = ent.bornes(ent.saison(ent.aujourdhui()))[0].isoformat()
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""SELECT f.id, f.groupe_id, g.nom AS groupe, f.du, f.au, f.motif FROM fermetures f
            LEFT JOIN groupes g ON g.id = f.groupe_id WHERE f.club_id = ? AND f.au >= ? ORDER BY f.du, f.id""",
                       (u["club_id"], debut))
        return rows(cursor)
    finally:
        conn.close()


@router.post("/fermetures")
def creer_fermeture(data: FermetureModel, taches: BackgroundTasks, u: dict = Depends(exiger("bureau"))):
    """Annule les séances des créneaux sur la période (passées comprises : elles sortent des statistiques) ; les
    séances générées plus tard naissent annulées. Prévient les groupes concernés si la période n'est pas finie."""
    if data.au < data.du:
        raise HTTPException(status_code=400, detail="La fin de la fermeture doit suivre son début.")
    if (data.au - data.du).days > 366:
        raise HTTPException(status_code=400, detail="Une fermeture dure au plus un an.")
    jour = ent.aujourdhui()
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        g = _groupe(cursor, data.groupe_id, u["club_id"])
        fid = insert(cursor, "INSERT INTO fermetures (club_id, groupe_id, du, au, motif, cree_par, cree_le) "
                             "VALUES (?, ?, ?, ?, ?, ?, ?)",
                     (u["club_id"], data.groupe_id, data.du.isoformat(), data.au.isoformat(), data.motif, u["id"],
                      push.horodatage()))
        ent.appliquer_fermetures(cursor, u["club_id"], fid)
        cursor.execute("SELECT COUNT(*) FROM seances WHERE fermeture_id = ?", (fid,))
        n = cursor.fetchone()[0]
        cursor.execute("SELECT id FROM groupes WHERE club_id = ?", (u["club_id"],))
        comptes = ent.comptes_a_prevenir(cursor, u["club_id"], [g["id"]] if g else [r[0] for r in cursor.fetchall()])
        conn.commit()
    finally:
        conn.close()
    if data.prevenir and data.au >= jour:
        periode = (f"Le {push.quand(data.du)}" if data.du == data.au
                   else f"Du {push.quand(data.du)} au {push.quand(data.au)}")
        push.notifier(taches, u["club_id"], "entrainements", f"Pas d'entraînement : {data.motif}",
                      periode + (f", {g['nom']}" if g else ""), "/seances", comptes=comptes, sauf=(u["id"],),
                      tag=f"fermeture-{fid}")
    return {"id": fid, "groupe_id": data.groupe_id, "groupe": g["nom"] if g else None, "du": data.du.isoformat(),
            "au": data.au.isoformat(), "motif": data.motif, "seances_annulees": n}


@router.delete("/fermetures/{fermeture_id}")
def supprimer_fermeture(fermeture_id: int, u: dict = Depends(exiger("bureau"))):
    """Ses séances reprennent (sauf si une autre fermeture les couvre). Personne n'est prévenu."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT id FROM fermetures WHERE id = ? AND club_id = ?", (fermeture_id, u["club_id"]))
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="Fermeture introuvable.")
        cursor.execute("UPDATE seances SET statut = 'prevue', motif_annulation = NULL, fermeture_id = NULL "
                       "WHERE fermeture_id = ?", (fermeture_id,))
        cursor.execute("DELETE FROM fermetures WHERE id = ?", (fermeture_id,))
        ent.appliquer_fermetures(cursor, u["club_id"])
        conn.commit()
    finally:
        conn.close()
    return {"status": "supprimé"}
