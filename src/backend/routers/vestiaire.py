"""Vestiaire : annonces du club."""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field

import push
from database import get_db_connection, insert, one, rows
from securite import a_le_role, exiger, utilisateur_courant

router = APIRouter(dependencies=[Depends(utilisateur_courant)])


class PostModel(BaseModel):
    titre: str = Field(min_length=1, max_length=120)
    contenu: str = Field(min_length=1, max_length=5000)
    type: str = "info"
    important: bool = False


@router.post("/vestiaire")
def ajouter_post(post: PostModel, taches: BackgroundTasks, u: dict = Depends(exiger("entraineur"))):
    """L'auteur est le compte connecté (un éventuel champ « auteur » envoyé est ignoré).
    « Importante » (bureau et admin) : notification « annonces » à tout le club, sauf l'auteur."""
    if post.important and not a_le_role(u, "bureau"):
        raise HTTPException(status_code=403, detail="Action réservée : bureau.")
    conn = get_db_connection()
    try:
        pid = insert(
            conn.cursor(),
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
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM posts WHERE club_id = ? ORDER BY date DESC, id DESC", (u["club_id"],))
    posts = rows(cursor)
    conn.close()
    for p in posts:
        p["important"] = bool(p["important"])
    return posts


@router.delete("/vestiaire/{post_id}")
def supprimer_post(post_id: int, u: dict = Depends(exiger("entraineur"))):
    """Son auteur (entraîneur et plus), le bureau, l'admin. Personne n'est prévenu."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT auteur_id FROM posts WHERE id = ? AND club_id = ?", (post_id, u["club_id"]))
        p = one(cursor)
        if p is None:
            raise HTTPException(status_code=404, detail="Annonce introuvable.")
        if p["auteur_id"] != u["id"] and not a_le_role(u, "bureau"):
            raise HTTPException(status_code=403, detail="Action réservée : auteur, bureau ou admin.")
        cursor.execute("DELETE FROM posts WHERE id = ?", (post_id,))
        conn.commit()
    finally:
        conn.close()
    return {"status": "supprimé"}
