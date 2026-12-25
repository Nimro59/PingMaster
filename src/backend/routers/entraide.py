"""« Qui fait quoi » : listes des jours à domicile et des événements à venir, inscriptions, liste habituelle du club."""
import datetime as dt
from typing import Annotated, List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, Field, StringConstraints

import entraide
import entrainements as ent
import push
from championnat import comptes_de
from comptes import joueurs_rattaches
from database import INTEGRITY_ERRORS, get_db_connection, one, rows
from entraide import Cible
from securite import a_le_role, exiger, utilisateur_courant

router = APIRouter()

Libelle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=60)]
Places = Annotated[int, Field(ge=1, le=20)]
CLE = r"^[tm][0-9]{1,9}$"
INTROUVABLE = "Cette tâche n'existe plus."


class CibleModel(BaseModel):
    """Un jour à domicile, ou un événement."""
    jour: Optional[dt.date] = None
    evenement_id: Optional[int] = None

    def cible(self) -> Cible:
        if (self.jour is None) == (self.evenement_id is None):
            raise HTTPException(status_code=422, detail="Un jour ou un événement.")
        return Cible(self.jour and self.jour.isoformat(), self.evenement_id)


class InscriptionModel(CibleModel):
    """joueur_id : inscrire quelqu'un d'autre (qui gère la liste) ; mot : ce qu'il apporte, une précision."""
    joueur_id: Optional[int] = None
    mot: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)]] = None


class MotModel(BaseModel):
    mot: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)]] = None


class TacheModel(CibleModel):
    libelle: Libelle
    places: Places = 1


class TacheModif(CibleModel):
    libelle: Optional[Libelle] = None
    places: Optional[Places] = None


class LigneModele(BaseModel):
    id: Optional[int] = None
    libelle: Libelle
    places: Places = 1


class ModeleModel(BaseModel):
    taches: List[LigneModele] = Field(max_length=entraide.MAX_TACHES)


class _Vue:
    """Ce qu'il faut pour répondre à un compte : ses proches, les rencontres à domicile, ses droits."""

    def __init__(self, cursor, u: dict):
        self.cursor, self.u = cursor, u
        self.bureau = a_le_role(u, "bureau")
        self.proches = joueurs_rattaches(cursor, u["id"])
        jour = ent.aujourdhui()
        self.du = jour.isoformat()
        self.jours = entraide.a_domicile(cursor, u["club_id"], self.du, (jour + entraide.A_VENIR).isoformat())

    def evenement(self, evenement_id: int) -> dict:
        self.cursor.execute("SELECT * FROM evenements WHERE id = ? AND club_id = ?", (evenement_id, self.u["club_id"]))
        e = one(self.cursor)
        if e is None:
            raise HTTPException(status_code=404, detail="Événement introuvable.")
        return e

    def verifier(self, c: Cible) -> bool:
        """404, 409 si la liste n'est plus ouverte ; vrai si le compte la gère : bureau, capitaine qui reçoit ce jour-là, auteur
        de l'événement."""
        if c.jour:
            if c.jour not in self.jours:
                raise HTTPException(status_code=409 if c.jour < self.du else 404,
                                    detail="Pas de rencontre à domicile à venir ce jour-là.")
            return self.gere_jour(c.jour)
        e = self.evenement(c.evenement_id)
        if e["statut"] == "annule" or not push.a_venir(push.jour(e["date"])):
            raise HTTPException(status_code=409, detail="Événement annulé ou passé : la liste est close.")
        return self.bureau or e["auteur_id"] == self.u["id"]

    def gere_jour(self, jour: str) -> bool:
        return self.bureau or any(r["capitaine_id"] == self.u["id"] for r in self.jours[jour])

    def taches(self, ts: List[dict]) -> List[dict]:
        return [{"cle": t["cle"], "libelle": t["libelle"], "places": t["places"], "inscrits": [
            {"id": i["id"], "nom": push.nom_court(i["prenom"], i["nom"]), "mot": i["mot"],
             "moi": i["utilisateur_id"] == self.u["id"] or i["joueur_id"] in self.proches} for i in t["inscrits"]]} for t in ts]

    def jour(self, jour: str, ts: List[dict]) -> dict:
        return {"jour": jour, "gerer": self.gere_jour(jour), "taches": self.taches(ts),
                "rencontres": [{k: r[k] for k in ("id", "equipe", "adversaire", "heure")} for r in self.jours[jour]]}

    def evt(self, e: dict, ts: List[dict]) -> dict:
        return {**{k: e[k] for k in ("id", "titre", "date", "heure", "lieu")}, "taches": self.taches(ts),
                "gerer": self.bureau or e["auteur_id"] == self.u["id"]}

    def une(self, c: Cible) -> dict:
        ts = entraide.taches(self.cursor, self.u["club_id"], [c])[c]
        return self.jour(c.jour, ts) if c.jour else self.evt(self.evenement(c.evenement_id), ts)


