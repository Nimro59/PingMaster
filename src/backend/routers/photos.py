"""Photos des annonces et des rencontres (fin du lot 7, P2), stockées chez Cloudinary (nuage.py) ; la base ne garde que
leur référence.

Droits (décision de Gabriel du 12/11/2026) : sur une annonce, son auteur, le bureau, l'admin ; sur une rencontre, les
joueurs de la composition (leurs comptes : eux-mêmes, leurs parents), le capitaine, le bureau, l'admin. Retirer : son
auteur, le bureau, l'admin. Avant chaque envoi, l'auteur confirme le droit à l'image des personnes reconnaissables.
"""
from collections import defaultdict
from typing import Dict, Iterable, List, Literal, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from starlette.formparsers import MultiPartParser

import championnat as champ
import nuage
import push
from database import get_db_connection, insert, one, rows
from securite import a_le_role, utilisateur_courant

router = APIRouter()

CHEMIN = "/photos"
MAX_PHOTO = 10 * 1024 * 1024  # limite d'une image sur un compte gratuit Cloudinary
PAR = {"post": 4, "rencontre": 30}
# Une photo reste en mémoire le temps de l'envoi, jamais écrite sur le disque du serveur (au-delà de 1 Mio, Starlette
# passerait par un fichier temporaire). Les imports de fichiers restent limités à 1 Mio par licencies.LimiteEnvoi.
MultiPartParser.spool_max_size = MAX_PHOTO + 1024 * 1024
INDISPONIBLE = "Photos indisponibles : le stockage n'est pas encore configuré (CLOUDINARY_URL sur Render)."


def format_image(b: bytes) -> Optional[str]:
    if b[:3] == b"\xff\xd8\xff":
        return "jpg"
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "webp"
    if b[4:8] == b"ftyp" and b[8:12] in (b"heic", b"heix", b"mif1", b"msf1", b"heif"):
        return "heic"
    return None


def _vue(p: dict, u: dict) -> dict:
    mini, grande = nuage.liens(p["public_id"], p["version"])
    return {"id": p["id"], "mini": mini, "url": grande, "largeur": p["largeur"], "hauteur": p["hauteur"],
            "retirer": p["auteur_id"] == u["id"] or a_le_role(u, "bureau")}


def photos_de(cursor, u: dict, cible: str, ids: Iterable[int]) -> Dict[int, List[dict]]:
    """Photos de ces annonces ou rencontres, dans l'ordre d'envoi, avec leurs liens signés."""
    ids = sorted(set(ids))
    res: Dict[int, List[dict]] = defaultdict(list)
    if ids:
        cursor.execute(f"SELECT * FROM photos WHERE cible = ? AND cible_id IN ({', '.join('?' * len(ids))}) ORDER BY id",
                       (cible, *ids))
        for p in rows(cursor):
            res[p["cible_id"]].append(_vue(p, u))
    return res


def effacer(cursor, cible: str, ids: Iterable[int]):
    """Photos d'annonces ou de rencontres supprimées : références effacées, fichiers retirés chez Cloudinary."""
    ids = sorted(set(ids))
    if not ids:
        return
    marques = ", ".join("?" * len(ids))
    cursor.execute(f"SELECT public_id FROM photos WHERE cible = ? AND cible_id IN ({marques})", (cible, *ids))
    for (public_id,) in cursor.fetchall():
        _detruire(public_id)
    cursor.execute(f"DELETE FROM photos WHERE cible = ? AND cible_id IN ({marques})", (cible, *ids))


def _detruire(public_id: str):
    try:
        nuage.supprimer(public_id)
    except Exception as e:  # le fichier orphelin ne gêne personne ; la référence, elle, est effacée
        print(f"[photos] suppression chez Cloudinary en échec : {type(e).__name__}")


def ajout_rencontre(cursor, u: dict, r: dict, e: dict) -> bool:
    """Joueurs de la composition (leurs comptes), capitaine, bureau, admin."""
    if a_le_role(u, "bureau") or e["capitaine_id"] == u["id"]:
        return True
    cursor.execute("SELECT joueur_id FROM compositions WHERE rencontre_id = ?", (r["id"],))
    return u["id"] in champ.comptes_de(cursor, [x[0] for x in cursor.fetchall()])


