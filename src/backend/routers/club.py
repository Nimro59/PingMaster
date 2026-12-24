"""Réglages du club, annuaire et administration des membres."""
import json
from collections import defaultdict
from typing import Annotated, List, Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, StringConstraints

import push
import sauvegarde
from championnat import phase_courante
from comptes import admins_actifs, club_public, horodatage, liens
from database import get_db_connection, one, rows
from securite import (calcul, confirmer_mdp, exiger, fin_mdp_temporaire, hacher, journaliser, mdp_temporaire,
                      normaliser_code, retenir_version, utilisateur_courant)

router = APIRouter()

Role = Literal["membre", "entraineur", "bureau", "admin"]
Texte = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
MODIFIABLES = ("nom", "numero_affiliation", "ville", "salle_nom", "salle_adresse")


class UtilisateurModif(BaseModel):
    role: Optional[Role] = None
    actif: Optional[bool] = None


class ValidationModel(BaseModel):
    accepte: bool


class ClubModel(BaseModel):
    nom: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    numero_affiliation: Optional[Texte] = None
    ville: Optional[Texte] = None
    salle_nom: Optional[Texte] = None
    salle_adresse: Optional[Texte] = None


class CodeModel(BaseModel):
    code: Annotated[str, StringConstraints(strip_whitespace=True, min_length=6, max_length=64)]


class SauvegardeModel(BaseModel):
    mdp: str = Field(max_length=128)


def _utilisateurs(cursor, club_id: int, utilisateur_id: Optional[int] = None) -> List[dict]:
    filtre = " AND id = ?" if utilisateur_id is not None else ""
    params = (club_id,) + ((utilisateur_id,) if utilisateur_id is not None else ())
    cursor.execute(
        "SELECT id, email, prenom, nom, role, actif, cree_le, derniere_connexion FROM utilisateurs "
        f"WHERE club_id = ?{filtre} ORDER BY LOWER(nom), LOWER(prenom), id",
        params,
    )
    resultat = rows(cursor)
    par_compte = liens(cursor, [u["id"] for u in resultat])
    for u in resultat:
        u["actif"] = bool(u["actif"])
        u["cree_le"] = horodatage(u["cree_le"])
        u["derniere_connexion"] = horodatage(u["derniere_connexion"])
        u["joueurs"] = par_compte[u["id"]]
    return resultat


