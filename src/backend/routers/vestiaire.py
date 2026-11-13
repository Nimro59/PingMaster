"""Vestiaire : annonces du club (catégories, épinglage, lecture)."""
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field, StrictBool

import push
from database import get_db_connection, insert, one, rows
from routers import photos
from securite import a_le_role, exiger, utilisateur_courant

router = APIRouter(dependencies=[Depends(utilisateur_courant)])

# « resultats » et « tournoi » : annonces automatiques (championnat, tournoi interne), rangées dans Sportif par l'app
Categorie = Literal["info", "bureau", "sportif", "jeunes"]


class PostModel(BaseModel):
    titre: str = Field(min_length=1, max_length=120)
    contenu: str = Field(min_length=1, max_length=5000)
    type: Categorie = "info"
    important: bool = False


class EpingleModel(BaseModel):
    epingle: StrictBool


class LuModel(BaseModel):
    id: int = Field(ge=0, le=2**31 - 1)


def nouveaux(cursor, u: dict) -> int:
    """Annonces des autres publiées depuis la dernière lecture (sans lecture : depuis la création du compte)."""
    if u.get("annonces_lues") is not None:
        cursor.execute("SELECT COUNT(*) FROM posts WHERE club_id = ? AND id > ? AND (auteur_id IS NULL OR auteur_id <> ?)",
                       (u["club_id"], u["annonces_lues"], u["id"]))
    else:
        cursor.execute("SELECT COUNT(*) FROM posts WHERE club_id = ? AND date >= ? AND (auteur_id IS NULL OR auteur_id <> ?)",
                       (u["club_id"], u["cree_le"], u["id"]))
    return cursor.fetchone()[0]


def _auteur_ou_bureau(cursor, post_id: int, u: dict) -> dict:
    cursor.execute("SELECT id, auteur_id FROM posts WHERE id = ? AND club_id = ?", (post_id, u["club_id"]))
    p = one(cursor)
    if p is None:
        raise HTTPException(status_code=404, detail="Annonce introuvable.")
    if p["auteur_id"] != u["id"] and not a_le_role(u, "bureau"):
        raise HTTPException(status_code=403, detail="Action réservée : auteur, bureau ou admin.")
    return p


@router.post("/vestiaire")
def ajouter_post(post: PostModel, taches: BackgroundTasks, u: dict = Depends(exiger("entraineur"))):
    """L'auteur est le compte connecté (un éventuel champ « auteur » envoyé est ignoré). Catégorie Bureau et
    « importante » (notification « annonces » à tout le club, sauf l'auteur) : bureau et admin."""
    if (post.important or post.type == "bureau") and not a_le_role(u, "bureau"):
        raise HTTPException(status_code=403, detail="Action réservée : bureau.")
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        pid = insert(
            cursor,
            "INSERT INTO posts (club_id, auteur, auteur_id, titre, contenu, type, important) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (u["club_id"], f"{u['prenom']} {u['nom']}", u["id"], post.titre, post.contenu, post.type, int(post.important)),
        )
        conn.commit()
    finally:
        conn.close()
    if post.important:
        push.notifier(taches, u["club_id"], "annonces", f"Important : {post.titre}", post.contenu,
                      f"/?tab=feed&post={pid}", sauf=(u["id"],))
    return {"message": "Post publié !", "id": pid}


@router.get("/vestiaire")
def lire_vestiaire(u: dict = Depends(utilisateur_courant)):
    """Épinglées d'abord (la plus récemment épinglée en tête), puis de la plus récente à la plus ancienne ;
    « nouveau » : publiée par un autre depuis la dernière lecture."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM posts WHERE club_id = ? ORDER BY epingle_le IS NULL, epingle_le DESC, date DESC, id DESC",
                       (u["club_id"],))
        posts = rows(cursor)
        images = photos.photos_de(cursor, u, "post", [p["id"] for p in posts])
    finally:
        conn.close()
    lues, cree = u.get("annonces_lues"), u["cree_le"]
    for p in posts:
        p["important"] = bool(p["important"])
        p["epingle"] = p.pop("epingle_le") is not None
        autre = p["auteur_id"] is None or p["auteur_id"] != u["id"]
        p["nouveau"] = autre and (p["id"] > lues if lues is not None else str(p["date"]) >= str(cree))
        p.pop("cle", None)
        p["photos"] = images.get(p["id"], [])
    return posts


@router.post("/vestiaire/lu")
def marquer_lu(data: LuModel, u: dict = Depends(utilisateur_courant)):
    """Annonces lues jusqu'à cet identifiant (jamais en arrière)."""
    conn = get_db_connection()
    try:
        conn.cursor().execute(
            "UPDATE utilisateurs SET annonces_lues = ? WHERE id = ? AND (annonces_lues IS NULL OR annonces_lues < ?)",
            (data.id, u["id"], data.id))
        conn.commit()
    finally:
        conn.close()
    return {"status": "ok"}


@router.post("/vestiaire/{post_id}/epingle")
def epingler(post_id: int, data: EpingleModel, u: dict = Depends(exiger("entraineur"))):
    """Son auteur (entraîneur et plus), le bureau, l'admin."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        p = _auteur_ou_bureau(cursor, post_id, u)
        cursor.execute("UPDATE posts SET epingle_le = ? WHERE id = ?", (push.horodatage() if data.epingle else None, p["id"]))
        conn.commit()
    finally:
        conn.close()
    return {"epingle": data.epingle}


@router.delete("/vestiaire/{post_id}")
def supprimer_post(post_id: int, u: dict = Depends(exiger("entraineur"))):
    """Son auteur (entraîneur et plus), le bureau, l'admin, avec ses photos. Personne n'est prévenu."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        p = _auteur_ou_bureau(cursor, post_id, u)
        photos.effacer(cursor, "post", [p["id"]])
        cursor.execute("DELETE FROM posts WHERE id = ?", (p["id"],))
        conn.commit()
    finally:
        conn.close()
    return {"status": "supprimé"}
