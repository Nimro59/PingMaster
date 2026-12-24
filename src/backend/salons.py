"""Groupes créés par les membres (lot 16) : une conversation à plusieurs, entre adultes du club comme les messages privés. Seuls
ses membres la voient, pas même le bureau ou un admin ; qui l'a créée la gère, et peut confier ce rôle à d'autres. Un nouveau
membre ne voit que ce qui s'écrit depuis son arrivée. Les messages s'effacent après un an, et le groupe avec son dernier membre.

« Salon » dans le code et l'API : les « groupes » y sont ceux de l'entraînement."""
import secrets
from typing import Iterable, List

import canaux as can
import push
from database import insert


def creer(cursor, u: dict, nom: str, membres: Iterable[int]) -> int:
    cid = insert(cursor, "INSERT INTO canaux (club_id, code, nom) VALUES (?, ?, ?)",
                 (u["club_id"], f"salon:{secrets.token_hex(8)}", nom))
    ajouter(cursor, cid, [u["id"]], gere=True)
    ajouter(cursor, cid, membres)
    return cid


def ajouter(cursor, canal_id: int, membres: Iterable[int], gere: bool = False):
    le = push.horodatage()
    cursor.execute("SELECT COALESCE(MAX(id), 0) FROM messages WHERE canal_id = ?", (canal_id,))
    depuis = cursor.fetchone()[0]
    for uid in dict.fromkeys(membres):
        cursor.execute("INSERT INTO salon_membres (canal_id, utilisateur_id, gere, depuis, le) VALUES (?, ?, ?, ?, ?) "
                       "ON CONFLICT (canal_id, utilisateur_id) DO NOTHING", (canal_id, uid, int(gere), depuis, le))
        can.marquer_lu(cursor, uid, canal_id, depuis)


def gerants(cursor, canal_id: int) -> List[int]:
    cursor.execute("SELECT utilisateur_id FROM salon_membres WHERE canal_id = ? AND gere = 1", (canal_id,))
    return [r[0] for r in cursor.fetchall()]


def retirer(cursor, canal_id: int, uid: int):
    """Le groupe reste géré : par le plus ancien de ses membres, si plus personne ne l'est. Le dernier parti l'efface."""
    cursor.execute("DELETE FROM salon_membres WHERE canal_id = ? AND utilisateur_id = ?", (canal_id, uid))
    cursor.execute("DELETE FROM canal_etats WHERE canal_id = ? AND utilisateur_id = ?", (canal_id, uid))
    cursor.execute("SELECT utilisateur_id FROM salon_membres WHERE canal_id = ? ORDER BY le, utilisateur_id", (canal_id,))
    restent = [r[0] for r in cursor.fetchall()]
    if not restent:
        can.effacer(cursor, "id = ?", (canal_id,))
    elif not gerants(cursor, canal_id):
        cursor.execute("UPDATE salon_membres SET gere = 1 WHERE canal_id = ? AND utilisateur_id = ?", (canal_id, restent[0]))


def quitter_tous(cursor, uid: int):
    """Avant la suppression du compte."""
    cursor.execute("SELECT canal_id FROM salon_membres WHERE utilisateur_id = ?", (uid,))
    for (canal_id,) in cursor.fetchall():
        retirer(cursor, canal_id, uid)