@router.get("/club")
def lire_club(u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    try:
        return club_public(conn.cursor(), u["club_id"])
    finally:
        conn.close()


@router.get("/annuaire")
def lire_annuaire(u: dict = Depends(utilisateur_courant)):
    """Membres qui ont choisi d'y figurer (Mon compte) : prénom, nom, téléphone et équipes de la phase en cours."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT id, prenom, nom, telephone FROM utilisateurs WHERE club_id = ? AND actif = 1 AND annuaire = 1 "
                       "AND telephone IS NOT NULL ORDER BY LOWER(prenom), LOWER(nom), id", (u["club_id"],))
        membres = rows(cursor)
        equipes = defaultdict(set)
        if membres:
            cursor.execute(f"""SELECT uj.utilisateur_id, e.nom FROM utilisateur_joueurs uj
                JOIN equipe_joueurs ej ON ej.joueur_id = uj.joueur_id JOIN equipes e ON e.id = ej.equipe_id
                WHERE uj.statut = 'valide' AND e.saison = ? AND e.phase = ?
                  AND uj.utilisateur_id IN ({', '.join('?' * len(membres))})""",
                           (*phase_courante(), *(m["id"] for m in membres)))
            for uid, nom in cursor.fetchall():
                equipes[uid].add(nom)
    finally:
        conn.close()
    return [{**m, "equipes": sorted(equipes[m["id"]])} for m in membres]


@router.get("/admin/utilisateurs")
def lister_utilisateurs(u: dict = Depends(exiger("admin"))):
    conn = get_db_connection()
    try:
        return _utilisateurs(conn.cursor(), u["club_id"])
    finally:
        conn.close()


@router.patch("/admin/utilisateurs/{utilisateur_id}")
def modifier_utilisateur(utilisateur_id: int, data: UtilisateurModif, request: Request,
                         u: dict = Depends(exiger("admin"))):
    """Change le rôle ou désactive un compte ; il reste toujours au moins un admin actif. Seuls les champs envoyés sont
    écrits, et la désactivation ferme les sessions par un incrément en SQL : une déconnexion ou un changement de mot de
    passe du membre au même instant n'est pas annulé."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT * FROM utilisateurs WHERE id = ? AND club_id = ?", (utilisateur_id, u["club_id"]))
        cible = one(cursor)
        if not cible:
            raise HTTPException(status_code=404, detail="Compte introuvable.")
        role = data.role if data.role is not None else cible["role"]
        actif = int(data.actif) if data.actif is not None else cible["actif"]
        if (role != "admin" or not actif) and admins_actifs(cursor, u["club_id"], sauf=cible["id"]) == 0:
            raise HTTPException(status_code=409, detail="Il doit rester au moins un administrateur actif.")
        champs = {"role": data.role, "actif": None if data.actif is None else actif}
        champs = {k: v for k, v in champs.items() if v is not None}
        if champs:
            fermer = ", jeton_version = jeton_version + 1" if data.actif is False else ""
            cursor.execute(f"UPDATE utilisateurs SET {', '.join(f'{k} = ?' for k in champs)}{fermer} WHERE id = ?",
                           (*champs.values(), cible["id"]))
            conn.commit()
            if fermer:
                retenir_version(cursor, cible["id"])
        _tracer(request, u, cible, role, actif)
        return _utilisateurs(cursor, u["club_id"], cible["id"])[0]
    finally:
        conn.close()


def _tracer(request: Request, u: dict, cible: dict, role: str, actif: int):
    """Journal : rôles, accès, et toute atteinte au compte d'un autre admin (alerte aux admins)."""
    qui = {"utilisateur_id": u["id"], "cible_id": cible["id"]}
    if role != cible["role"]:
        journaliser("admin_nomme" if role == "admin" else "role_modifie", request, detail=f"{cible['role']} → {role}", **qui)
    if actif != cible["actif"]:
        journaliser("compte_reactive" if actif else "compte_desactive", request, **qui)
    if cible["role"] == "admin" and cible["id"] != u["id"] and (role != "admin" or not actif):
        journaliser("compte_admin_modifie", request, detail="rôle ou accès retiré", **qui)


@router.post("/admin/utilisateurs/{utilisateur_id}/mdp-temporaire")
def reinitialiser_mdp(utilisateur_id: int, request: Request, u: dict = Depends(exiger("admin"))):
    """Mot de passe oublié : l'admin transmet ce mot de passe, valable 72 heures (expire_le, que l'app lui montre), à
    changer à la prochaine connexion."""
    mdp, fin = mdp_temporaire(), fin_mdp_temporaire()
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT role FROM utilisateurs WHERE id = ? AND club_id = ?", (utilisateur_id, u["club_id"]))
        cible = cursor.fetchone()
        if cible is None:
            raise HTTPException(status_code=404, detail="Compte introuvable.")
        with calcul(request, u["id"]):
            mdp_hash = hacher(mdp)
        cursor.execute(
            "UPDATE utilisateurs SET mdp_hash = ?, doit_changer_mdp = 1, mdp_temp_expire = ?, "
            "jeton_version = jeton_version + 1 WHERE id = ?",
            (mdp_hash, fin, utilisateur_id),
        )
        conn.commit()
        retenir_version(cursor, utilisateur_id)
    finally:
        conn.close()
    journaliser("mdp_temporaire", request, utilisateur_id=u["id"], cible_id=utilisateur_id)
    if cible[0] == "admin" and utilisateur_id != u["id"]:
        journaliser("compte_admin_modifie", request, utilisateur_id=u["id"], cible_id=utilisateur_id,
                    detail="mot de passe temporaire")
    return {"mdp_temporaire": mdp, "expire_le": fin}


@router.get("/admin/rattachements")
def lister_rattachements(
    statut: Literal["en_attente", "valide", "refuse", "tous"] = "en_attente",
    u: dict = Depends(exiger("bureau")),
):
    filtre = "" if statut == "tous" else " AND uj.statut = ?"
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(f"""
            SELECT uj.id, uj.utilisateur_id, ut.prenom AS u_prenom, ut.nom AS u_nom, ut.email,
                   uj.joueur_id, j.prenom AS j_prenom, j.nom AS j_nom, j.licence, uj.lien, uj.statut, uj.cree_le
            FROM utilisateur_joueurs uj
            JOIN utilisateurs ut ON ut.id = uj.utilisateur_id
            JOIN joueurs j ON j.id = uj.joueur_id
            WHERE ut.club_id = ?{filtre}
            ORDER BY uj.cree_le, uj.id
        """, (u["club_id"],) + (() if statut == "tous" else (statut,)))
        res = rows(cursor)
    finally:
        conn.close()
    return [{
        "id": r["id"],
        "utilisateur_id": r["utilisateur_id"],
        "utilisateur": f"{r['u_prenom']} {r['u_nom']}",
        "email": r["email"],
        "joueur_id": r["joueur_id"],
        "joueur": f"{r['j_prenom']} {r['j_nom']}",
        "licence": r["licence"],
        "lien": r["lien"],
        "statut": r["statut"],
        "cree_le": horodatage(r["cree_le"]),
    } for r in res]


@router.post("/admin/rattachements/{lien_id}/valider")
def valider_rattachement(lien_id: int, data: ValidationModel, taches: BackgroundTasks, u: dict = Depends(exiger("bureau"))):
    """Le demandeur est prévenu d'une acceptation : convocations, dispos et séances de ce licencié lui sont alors ouvertes."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            SELECT uj.*, j.prenom, j.nom FROM utilisateur_joueurs uj JOIN utilisateurs ut ON ut.id = uj.utilisateur_id
            JOIN joueurs j ON j.id = uj.joueur_id WHERE uj.id = ? AND ut.club_id = ?
        """, (lien_id, u["club_id"]))
        lien = one(cursor)
        if not lien:
            raise HTTPException(status_code=404, detail="Rattachement introuvable.")
        if data.accepte and lien["lien"] == "moi":
            cursor.execute(
                "SELECT COUNT(*) FROM utilisateur_joueurs "
                "WHERE joueur_id = ? AND lien = 'moi' AND statut = 'valide' AND id <> ?",
                (lien["joueur_id"], lien_id),
            )
            if cursor.fetchone()[0]:
                raise HTTPException(status_code=409, detail="Ce licencié est déjà rattaché à un autre compte.")
            cursor.execute(
                "SELECT COUNT(*) FROM utilisateur_joueurs "
                "WHERE utilisateur_id = ? AND lien = 'moi' AND statut = 'valide' AND id <> ?",
                (lien["utilisateur_id"], lien_id),
            )
            if cursor.fetchone()[0]:
                raise HTTPException(status_code=409, detail="Ce compte est déjà rattaché à son propre licencié.")
        statut = "valide" if data.accepte else "refuse"
        cursor.execute(
            "UPDATE utilisateur_joueurs SET statut = ?, valide_par = ?, valide_le = CURRENT_TIMESTAMP WHERE id = ?",
            (statut, u["id"], lien_id),
        )
        conn.commit()
    finally:
        conn.close()
    if data.accepte and lien["statut"] != "valide":
        push.notifier(taches, u["club_id"], "annonces", "Rattachement validé",
                      f"Ton compte est relié à {push.nom_court(lien['prenom'], lien['nom'])}", "/compte",
                      comptes=[lien["utilisateur_id"]], sauf=(u["id"],), tag=f"rattachement-{lien_id}")
    return {"statut": statut}


