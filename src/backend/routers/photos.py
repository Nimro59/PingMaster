"""Photos des annonces et des rencontres (fin du lot 7, P2) et des conversations (lot 16), stockées chez Cloudinary (nuage.py) ;
la base ne garde que leur référence (images.py).

Droits (décision de Gabriel du 12/11/2026) : sur une annonce, son auteur, le bureau, l'admin ; sur une rencontre, les
joueurs de la composition (leurs comptes : eux-mêmes, leurs parents), le capitaine, le bureau, l'admin ; dans une
conversation, qui peut y écrire. Retirer : son auteur, le bureau, l'admin (dans une conversation : avec le message). Avant
chaque envoi, l'auteur confirme le droit à l'image des personnes reconnaissables.
"""
from typing import Iterable, List, Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from starlette.formparsers import MultiPartParser

import championnat as champ
import messagerie
import nuage
from database import get_db_connection, one
from images import detruire, effacer, photos_de, rattacher, vue  # noqa: F401 (effacer, photos_de : annonces, rencontres)
from routers.chat import CLE, MAX_ID, canal_visible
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


def _stocker(contenu: bytes, club_id: int) -> dict:
    """Envoi à Cloudinary ; renvoie la référence à garder."""
    try:
        res = nuage.envoyer(contenu, club_id)
    except Exception as e:
        print(f"[photos] envoi à Cloudinary en échec : {type(e).__name__}")
        raise HTTPException(status_code=502, detail="Envoi de la photo impossible : réessaie dans un instant.") from None
    return {"public_id": res["public_id"], "version": res.get("version"), "largeur": res.get("width"),
            "hauteur": res.get("height"), "octets": res.get("bytes")}


@router.post(CHEMIN)
def ajouter_photo(taches: BackgroundTasks, fichier: UploadFile = File(...),
                  cible: Literal["post", "rencontre", "canal"] = Form(...), cible_id: int = Form(..., ge=1, le=MAX_ID),
                  accord: bool = Form(False), legende: str = Form("", max_length=2000),
                  reponse_a: Optional[int] = Form(None, ge=1, le=MAX_ID), cle: Optional[str] = Form(None, pattern=CLE),
                  u: dict = Depends(utilisateur_courant)):
    """Une photo (JPEG, PNG, WebP ou HEIC, 10 Mo au plus) ; 4 par annonce, 30 par rencontre. canal : elle devient un message de
    la conversation, avec sa légende ; renvoie alors {id} du message."""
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
        if cible == "canal":
            c = canal_visible(conn, u, cible_id)
            messagerie.verifier_ouvert(cursor, u, c)
            mid = messagerie.deja_envoye(cursor, u, cle)
            conn.commit()
            if mid is None:
                photo = _stocker(contenu, u["club_id"])
                mid = messagerie.envoyer(conn, taches, u, c, legende.strip(), reponse_a=reponse_a, cle=cle, photo=photo)
            return {"id": mid}
        _cible(cursor, u, cible, cible_id)
        cursor.execute("SELECT COUNT(*) FROM photos WHERE cible = ? AND cible_id = ?", (cible, cible_id))
        if cursor.fetchone()[0] >= PAR[cible]:
            raise HTTPException(status_code=409, detail=f"{PAR[cible]} photos au plus.")
        conn.commit()
        pid = rattacher(cursor, u, cible, cible_id, _stocker(contenu, u["club_id"]))
        conn.commit()
        cursor.execute("SELECT * FROM photos WHERE id = ?", (pid,))
        return vue(one(cursor), u)
    finally:
        conn.close()


@router.delete("/photos/{photo_id}")
def retirer_photo(photo_id: int, u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM photos WHERE id = ? AND club_id = ? AND cible <> 'message'", (photo_id, u["club_id"]))
        p = one(cursor)
        if p is None:
            raise HTTPException(status_code=404, detail="Photo introuvable.")
        if p["auteur_id"] != u["id"] and not a_le_role(u, "bureau"):
            raise HTTPException(status_code=403, detail="Action réservée : auteur de la photo, bureau ou admin.")
        cursor.execute("DELETE FROM photos WHERE id = ?", (photo_id,))
        conn.commit()
        detruire(cursor, p["public_id"])
    finally:
        conn.close()
    return {"status": "supprimé"}
