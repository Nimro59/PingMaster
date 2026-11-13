"""Licenciés (bureau) : import du fichier du club en deux temps (aperçu, application), liste,
ajout et modification à la main. Le fichier envoyé n'est ni écrit sur disque ni conservé."""
from datetime import date, datetime, timezone
from typing import Annotated, Callable, List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import JSONResponse
from pydantic import AfterValidator, BaseModel, Field, StringConstraints

from database import INTEGRITY_ERRORS, get_db_connection, insert, one, rows, verrou_club
from fftt import arrondi, normaliser_categorie, normaliser_sexe
from import_licencies import (MAX_OCTETS, TROP_GROS, FichierInvalide, Plan, cle_nom, empreinte_de, est_licence, lire,
                              planifier)
from securite import exiger

router = APIRouter()

CHEMIN_IMPORT = "/admin/licencies/import"
# Au-delà de 1 Mio, Starlette écrirait le fichier reçu dans un fichier temporaire sur disque
MAX_ENVOI = 1024 * 1024
# Envois de fichier : imports (licenciés, calendrier) ; photos (10 Mo, gardées en mémoire : routers/photos.py)
LIMITES = {CHEMIN_IMPORT: (MAX_ENVOI, TROP_GROS), "/championnat/import": (MAX_ENVOI, TROP_GROS),
           "/photos": (11 * 1024 * 1024, "Photo trop lourde (10 Mo au maximum).")}
CHEMINS_ENVOI = tuple(LIMITES)
INCONNUE = "Taille du fichier inconnue (en-tête Content-Length manquant)."
PERIME = "Les licenciés ont changé depuis l'aperçu : relance l'aperçu."
CONFLIT = "Import annulé : un numéro de licence est déjà utilisé ou la liste a changé. Relance l'aperçu."
TENU = "Fiche tenue par l'import : corrige le fichier puis réimporte."
MEME_NOM = "Un joueur porte déjà ce nom : confirme pour créer un homonyme."
SEXE = "Sexe non reconnu (F ou M)."
CATEGORIE = "Catégorie inconnue (ex. B2, S, V45)."
INTROUVABLE = "Joueur introuvable."

CHAMPS = "id, licence, nom, prenom, points, sexe, categorie, type_licence, actif, maj_le"
INSERTION = ("INSERT INTO joueurs (club_id, club, licence, nom, prenom, points, sexe, categorie, type_licence, actif, "
             "maj_le) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)")
MISE_A_JOUR = ("UPDATE joueurs SET licence = ?, nom = ?, prenom = ?, sexe = ?, categorie = ?, type_licence = ?, "
               "points = ?, actif = ?, maj_le = ? WHERE id = ?")
HISTORIQUE = ("INSERT INTO points_historique (club_id, joueur_id, date, points, source) VALUES (?, ?, ?, ?, 'import') "
              "ON CONFLICT (joueur_id, date, source) DO UPDATE SET points = excluded.points")

Nom = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100),
                AfterValidator(lambda v: " ".join(v.split()))]
Code = Optional[Annotated[str, Field(max_length=40)]]


class NonLicencie(BaseModel):
    nom: Nom
    prenom: Nom
    sexe: Code = None
    categorie: Code = None
    forcer: bool = False


class LicencieModif(BaseModel):
    nom: Optional[Nom] = None
    prenom: Optional[Nom] = None
    sexe: Code = None
    categorie: Code = None
    actif: Optional[bool] = None


def aujourdhui() -> date:
    """Date du jour (UTC, comme les présences) ; remplacée dans les tests."""
    return datetime.now(timezone.utc).date()


class _TropRecu(Exception):
    pass


async def _refus(statut: int, motif: str, scope, receive, send):
    await JSONResponse({"detail": motif}, status_code=statut)(scope, receive, send)


