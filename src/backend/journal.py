"""Journal de sécurité (table journal_securite), consulté par l'admin (écran Sécurité).

Une ligne : le type d'événement, le compte concerné, l'adresse IP, une précision courte. Jamais de mot de passe, de
jeton ni de contenu. Écrite sur sa propre connexion et jamais bloquante : une erreur d'écriture n'empêche pas la
requête. Conservée 90 jours (tâche quotidienne). Une alerte prévient les admins par une notification, au plus une par
type et par heure. À appeler après le commit de la route (sous SQLite, une écriture en cours bloquerait le journal).
"""
import threading
from datetime import timedelta
from typing import Dict, NamedTuple, Optional

import push
from database import get_db_connection

GARDE = timedelta(days=90)
MAX_DETAIL = 200
LIEN = "/securite"
ALERTES = True  # coupées dans les tests, sauf ceux du journal


class Type(NamedTuple):
    alerte: bool
    libelle: str


TYPES: Dict[str, Type] = {
    "connexion_echec": Type(False, "Mot de passe incorrect"),
    "connexion_bloquee": Type(True, "Tentatives bloquées après trop d'échecs"),
    "connexion_privilegiee": Type(False, "Connexion d'un compte du bureau ou admin"),
    "jeton_invalide": Type(False, "Jeton de session falsifié ou illisible"),
    "refus_droits": Type(False, "Action refusée : droits insuffisants"),
    "limite_debit": Type(True, "Trop de requêtes"),
    "code_club_invalide": Type(False, "Code club incorrect à l'inscription"),
    "inscription": Type(False, "Nouveau compte"),
    "secours_admin": Type(True, "Rôle admin attribué par ADMIN_EMAIL"),
    "role_modifie": Type(False, "Rôle modifié"),
    "admin_nomme": Type(True, "Nouvel administrateur"),
    "compte_admin_modifie": Type(True, "Compte d'un autre administrateur modifié"),
    "compte_desactive": Type(False, "Compte désactivé"),
    "compte_reactive": Type(False, "Compte réactivé"),
    "mdp_temporaire": Type(False, "Mot de passe temporaire créé"),
    "mdp_temporaire_expire": Type(False, "Mot de passe temporaire expiré"),
    "mdp_change": Type(False, "Mot de passe changé"),
    "deconnexion_partout": Type(False, "Autres appareils déconnectés"),
    "compte_supprime": Type(False, "Compte supprimé"),
    "code_club_change": Type(True, "Code d'invitation du club changé"),
    "tache_refusee": Type(True, "Jeton de la tâche quotidienne refusé"),
    "erreur_interne": Type(False, "Erreur interne du serveur"),
}

# Fréquents pendant une attaque : une ligne par minute au plus pour la même adresse et le même compte
BRUYANTS = {"connexion_echec", "connexion_bloquee", "jeton_invalide", "refus_droits", "limite_debit", "tache_refusee",
            "code_club_invalide", "erreur_interne"}
_RAFALE = push.Compteur(1, timedelta(minutes=1))
_PLAFOND = push.Compteur(2000, timedelta(hours=1))
_ALERTE = push.Compteur(1, timedelta(hours=1))


def noter(type_: str, ip: Optional[str] = None, utilisateur_id: Optional[int] = None, cible_id: Optional[int] = None,
          detail: Optional[str] = None, club_id: int = 1):
    if type_ not in TYPES:
        raise ValueError(f"Type inconnu : {type_}")
    if type_ in BRUYANTS and not _RAFALE.prendre((type_, ip, utilisateur_id)):
        return
    if not _PLAFOND.prendre(club_id):
        return
    try:
        conn = get_db_connection()
        try:
            conn.cursor().execute(
                "INSERT INTO journal_securite (club_id, le, type, utilisateur_id, cible_id, ip, detail) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (club_id, push.horodatage(), type_, utilisateur_id, cible_id, (ip or "")[:64] or None,
                 " ".join((detail or "").split())[:MAX_DETAIL] or None),
            )
            conn.commit()
        finally:
            conn.close()
    except Exception as e:
        print(f"[journal] écriture en échec : {type(e).__name__}")
        return
    if ALERTES and TYPES[type_].alerte and _ALERTE.prendre((club_id, type_)):
        threading.Thread(target=_alerter, args=(club_id, type_), daemon=True).start()


def _alerter(club_id: int, type_: str):
    """Notification aux admins actifs (catégorie générale, toujours reçue), sans adresse ni nom."""
    try:
        conn = get_db_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM utilisateurs WHERE club_id = ? AND role = 'admin' AND actif = 1", (club_id,))
            admins = tuple(r[0] for r in cursor.fetchall())
        finally:
            conn.close()
        if admins:
            push.diffuser(club_id, "general", "Alerte de sécurité", TYPES[type_].libelle, LIEN, comptes=admins)
    except Exception as e:
        print(f"[journal] alerte en échec : {type(e).__name__}")


def purger() -> int:
    """Lignes de plus de 90 jours effacées (tâche quotidienne)."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM journal_securite WHERE le < ?", (push.horodatage(push.maintenant() - GARDE),))
        n = cursor.rowcount
        conn.commit()
        return n
    finally:
        conn.close()
