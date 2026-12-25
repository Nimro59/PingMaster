"""Horloge du serveur (25/12/2026). Sur l'offre gratuite de Render, l'API s'endort après 15 minutes sans visite et met près
d'une minute à se réveiller ; GitHub, lui, lance ses tâches planifiées avec des heures de retard. Tant que l'API tourne :
- les jours d'entraînement (CLUB), elle s'appelle par son adresse publique toutes les 10 minutes : réveillée une fois dans la
  journée, elle le reste jusqu'à la fin des séances. Le workflow GitHub peut la garder éveillée à un autre moment, pour une
  durée donnée (tournoi, assemblée) ;
- à 18 h 07, elle lance les tâches du jour. Manquées parce qu'elle dormait, elles partent au réveil suivant, jamais la nuit.
"""
import os
import threading
from datetime import date, datetime, time, timedelta
from typing import Dict, Optional

import requests

import championnat
import criterium
import entraide
import entrainements as ent
import equipes_fftt
import journal
import push
import smartping
import suivi_fftt
import vie
from database import get_db_connection
from routers import licencies

# Fin du dernier entraînement de la journée, heure de Paris : mardi 17 h-21 h, jeudi 17 h-20 h (Gabriel, 25/12/2026)
CLUB = {1: time(21), 3: time(20)}
HEURE = time(18, 7)
JOURNEE = (time(8), time(22))  # aucun rappel ne part en dehors
PAS = 600  # secondes : Render compte 15 minutes sans visite
ESSAIS = 3
MAX_MINUTES = 12 * 60

_prolonge: Optional[datetime] = None
_faites: Optional[date] = None
_echecs: Dict[date, int] = {}
_verrou = threading.Lock()
_arret = threading.Event()


# ---------------------------------------------------------------------------
# Rester éveillée
# ---------------------------------------------------------------------------
def eveillee_jusqua(t: Optional[datetime] = None) -> Optional[datetime]:
    t = t or ent.maintenant()
    club = CLUB.get(t.weekday())
    fins = [datetime.combine(t.date(), club, ent.PARIS) if club else None, _prolonge]
    return max((f for f in fins if f and f > t), default=None)


def prolonger(minutes: int):
    """Un redémarrage du serveur l'oublie : la visite suivante le réveille, comme d'habitude."""
    global _prolonge
    _prolonge = ent.maintenant() + timedelta(minutes=minutes)


def appeler():
    """Seul appel réseau du module, remplacé dans les tests. Il ne touche pas la base, qui peut dormir."""
    requests.get(f"{os.environ['RENDER_EXTERNAL_URL']}/", timeout=(5, 30))


# ---------------------------------------------------------------------------
# Tâches du jour
# ---------------------------------------------------------------------------
def soir(t: datetime) -> date:
    """Le dernier soir dont les tâches sont dues : aujourd'hui à partir de 18 h 07, sinon hier."""
    return t.date() if t.time() >= HEURE else t.date() - timedelta(days=1)


def quotidiennes(jour: Optional[date] = None) -> dict:
    """Séances des 8 semaines suivantes, rappels (championnat, agenda, « Qui fait quoi »), anonymisation, messages de plus d'un
    an, ce qui est périmé, reçus et appareils, réponses FFTT de plus de 24 h, registre, équipes, critérium et points de la FFTT.
    Rien que des compteurs : la réponse s'affiche dans le journal GitHub. `jour` : le soir des rappels, hier quand ils ont du
    retard."""
    jour = jour or ent.aujourdhui()
    journal.purger()
    with smartping.renouveler():
        return {"seances_creees": ent.generer_clubs(), **championnat.rappels(jour), "rappels_agenda": vie.rappels_agenda(jour),
                "rappels_entraide": entraide.rappels(jour), "anonymises": vie.anonymiser(),
                "messages_effaces": vie.purger_messages(), "perimes_effaces": vie.menage(), **push.quotidien(),
                "fftt_purges": smartping.purger(), **_registre(), **equipes_fftt.quotidien(),
                **criterium.quotidien(jour=jour), **suivi_fftt.quotidien()}


def _registre() -> dict:
    """Une FFTT indisponible ne fait pas échouer les autres tâches."""
    if not smartping.registre():
        return {}
    try:
        return {"fftt_registre": licencies.synchroniser(1)}
    except smartping.Indisponible:
        return {"fftt_registre": "indisponible"}


def _cle(s: date) -> str:
    return f"taches:{s.isoformat()}"


def _noter(s: date) -> bool:
    """Vrai la première fois seulement, même après un redémarrage."""
    conn = get_db_connection()
    try:
        nouveau = championnat._marquer(conn.cursor(), _cle(s))
        conn.commit()
    finally:
        conn.close()
    return nouveau


def _oublier(s: date):
    conn = get_db_connection()
    try:
        conn.cursor().execute("DELETE FROM rappels WHERE cle = ?", (_cle(s),))
        conn.commit()
    finally:
        conn.close()


def taches_dues(t: Optional[datetime] = None):
    """Les tâches du dernier soir, une seule fois, de jour. Renvoie leurs compteurs, sinon pourquoi rien n'est parti."""
    global _faites
    t = t or ent.maintenant()
    if not JOURNEE[0] <= t.time() < JOURNEE[1]:
        return "la nuit, rien ne part"
    s = soir(t)
    with _verrou:
        if _faites == s:
            return "déjà faites"
        if _echecs.get(s, 0) >= ESSAIS:
            return f"en échec {ESSAIS} fois"
        if not _noter(s):
            _faites = s
            return "déjà faites"
        try:
            res = quotidiennes(s)
        except Exception:
            _echecs[s] = _echecs.get(s, 0) + 1
            _oublier(s)
            raise
        _faites = s
        return res


# ---------------------------------------------------------------------------
# Le fil
# ---------------------------------------------------------------------------
def tic():
    if eveillee_jusqua():
        appeler()
    if _faites != soir(ent.maintenant()):
        taches_dues()


def _boucle():
    while not _arret.wait(PAS):
        try:
            tic()
        except Exception as e:
            # La classe seulement, comme les tâches de fond : le message pourrait contenir un jeton
            print(f"[horloge] échec : {type(e).__name__}")


def demarrer():
    """Seulement chez Render, qui fournit l'adresse publique du service."""
    if os.getenv("RENDER_EXTERNAL_URL"):
        _arret.clear()
        threading.Thread(target=_boucle, name="horloge", daemon=True).start()


def arreter():
    _arret.set()