def _tache(cursor, u: dict, c: Cible, cle: str) -> dict:
    """La tâche de cette liste, enregistrée au besoin d'après le modèle."""
    n = int(cle[1:])
    if cle[0] == "m":
        n = entraide.reprendre(cursor, u["club_id"], c.jour, n) if c.jour else None
    cursor.execute("SELECT * FROM entraide_taches WHERE id = ? AND club_id = ? AND retiree = 0", (n, u["club_id"]))
    t = one(cursor)
    if t is None or Cible(t["jour"], t["evenement_id"]) != c:
        raise HTTPException(status_code=404, detail=INTROUVABLE)
    return t


def _exiger(gere: bool):
    if not gere:
        raise HTTPException(status_code=403,
                            detail="Action réservée : bureau, capitaine qui reçoit ce jour-là ou auteur de l'événement.")


@router.get("/entraide")
def lire(jour: Optional[dt.date] = None, evenement_id: Optional[int] = Query(None), u: dict = Depends(utilisateur_courant)):
    """Listes des 8 semaines à venir ; `jour` ou `evenement_id` : une seule. modele : la liste habituelle, pour le bureau."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        v = _Vue(cursor, u)
        if jour or evenement_id:
            c = CibleModel(jour=jour, evenement_id=evenement_id).cible()
            v.verifier(c)
            return v.une(c)
        evts = entraide.evenements_a_venir(cursor, u["club_id"], v.du)
        listes = entraide.taches(cursor, u["club_id"], [*(Cible(jour=j) for j in v.jours),
                                                        *(Cible(evenement_id=e["id"]) for e in evts)])
        habituelle = entraide.modele(cursor, u["club_id"]) if v.bureau else None
        return {"jours": [v.jour(j, listes[Cible(jour=j)]) for j in v.jours if listes[Cible(jour=j)] or v.gere_jour(j)],
                "evenements": [v.evt(e, listes[Cible(evenement_id=e["id"])]) for e in evts],
                "modele": habituelle and [{k: m[k] for k in ("id", "libelle", "places")} for m in habituelle]}
    finally:
        conn.close()


@router.post("/entraide/taches/{cle}/inscrits")
def s_inscrire(cle: Annotated[str, StringConstraints(pattern=CLE)], data: InscriptionModel, taches: BackgroundTasks,
               u: dict = Depends(utilisateur_courant)):
    """« Je m'en charge ». Qui gère la liste peut inscrire un licencié, prévenu par une notification."""
    c = data.cible()
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        v = _Vue(cursor, u)
        gere = v.verifier(c)
        joueur_id, compte_id = entraide.moi_de(cursor, u)
        autre = data.joueur_id is not None and data.joueur_id != joueur_id
        if autre:
            _exiger(gere)
            cursor.execute("SELECT id FROM joueurs WHERE id = ? AND club_id = ? AND actif = 1", (data.joueur_id, u["club_id"]))
            if not cursor.fetchone():
                raise HTTPException(status_code=404, detail="Licencié introuvable.")
            joueur_id, compte_id = data.joueur_id, None
        t = _tache(cursor, u, c, cle)
        cursor.execute("SELECT COUNT(*) FROM entraide_inscrits WHERE tache_id = ?", (t["id"],))
        if cursor.fetchone()[0] >= t["places"]:
            raise HTTPException(status_code=409, detail="Il y a déjà assez de monde pour cette tâche.")
        try:
            cursor.execute("INSERT INTO entraide_inscrits (tache_id, joueur_id, utilisateur_id, mot, par, le) "
                           "VALUES (?, ?, ?, ?, ?, ?)",
                           (t["id"], joueur_id, compte_id, data.mot or None, u["id"], push.horodatage()))
        except INTEGRITY_ERRORS:
            conn.rollback()
            raise HTTPException(status_code=409, detail="Déjà inscrit pour cette tâche.") from None
        e = v.evenement(c.evenement_id) if c.evenement_id else None
        if e and e["reponse"] and not autre:
            # Qui apporte un gâteau vient : sa réponse à l'événement suit, s'il n'en avait pas donné
            cursor.execute("INSERT INTO reponses_evenement (evenement_id, utilisateur_id, statut, accompagnants, maj_le) "
                           "VALUES (?, ?, 'oui', 0, ?) ON CONFLICT (evenement_id, utilisateur_id) DO NOTHING",
                           (e["id"], u["id"], push.horodatage()))
        conn.commit()
        if autre:
            quand = push.quand(push.jour(c.jour or e["date"]), (v.jours[c.jour][0] if c.jour else e)["heure"])
            lien = f"/rencontre/{v.jours[c.jour][0]['id']}" if c.jour else f"/?tab=agenda&evt={e['id']}"
            push.notifier(taches, u["club_id"], "agenda", f"{push.nom_court(u['prenom'], u['nom'])} compte sur toi",
                          f"{t['libelle']} : {e['titre'] if e else 'rencontres à domicile'}, {quand}.", lien,
                          comptes=comptes_de(cursor, [joueur_id]), sauf=(u["id"],), tag=f"entraide-{c.jour or c.evenement_id}")
        return v.une(c)
    finally:
        conn.close()


