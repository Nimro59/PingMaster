"""Messages des conversations (lot 16) : ce qu'en montre l'application (message cité, réactions, photo, état), envoi, annonces
d'un groupe, recherche. Les canaux et leurs droits sont dans canaux.py, les groupes dans salons.py, ce qui change en direct dans
direct.py."""
import unicodedata
from datetime import datetime, timedelta, timezone
from typing import Dict, Iterable, List, Optional, Sequence

from fastapi import BackgroundTasks, HTTPException

import canaux as can
import direct
import images
import push
from database import INTEGRITY_ERRORS, insert, one, rows

CHAMPS = ("id, club_id, canal_id, auteur, auteur_id, contenu, date, mentions, epingle_le, reponse_a, modifie_le, transfere, "
          "systeme")
EXTRAIT = 120
PHOTO = "📷 Photo"  # texte d'un message qui n'a qu'une photo
SUPPRIME = "Message supprimé"
PRIVE_FERME = "Cette conversation est fermée : tu ne peux pas y écrire."
MODIFIABLE = timedelta(minutes=15)
REACTIONS = ("👍", "❤️", "😂", "😮", "😢", "🙏", "👏", "🔥", "🏓", "🏆", "💪", "🎉", "✅", "❌", "👎", "🤔", "😅", "😍", "🙌", "👌",
             "😡", "🤝", "🍻", "🚗")
LUS = 6000  # messages parcourus par une recherche, des plus récents aux plus anciens


def mentions_de(texte: Optional[str]) -> List[int]:
    return [int(x) for x in texte.split(",") if x.isdigit()] if texte else []


def extrait(m: dict) -> str:
    return m["contenu"][:EXTRAIT] or PHOTO


def _marques(ids: Sequence[int]) -> str:
    return ", ".join("?" * len(ids))


def depuis(c: dict) -> int:
    """Dernier message du canal que le compte ne voit pas : dans un groupe, ce qui s'est écrit avant son arrivée."""
    return c.get("depuis", 0)


def lire(cursor, c: dict, n: int, avant: Optional[int] = None, jusqua: Optional[int] = None) -> List[dict]:
    """Les n derniers messages du canal (avant un identifiant ; pas plus loin que jusqua), du plus ancien au plus récent."""
    filtre, params = "", [c["id"], depuis(c)]
    for x, comparaison in ((avant, "<"), (jusqua, ">=")):
        if x is not None:
            filtre += f" AND id {comparaison} ?"
            params.append(x)
    cursor.execute(f"SELECT {CHAMPS} FROM messages WHERE canal_id = ? AND id > ?{filtre} ORDER BY id DESC LIMIT ?", (*params, n))
    return rows(cursor)[::-1]


def epingles(cursor, c: dict) -> List[dict]:
    cursor.execute(f"SELECT {CHAMPS} FROM messages WHERE canal_id = ? AND id > ? AND epingle_le IS NOT NULL "
                   "ORDER BY epingle_le DESC, id DESC LIMIT 10", (c["id"], depuis(c)))
    return rows(cursor)


def reactions(cursor, u: dict, ids: Sequence[int]) -> Dict[int, List[dict]]:
    """{message : [emoji, nombre, si j'en suis]}, l'emoji le plus choisi d'abord."""
    res: Dict[int, Dict[str, dict]] = {}
    if ids:
        cursor.execute(f"SELECT message_id, utilisateur_id, emoji FROM reactions WHERE message_id IN ({_marques(ids)}) "
                       "ORDER BY le, utilisateur_id", tuple(ids))
        for mid, uid, emoji in cursor.fetchall():
            r = res.setdefault(mid, {}).setdefault(emoji, {"emoji": emoji, "n": 0, "moi": False})
            r["n"] += 1
            r["moi"] |= uid == u["id"]
    return {mid: sorted(r.values(), key=lambda x: -x["n"]) for mid, r in res.items()}


