"""Photos rattachées à une annonce, une rencontre ou un message : lecture et effacement. Les fichiers sont chez Cloudinary
(nuage.py), la base n'a que leur référence. L'envoi et les droits sont dans routers/photos.py."""
from collections import defaultdict
from typing import Dict, Iterable, List

import nuage
import push
from database import insert, rows
from securite import a_le_role


def vue(p: dict, u: dict) -> dict:
    """La photo d'un message ne se retire pas seule : c'est le message qu'on supprime."""
    mini, grande = nuage.liens(p["public_id"], p["version"])
    return {"id": p["id"], "mini": mini, "url": grande, "largeur": p["largeur"], "hauteur": p["hauteur"],
            "retirer": p["cible"] != "message" and (p["auteur_id"] == u["id"] or a_le_role(u, "bureau"))}


def photos_de(cursor, u: dict, cible: str, ids: Iterable[int]) -> Dict[int, List[dict]]:
    """Photos de ces annonces, rencontres ou messages, dans l'ordre d'envoi, avec leurs liens signés."""
    ids = sorted(set(ids))
    res: Dict[int, List[dict]] = defaultdict(list)
    if ids:
        cursor.execute(f"SELECT * FROM photos WHERE cible = ? AND cible_id IN ({', '.join('?' * len(ids))}) ORDER BY id",
                       (cible, *ids))
        for p in rows(cursor):
            res[p["cible_id"]].append(vue(p, u))
    return res


def rattacher(cursor, u: dict, cible: str, cible_id: int, photo: dict) -> int:
    """photo : référence de l'image chez Cloudinary (public_id, version, largeur, hauteur, octets)."""
    return insert(cursor, "INSERT INTO photos (club_id, cible, cible_id, auteur_id, public_id, version, largeur, hauteur, octets, "
                          "cree_le) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                  (u["club_id"], cible, cible_id, u["id"],
                   *(photo[k] for k in ("public_id", "version", "largeur", "hauteur", "octets")), push.horodatage()))


def effacer(cursor, cible: str, ids: Iterable[int]):
    """Photos de ce qui est supprimé : références effacées, et fichiers retirés chez Cloudinary, sauf ceux qu'un message
    transféré montre encore."""
    ids = sorted(set(ids))
    if not ids:
        return
    marques = ", ".join("?" * len(ids))
    cursor.execute(f"SELECT DISTINCT public_id FROM photos WHERE cible = ? AND cible_id IN ({marques})", (cible, *ids))
    publics = [r[0] for r in cursor.fetchall()]
    cursor.execute(f"DELETE FROM photos WHERE cible = ? AND cible_id IN ({marques})", (cible, *ids))
    for public_id in publics:
        detruire(cursor, public_id)


def detruire(cursor, public_id: str):
    cursor.execute("SELECT 1 FROM photos WHERE public_id = ? LIMIT 1", (public_id,))
    if cursor.fetchone():
        return
    try:
        nuage.supprimer(public_id)
    except Exception as e:  # le fichier orphelin ne gêne personne ; la référence, elle, est effacée
        print(f"[photos] suppression chez Cloudinary en échec : {type(e).__name__}")
