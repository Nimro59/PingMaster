"""Comptes et authentification : inscription, connexion, profil « Moi »."""
import re
from typing import Annotated, List, Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel, Field, StringConstraints

import mdp as politique
import protections
import push
import qualites
import salons
from canaux import effacer_prives
from comptes import admins_actifs, compte, profil
from database import INTEGRITY_ERRORS, get_db_connection, insert, one
from securite import (TEMP_EXPIRE, a_le_role, appareil_connu, calcul, confirmer_mdp, creer_jeton, est_admin_email,
                      fermer_sessions, hacher, jeton_appareil, journaliser, liberer, mdp_temp_expire, normaliser_code,
                      noter_echec, reserver, utilisateur_courant, verifier, verifier_factice, verifier_limite)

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
    """appareil : jeton d'appareil reçu à la dernière connexion réussie sur cet appareil (securite.jeton_appareil)."""
    email: str = Field(max_length=254)
    mdp: str = Field(max_length=128)
    appareil: Optional[str] = Field(default=None, max_length=512)


class ProfilModel(BaseModel):
    """telephone vide : effacé (et retiré de l'annuaire)."""
    prenom: Optional[Nom] = None
    nom: Optional[Nom] = None
    telephone: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=25)]] = None
    annuaire: Optional[bool] = None
    prive: Optional[bool] = None
    lecture: Optional[bool] = None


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
    return {"jeton": creer_jeton(u["id"], u["jeton_version"]), "appareil": jeton_appareil(u["id"]),
            "utilisateur": profil(cursor, u)}


@router.post("/auth/inscription")
def inscription(data: InscriptionModel, request: Request):
    verifier_limite(request, famille="code")
    if not data.consentement:
        raise HTTPException(status_code=400, detail="Tu dois accepter la politique de confidentialité.")
    email = data.email.strip().lower()
    if not EMAIL.match(email):
        raise HTTPException(status_code=400, detail="Adresse e-mail invalide.")
    motif = politique.refus(data.mdp, email, data.prenom, data.nom)
    if motif:
        raise HTTPException(status_code=400, detail=motif)
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        admin = est_admin_email(email) and admins_actifs(cursor, 1) == 0
        cursor.execute("SELECT code_invitation_hash FROM club WHERE id = 1")
        code_hash = cursor.fetchone()[0]
        if code_hash is None and not admin:
            raise HTTPException(status_code=400, detail="Le club n'a pas encore ouvert les inscriptions.")
        # Une seule place de calcul pour le code et le mot de passe : un refus faute de place précède tout calcul
        with calcul(request):
            if code_hash is not None and not verifier(normaliser_code(data.code_club), code_hash):
                noter_echec(request, famille="code")
                journaliser("code_club_invalide", request)
                raise HTTPException(status_code=400, detail="Code club invalide.")
            cursor.execute("SELECT id FROM utilisateurs WHERE email = ?", (email,))
            if cursor.fetchone():
                noter_echec(request, famille="code")  # chercher les e-mails inscrits coûte aussi des essais
                raise HTTPException(status_code=409, detail="Un compte existe déjà avec cet e-mail.")
            # Quota du club décompté ici seulement : des essais sans le bon code ne bloquent pas les vraies inscriptions
            if not admin and (attente := protections.quota_inscription()):
                journaliser("limite_debit", request, detail="inscriptions")
                raise HTTPException(status_code=429, detail=protections.TROP, headers=protections.reessai(attente))
            mdp_hash = hacher(data.mdp)
        try:
            uid = insert(
                cursor,
                "INSERT INTO utilisateurs (club_id, email, mdp_hash, prenom, nom, role, consenti_le, derniere_connexion) "
                "VALUES (1, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                (email, mdp_hash, data.prenom, data.nom, "admin" if admin else "membre"),
            )
            conn.commit()
            journaliser("secours_admin" if admin else "inscription", request, utilisateur_id=uid)
        except INTEGRITY_ERRORS:
            conn.rollback()
            raise HTTPException(status_code=409, detail="Un compte existe déjà avec cet e-mail.")
        return session(cursor, compte(cursor, uid))
    finally:
        conn.close()