class LimiteEnvoi:
    """Middleware ASGI des imports : un envoi de taille inconnue (411) ou annoncé trop gros (413) est refusé
    avant la lecture du corps, donc avant la vérification du compte ; les octets reçus sont aussi comptés."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if not (scope["type"] == "http" and scope["method"] == "POST" and scope["path"] in LIMITES):
            await self.app(scope, receive, send)
            return
        maximum, trop_gros = LIMITES[scope["path"]]
        entetes = dict(scope["headers"])
        taille = entetes.get(b"content-length", b"")
        # Avec Transfer-Encoding, le serveur ignore Content-Length : la taille réelle est inconnue
        if b"transfer-encoding" in entetes or not taille.isdigit():
            await _refus(411, INCONNUE, scope, receive, send)
            return
        if int(taille) > maximum:
            await _refus(413, trop_gros, scope, receive, send)
            return
        recu, trop, repondu = 0, False, False

        async def recevoir():
            nonlocal recu, trop
            message = await receive()
            recu += len(message.get("body", b""))
            if recu > maximum:
                trop = True
                raise _TropRecu
            return message

        async def envoyer(message):
            # FastAPI répond 400 à la lecture interrompue : remplacé par le 413
            nonlocal repondu
            if not trop:
                await send(message)
            elif not repondu:
                repondu = True
                await _refus(413, trop_gros, scope, receive, send)

        try:
            await self.app(scope, recevoir, envoyer)
        except _TropRecu:
            if not repondu:
                await _refus(413, trop_gros, scope, receive, send)


def fiche(j: dict) -> dict:
    return {**j, "points": arrondi(j["points"]), "actif": bool(j["actif"])}


def _joueurs(cursor, club_id: int) -> List[dict]:
    cursor.execute(f"SELECT {CHAMPS} FROM joueurs WHERE club_id = ? ORDER BY LOWER(nom), LOWER(prenom), id", (club_id,))
    return rows(cursor)


def _valeur(v: Optional[str], normaliser: Callable[[str], Optional[str]], motif: str) -> Optional[str]:
    if v is None or not v.strip():
        return None
    code = normaliser(v)
    if code is None:
        raise HTTPException(status_code=400, detail=motif)
    return code


def nom_club(cursor, club_id: int) -> str:
    cursor.execute("SELECT nom FROM club WHERE id = ?", (club_id,))
    r = cursor.fetchone()
    return r[0] if r else ""


def creer_joueur(cursor, club_id: int, nom: str, prenom: str, licence: Optional[str] = None,
                 points: Optional[float] = None, club: Optional[str] = None, sexe: Optional[str] = None,
                 categorie: Optional[str] = None, type_licence: Optional[str] = None) -> int:
    """Fiche créée à la main ; une licence vide est enregistrée comme absente."""
    return insert(cursor, INSERTION, (club_id, club or nom_club(cursor, club_id), (licence or "").strip() or None,
                                      nom, prenom, points, sexe, categorie, type_licence, aujourdhui().isoformat()))


def _appliquer(cursor, plan: Plan, u: dict, jour: str, lignes: int) -> int:
    """Écritures de l'import (envois groupés), dans la transaction ouverte par la route."""
    club_id = u["club_id"]
    if plan.nouveaux:
        club = nom_club(cursor, club_id)
        cursor.executemany(INSERTION, [(club_id, club, n.licence, n.nom, n.prenom, n.points, n.sexe, n.categorie,
                                        n.type_licence, jour) for n in plan.nouveaux])
    majs = plan.modifies + plan.rapproches
    if majs:
        cursor.executemany(MISE_A_JOUR, [(m.apres["licence"], m.apres["nom"], m.apres["prenom"], m.apres["sexe"],
                                          m.apres["categorie"], m.apres["type_licence"], m.apres["points"],
                                          int(m.apres["actif"]), jour, m.id) for m in majs])
    if plan.absents:
        cursor.executemany("UPDATE joueurs SET actif = 0, maj_le = ? WHERE id = ?",
                           [(jour, j["id"]) for j in plan.absents])
    historique = list(plan.historique)
    if plan.historises():
        cursor.execute("SELECT id, licence FROM joueurs WHERE club_id = ? AND licence IS NOT NULL", (club_id,))
        ids = {r[1]: r[0] for r in cursor.fetchall()}
        historique += [(ids[n.licence], n.points) for n in plan.historises()]
    if historique:
        cursor.executemany(HISTORIQUE, [(club_id, jid, jour, points) for jid, points in historique])
    r = plan.resume()
    return insert(cursor, "INSERT INTO imports (club_id, utilisateur_id, date, lignes, nouveaux, modifies, rapproches, "
                          "reactives, desactives, erreurs) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                  (club_id, u["id"], jour, lignes, r["nouveaux"], r["modifies"], r["rapproches"], r["reactives"],
                   r["absents"], r["erreurs"]))


@router.post(CHEMIN_IMPORT)
def importer(fichier: UploadFile = File(...), simulation: bool = True,
             empreinte: Optional[str] = Query(None, max_length=64), refuser: List[int] = Query([]),
             u: dict = Depends(exiger("bureau"))):
    """Aperçu (simulation=true), puis application du même fichier avec l'empreinte de l'aperçu.
    refuser : joueurs dont le rapprochement par le nom est refusé (la ligne devient un nouveau joueur)."""
    if not simulation and not empreinte:
        raise HTTPException(status_code=400, detail="Empreinte de l'aperçu manquante : relance l'aperçu.")
    contenu = fichier.file.read(MAX_OCTETS + 1)
    jour = aujourdhui()
    try:
        lecture = lire(contenu, jour)
    except FichierInvalide as e:
        raise HTTPException(status_code=e.statut, detail=e.motif) from None
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        if not simulation:
            # Un import ou une modification simultanés attendent la fin de celui-ci (l'empreinte du suivant est périmée)
            verrou_club(cursor, u["club_id"])
        joueurs = _joueurs(cursor, u["club_id"])
        cursor.execute("SELECT DISTINCT joueur_id FROM points_historique WHERE club_id = ?", (u["club_id"],))
        historises = {r[0] for r in cursor.fetchall()}
        signe = empreinte_de(contenu, joueurs, historises)
        if not simulation and empreinte != signe:
            raise HTTPException(status_code=409, detail=PERIME)
        plan = planifier(lecture, joueurs, historises, refuser)
        reponse = {"simulation": simulation, "date": jour.isoformat(), "empreinte": signe, "fichier": lecture.fichier(),
                   **plan.apercu()}
        if not simulation:
            reponse["import_id"] = _appliquer(cursor, plan, u, jour.isoformat(), lecture.total)
            conn.commit()
        return reponse
    except HTTPException:
        conn.rollback()
        raise
    except INTEGRITY_ERRORS:
        conn.rollback()
        raise HTTPException(status_code=409, detail=CONFLIT) from None
    except Exception as e:
        conn.rollback()
        # Jamais str(e) : le message d'une erreur SQL peut contenir une valeur du fichier
        print(f"[licencies] import interrompu : {type(e).__name__}")
        raise HTTPException(status_code=500, detail="Import interrompu : rien n'a été modifié.") from None
    finally:
        conn.close()


