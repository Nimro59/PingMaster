"""Journal de sécurité (table journal_securite), consulté par l'admin (écran Sécurité).

Une ligne : le type d'événement, le compte qui agit (celui de la session, ou celui dont le mot de passe vient d'être
vérifié ; aucun pour une requête anonyme), le compte visé, l'adresse IP, une précision courte. Jamais de mot de passe,
de jeton ni de contenu. Écrite sur sa propre connexion et jamais bloquante : une erreur d'écriture n'empêche pas la
requête. Conservée 90 jours (tâche quotidienne). À appeler après le commit de la route (sous SQLite, une écriture en
cours bloquerait le journal).

Plafonds par heure glissante, pour qu'un flot ne remplisse pas la base : un événement anonyme compte pour son adresse
(son /64 en IPv6) et pour le club ; celui d'un compte, pour ce compte et ce type ; un type d'alerte venu d'une requête
anonyme, pour ce type. Un flot anonyme n'efface donc ni les événements des comptes ni les alertes. Les événements
écartés sont comptés dans une ligne « journal_plafond » par plafond atteint, écrite dès le premier.

Alertes : notification aux admins (catégorie « securite », qu'ils peuvent couper), au plus une par type et par heure,
et une par jour quand la requête est anonyme : un inconnu ne réveille pas les admins à volonté.
"""
import threading
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Tuple

import push
from database import get_db_connection, insert

GARDE = timedelta(days=90)
MAX_DETAIL = 200
LIEN = "/securite"
ALERTES = True  # coupées dans les tests, sauf ceux du journal
HEURE = timedelta(hours=1)
REECRITURE = 60  # secondes au moins entre deux mises à jour d'une ligne de synthèse pendant un flot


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
    "sauvegarde": Type(True, "Sauvegarde des données du club téléchargée"),
    "tache_refusee": Type(True, "Jeton de la tâche quotidienne refusé"),
    "erreur_interne": Type(False, "Erreur interne du serveur"),
    "fftt_refus": Type(True, "Accès à l'API de la FFTT refusé"),
    "fftt_coupe": Type(True, "Données FFTT coupées ou rétablies"),
    "journal_plafond": Type(False, "Événements non journalisés (trop nombreux)"),
}

# Fréquents pendant une attaque : une ligne par minute au plus pour la même adresse, le même compte et la même cible
BRUYANTS = {"connexion_echec", "connexion_bloquee", "jeton_invalide", "refus_droits", "limite_debit", "tache_refusee",
            "code_club_invalide", "erreur_interne"}
_RAFALE = push.Compteur(1, timedelta(minutes=1))


class Plafond(NamedTuple):
    compteur: push.Compteur
    portee: str  # fin de la ligne de synthèse
    par_type: bool  # la ligne de synthèse nomme le type


RESEAU = Plafond(push.Compteur(60, HEURE), "pour cette adresse", False)
CLUB = Plafond(push.Compteur(300, HEURE), "pour le club", False)
ANONYME = Plafond(push.Compteur(60, HEURE), "sans compte", True)
COMPTE = Plafond(push.Compteur(100, HEURE), "pour ce compte", True)
_ALERTE = push.Compteur(1, HEURE)
_ALERTE_ANONYME = push.Compteur(1, timedelta(days=1))


@dataclass
class _Coupe:
    """Événements écartés par un plafond pendant l'heure qui suit `debut`, comptés dans la ligne `ligne`."""
    plafond: Plafond
    type_: str
    debut: float
    ligne: Optional[int] = None
    n: int = 1
    ecrits: int = 1
    ecrit_a: float = 0.0

    def bilan(self) -> str:
        n, p = self.n, self.plafond
        s = "s" if n > 1 else ""
        quoi = f"« {TYPES[self.type_].libelle} »" if p.par_type else f"anonyme{s}"
        return f"{n} événement{s} {quoi} non journalisé{s} : plus de {p.compteur.maximum} par heure {p.portee}."


_coupes: Dict[Tuple[push.Compteur, Any], _Coupe] = {}
_verrou = threading.Lock()  # compteurs des plafonds et épisodes : jamais d'accès à la base sous ce verrou
_ecriture = threading.Lock()  # lignes de synthèse : jamais un compte plus ancien écrit par-dessus un plus récent


def noter(type_: str, ip: Optional[str] = None, utilisateur_id: Optional[int] = None, cible_id: Optional[int] = None,
          detail: Optional[str] = None, club_id: int = 1, reseau: Optional[str] = None):
    """reseau : clé de l'adresse pour les plafonds (securite.cles_ip : le /64 d'une adresse IPv6), l'adresse à défaut."""
    if type_ not in TYPES:
        raise ValueError(f"Type inconnu : {type_}")
    reseau = reseau or ip
    if type_ in BRUYANTS and not _RAFALE.prendre((type_, reseau, utilisateur_id, cible_id)):
        return
    plein = _prendre(_plafonds(type_, reseau, utilisateur_id, club_id))
    if plein:
        _ecarter(*plein, type_, club_id, utilisateur_id, reseau)
        return
    if _ecrire(club_id, type_, utilisateur_id, cible_id, ip, detail) is None:
        return
    limite = _ALERTE if utilisateur_id is not None else _ALERTE_ANONYME
    if ALERTES and TYPES[type_].alerte and limite.prendre((club_id, type_)):
        threading.Thread(target=_alerter, args=(club_id, type_), daemon=True).start()