@router.post("/auth/connexion")
def connexion(data: ConnexionModel, request: Request):
    email = data.email.strip().lower()
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT * FROM utilisateurs WHERE email = ?", (email,))
        u = one(cursor)
        appareil = appareil_connu(data.appareil, u["id"] if u else None)
        with calcul(request, u["id"] if appareil else None):
            tentative = reserver(request, email, appareil=appareil)
            if u is None:
                verifier_factice(data.mdp)
            bon = u is not None and verifier(data.mdp, u["mdp_hash"])
        if not bon:
            # Requête anonyme : le compte essayé est la cible
            journaliser("connexion_echec", request, cible_id=u["id"] if u else None)
            raise HTTPException(status_code=401, detail="E-mail ou mot de passe incorrect.")
        liberer(tentative)
        if not u["actif"]:
            raise HTTPException(status_code=403, detail="Ce compte est désactivé.")
        if mdp_temp_expire(u):
            journaliser("mdp_temporaire_expire", request, utilisateur_id=u["id"])
            raise HTTPException(status_code=401, detail=TEMP_EXPIRE)
        secours = est_admin_email(email) and admins_actifs(cursor, u["club_id"]) == 0
        if secours:
            cursor.execute("UPDATE utilisateurs SET role = 'admin' WHERE id = ?", (u["id"],))
        # Seule la date change sinon : un changement de rôle fait au même instant n'est pas écrasé
        cursor.execute("UPDATE utilisateurs SET derniere_connexion = CURRENT_TIMESTAMP WHERE id = ?", (u["id"],))
        conn.commit()
        if secours or u["role"] in ("bureau", "admin"):
            journaliser("secours_admin" if secours else "connexion_privilegiee", request, utilisateur_id=u["id"])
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
    """Téléphone et annuaire (lot 7) : le numéro n'est visible des autres membres que si annuaire est vrai. prive : accepte
    les messages privés (lot 14) ; lecture : confirmations de lecture des messages (lot 16)."""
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
    for k in ("prive", "lecture"):
        if getattr(data, k) is not None:
            champs[k] = int(getattr(data, k))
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
def changer_mdp(data: MdpModel, request: Request, u: dict = Depends(utilisateur_courant)):
    """Nouveau mot de passe : les autres appareils sont déconnectés, celui-ci reçoit un nouveau jeton.
    L'ancien mot de passe est exigé, avec le même plafond d'essais qu'une connexion (jeton volé)."""
    with calcul(request, u["id"]):
        tentative = reserver(request, str(u["id"]), "compte")
        if not verifier(data.ancien, u["mdp_hash"]):
            journaliser("connexion_echec", request, utilisateur_id=u["id"], detail="changement de mot de passe")
            raise HTTPException(status_code=400, detail="Mot de passe actuel incorrect.")
        liberer(tentative)
        motif = politique.refus(data.nouveau, u["email"], u["prenom"], u["nom"])
        if motif or verifier(data.nouveau, u["mdp_hash"]):
            raise HTTPException(status_code=400, detail=motif or "Choisis un mot de passe différent de l'actuel.")
        mdp_hash = hacher(data.nouveau)
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        version = fermer_sessions(cursor, u)
        cursor.execute("UPDATE utilisateurs SET mdp_hash = ?, doit_changer_mdp = 0, mdp_temp_expire = NULL WHERE id = ?",
                       (mdp_hash, u["id"]))
        conn.commit()
    finally:
        conn.close()
    journaliser("mdp_change", request, utilisateur_id=u["id"])
    return {"jeton": creer_jeton(u["id"], version)}


@router.post("/moi/deconnexion")
def deconnecter_ailleurs(request: Request, u: dict = Depends(utilisateur_courant)):
    """Téléphone perdu, session oubliée sur un ordinateur : tous les autres appareils sont déconnectés,
    celui-ci reçoit un nouveau jeton."""
    conn = get_db_connection()
    try:
        version = fermer_sessions(conn.cursor(), u)
        conn.commit()
    finally:
        conn.close()
    journaliser("deconnexion_partout", request, utilisateur_id=u["id"])
    return {"jeton": creer_jeton(u["id"], version)}


@router.post("/moi/joueurs")
def demander_rattachements(data: RattachementModel, taches: BackgroundTasks, u: dict = Depends(utilisateur_courant)):
    """Rattache le compte à des licenciés (soi, ses enfants) : à valider par le bureau, qui en est prévenu, sauf si le demandeur
    en fait partie. Tout ou rien."""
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
        if statut == "en_attente" and push.DEMANDE.prendre(u["id"]):
            n = len(data.joueurs)
            push.notifier(taches, u["club_id"], "affiliations", "Rattachement à valider",
                          f"{push.nom_court(u['prenom'], u['nom'])} demande à être relié à {n} licencié{'s' if n > 1 else ''}.",
                          "/admin", comptes=qualites.comptes(cursor, u["club_id"], "bureau"), tag=f"rattachement-{u['id']}")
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
def supprimer_compte(data: SuppressionModel, request: Request, u: dict = Depends(utilisateur_courant)):
    """Suppression du compte (RGPD) : rattachements, appareils, préférences, lectures, réactions, réponses aux événements, votes,
    directs et conversations privées effacés ; messages des canaux et des groupes, annonces et événements anonymisés. Les fiches
    licenciés restent (données du club)."""
    confirmer_mdp(request, u, data.mdp, "suppression du compte")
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
        effacer_prives(cursor, u["id"])
        salons.quitter_tous(cursor, u["id"])
        for table in ("canal_etats", "reactions", "reponses_evenement", "sondage_votes", "entraide_inscrits"):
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
                               ("photos", "auteur_id"), ("salle_etats", "par"), ("entraide_inscrits", "par"), ("reprises", "par")):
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
    journaliser("compte_supprime", request, utilisateur_id=u["id"], detail=f"compte n° {u['id']}")
    return {"status": "supprimé"}