@router.get("/admin/licencies")
def lister_licencies(u: dict = Depends(exiger("bureau"))):
    """Tous les joueurs du club (inactifs compris), dernier import, nombre d'actifs sans catégorie."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        joueurs = [fiche(j) for j in _joueurs(cursor, u["club_id"])]
        cursor.execute("""
            SELECT i.id, i.date, i.lignes, i.nouveaux, i.modifies, i.rapproches, i.reactives, i.desactives, i.erreurs,
                   ut.prenom AS par_prenom, ut.nom AS par_nom
            FROM imports i LEFT JOIN utilisateurs ut ON ut.id = i.utilisateur_id
            WHERE i.club_id = ? ORDER BY i.id DESC LIMIT 1
        """, (u["club_id"],))
        dernier = one(cursor)
    finally:
        conn.close()
    if dernier:
        prenom, nom = dernier.pop("par_prenom"), dernier.pop("par_nom")
        dernier["par"] = f"{prenom} {nom}" if prenom else None
    return {"dernier_import": dernier, "sans_categorie": sum(1 for j in joueurs if j["actif"] and not j["categorie"]),
            "licencies": joueurs}


@router.post("/admin/licencies")
def ajouter_non_licencie(data: NonLicencie, u: dict = Depends(exiger("bureau"))):
    """Personne sans licence (parent, essai) : sans points ; homonyme créé seulement avec forcer."""
    sexe = _valeur(data.sexe, normaliser_sexe, SEXE)
    categorie = _valeur(data.categorie, normaliser_categorie, CATEGORIE)
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        verrou_club(cursor, u["club_id"])
        if not data.forcer:
            cursor.execute("SELECT nom, prenom FROM joueurs WHERE club_id = ?", (u["club_id"],))
            cle = cle_nom(data.nom, data.prenom)
            if any(cle_nom(nom, prenom) == cle for nom, prenom in cursor.fetchall()):
                raise HTTPException(status_code=409, detail=MEME_NOM)
        jid = creer_joueur(cursor, u["club_id"], data.nom, data.prenom, sexe=sexe, categorie=categorie,
                           type_licence="non_licencie")
        conn.commit()
        cursor.execute(f"SELECT {CHAMPS} FROM joueurs WHERE id = ?", (jid,))
        return fiche(one(cursor))
    finally:
        conn.close()


@router.patch("/admin/licencies/{joueur_id}")
def modifier_licencie(joueur_id: int, data: LicencieModif, u: dict = Depends(exiger("bureau"))):
    """Sexe, catégorie et actif pour tous ; nom et prénom seulement sans numéro FFTT (sinon tenus par l'import)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        verrou_club(cursor, u["club_id"])
        cursor.execute(f"SELECT {CHAMPS} FROM joueurs WHERE id = ? AND club_id = ?", (joueur_id, u["club_id"]))
        j = one(cursor)
        if not j:
            raise HTTPException(status_code=404, detail=INTROUVABLE)
        apres = dict(j)
        for champ in ("nom", "prenom"):
            v = getattr(data, champ)
            if v is not None and v != j[champ]:
                if j["licence"] and est_licence(j["licence"]):
                    raise HTTPException(status_code=409, detail=TENU)
                apres[champ] = v
        envoyes = data.model_fields_set
        if "sexe" in envoyes:
            apres["sexe"] = _valeur(data.sexe, normaliser_sexe, SEXE)
        if "categorie" in envoyes:
            apres["categorie"] = _valeur(data.categorie, normaliser_categorie, CATEGORIE)
        if data.actif is not None:
            apres["actif"] = int(data.actif)
        if apres != j:
            apres["maj_le"] = aujourdhui().isoformat()
            cursor.execute(
                "UPDATE joueurs SET nom = ?, prenom = ?, sexe = ?, categorie = ?, actif = ?, maj_le = ? WHERE id = ?",
                (apres["nom"], apres["prenom"], apres["sexe"], apres["categorie"], apres["actif"], apres["maj_le"],
                 joueur_id),
            )
            conn.commit()
        return fiche(apres)
    finally:
        conn.close()
