"""Journal de sécurité (admin) : derniers événements et résumé des dernières 24 heures, lignes de synthèse à jour."""
from datetime import timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

import journal
import push
from database import get_db_connection, rows
from securite import exiger

router = APIRouter()

PAGE = 50


@router.get("/admin/journal")
def lire_journal(avant: Optional[int] = Query(None, ge=1, le=2**31 - 1), type: Optional[str] = Query(None, max_length=40),
                 u: dict = Depends(exiger("admin"))):
    if type is not None and type not in journal.TYPES:
        raise HTTPException(status_code=400, detail="Type d'événement inconnu.")
    journal.synthese()
    filtres, valeurs = ["j.club_id = ?"], [u["club_id"]]
    if avant:
        filtres.append("j.id < ?")
        valeurs.append(avant)
    if type:
        filtres.append("j.type = ?")
        valeurs.append(type)
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(f"""
            SELECT j.id, j.le, j.type, j.ip, j.detail, a.prenom AS a_prenom, a.nom AS a_nom,
                   c.prenom AS c_prenom, c.nom AS c_nom
            FROM journal_securite j
            LEFT JOIN utilisateurs a ON a.id = j.utilisateur_id
            LEFT JOIN utilisateurs c ON c.id = j.cible_id
            WHERE {' AND '.join(filtres)}
            ORDER BY j.id DESC LIMIT {PAGE}
        """, tuple(valeurs))
        evenements = rows(cursor)
        cursor.execute("SELECT type, COUNT(*) AS n FROM journal_securite WHERE club_id = ? AND le >= ? GROUP BY type",
                       (u["club_id"], push.horodatage(push.maintenant() - timedelta(hours=24))))
        resume = {r["type"]: r["n"] for r in rows(cursor)}
    finally:
        conn.close()
    return {
        "evenements": [{
            "id": e["id"],
            "le": e["le"],
            "type": e["type"],
            "libelle": journal.TYPES[e["type"]].libelle if e["type"] in journal.TYPES else e["type"],
            "alerte": e["type"] in journal.TYPES and journal.TYPES[e["type"]].alerte,
            "compte": f"{e['a_prenom']} {e['a_nom']}" if e["a_prenom"] else None,
            "cible": f"{e['c_prenom']} {e['c_nom']}" if e["c_prenom"] else None,
            "ip": e["ip"],
            "detail": e["detail"],
        } for e in evenements],
        "suite": len(evenements) == PAGE,
        "resume": resume,
        "types": {k: v.libelle for k, v in journal.TYPES.items()},
    }
