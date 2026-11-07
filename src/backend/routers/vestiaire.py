"""Vestiaire : annonces du club."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from database import get_db_connection, rows
from securite import exiger, utilisateur_courant

router = APIRouter(dependencies=[Depends(utilisateur_courant)])


class PostModel(BaseModel):
    titre: str = Field(min_length=1)
    contenu: str = Field(min_length=1)
    type: str = "info"


@router.post("/vestiaire")
def ajouter_post(post: PostModel, u: dict = Depends(exiger("entraineur"))):
    """L'auteur est le compte connecté (un éventuel champ « auteur » envoyé est ignoré)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO posts (club_id, auteur, auteur_id, titre, contenu, type) VALUES (?, ?, ?, ?, ?, ?)",
        (u["club_id"], f"{u['prenom']} {u['nom']}", u["id"], post.titre, post.contenu, post.type),
    )
    conn.commit()
    conn.close()
    return {"message": "Post publié !"}


@router.get("/vestiaire")
def lire_vestiaire(u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM posts WHERE club_id = ? ORDER BY date DESC, id DESC", (u["club_id"],))
    posts = rows(cursor)
    conn.close()
    return posts
