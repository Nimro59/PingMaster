"""« Viens essayer » (lot 17) : page ouverte sans compte, éteinte tant que le bureau ne l'allume pas. Elle montre les horaires et
la salle ; un visiteur y annonce sa venue à une séance : son prénom, enfant, ado ou adulte, et s'il le veut de quoi le joindre.

Vu de l'encadrement seulement. Prénom, contact et mot sont effacés 30 jours après la séance (vie.menage)."""
import datetime as dt
import re
import unicodedata
from typing import Annotated, List, Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, StrictBool, StringConstraints

import entrainements as ent
import push
import qualites
from comptes import club_public
from database import get_db_connection, insert, one, rows
from fftt import cle
from routers.fftt import CLUB_PUBLIC
from securite import exiger

router = APIRouter()

AVANCE = dt.timedelta(days=21)
# Au-delà, un robot plus sûrement qu'une affluence : le visiteur est renvoyé vers le contact du club
PAR_SEANCE, PAR_JOUR = 12, 30
AGES = {"enfant": "Enfant", "ado": "Ado", "adulte": "Adulte"}
PRENOM = re.compile(r"[^\W\d_]+([ '’.-]{1,2}[^\W\d_]+)*\.?")
FERMEE = "Le club n'a pas ouvert cette page pour l'instant."
PLEIN = "Beaucoup de monde s'est déjà annoncé : contacte le club directement."


def _texte(taille: int):
    return Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=taille)]]


class EssaiModel(BaseModel):
    seance_id: int
    prenom: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=40)]
    age: Literal["enfant", "ado", "adulte"]
    contact: _texte(80) = None
    mot: _texte(200) = None


class StatutModel(BaseModel):
    statut: Literal["annonce", "venu", "absent"]


class ReglageModel(BaseModel):
    ouvert: StrictBool
    texte: _texte(400) = None
    contact: _texte(120) = None


def _reglages(cursor, club_id: int) -> dict:
    cursor.execute("SELECT essai_ouvert, essai_texte, essai_contact FROM club WHERE id = ?", (club_id,))
    r = one(cursor) or {}
    return {"ouvert": bool(r.get("essai_ouvert")), "texte": r.get("essai_texte"), "contact": r.get("essai_contact")}


def _seances(cursor, club_id: int) -> List[dict]:
    """Séances ouvertes aux visiteurs : prévues, pas encore commencées, dans les trois semaines."""
    t = ent.maintenant()
    cursor.execute("""SELECT s.id, s.date, s.heure_debut, s.heure_fin, s.lieu, COALESCE(s.titre, g.nom) AS nom
        FROM seances s LEFT JOIN groupes g ON g.id = s.groupe_id
        WHERE s.club_id = ? AND s.statut <> 'annulee' AND s.date BETWEEN ? AND ? ORDER BY s.date, s.heure_debut, s.id""",
                   (club_id, t.date().isoformat(), (t.date() + AVANCE).isoformat()))
    return [s for s in rows(cursor) if not ent.commencee(s, t)]


@router.get("/public/essai")
def page():
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        r, club = _reglages(cursor, CLUB_PUBLIC), club_public(cursor, CLUB_PUBLIC)
        if not r["ouvert"]:
            return {"ouvert": False, "club": {"nom": club["nom"]}}
        ent.assurer(conn, CLUB_PUBLIC)
        cursor.execute("""SELECT c.jour_semaine AS jour, c.heure_debut, c.heure_fin, c.lieu, g.nom FROM creneaux c
            JOIN groupes g ON g.id = c.groupe_id WHERE c.club_id = ? AND c.actif = 1 AND c.saison = ?
            ORDER BY c.jour_semaine, c.heure_debut, c.id""", (CLUB_PUBLIC, ent.saison(ent.aujourdhui())))
        return {**r, "club": {k: club[k] for k in ("nom", "ville", "salle_nom", "salle_adresse")},
                "creneaux": rows(cursor), "seances": _seances(cursor, CLUB_PUBLIC)}
    finally:
        conn.close()


def _nb(cursor, filtre: str, *params) -> int:
    cursor.execute(f"SELECT COUNT(*) FROM essais WHERE club_id = ? AND {filtre}", (CLUB_PUBLIC, *params))
    return cursor.fetchone()[0]