def sans_accord(cursor, joueur_ids: Iterable[int]) -> List[str]:
    """Prénom et nom des joueurs sans autorisation de photo (refus ou pas de réponse)."""
    ids = sorted(set(joueur_ids))
    if not ids:
        return []
    cursor.execute(f"""SELECT j.prenom, j.nom FROM joueurs j LEFT JOIN droit_image d ON d.joueur_id = j.id
        WHERE j.id IN ({', '.join('?' * len(ids))}) AND (d.autorise IS NULL OR d.autorise = 0)
        ORDER BY LOWER(j.nom), LOWER(j.prenom)""", tuple(ids))
    return [f"{p} {n}" for p, n in cursor.fetchall()]


def _cible(cursor, u: dict, cible: str, cible_id: int):
    if cible == "post":
        cursor.execute("SELECT auteur_id FROM posts WHERE id = ? AND club_id = ?", (cible_id, u["club_id"]))
        p = one(cursor)
        if p is None:
            raise HTTPException(status_code=404, detail="Annonce introuvable.")
        if p["auteur_id"] != u["id"] and not a_le_role(u, "bureau"):
            raise HTTPException(status_code=403, detail="Action réservée : auteur de l'annonce, bureau ou admin.")
        return
    cursor.execute("SELECT * FROM rencontres WHERE id = ? AND club_id = ?", (cible_id, u["club_id"]))
    r = one(cursor)
    if r is None:
        raise HTTPException(status_code=404, detail="Rencontre introuvable.")
    cursor.execute("SELECT * FROM equipes WHERE id = ?", (r["equipe_id"],))
    if not ajout_rencontre(cursor, u, r, one(cursor)):
        raise HTTPException(status_code=403, detail="Action réservée : joueurs de la rencontre, capitaine, bureau.")


@router.post(CHEMIN)
def ajouter_photo(fichier: UploadFile = File(...), cible: Literal["post", "rencontre"] = Form(...),
                  cible_id: int = Form(...), accord: bool = Form(False), u: dict = Depends(utilisateur_courant)):
    """Une photo (JPEG, PNG, WebP ou HEIC, 10 Mo au plus) ; 4 par annonce, 30 par rencontre."""
    if not nuage.actif():
        raise HTTPException(status_code=503, detail=INDISPONIBLE)
    if not accord:
        raise HTTPException(status_code=400, detail="Confirme que les personnes reconnaissables ont donné leur accord "
                                                    "(droit à l'image).")
    contenu = fichier.file.read(MAX_PHOTO + 1)
    if len(contenu) > MAX_PHOTO:
        raise HTTPException(status_code=413, detail="Photo trop lourde (10 Mo au maximum).")
    if format_image(contenu) is None:
        raise HTTPException(status_code=415, detail="Format non pris en charge : JPEG, PNG, WebP ou HEIC.")
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        _cible(cursor, u, cible, cible_id)
        cursor.execute("SELECT COUNT(*) FROM photos WHERE cible = ? AND cible_id = ?", (cible, cible_id))
        if cursor.fetchone()[0] >= PAR[cible]:
            raise HTTPException(status_code=409, detail=f"{PAR[cible]} photos au plus.")
        conn.commit()
        try:
            res = nuage.envoyer(contenu, u["club_id"])
        except Exception as e:
            print(f"[photos] envoi à Cloudinary en échec : {type(e).__name__}")
            raise HTTPException(status_code=502, detail="Envoi de la photo impossible : réessaie dans un instant.") from None
        pid = insert(cursor, "INSERT INTO photos (club_id, cible, cible_id, auteur_id, public_id, version, largeur, hauteur, "
                             "octets, cree_le) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     (u["club_id"], cible, cible_id, u["id"], res["public_id"], res.get("version"), res.get("width"),
                      res.get("height"), res.get("bytes"), push.horodatage()))
        conn.commit()
        cursor.execute("SELECT * FROM photos WHERE id = ?", (pid,))
        return _vue(one(cursor), u)
    finally:
        conn.close()


@router.delete("/photos/{photo_id}")
def retirer_photo(photo_id: int, u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM photos WHERE id = ? AND club_id = ?", (photo_id, u["club_id"]))
        p = one(cursor)
        if p is None:
            raise HTTPException(status_code=404, detail="Photo introuvable.")
        if p["auteur_id"] != u["id"] and not a_le_role(u, "bureau"):
            raise HTTPException(status_code=403, detail="Action réservée : auteur de la photo, bureau ou admin.")
        cursor.execute("DELETE FROM photos WHERE id = ?", (photo_id,))
        conn.commit()
    finally:
        conn.close()
    _detruire(p["public_id"])
    return {"status": "supprimé"}