@router.get("/admin/club")
def lire_club_admin(u: dict = Depends(exiger("admin"))):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT code_invitation_hash FROM club WHERE id = ?", (u["club_id"],))
        code = cursor.fetchone()
        cursor.execute("SELECT valeur FROM reglages WHERE cle = 'sauvegarde'")
        derniere = cursor.fetchone()
        return {**club_public(cursor, u["club_id"]), "code_defini": bool(code and code[0]),
                "sauvegarde": derniere[0] if derniere else None}
    finally:
        conn.close()


@router.put("/admin/club")
def modifier_club(data: ClubModel, u: dict = Depends(exiger("admin"))):
    valeurs = [getattr(data, c) or None for c in MODIFIABLES]
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            f"UPDATE club SET {', '.join(f'{c} = ?' for c in MODIFIABLES)} WHERE id = ?",
            (*valeurs, u["club_id"]),
        )
        conn.commit()
        return club_public(cursor, u["club_id"])
    finally:
        conn.close()


@router.post("/admin/club/code")
def changer_code(data: CodeModel, request: Request, u: dict = Depends(exiger("admin"))):
    """Nouveau code d'invitation, stocké haché : l'ancien code ne fonctionne plus."""
    with calcul(request, u["id"]):
        code_hash = hacher(normaliser_code(data.code))
    conn = get_db_connection()
    try:
        conn.cursor().execute("UPDATE club SET code_invitation_hash = ? WHERE id = ?", (code_hash, u["club_id"]))
        conn.commit()
    finally:
        conn.close()
    journaliser("code_club_change", request, utilisateur_id=u["id"])
    return {"status": "ok"}


@router.post("/admin/sauvegarde")
def telecharger_sauvegarde(data: SauvegardeModel, request: Request, u: dict = Depends(exiger("admin"))):
    """Données du club dans un fichier JSON (sauvegarde.py), contre le mot de passe de l'admin."""
    confirmer_mdp(request, u, data.mdp, "sauvegarde")
    if not sauvegarde.TELECHARGEMENTS.prendre(u["id"]):
        raise HTTPException(status_code=429, detail="Cinq sauvegardes par heure au plus : réessaie plus tard.")
    try:
        contenu = sauvegarde.exporter(u["club_id"])
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    conn = get_db_connection()
    try:
        conn.cursor().execute("INSERT INTO reglages (cle, valeur) VALUES ('sauvegarde', ?) "
                              "ON CONFLICT (cle) DO UPDATE SET valeur = excluded.valeur", (contenu["le"],))
        conn.commit()
    finally:
        conn.close()
    journaliser("sauvegarde", request, utilisateur_id=u["id"])
    return Response(json.dumps(contenu, ensure_ascii=False, separators=(",", ":")), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="pingmaster-{contenu["le"][:10]}.json"'})