@router.post("/public/essai")
def annoncer(data: EssaiModel, taches: BackgroundTasks):
    """Sans compte : débit limité par adresse (protections.REGLES), et nombre borné par séance et par jour."""
    prenom = unicodedata.normalize("NFC", data.prenom)
    if not PRENOM.fullmatch(prenom):
        raise HTTPException(status_code=422, detail="Écris seulement ton prénom.")
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        if not _reglages(cursor, CLUB_PUBLIC)["ouvert"]:
            raise HTTPException(status_code=409, detail=FERMEE)
        s = next((x for x in _seances(cursor, CLUB_PUBLIC) if x["id"] == data.seance_id), None)
        if s is None:
            raise HTTPException(status_code=409, detail="Cette séance n'est plus possible : choisis-en une autre.")
        reponse = {"status": "ok", "date": s["date"], "heure": s["heure_debut"]}
        cursor.execute("SELECT id, prenom FROM essais WHERE seance_id = ? AND age = ? AND COALESCE(contact, '') = ? "
                       "AND cree_le >= ?",
                       (s["id"], data.age, data.contact or "", push.horodatage(push.maintenant() - dt.timedelta(hours=1))))
        deja = next((e["id"] for e in rows(cursor) if cle(e["prenom"]) == cle(prenom)), None)
        if deja:  # bouton touché deux fois, ou message complété
            cursor.execute("UPDATE essais SET mot = COALESCE(?, mot) WHERE id = ?", (data.mot or None, deja))
            conn.commit()
            return reponse
        if _nb(cursor, "seance_id = ?", s["id"]) >= PAR_SEANCE or _nb(cursor, "cree_le >= ?", push.horodatage()[:10]) >= PAR_JOUR:
            raise HTTPException(status_code=429, detail=PLEIN)
        insert(cursor, "INSERT INTO essais (club_id, seance_id, date, heure, prenom, age, contact, mot, cree_le) "
                       "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
               (CLUB_PUBLIC, s["id"], s["date"], s["heure_debut"], prenom, data.age, data.contact or None, data.mot or None,
                push.horodatage()))
        cursor.execute("SELECT c.entraineur_id FROM seances s JOIN creneaux c ON c.id = s.creneau_id WHERE s.id = ?", (s["id"],))
        r = cursor.fetchone()
        encadrants = [r[0]] if r and r[0] else qualites.comptes(cursor, CLUB_PUBLIC, "entraineur")
        bureau = qualites.comptes(cursor, CLUB_PUBLIC, "bureau")
        conn.commit()
    finally:
        conn.close()
    titre, tag = f"{prenom} vient essayer {push.quand(dt.date.fromisoformat(s['date']), s['heure_debut'])}", f"essai-{s['id']}"
    corps = f"{AGES[data.age]}, séance {s['nom'] or 'du club'}. Pense à l'accueillir."
    push.notifier(taches, CLUB_PUBLIC, "entrainements", titre, corps, "/essais", comptes=encadrants, tag=tag)
    push.notifier(taches, CLUB_PUBLIC, "organisation", titre, corps, "/essais", comptes=bureau, sauf=encadrants, tag=tag)
    return reponse


# ---------------------------------------------------------------------------
# Encadrement
# ---------------------------------------------------------------------------
def de_la_seance(cursor, seance_id: int) -> List[dict]:
    cursor.execute("SELECT id, prenom, age, mot, statut FROM essais WHERE seance_id = ? AND prenom <> '' ORDER BY id",
                   (seance_id,))
    return rows(cursor)


def a_accueillir(cursor, club_id: int) -> int:
    cursor.execute("SELECT COUNT(*) FROM essais WHERE club_id = ? AND date >= ? AND statut = 'annonce' AND prenom <> ''",
                   (club_id, ent.aujourdhui().isoformat()))
    return cursor.fetchone()[0]


def _vue(cursor, club_id: int) -> dict:
    """À venir d'abord, de la plus proche à la plus lointaine ; puis les passées, de la plus récente à la plus ancienne."""
    cursor.execute("""SELECT e.id, e.seance_id, e.date, e.heure, e.prenom, e.age, e.contact, e.mot, e.statut, e.cree_le,
            COALESCE(s.titre, g.nom) AS seance, CASE WHEN s.id IS NULL OR s.statut = 'annulee' THEN 1 ELSE 0 END AS annulee
        FROM essais e LEFT JOIN seances s ON s.id = e.seance_id LEFT JOIN groupes g ON g.id = s.groupe_id
        WHERE e.club_id = ? AND e.prenom <> '' ORDER BY e.date, e.heure, e.id""", (club_id,))
    jour = ent.aujourdhui().isoformat()
    visites = [{**v, "annulee": bool(v["annulee"]), "passee": v["date"] < jour} for v in rows(cursor)]
    return {**_reglages(cursor, club_id),
            "visites": [v for v in visites if not v["passee"]] + [v for v in reversed(visites) if v["passee"]]}


@router.get("/essais")
def lister(u: dict = Depends(exiger("entraineur"))):
    conn = get_db_connection()
    try:
        return _vue(conn.cursor(), u["club_id"])
    finally:
        conn.close()


def _changer(essai_id: int, u: dict, requete: str, *params) -> dict:
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(f"{requete} WHERE id = ? AND club_id = ? AND prenom <> ''", (*params, essai_id, u["club_id"]))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Visiteur introuvable.")
        conn.commit()
        return _vue(cursor, u["club_id"])
    finally:
        conn.close()


@router.patch("/essais/{essai_id}")
def noter(essai_id: int, data: StatutModel, u: dict = Depends(exiger("entraineur"))):
    return _changer(essai_id, u, "UPDATE essais SET statut = ?", data.statut)


@router.delete("/essais/{essai_id}")
def effacer(essai_id: int, u: dict = Depends(exiger("entraineur"))):
    """À la demande du visiteur, ou pour une fausse annonce."""
    return _changer(essai_id, u, "DELETE FROM essais")


@router.put("/admin/essai")
def regler(data: ReglageModel, u: dict = Depends(exiger("bureau"))):
    """Ouvre ou ferme la page, change son texte et le contact affiché à tous."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("UPDATE club SET essai_ouvert = ?, essai_texte = ?, essai_contact = ? WHERE id = ?",
                       (int(data.ouvert), data.texte or None, data.contact or None, u["club_id"]))
        conn.commit()
        return _vue(cursor, u["club_id"])
    finally:
        conn.close()
