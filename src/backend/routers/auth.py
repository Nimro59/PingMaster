"""Comptes et authentification : inscription, connexion, profil « Moi »."""
import re
from typing import Annotated, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, StringConstraints

from comptes import admins_actifs, compte, profil
from database import INTEGRITY_ERRORS, get_db_connection, insert, one
from securite import (a_le_role, creer_jeton, est_admin_email, hacher, normaliser_code, noter_echec,
                      utilisateur_courant, verifier, verifier_factice, verifier_limite)

router = APIRouter()

Nom = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Mdp = Annotated[str, Field(min_length=8, max_length=128)]
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
TELEPHONE = re.compile(r"\+?[0-9][0-9 .\-]{7,20}")


class InscriptionModel(BaseModel):
    email: str = Field(max_length=254)
    mdp: Mdp
    prenom: Nom
    nom: Nom
    code_club: str = Field(default="", max_length=128)
    consentement: bool = False


class ConnexionModel(BaseModel):
    email: str = Field(max_length=254)
    mdp: str = Field(max_length=128)


class ProfilModel(BaseModel):
    """telephone vide : effacé (et retiré de l'annuaire)."""
    prenom: Optional[Nom] = None
    nom: Optional[Nom] = None
    telephone: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=25)]] = None
    annuaire: Optional[bool] = None


class MdpModel(BaseModel):
    ancien: str = Field(max_length=128)
    nouveau: Mdp


class LienDemande(BaseModel):
    joueur_id: int
    lien: Literal["moi", "enfant"]


class RattachementModel(BaseModel):
    joueurs: List[LienDemande] = Field(min_length=1, max_length=20)


class SuppressionModel(BaseModel):
    mdp: str = Field(max_length=128)


def session(cursor, u: dict) -> dict:
    return {"jeton": creer_jeton(u["id"], u["jeton_version"]), "utilisateur": profil(cursor, u)}


@router.post("/auth/inscription")
def inscription(data: InscriptionModel, request: Request):
    verifier_limite(request)
    if not data.consentement:
        raise HTTPException(status_code=400, detail="Tu dois accepter la politique de confidentialité.")
    email = data.email.strip().lower()
    if not EMAIL.match(email):
        raise HTTPException(status_code=400, detail="Adresse e-mail invalide.")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        admin = est_admin_email(email) and admins_actifs(cursor, 1) == 0
        cursor.execute("SELECT code_invitation_hash FROM club WHERE id = 1")
        code_hash = cursor.fetchone()[0]
        if code_hash is None:
            if not admin:
                raise HTTPException(status_code=400, detail="Le club n'a pas encore ouvert les inscriptions.")
        elif not verifier(normaliser_code(data.code_club), code_hash):
            noter_echec(request)
            raise HTTPException(status_code=400, detail="Code club invalide.")
        cursor.execute("SELECT id FROM utilisateurs WHERE email = ?", (email,))
        if cursor.fetchone():
            raise HTTPException(status_code=409, detail="Un compte existe déjà avec cet e-mail.")
        try:
            uid = insert(
                cursor,
                "INSERT INTO utilisateurs (club_id, email, mdp_hash, prenom, nom, role, consenti_le, derniere_connexion) "
                "VALUES (1, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                (email, hacher(data.mdp), data.prenom, data.nom, "admin" if admin else "membre"),
            )
            conn.commit()
        except INTEGRITY_ERRORS:
            conn.rollback()
            raise HTTPException(status_code=409, detail="Un compte existe déjà avec cet e-mail.")
        return session(cursor, compte(cursor, uid))
    finally:
        conn.close()


@router.post("/auth/connexion")
def connexion(data: ConnexionModel, request: Request):
    email = data.email.strip().lower()
    verifier_limite(request, email)
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT * FROM utilisateurs WHERE email = ?", (email,))
        u = one(cursor)
        if u is None:
            verifier_factice(data.mdp)
        if u is None or not verifier(data.mdp, u["mdp_hash"]):
            noter_echec(request, email)
            raise HTTPException(status_code=401, detail="E-mail ou mot de passe incorrect.")
        if not u["actif"]:
            raise HTTPException(status_code=403, detail="Ce compte est désactivé.")
        secours = est_admin_email(email) and admins_actifs(cursor, u["club_id"]) == 0
        role = "admin" if secours else u["role"]
        cursor.execute(
            "UPDATE utilisateurs SET role = ?, derniere_connexion = CURRENT_TIMESTAMP WHERE id = ?",
            (role, u["id"]),
        )
        conn.commit()
        return session(cursor, compte(cursor, u["id"]))
    finally:
        conn.close()


