"""Documents du club (lot 7) : liens vers le règlement intérieur, les horaires, les tarifs, les formulaires... gérés par
le bureau. L'application ne stocke aucun fichier : le document reste en ligne (Drive, site du club...)."""
import re
from typing import Annotated, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import AfterValidator, BaseModel, StringConstraints

import push
from database import get_db_connection, insert, one, rows
from securite import exiger, utilisateur_courant

router = APIRouter(dependencies=[Depends(utilisateur_courant)])

Categorie = Literal["club", "inscription", "autre"]
ORDRE = "CASE categorie WHEN 'club' THEN 0 WHEN 'inscription' THEN 1 ELSE 2 END"
# http(s) seulement : un lien « javascript: » ou « intent: » ouvert par l'app serait dangereux
URL = re.compile(r"https?://[^\s/$.?#][^\s]*", re.IGNORECASE)


def _url(v: str) -> str:
    if not URL.fullmatch(v):
        raise ValueError("Lien invalide : il doit commencer par https://")
    return v


Titre = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Lien = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500), AfterValidator(_url)]


class DocumentModel(BaseModel):
    titre: Titre
    url: Lien
    categorie: Categorie = "club"


class DocumentModif(BaseModel):
    titre: Optional[Titre] = None
    url: Optional[Lien] = None
    categorie: Optional[Categorie] = None


def _document(cursor, doc_id: int, club_id: int) -> dict:
    cursor.execute("SELECT id, titre, url, categorie FROM documents WHERE id = ? AND club_id = ?", (doc_id, club_id))
    d = one(cursor)
    if d is None:
        raise HTTPException(status_code=404, detail="Document introuvable.")
    return d


@router.get("/documents")
def lister_documents(u: dict = Depends(utilisateur_courant)):
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(f"SELECT id, titre, url, categorie FROM documents WHERE club_id = ? ORDER BY {ORDRE}, LOWER(titre), id",
                       (u["club_id"],))
        return rows(cursor)
    finally:
        conn.close()


@router.post("/documents")
def ajouter_document(data: DocumentModel, u: dict = Depends(exiger("bureau"))):
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        did = insert(cursor, "INSERT INTO documents (club_id, titre, url, categorie, cree_le) VALUES (?, ?, ?, ?, ?)",
                     (u["club_id"], data.titre, data.url, data.categorie, push.horodatage()))
        conn.commit()
        return _document(cursor, did, u["club_id"])
    finally:
        conn.close()


@router.patch("/documents/{doc_id}")
def modifier_document(doc_id: int, data: DocumentModif, u: dict = Depends(exiger("bureau"))):
    champs = {k: v for k, v in data.model_dump().items() if v is not None}
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        _document(cursor, doc_id, u["club_id"])
        if champs:
            cursor.execute(f"UPDATE documents SET {', '.join(f'{k} = ?' for k in champs)} WHERE id = ?",
                           (*champs.values(), doc_id))
            conn.commit()
        return _document(cursor, doc_id, u["club_id"])
    finally:
        conn.close()


@router.delete("/documents/{doc_id}")
def supprimer_document(doc_id: int, u: dict = Depends(exiger("bureau"))):
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        _document(cursor, doc_id, u["club_id"])
        cursor.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
        conn.commit()
    finally:
        conn.close()
    return {"status": "supprimé"}