def _cites(cursor, u: dict, msgs: Sequence[dict]) -> Dict[int, dict]:
    """Messages auxquels ceux-ci répondent : auteur, début du texte, miniature de la photo."""
    ids = sorted({m["reponse_a"] for m in msgs if m["reponse_a"]})
    if not ids:
        return {}
    cursor.execute(f"SELECT id, auteur, auteur_id, contenu FROM messages WHERE id IN ({_marques(ids)})", tuple(ids))
    trouves = rows(cursor)
    photos = images.photos_de(cursor, u, "message", ids)
    res = {i: {"id": i, "auteur": None, "auteur_id": None, "contenu": SUPPRIME, "photo": None} for i in ids}
    for m in trouves:
        res[m["id"]] = {"id": m["id"], "auteur": m["auteur"], "auteur_id": m["auteur_id"], "contenu": extrait(m),
                        "photo": photos[m["id"]][0]["mini"] if m["id"] in photos else None}
    return res


def vues(cursor, u: dict, msgs: Sequence[dict], lecteurs: Sequence[dict] = ()) -> List[dict]:
    """Messages tels que l'application les reçoit. reponse, reactions, photo, modifie, transfere, systeme, muet (photo sans
    texte) et etat (mes messages : lus, reçus sans être ouverts, sur combien) n'y sont que s'ils ont quelque chose à dire."""
    ids = [m["id"] for m in msgs]
    cites, photos, choisies = _cites(cursor, u, msgs), images.photos_de(cursor, u, "message", ids), reactions(cursor, u, ids)
    res = []
    for m in msgs:
        v = {"id": m["id"], "canal_id": m["canal_id"], "auteur": m["auteur"], "auteur_id": m["auteur_id"],
             "contenu": m["contenu"] or PHOTO, "date": m["date"], "mentions": mentions_de(m["mentions"]),
             "epingle": m["epingle_le"] is not None}
        plus = {"reponse": cites.get(m["reponse_a"]), "reactions": choisies.get(m["id"]),
                "photo": photos[m["id"]][0] if m["id"] in photos else None, "muet": not m["contenu"],
                "modifie": m["modifie_le"] is not None, "transfere": bool(m["transfere"]), "systeme": bool(m["systeme"])}
        if m["auteur_id"] == u["id"]:
            n = {k: len(x) for k, x in can.etat(lecteurs, m).items()}
            plus["etat"] = {"lus": n["lus"], "recus": n["recus"], "sur": sum(n.values())}
        res.append({**v, **{k: x for k, x in plus.items() if x}})
    return res


def verifier_ouvert(cursor, u: dict, c: dict):
    if c["type"] == "prive" and not can.Prives(cursor, u).ouvert(c["autre"]):
        raise HTTPException(status_code=403, detail=PRIVE_FERME)


def mentions_gardees(c: dict, mentions: Iterable[int], autres: Sequence[int]) -> List[int]:
    """Identifiants de comptes (pas le texte « @Prénom », ambigu) : seuls les membres actifs du canal, sans l'auteur ni
    doublon. En privé, aucune : elle passerait outre des notifications coupées."""
    return [] if c["type"] == "prive" else [m for m in dict.fromkeys(mentions) if m in set(autres)]


def deja_envoye(cursor, u: dict, cle: Optional[str]) -> Optional[int]:
    if not cle:
        return None
    cursor.execute("SELECT id FROM messages WHERE auteur_id = ? AND cle = ?", (u["id"], cle))
    r = cursor.fetchone()
    return r[0] if r else None


def envoyer(conn, taches: BackgroundTasks, u: dict, c: dict, contenu: str, mentions: Iterable[int] = (),
            reponse_a: Optional[int] = None, cle: Optional[str] = None, transfere: bool = False,
            photo: Optional[dict] = None) -> int:
    """Écrit le message (auteur et club viennent du compte connecté) et prévient ceux qui suivent le canal. Le même envoi répété
    (cle) ne compte qu'une fois. photo : référence de l'image chez Cloudinary."""
    cursor = conn.cursor()
    deja = deja_envoye(cursor, u, cle)
    if deja is not None:
        return deja
    verifier_ouvert(cursor, u, c)
    repondu = None
    if reponse_a is not None:
        cursor.execute("SELECT canal_id, auteur_id FROM messages WHERE id = ?", (reponse_a,))
        r = cursor.fetchone()
        if r and r[0] != c["id"]:
            raise HTTPException(status_code=400, detail="Ce message est dans une autre conversation.")
        repondu = r[1] if r else None
    autres = [m["id"] for m in can.membres(cursor, u["club_id"], c) if m["id"] != u["id"]]
    gardees = mentions_gardees(c, mentions, autres)
    try:
        mid = insert(cursor, "INSERT INTO messages (club_id, canal_id, auteur, auteur_id, contenu, mentions, reponse_a, cle, "
                             "transfere) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     (u["club_id"], c["id"], f"{u['prenom']} {u['nom']}", u["id"], contenu,
                      ",".join(map(str, gardees)) or None, reponse_a, cle, int(transfere)))
    except INTEGRITY_ERRORS:
        conn.rollback()
        deja = deja_envoye(cursor, u, cle)
        if deja is None:
            raise
        return deja
    if photo:
        images.rattacher(cursor, u, "message", mid, photo)
    can.marquer_lu(cursor, u["id"], c["id"], mid)
    abonnes = can.abonnes(cursor, u["club_id"], c, autres)
    conn.commit()
    direct.a_ecrit(c["id"], u["id"])
    direct.change(c["id"])
    entre_nous = c["type"] in can.ENTRE_NOUS
    push.discussion(taches, u["club_id"], c["id"], "Message privé" if c["type"] == "prive" else c["nom"], u["id"],
                    push.nom_court(u["prenom"], u["nom"]), gardees, abonnes, "prives" if entre_nous else "messages",
                    repondu if repondu in autres and c["type"] != "prive" else None)
    return mid