def _plafonds(type_: str, reseau: Optional[str], utilisateur_id: Optional[int], club_id: int) -> List[Tuple[Plafond, Any]]:
    if utilisateur_id is not None:
        return [(COMPTE, (club_id, utilisateur_id, type_))]
    if TYPES[type_].alerte:
        return [(ANONYME, (club_id, type_))]
    return [(RESEAU, (club_id, reseau)), (CLUB, club_id)]


def _prendre(plafonds: List[Tuple[Plafond, Any]]) -> Optional[Tuple[Plafond, Any]]:
    """Compté dans chaque plafond s'il reste de la place dans tous ; sinon rien de compté, et le premier plafond plein."""
    with _verrou:
        for p, cle in plafonds:
            if not p.compteur.libre(cle):
                return p, cle
        for p, cle in plafonds:
            p.compteur.noter(cle)
    return None


def _ecarter(p: Plafond, cle: Any, type_: str, club_id: int, utilisateur_id: Optional[int], reseau: Optional[str]):
    """Un événement de plus écarté par ce plafond. Sa ligne de synthèse est écrite au premier, puis mise à jour au plus
    une fois par minute (synthese() écrit le reste) ; une heure après le premier, une nouvelle ligne."""
    t = push.maintenant().timestamp()
    with _verrou:
        c = _coupes.get((p.compteur, cle))
        fini = c if c is not None and t - c.debut >= HEURE.total_seconds() else None
        neuf = c is None or fini is not None
        if neuf:
            c = _coupes[(p.compteur, cle)] = _Coupe(p, type_, t, ecrit_a=t)
        else:
            c.n += 1
        a_jour = not neuf and c.ligne is not None and t - c.ecrit_a >= REECRITURE
        if a_jour:
            c.ecrit_a = t
    if fini:
        _maj(fini)
    if neuf:
        with _ecriture:
            with _verrou:
                c.ecrits, detail = c.n, c.bilan()
            c.ligne = _ecrire(club_id, "journal_plafond", utilisateur_id if p is COMPTE else None, None,
                              reseau if p is RESEAU else None, detail)
    elif a_jour:
        _maj(c)


def _maj(c: _Coupe):
    with _ecriture:
        with _verrou:
            if c.ligne is None or c.n == c.ecrits:
                return
            c.ecrits, detail = c.n, c.bilan()
        _base(lambda cursor: cursor.execute("UPDATE journal_securite SET detail = ? WHERE id = ?", (detail, c.ligne)))


def synthese():
    """Comptes à jour dans les lignes de synthèse (avant chaque lecture du journal, et chaque jour) ; les épisodes de
    plus d'une heure sont ensuite oubliés."""
    t = push.maintenant().timestamp()
    with _verrou:
        coupes = list(_coupes.values())
        for cle in [cle for cle, c in _coupes.items() if t - c.debut >= HEURE.total_seconds()]:
            del _coupes[cle]
    for c in coupes:
        _maj(c)


def _base(ecrire: Callable[[Any], Any]) -> Any:
    """Écriture sur sa propre connexion, jamais bloquante : None si elle échoue."""
    try:
        conn = get_db_connection()
        try:
            r = ecrire(conn.cursor())
            conn.commit()
            return r
        finally:
            conn.close()
    except Exception as e:
        print(f"[journal] écriture en échec : {type(e).__name__}")
        return None


def _ecrire(club_id: int, type_: str, utilisateur_id: Optional[int], cible_id: Optional[int], ip: Optional[str],
            detail: Optional[str]) -> Optional[int]:
    """Identifiant de la ligne écrite, None si l'écriture a échoué."""
    return _base(lambda cursor: insert(
        cursor,
        "INSERT INTO journal_securite (club_id, le, type, utilisateur_id, cible_id, ip, detail) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (club_id, push.horodatage(), type_, utilisateur_id, cible_id, (ip or "")[:64] or None,
         " ".join((detail or "").split())[:MAX_DETAIL] or None),
    ))


def _alerter(club_id: int, type_: str):
    """Notification aux admins actifs (catégorie « securite », active sauf s'ils l'ont coupée), sans adresse ni nom."""
    try:
        conn = get_db_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM utilisateurs WHERE club_id = ? AND role = 'admin' AND actif = 1", (club_id,))
            admins = tuple(r[0] for r in cursor.fetchall())
        finally:
            conn.close()
        if admins:
            push.diffuser(club_id, "securite", "Alerte de sécurité", TYPES[type_].libelle, LIEN, comptes=admins)
    except Exception as e:
        print(f"[journal] alerte en échec : {type(e).__name__}")


def purger() -> int:
    """Lignes de plus de 90 jours effacées (tâche quotidienne), après la mise à jour des lignes de synthèse."""
    synthese()
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM journal_securite WHERE le < ?", (push.horodatage(push.maintenant() - GARDE),))
        n = cursor.rowcount
        conn.commit()
        return n
    finally:
        conn.close()