def _inscription(cursor, u: dict, inscrit_id: int):
    """La vue du compte et la liste de cette inscription, si elle est la sienne ou s'il gère la liste."""
    cursor.execute("""SELECT i.*, t.jour, t.evenement_id FROM entraide_inscrits i JOIN entraide_taches t ON t.id = i.tache_id
        WHERE i.id = ? AND t.club_id = ?""", (inscrit_id, u["club_id"]))
    i = one(cursor)
    if i is None:
        raise HTTPException(status_code=404, detail="Cette inscription n'existe plus.")
    v, c = _Vue(cursor, u), Cible(i["jour"], i["evenement_id"])
    gere = v.verifier(c)
    if not (i["utilisateur_id"] == u["id"] or i["joueur_id"] in v.proches):
        _exiger(gere)
    return v, c


@router.patch("/entraide/inscrits/{inscrit_id}")
def preciser(inscrit_id: int, data: MotModel, u: dict = Depends(utilisateur_courant)):
    """« Tarte aux pommes », « j'arrive à 13 h »."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        v, c = _inscription(cursor, u, inscrit_id)
        cursor.execute("UPDATE entraide_inscrits SET mot = ? WHERE id = ?", (data.mot or None, inscrit_id))
        conn.commit()
        return v.une(c)
    finally:
        conn.close()


@router.delete("/entraide/inscrits/{inscrit_id}")
def se_desinscrire(inscrit_id: int, u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        v, c = _inscription(cursor, u, inscrit_id)
        cursor.execute("DELETE FROM entraide_inscrits WHERE id = ?", (inscrit_id,))
        conn.commit()
        return v.une(c)
    finally:
        conn.close()


@router.post("/entraide/taches")
def ajouter(data: TacheModel, u: dict = Depends(utilisateur_courant)):
    c = data.cible()
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        v = _Vue(cursor, u)
        _exiger(v.verifier(c))
        if len(entraide.taches(cursor, u["club_id"], [c])[c]) >= entraide.MAX_TACHES:
            raise HTTPException(status_code=409, detail=f"{entraide.MAX_TACHES} tâches au plus.")
        entraide.ajouter(cursor, u["club_id"], c, data.libelle, data.places)
        conn.commit()
        return v.une(c)
    finally:
        conn.close()


@router.patch("/entraide/taches/{cle}")
def modifier(cle: Annotated[str, StringConstraints(pattern=CLE)], data: TacheModif, u: dict = Depends(utilisateur_courant)):
    """Pour cette liste seulement : le modèle ne change pas."""
    c = data.cible()
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        v = _Vue(cursor, u)
        _exiger(v.verifier(c))
        t = _tache(cursor, u, c, cle)
        cursor.execute("SELECT COUNT(*) FROM entraide_inscrits WHERE tache_id = ?", (t["id"],))
        if data.places and data.places < cursor.fetchone()[0]:
            raise HTTPException(status_code=409, detail="Plus de personnes sont déjà inscrites : retire d'abord quelqu'un.")
        cursor.execute("UPDATE entraide_taches SET libelle = ?, places = ? WHERE id = ?",
                       (data.libelle or t["libelle"], data.places or t["places"], t["id"]))
        conn.commit()
        return v.une(c)
    finally:
        conn.close()


@router.post("/entraide/taches/{cle}/retrait")
def retirer(cle: Annotated[str, StringConstraints(pattern=CLE)], data: CibleModel, u: dict = Depends(utilisateur_courant)):
    """Inutile cette fois-ci : la tâche et ses inscrits disparaissent de cette liste."""
    c = data.cible()
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        v = _Vue(cursor, u)
        _exiger(v.verifier(c))
        t = _tache(cursor, u, c, cle)
        entraide.effacer(cursor, [t["id"]], retirer=t["modele_id"] is not None)
        conn.commit()
        return v.une(c)
    finally:
        conn.close()


@router.put("/entraide/modele")
def ecrire_modele(data: ModeleModel, u: dict = Depends(exiger("bureau"))):
    """La liste habituelle des jours à domicile, dans cet ordre. Les jours où quelqu'un s'est déjà inscrit à une tâche gardent
    cette tâche telle quelle. Liste vide : plus rien n'est proposé pour les rencontres."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        avant = {m["id"] for m in entraide.modele(cursor, u["club_id"])}
        gardes = set()
        for i, t in enumerate(data.taches):
            if t.id in avant and t.id not in gardes:
                gardes.add(t.id)
                cursor.execute("UPDATE entraide_taches SET libelle = ?, places = ?, ordre = ? WHERE id = ?",
                               (t.libelle, t.places, i, t.id))
            else:
                cursor.execute("INSERT INTO entraide_taches (club_id, libelle, places, ordre, cree_le) VALUES (?, ?, ?, ?, ?)",
                               (u["club_id"], t.libelle, t.places, i, push.horodatage()))
        for m in avant - gardes:
            cursor.execute("DELETE FROM entraide_taches WHERE id = ?", (m,))
        conn.commit()
        return [{k: m[k] for k in ("id", "libelle", "places")} for m in entraide.modele(cursor, u["club_id"])]
    finally:
        conn.close()