def annoncer(cursor, u: dict, canal_id: int, texte: str) -> int:
    """Changement d'un groupe, écrit au milieu de la conversation (« Loïc G. a ajouté Karim B. »), sans auteur."""
    mid = insert(cursor, "INSERT INTO messages (club_id, canal_id, auteur, contenu, systeme) VALUES (?, ?, '', ?, 1)",
                 (u["club_id"], canal_id, texte))
    can.marquer_lu(cursor, u["id"], canal_id, mid)
    return mid


def modifiable(m: dict) -> bool:
    """Un quart d'heure après l'envoi (date de la base, UTC)."""
    envoi = datetime.fromisoformat(str(m["date"])[:19]).replace(tzinfo=timezone.utc)
    return push.maintenant() - envoi <= MODIFIABLE


def plier(texte: str) -> str:
    """Sans accents ni majuscules."""
    return "".join(x for x in unicodedata.normalize("NFD", texte.lower()) if not unicodedata.combining(x))


def _autour(texte: str, mot: str) -> str:
    """Passage du message qui contient le mot."""
    texte = " ".join(texte.split())
    plie = plier(texte)
    i = plie.find(mot) if len(plie) == len(texte) else 0
    debut = max(0, i - EXTRAIT // 3)
    passage = texte[debut:debut + EXTRAIT]
    return f"{'…' if debut else ''}{passage}{'…' if debut + EXTRAIT < len(texte) else ''}"


def chercher(cursor, canaux: Sequence[dict], q: str, maxi: int) -> List[dict]:
    """Messages de ces canaux qui contiennent tous les mots, les plus récents d'abord. Filtrés ici : les deux bases ne savent pas
    ignorer les accents de la même façon."""
    mots = plier(q).split()
    if not mots or not canaux:
        return []
    noms = {c["id"]: c for c in canaux}
    cursor.execute(f"SELECT id, canal_id, auteur, auteur_id, contenu, date FROM messages WHERE canal_id IN ({_marques(noms)}) "
                   "AND systeme = 0 AND contenu <> '' ORDER BY id DESC LIMIT ?", (*noms, LUS))
    res = []
    for m in rows(cursor):
        plie = plier(m["contenu"])
        c = noms[m["canal_id"]]
        if m["id"] > depuis(c) and all(mot in plie for mot in mots):
            res.append({**m, "contenu": _autour(m["contenu"], mots[0]), "canal": {k: c[k] for k in ("id", "nom", "type")}})
            if len(res) == maxi:
                break
    return res


def dernieres_photos(cursor, u: dict, c: dict, n: int = 60) -> List[dict]:
    """Photos de la conversation, la plus récente d'abord."""
    cursor.execute("SELECT p.* FROM photos p JOIN messages m ON m.id = p.cible_id WHERE p.cible = 'message' AND m.canal_id = ? "
                   "AND m.id > ? ORDER BY p.id DESC LIMIT ?", (c["id"], depuis(c), n))
    return [images.vue(p, u) for p in rows(cursor)]


def du_message(cursor, club_id: int, message_id: int) -> Optional[dict]:
    cursor.execute(f"SELECT {CHAMPS} FROM messages WHERE id = ? AND club_id = ?", (message_id, club_id))
    return one(cursor)
