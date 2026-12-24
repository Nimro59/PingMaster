"""Ce qui se passe dans les conversations en ce moment (lot 16), en mémoire : version de chaque canal, qui écrit, qui regarde.

L'application redemande la conversation ouverte toutes les 2 secondes, avec la version qu'elle a déjà : si rien n'a changé, la
réponse tient en quelques octets et aucun message n'est relu. Un seul processus sert l'API ; après un redémarrage, les versions
repartent d'un autre aléa et chacun relit tout une fois.
"""
import secrets
import threading
import time
from typing import Dict, List, Set, Tuple

ECRIT = 7.0  # secondes que vaut un signal « écrit », renvoyé toutes les 4 s
REGARDE = 8.0
ACCES = 60.0  # secondes que vaut un contrôle d'accès ; l'application relit tout, contrôle compris, au bout de 20 s

horloge = time.monotonic


class _Fil:
    __slots__ = ("alea", "n", "ecrivent", "regardent", "acces")

    def __init__(self):
        self.alea, self.n = secrets.token_hex(6), 0
        self.ecrivent: Dict[int, Tuple[str, float]] = {}
        self.regardent: Dict[int, float] = {}
        self.acces: Dict[int, float] = {}


_FILS: Dict[int, _Fil] = {}
_verrou = threading.Lock()


def _fil(canal_id: int) -> _Fil:
    with _verrou:
        return _FILS.setdefault(canal_id, _Fil())


def version(canal_id: int) -> str:
    """À prendre avant de lire la base : ce qui change pendant la lecture sera vu à la suivante."""
    f = _fil(canal_id)
    return f"{f.alea}.{f.n}"


def change(canal_id: int):
    """À appeler une fois l'écriture validée en base."""
    f = _fil(canal_id)
    with _verrou:
        f.n += 1


def avancer(canal_id: int, v: str) -> str:
    """Change la version, après une écriture de celui qui vient de lire à la version v. Il reçoit la nouvelle, sauf si un autre
    changement s'est glissé entre-temps : il garde alors la sienne, périmée, et relira."""
    f = _fil(canal_id)
    with _verrou:
        etait = f"{f.alea}.{f.n}"
        f.n += 1
        return f"{f.alea}.{f.n}" if v == etait else v


def acceder(canal_id: int, uid: int):
    """À appeler quand l'accès du compte au canal vient d'être contrôlé."""
    f = _fil(canal_id)
    with _verrou:
        f.acces[uid] = horloge()


def recue(canal_id: int, uid: int, v: str) -> bool:
    """Cette version vient d'une lecture du canal (son aléa ne se devine pas), par un compte dont l'accès a été contrôlé il y a
    peu : retiré du canal, il n'en apprend plus rien."""
    f = _FILS.get(canal_id)
    if f is None or horloge() - f.acces.get(uid, -ACCES) >= ACCES:
        return False
    return secrets.compare_digest(v.partition(".")[0].encode(), f.alea.encode())


def ecrit(canal_id: int, uid: int, prenom: str):
    f = _fil(canal_id)
    with _verrou:
        f.ecrivent[uid] = (prenom, horloge())


def a_ecrit(canal_id: int, uid: int):
    """Son message est parti : il n'écrit plus."""
    f = _FILS.get(canal_id)
    if f:
        with _verrou:
            f.ecrivent.pop(uid, None)


def ecrivent(canal_id: int, sauf: int) -> List[str]:
    """Prénoms de ceux qui écrivent."""
    f = _fil(canal_id)
    with _verrou:
        f.ecrivent = {k: v for k, v in f.ecrivent.items() if horloge() - v[1] < ECRIT}
        return [prenom for uid, (prenom, _) in f.ecrivent.items() if uid != sauf]


def regarde(canal_id: int, uid: int):
    f = _fil(canal_id)
    with _verrou:
        f.regardent[uid] = horloge()


def regardent(canal_id: int) -> Set[int]:
    """Comptes dont la conversation est à l'écran : une notification ne leur apprendrait rien."""
    f = _FILS.get(canal_id)
    if f is None:
        return set()
    with _verrou:
        f.regardent = {k: t for k, t in f.regardent.items() if horloge() - t < REGARDE}
        return set(f.regardent)


def vider():
    with _verrou:
        _FILS.clear()