@router.get("/moi")
def lire_moi(u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    try:
        return profil(conn.cursor(), u)
    finally:
        conn.close()


@router.patch("/moi")
def modifier_moi(data: ProfilModel, u: dict = Depends(utilisateur_courant)):
    """Téléphone et annuaire (lot 7) : le numéro n'est visible des autres membres que si annuaire est vrai."""
    champs = {k: getattr(data, k) for k in ("prenom", "nom") if getattr(data, k) is not None}
    if data.telephone is not None:
        tel = " ".join(data.telephone.split())
        if tel and not TELEPHONE.fullmatch(tel):
            raise HTTPException(status_code=400, detail="Numéro de téléphone invalide.")
        champs["telephone"] = tel or None
    telephone = champs["telephone"] if "telephone" in champs else u.get("telephone")
    if data.annuaire is not None:
        if data.annuaire and not telephone:
            raise HTTPException(status_code=400, detail="Ajoute d'abord ton numéro de téléphone.")
        champs["annuaire"] = int(data.annuaire)
    if not telephone:
        champs["annuaire"] = 0
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        if champs:
            cursor.execute(f"UPDATE utilisateurs SET {', '.join(f'{k} = ?' for k in champs)} WHERE id = ?",
                           (*champs.values(), u["id"]))
        conn.commit()
        return profil(cursor, compte(cursor, u["id"]))
    finally:
        conn.close()


@router.post("/moi/mdp")
def changer_mdp(data: MdpModel, u: dict = Depends(utilisateur_courant)):
    """Nouveau mot de passe : les autres appareils sont déconnectés, celui-ci reçoit un nouveau jeton."""
    if not verifier(data.ancien, u["mdp_hash"]):
        raise HTTPException(status_code=400, detail="Mot de passe actuel incorrect.")
    version = u["jeton_version"] + 1
    conn = get_db_connection()
    try:
        conn.cursor().execute(
            "UPDATE utilisateurs SET mdp_hash = ?, doit_changer_mdp = 0, jeton_version = ? WHERE id = ?",
            (hacher(data.nouveau), version, u["id"]),
        )
        conn.commit()
    finally:
        conn.close()
    return {"jeton": creer_jeton(u["id"], version)}


@router.post("/moi/joueurs")
def demander_rattachements(data: RattachementModel, u: dict = Depends(utilisateur_courant)):
    """Rattache le compte à des licenciés (soi, ses enfants) : à valider par le bureau,
    sauf si le demandeur est lui-même du bureau. Tout ou rien."""
    statut = "valide" if a_le_role(u, "bureau") else "en_attente"
    valide_par = u["id"] if statut == "valide" else None
    valide_le = "CURRENT_TIMESTAMP" if valide_par else "NULL"
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        vus = set()
        for d in data.joueurs:
            if d.joueur_id in vus:
                raise HTTPException(status_code=409, detail="Ce licencié figure deux fois dans la demande.")
            vus.add(d.joueur_id)
            cursor.execute(
                "SELECT id FROM joueurs WHERE id = ? AND club_id = ? AND actif = 1", (d.joueur_id, u["club_id"])
            )
            if not cursor.fetchone():
                raise HTTPException(status_code=404, detail="Licencié introuvable.")
            cursor.execute(
                "SELECT id, statut FROM utilisateur_joueurs WHERE utilisateur_id = ? AND joueur_id = ?",
                (u["id"], d.joueur_id),
            )
            existant = one(cursor)
            if existant and existant["statut"] != "refuse":
                raise HTTPException(status_code=409, detail="Ce licencié est déjà rattaché à ton compte.")
            if d.lien == "moi":
                cursor.execute(
                    "SELECT COUNT(*) FROM utilisateur_joueurs "
                    "WHERE utilisateur_id = ? AND lien = 'moi' AND statut <> 'refuse'",
                    (u["id"],),
                )
                if cursor.fetchone()[0]:
                    raise HTTPException(status_code=409, detail="Ton compte est déjà rattaché à ton propre licencié.")
                cursor.execute(
                    "SELECT COUNT(*) FROM utilisateur_joueurs "
                    "WHERE joueur_id = ? AND lien = 'moi' AND statut = 'valide' AND utilisateur_id <> ?",
                    (d.joueur_id, u["id"]),
                )
                if cursor.fetchone()[0]:
                    raise HTTPException(status_code=409, detail="Ce licencié est déjà rattaché à un autre compte.")
            if existant:
                cursor.execute(
                    "UPDATE utilisateur_joueurs SET lien = ?, statut = ?, cree_le = CURRENT_TIMESTAMP, "
                    f"valide_par = ?, valide_le = {valide_le} WHERE id = ?",
                    (d.lien, statut, valide_par, existant["id"]),
                )
            else:
                cursor.execute(
                    "INSERT INTO utilisateur_joueurs (utilisateur_id, joueur_id, lien, statut, valide_par, valide_le) "
                    f"VALUES (?, ?, ?, ?, ?, {valide_le})",
                    (u["id"], d.joueur_id, d.lien, statut, valide_par),
                )
        conn.commit()
        return profil(cursor, u)
    finally:
        conn.close()


@router.delete("/moi/joueurs/{lien_id}")
def retirer_rattachement(lien_id: int, u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("DELETE FROM utilisateur_joueurs WHERE id = ? AND utilisateur_id = ?", (lien_id, u["id"]))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Rattachement introuvable.")
        conn.commit()
        return profil(cursor, u)
    finally:
        conn.close()


@router.delete("/moi")
def supprimer_compte(data: SuppressionModel, u: dict = Depends(utilisateur_courant)):
    """Suppression du compte (RGPD) : rattachements, appareils, préférences, lectures, réponses aux événements, votes et
    directs effacés ; messages, annonces et événements anonymisés. Les fiches licenciés restent (données du club)."""
    if not verifier(data.mdp, u["mdp_hash"]):
        raise HTTPException(status_code=400, detail="Mot de passe incorrect.")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        if u["role"] == "admin" and admins_actifs(cursor, u["club_id"], sauf=u["id"]) == 0:
            raise HTTPException(
                status_code=409,
                detail="Tu es le seul administrateur : nomme un autre admin avant de supprimer ton compte.",
            )
        # Dans cet ordre : les tickets n'ont pas de clé étrangère, les appareils et préférences en ont une (PostgreSQL)
        cursor.execute("DELETE FROM tickets_push WHERE appareil_id IN "
                       "(SELECT id FROM appareils WHERE utilisateur_id = ?)", (u["id"],))
        cursor.execute("DELETE FROM appareils WHERE utilisateur_id = ?", (u["id"],))
        cursor.execute("DELETE FROM preferences_notif WHERE utilisateur_id = ?", (u["id"],))
        for table in ("canal_etats", "reponses_evenement", "sondage_votes"):
            cursor.execute(f"DELETE FROM {table} WHERE utilisateur_id = ?", (u["id"],))
        cursor.execute("DELETE FROM lives WHERE compte_id = ?", (u["id"],))
        cursor.execute("UPDATE evenements SET auteur_id = NULL WHERE auteur_id = ?", (u["id"],))
        cursor.execute("DELETE FROM passagers WHERE covoiturage_id IN "
                       "(SELECT id FROM covoiturages WHERE conducteur_id = ?)", (u["id"],))
        cursor.execute("DELETE FROM covoiturages WHERE conducteur_id = ?", (u["id"],))
        for table, colonne in (("creneaux", "entraineur_id"), ("presences", "pointe_par"), ("fermetures", "cree_par"),
                               ("equipes", "capitaine_id"), ("disponibilites", "maj_par"), ("passagers", "inscrit_par"),
                               ("messages", "epingle_par"), ("droit_image", "par"), ("dossiers", "maj_par"),
                               ("sondages", "auteur_id"), ("signalements", "auteur_id"), ("signalements", "traite_par"),
                               ("photos", "auteur_id"), ("salle_etats", "par")):
            cursor.execute(f"UPDATE {table} SET {colonne} = NULL WHERE {colonne} = ?", (u["id"],))
        cursor.execute("DELETE FROM utilisateur_joueurs WHERE utilisateur_id = ?", (u["id"],))
        cursor.execute("UPDATE utilisateur_joueurs SET valide_par = NULL WHERE valide_par = ?", (u["id"],))
        cursor.execute("UPDATE imports SET utilisateur_id = NULL WHERE utilisateur_id = ?", (u["id"],))
        for table in ("posts", "messages"):
            cursor.execute(
                f"UPDATE {table} SET auteur = 'Ancien membre', auteur_id = NULL WHERE auteur_id = ?", (u["id"],)
            )
        cursor.execute("DELETE FROM utilisateurs WHERE id = ?", (u["id"],))
        conn.commit()
    finally:
        conn.close()
    return {"status": "supprimé"}
