"""Lecture d'un fichier de licenciés (tableur du club ou export SPID) : XLSX ou CSV,
puis calcul des différences avec les joueurs du club (aperçu de l'import).

Module sans base de données. RGPD : aucun message ne reprend une valeur du fichier,
seulement un numéro de ligne (celui d'Excel) et un motif ; le fichier n'est jamais écrit sur disque.
"""
import codecs
import csv
import hashlib
import io
import json
import re
import warnings
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from itertools import islice
from typing import Callable, Dict, Iterable, List, Optional, Set, Tuple

from openpyxl import DEFUSEDXML
from openpyxl.reader.excel import ExcelReader
from openpyxl.styles.stylesheet import apply_stylesheet
from openpyxl.utils import get_column_letter
from openpyxl.worksheet._read_only import ReadOnlyWorksheet

from fftt import (arrondi, categorie_age, cle, clt, normaliser_categorie, normaliser_sexe, normaliser_type, plat,
                  saison_de)

MAX_OCTETS = 1_000_000
MAX_LIGNES = 2000
MAX_COLONNES = 60
MAX_CARACTERES = 100
MAX_DECOMPRESSE = 1_000_000
MAX_STYLES = 250_000
MAX_ELEMENTS_ZIP = 200
MAX_RANGEES = 50 * MAX_LIGNES  # lignes d'une feuille parcourues, vides comprises
COMPRESSIONS = (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)  # les seules qu'emploie Excel
LIGNES_ENTETE = 15
POINTS_MIN, POINTS_MAX = 100, 4000

FORMAT = "Format non reconnu : enregistre le fichier en .xlsx ou en CSV."
XLS = ("Ancien format Excel (.xls) ou classeur protégé : ouvre-le dans Excel et enregistre-le "
       "en .xlsx (sans mot de passe) ou en CSV.")
ILLISIBLE = "Fichier illisible : enregistre-le de nouveau en .xlsx ou en CSV."
TROP_LONG = f"Fichier trop long ({MAX_LIGNES} lignes au maximum)."
TROP_GROS = "Fichier trop volumineux (1 Mo au maximum)."
DECOMPRESSE = "Classeur Excel trop volumineux une fois décompressé (1 Mo au maximum) : enregistre-le en CSV."
RANGEES = (f"Feuille trop longue ({MAX_RANGEES} lignes au maximum, vides comprises) : supprime les lignes "
           "inutiles sous le tableau, puis enregistre de nouveau.")
ENTETE = "Ligne d'en-tête introuvable : il faut au moins les colonnes numéro de licence, nom et prénom."
SANS_LICENCE = "Colonne du numéro de licence introuvable."
LICENCES_ILLISIBLES = "Colonne du numéro de licence : trop de numéros illisibles (4 à 9 chiffres attendus)."
HOMONYME = ("Homonymes : rapprochement par le nom impossible. Renomme dans l'app la fiche sans numéro FFTT "
            "concernée, puis réimporte.")
SEUIL_ABSENTS = 0.3

# Intitulés reconnus (forme de cle_entete), du plus précis au plus général
SYNONYMES = {
    "licence": ("numlicence", "licence", "licencenum", "num", "numlic", "lic"),
    "nom": ("nom", "nomusage", "nomfamille"),
    "prenom": ("prenom", "prenoms"),
    "sexe": ("sexe", "genre", "civilite", "hf", "mf"),
    "categorie": ("categorie", "categorieage", "categ", "cat"),
    "points": ("pointsmensuels", "ptsmensuels", "points", "pts", "point", "pointslicence", "pointsofficiels"),
    "classement": ("classement", "clt"),
    "type_licence": ("typelicence", "typelic", "type"),
    # sert seulement à déduire la catégorie ; jamais conservée
    "naissance": ("datenaissance", "naissance", "nee", "ne", "ddn"),
}
_CHAMP = {k: (champ, rang) for champ, cles in SYNONYMES.items() for rang, k in enumerate(cles)}
_NUM = {"n", "no", "num", "numero"}
_VIDES = {"de", "du", "des", "d", "la", "le", "l"}
_LICENCE = re.compile(r"[0-9]{4,9}")
_LICENCE_SECOURS = re.compile(r"[0-9]{5,9}")


class FichierInvalide(Exception):
    """Fichier refusé en entier ; motif sûr à renvoyer tel quel."""

    def __init__(self, motif: str, statut: int = 400):
        super().__init__(motif)
        self.motif, self.statut = motif, statut


@dataclass
class Ligne:
    ligne: int
    licence: str
    cle: str
    nom: str
    prenom: str
    sexe: Optional[str] = None
    categorie: Optional[str] = None
    type_licence: Optional[str] = None
    points: Optional[float] = None
    estime: bool = False  # points déduits du classement : jamais inscrits dans l'historique


@dataclass
class Lecture:
    format: str
    encodage: Optional[str] = None
    separateur: Optional[str] = None
    ligne_entete: int = 0
    total: int = 0
    colonnes: Dict[str, str] = field(default_factory=dict)
    ignorees: List[str] = field(default_factory=list)
    lignes: List[Ligne] = field(default_factory=list)
    erreurs: List[dict] = field(default_factory=list)
    avertissements: List[dict] = field(default_factory=list)
    licences: Set[str] = field(default_factory=set)  # clés de toutes les licences lisibles, lignes en erreur comprises

    def fichier(self) -> dict:
        return {"format": self.format, "encodage": self.encodage, "separateur": self.separateur,
                "ligne_entete": self.ligne_entete, "lignes": self.total,
                "colonnes": self.colonnes, "ignorees": self.ignorees}


def _texte(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    elif isinstance(v, datetime):
        v = v.date()
    return " ".join(str(v).split())


def _vide(v) -> bool:
    return v is None or (isinstance(v, str) and not v.strip())


def _licence(v) -> str:
    return _texte(v).replace(" ", "")


def est_licence(v) -> bool:
    """Numéro FFTT : 4 à 9 chiffres."""
    return bool(_LICENCE.fullmatch(_licence(v)))


def cle_licence(licence) -> str:
    """0712345 (CSV) et 712345 (Excel) désignent le même licencié."""
    t = _licence(licence).upper()
    return (t.lstrip("0") or "0") if t.isascii() and t.isdigit() else t


def cle_nom(nom, prenom) -> str:
    """« Jean-Pierre » et « JEAN PIERRE » se rapprochent."""
    return f"{cle(nom)}|{cle(prenom)}"


def cle_entete(texte) -> str:
    """« N° de licence » -> « numlicence », mot par mot : « nom » reste « nom »."""
    mots = re.findall(r"[a-z0-9]+", plat(_texte(texte)))
    return "".join("num" if m in _NUM else m for m in mots if m not in _VIDES)


def _score(cellules: list) -> int:
    return len({_CHAMP[k][0] for k in map(cle_entete, cellules) if k in _CHAMP})


def _nombre(t: str) -> Optional[float]:
    t = t.replace(" ", "").replace(",", ".")
    return float(t) if re.fullmatch(r"[0-9]+(\.[0-9]+)?", t) else None


def _points(t: str) -> Optional[float]:
    x = _nombre(t)
    return round(x, 2) if x is not None and POINTS_MIN <= x <= POINTS_MAX else None


def _classement(t: str) -> Optional[int]:
    x = _nombre(t)
    return int(x) if x is not None and x.is_integer() and 5 <= x <= 40 else None


def _categorie_naissance(t: str, saison: int) -> Optional[str]:
    m = re.search(r"(?<![0-9])(19|20)[0-9]{2}(?![0-9])", t)
    return categorie_age(saison - int(m.group())) if m else None


def _grille(lignes) -> List[Tuple[int, list]]:
    """Lignes non vides : (numéro de ligne dans le fichier, cellules)."""
    grille = []
    for n, cellules in enumerate(lignes, 1):
        cellules = list(cellules)
        while cellules and _vide(cellules[-1]):
            cellules.pop()
        if not cellules:
            continue
        if len(cellules) > MAX_COLONNES:
            raise FichierInvalide(f"Trop de colonnes ({MAX_COLONNES} au maximum).")
        grille.append((n, cellules))
        if len(grille) > MAX_LIGNES + LIGNES_ENTETE:
            raise FichierInvalide(TROP_LONG)
    return grille


# openpyxl garde en mémoire jusqu'à 80 fois la taille d'une partie XML, et 120 fois celle des styles : plafond sur le
# total décompressé, quel que soit le nom des parties, et plafond propre aux styles (chemin fixe chez openpyxl)
STYLES = "xl/styles.xml"


def _plafond(nom: str) -> int:
    return MAX_STYLES if nom == STYLES else MAX_DECOMPRESSE


def _extraire(contenu: bytes) -> io.BytesIO:
    """Copie du classeur décompressée par blocs, sous plafond. Anti « bombe zip » : les tailles déclarées
    dans le zip peuvent mentir, et openpyxl décompresse chaque partie d'un seul coup."""
    try:
        source = zipfile.ZipFile(io.BytesIO(contenu))
    except zipfile.BadZipFile:
        raise FichierInvalide(FORMAT) from None
    with source:
        infos = source.infolist()
        if "xl/workbook.xml" not in {i.filename for i in infos}:
            raise FichierInvalide(FORMAT)
        if (len(infos) > MAX_ELEMENTS_ZIP or sum(i.file_size for i in infos) > MAX_DECOMPRESSE
                or any(i.file_size > _plafond(i.filename) for i in infos)):
            raise FichierInvalide(DECOMPRESSE)
        if any(i.compress_type not in COMPRESSIONS for i in infos):
            raise FichierInvalide(ILLISIBLE)
        copie, total = io.BytesIO(), 0
        with zipfile.ZipFile(copie, "w") as z:
            for i in infos:
                if i.is_dir():
                    continue
                with source.open(i) as lu, z.open(i.filename, "w") as ecrit:
                    partie = 0
                    while bloc := lu.read(1 << 16):
                        total += len(bloc)
                        partie += len(bloc)
                        if total > MAX_DECOMPRESSE or partie > _plafond(i.filename):
                            raise FichierInvalide(DECOMPRESSE)
                        ecrit.write(bloc)
    copie.seek(0)
    return copie


def _premiere_feuille(lecteur: ExcelReader) -> ReadOnlyWorksheet:
    """Première feuille de calcul du classeur, seule ouverte : load_workbook ouvrirait chaque feuille déclarée,
    autant de fois qu'elle l'est, et chaque graphique cité par une feuille graphique."""
    lecteur.read_manifest()
    lecteur.read_strings()
    lecteur.read_workbook()
    apply_stylesheet(lecteur.archive, lecteur.wb)
    for feuille, lien in lecteur.parser.find_sheets():
        if lien.target in lecteur.valid_files and "chartsheet" not in lien.Type:
            return ReadOnlyWorksheet(lecteur.wb, feuille.name, lien.target, lecteur.shared_strings)
    raise FichierInvalide(ILLISIBLE)


def _xlsx(contenu: bytes) -> List[Tuple[int, list]]:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        copie = _extraire(contenu)
        if not DEFUSEDXML:
            raise FichierInvalide("Lecture des fichiers Excel indisponible sur le serveur : envoie un CSV.")
        lecteur = ExcelReader(copie, read_only=True, data_only=True, keep_links=False)
        try:
            feuille = _premiere_feuille(lecteur)
            # En lecture seule, openpyxl s'arrête à la dimension déclarée, parfois fausse
            feuille.reset_dimensions()
            # Bornes explicites : sinon une seule case en colonne XFD donne des lignes de 16 384 cases,
            # et une ligne numérotée 1 048 576 autant de lignes vides
            lignes = feuille.iter_rows(max_col=MAX_COLONNES + 1, values_only=True)
            grille = _grille(islice(lignes, MAX_RANGEES))
            if next(lignes, None) is not None:
                raise FichierInvalide(RANGEES)
            return grille
        finally:
            lecteur.archive.close()


def _decoder(contenu: bytes) -> Tuple[str, str]:
    for encodage in ("utf-8-sig",) if contenu.startswith(codecs.BOM_UTF8) else ("utf-8", "cp1252"):
        try:
            return contenu.decode(encodage), encodage
        except UnicodeDecodeError:
            pass
    raise FichierInvalide("Encodage non reconnu : enregistre le fichier en CSV UTF-8.")


def _csv(texte: str, score_entete: Optional[Callable[[list], int]] = None) -> Tuple[str, List[Tuple[int, list]]]:
    """Séparateur qui reconnaît le plus d'intitulés (« ; » à égalité)."""
    choix, refus = None, None
    for sep in (";", ","):
        try:
            grille = _grille(csv.reader(io.StringIO(texte, newline=""), delimiter=sep))
        except csv.Error:
            continue
        except FichierInvalide as e:
            refus = refus or e
            continue
        score = max(((score_entete or _score)(c) for n, c in grille if n <= LIGNES_ENTETE), default=0)
        if choix is None or score > choix[0]:
            choix = (score, sep, grille)
    if choix is None:
        raise refus or FichierInvalide(ILLISIBLE)
    return choix[1], choix[2]


def _part(valeurs: List[str], test: Callable[[str], object]) -> float:
    return sum(1 for v in valeurs if test(v)) / len(valeurs) if valeurs else 0.0


def _colonnes(entete: list, donnees: List[Tuple[int, list]], largeur: int) -> Tuple[Dict[str, int], bool]:
    """Rôle de chaque colonne d'après son intitulé ; le numéro de licence est confirmé par le contenu."""
    def contenu(i: int) -> List[str]:
        return [t for t in (_texte(c[i]) if i < len(c) else "" for _, c in donnees) if t]

    candidats: Dict[str, List[Tuple[int, int]]] = {}
    for i, h in enumerate(entete):
        champ = _CHAMP.get(cle_entete(h))
        if champ:
            candidats.setdefault(champ[0], []).append((champ[1], i))
    numeros, majoritaires, douteux = [], [], False
    for _, i in sorted(candidats.pop("licence", [])):
        valeurs = contenu(i)
        if not valeurs:
            continue
        part = _part(valeurs, est_licence)
        if part >= 0.9:
            numeros.append(i)
        elif _part(valeurs, normaliser_type) >= 0.9:
            # « LICENCE » rempli de Compétition / Loisir : c'est le type de licence
            candidats.setdefault("type_licence", []).append((len(SYNONYMES["type_licence"]), i))
        elif part >= 0.5:
            # intitulé explicite : quelques numéros mal saisis deviennent des erreurs de ligne
            majoritaires.append(i)
        else:
            douteux = True
    choix = {champ: min(liste)[1] for champ, liste in candidats.items()}
    secours = False
    if numeros:
        choix["licence"] = numeros[0]
    else:
        # Repli : colonne sans intitulé reconnu, de numéros de 5 à 9 chiffres presque tous différents
        # (un code postal se répète, un téléphone a 10 chiffres)
        pris = {i for liste in candidats.values() for _, i in liste}
        for i in range(largeur):
            valeurs = [] if i in pris else [_licence(v) for v in contenu(i)]
            if (_part(valeurs, _LICENCE_SECOURS.fullmatch) >= 0.9
                    and len({cle_licence(v) for v in valeurs}) >= 0.9 * len(valeurs)):
                choix["licence"], secours = i, True
                break
    if "licence" not in choix and majoritaires:
        choix["licence"] = majoritaires[0]
    if "licence" not in choix:
        raise FichierInvalide(LICENCES_ILLISIBLES if douteux else SANS_LICENCE)
    if "nom" not in choix or "prenom" not in choix:
        raise FichierInvalide("Colonnes du nom et du prénom introuvables.")
    return choix, secours


def lire(contenu: bytes, jour: Optional[date] = None) -> Lecture:
    """Lit et normalise le fichier ; FichierInvalide s'il est refusé en entier."""
    try:
        return _lire(contenu, jour or datetime.now(timezone.utc).date())
    except FichierInvalide:
        raise
    except Exception:
        # Jamais str(e) : le message d'une erreur de lecture peut contenir une cellule
        raise FichierInvalide(ILLISIBLE) from None


def _verifier(contenu: bytes):
    if not contenu:
        raise FichierInvalide("Fichier vide.")
    if len(contenu) > MAX_OCTETS:
        raise FichierInvalide(TROP_GROS, 413)
    if contenu.startswith(b"\xd0\xcf\x11\xe0"):
        raise FichierInvalide(XLS)


def grille_fichier(contenu: bytes, score_entete: Callable[[list], int]) -> List[Tuple[int, list]]:
    """Cellules d'un autre tableur (calendrier du championnat), avec les mêmes limites et protections que l'import
    des licenciés ; score_entete choisit le séparateur d'un CSV."""
    try:
        _verifier(contenu)
        if contenu.startswith(b"PK\x03\x04"):
            return _xlsx(contenu)
        if b"\x00" in contenu:
            raise FichierInvalide(FORMAT)
        return _csv(_decoder(contenu)[0], score_entete)[1]
    except FichierInvalide:
        raise
    except Exception:
        raise FichierInvalide(ILLISIBLE) from None


def _lire(contenu: bytes, jour: date) -> Lecture:
    _verifier(contenu)
    if contenu.startswith(b"PK\x03\x04"):
        lecture, grille = Lecture("xlsx"), _xlsx(contenu)
    else:
        if b"\x00" in contenu:
            raise FichierInvalide(FORMAT)
        texte, encodage = _decoder(contenu)
        sep, grille = _csv(texte)
        lecture = Lecture("csv", encodage, sep)
    _analyser(lecture, grille, saison_de(jour))
    return lecture


def _analyser(lecture: Lecture, grille: List[Tuple[int, list]], saison: int):
    n_entete, entete = max(((n, c) for n, c in grille if n <= LIGNES_ENTETE),
                           key=lambda t: _score(t[1]), default=(0, []))
    if _score(entete) < 2:
        raise FichierInvalide(ENTETE)
    donnees = [(n, c) for n, c in grille if n > n_entete]
    if len(donnees) > MAX_LIGNES:
        raise FichierInvalide(TROP_LONG)
    toutes = [entete] + [c for _, c in donnees]
    largeur = max(len(c) for c in toutes)
    choix, secours = _colonnes(entete, donnees, largeur)
    lecture.ligne_entete = n_entete

    def libelle(i: int) -> str:
        return _texte(entete[i] if i < len(entete) else None)[:MAX_CARACTERES] or f"Colonne {get_column_letter(i + 1)}"

    def remplie(i: int) -> bool:
        return any(i < len(c) and not _vide(c[i]) for c in toutes)

    lues = set(choix.values())
    lecture.colonnes = {champ: libelle(choix[champ]) for champ in SYNONYMES if champ in choix}
    lecture.ignorees = [libelle(i) for i in range(largeur) if i not in lues and remplie(i)]

    avert: List[dict] = []

    def cellule(c: list, champ: str):
        i = choix.get(champ)
        return c[i] if i is not None and i < len(c) else None

    def secondaire(n: int, c: list, champ: str, normaliser: Callable[[str], object], motif: str):
        """Valeur invalide : avertissement, seul ce champ est ignoré."""
        t = _texte(cellule(c, champ))
        if not t or t.upper() in ("NC", "-"):
            return None
        r = normaliser(t) if len(t) <= MAX_CARACTERES else None
        if r is None:
            avert.append({"ligne": n, "motif": motif})
        return r

    def erreur(n: int, motif: str):
        lecture.erreurs.append({"ligne": n, "motif": motif})

    vues: Dict[str, int] = {}
    estimes = 0
    for n, c in donnees:
        if all(_vide(cellule(c, champ)) for champ in choix):
            continue
        lecture.total += 1
        licence = _licence(cellule(c, "licence"))
        if not licence:
            erreur(n, "Numéro de licence manquant.")
            continue
        if not est_licence(licence):
            erreur(n, "Numéro de licence invalide.")
            continue
        k = cle_licence(licence)
        if k in vues:
            erreur(n, f"Licence déjà présente ligne {vues[k]}.")
            continue
        vues[k] = n
        lecture.licences.add(k)
        nom, prenom = _texte(cellule(c, "nom")), _texte(cellule(c, "prenom"))
        if not nom or not prenom:
            erreur(n, "Nom ou prénom manquant.")
            continue
        if max(len(nom), len(prenom)) > MAX_CARACTERES:
            erreur(n, f"Nom ou prénom trop long ({MAX_CARACTERES} caractères au maximum).")
            continue
        ligne = Ligne(n, licence, k, nom, prenom)
        ligne.sexe = secondaire(n, c, "sexe", normaliser_sexe, "Sexe non reconnu : champ ignoré.")
        ligne.type_licence = secondaire(n, c, "type_licence", normaliser_type,
                                        "Type de licence non reconnu (Compétition ou Loisir) : champ ignoré.")
        ligne.categorie = secondaire(n, c, "categorie", normaliser_categorie,
                                     "Catégorie non reconnue : champ ignoré.")
        if ligne.categorie is None:
            ligne.categorie = secondaire(n, c, "naissance", lambda t: _categorie_naissance(t, saison),
                                         "Date de naissance illisible : champ ignoré.")
        ligne.points = secondaire(n, c, "points", _points, "Points illisibles ou hors de 100 à 4 000 : champ ignoré.")
        if ligne.points is None:
            clt = secondaire(n, c, "classement", _classement, "Classement illisible : champ ignoré.")
            if clt:
                ligne.points, ligne.estime = clt * 100.0, True
                estimes += 1
        lecture.lignes.append(ligne)

    globaux = []
    if secours:
        globaux.append("Numéro de licence reconnu d'après le contenu d'une colonne : vérifie les colonnes lues.")
    if "points" not in choix and "classement" not in choix:
        globaux.append("Pas de colonne de points : les nouveaux licenciés resteront sans points (non classés).")
    if estimes:
        globaux.append(f"Points estimés d'après le classement (classement × 100) pour {estimes} "
                       f"ligne{'s' if estimes > 1 else ''} : ils ne vont pas dans l'historique.")
    if "categorie" not in choix and "naissance" not in choix:
        globaux.append("Pas de colonne de catégorie : l'assiduité de ces joueurs reste masquée aux autres membres.")
    lecture.avertissements = [{"ligne": None, "motif": m} for m in globaux] + avert


# ---------------------------------------------------------------------------
# Différences avec les joueurs du club : aperçu, puis application par la route
# ---------------------------------------------------------------------------
CHAMPS = ("licence", "nom", "prenom", "sexe", "categorie", "type_licence", "points", "actif")


def _etat(j: dict) -> dict:
    return {**{k: j[k] for k in CHAMPS}, "points": arrondi(j["points"]), "actif": bool(j["actif"])}


def _licencie_actif(j: dict) -> bool:
    return bool(j["licence"]) and bool(j["actif"]) and j["type_licence"] != "non_licencie"


@dataclass
class Maj:
    id: int
    ligne: int
    avant: dict
    apres: dict

    def changements(self) -> Dict[str, list]:
        return {k: [self.avant[k], self.apres[k]] for k in CHAMPS if self.avant[k] != self.apres[k]}


@dataclass
class Plan:
    nouveaux: List[Ligne] = field(default_factory=list)
    modifies: List[Maj] = field(default_factory=list)
    rapproches: List[Maj] = field(default_factory=list)
    absents: List[dict] = field(default_factory=list)
    inchanges: int = 0
    historique: List[Tuple[int, float]] = field(default_factory=list)  # (joueur existant, points)
    erreurs: List[dict] = field(default_factory=list)
    avertissements: List[dict] = field(default_factory=list)

    def historises(self) -> List[Ligne]:
        """Nouveaux joueurs dont les points viennent d'une vraie colonne de points."""
        return [n for n in self.nouveaux if n.points is not None and not n.estime]

    def resume(self) -> dict:
        return {"nouveaux": len(self.nouveaux), "modifies": len(self.modifies), "rapproches": len(self.rapproches),
                "reactives": sum(1 for m in self.modifies + self.rapproches if not m.avant["actif"]),
                "absents": len(self.absents), "inchanges": self.inchanges, "erreurs": len(self.erreurs),
                "historique": len(self.historique) + len(self.historises())}

    def apercu(self) -> dict:
        def maj(m: Maj) -> dict:
            return {"id": m.id, "ligne": m.ligne, "nom": m.apres["nom"], "prenom": m.apres["prenom"],
                    "changements": m.changements()}

        return {
            "resume": self.resume(),
            "nouveaux": [{"ligne": n.ligne, "licence": n.licence, "nom": n.nom, "prenom": n.prenom, "sexe": n.sexe,
                          "categorie": n.categorie, "type_licence": n.type_licence, "points": n.points}
                         for n in self.nouveaux],
            "modifies": [maj(m) for m in self.modifies],
            "rapproches": [maj(m) for m in self.rapproches],
            "absents": [{"id": j["id"], "nom": j["nom"], "prenom": j["prenom"], "licence": j["licence"]}
                        for j in self.absents],
            "erreurs": self.erreurs,
            "avertissements": self.avertissements,
        }


def _fusion(j: dict, n: Ligne, rapproche: bool) -> Maj:
    """État final du joueur : une case vide ou invalide (None) n'efface jamais une valeur existante."""
    avant = _etat(j)
    apres = {**avant, "nom": n.nom, "prenom": n.prenom, "actif": True}
    if rapproche:
        apres["licence"] = n.licence
    for k in ("sexe", "categorie", "type_licence"):
        if getattr(n, k) is not None:
            apres[k] = getattr(n, k)
    if apres["type_licence"] == "non_licencie":
        apres["type_licence"] = None  # licencié désormais : type du fichier, sinon inconnu
    # Points estimés d'après le classement : les points connus restent tant que le classement concorde
    concorde = n.estime and avant["points"] is not None and clt(avant["points"]) == clt(n.points)
    if n.points is not None and not concorde:
        apres["points"] = n.points
    return Maj(j["id"], n.ligne, avant, apres)


def planifier(lecture: Lecture, joueurs: List[dict], historises: Set[int], refuser: Iterable[int] = ()) -> Plan:
    """Rattache chaque ligne : par licence, sinon par le nom à un joueur sans numéro FFTT (rapprochement
    refusable, il reçoit le numéro), sinon nouveau joueur. Homonymes, dans la base ou dans le fichier : ligne en erreur.

    joueurs : tous les joueurs du club, inactifs compris ; historises : ids ayant déjà un historique de points.
    """
    refuser = set(refuser)
    par_licence: Dict[str, dict] = {}
    sans_licence: Dict[str, List[dict]] = {}
    for j in sorted(joueurs, key=lambda j: j["id"]):
        # Licence qui n'est pas un numéro FFTT (saisie d'avant l'import) : rapprochement par le nom
        if j["licence"] and est_licence(j["licence"]):
            par_licence.setdefault(cle_licence(j["licence"]), j)
        else:
            sans_licence.setdefault(cle_nom(j["nom"], j["prenom"]), []).append(j)
    dans_fichier = Counter(cle_nom(n.nom, n.prenom) for n in lecture.lignes if n.cle not in par_licence)
    plan = Plan()
    erreurs = list(lecture.erreurs)
    # Rapprochés et fiches visées par une ligne d'homonymes : jamais absents, même avec une ancienne licence
    gardes: Set[int] = set()
    for n in lecture.lignes:
        j, rapproche = par_licence.get(n.cle), False
        if j is None:
            k = cle_nom(n.nom, n.prenom)
            candidats = sans_licence.get(k, [])
            if len(candidats) > 1 or (candidats and dans_fichier[k] > 1):
                erreurs.append({"ligne": n.ligne, "motif": HOMONYME})
                gardes.update(c["id"] for c in candidats)
                continue
            if candidats and candidats[0]["id"] not in refuser:
                j, rapproche = candidats[0], True
        if j is None:
            plan.nouveaux.append(n)
            continue
        m = _fusion(j, n, rapproche)
        if rapproche:
            gardes.add(j["id"])
            plan.rapproches.append(m)
        elif m.changements():
            plan.modifies.append(m)
        else:
            plan.inchanges += 1
        reels = n.points is not None and not n.estime
        if reels and (m.apres["points"] != m.avant["points"] or j["id"] not in historises):
            plan.historique.append((j["id"], n.points))
    # Licences lisibles de tout le fichier, lignes en erreur comprises : une ligne refusée ne désactive personne
    absents = (j for j in joueurs if _licencie_actif(j) and j["id"] not in gardes
               and cle_licence(j["licence"]) not in lecture.licences)
    plan.absents = sorted(absents, key=lambda j: (cle(j["nom"]), cle(j["prenom"]), j["id"]))
    actifs = sum(1 for j in joueurs if _licencie_actif(j))
    massif = []
    if plan.absents and len(plan.absents) > SEUIL_ABSENTS * actifs:
        nb, s = len(plan.absents), "s" if len(plan.absents) > 1 else ""
        massif.append({"ligne": None, "motif": f"{nb} licencié{s} passerai{'ent' if s else 't'} inactif{s} "
                                               f"({round(100 * nb / actifs)} %) : vérifie que le fichier est complet "
                                               "et de la saison en cours."})
    plan.erreurs = sorted(erreurs, key=lambda e: e["ligne"])
    plan.avertissements = massif + lecture.avertissements
    return plan


def empreinte_de(contenu: bytes, joueurs: List[dict], historises: Set[int]) -> str:
    """Condensé du fichier et de l'état des joueurs du club, recalculé à l'application (409 s'il diffère).
    Ni la date ni les rapprochements refusés n'y entrent : ils peuvent changer entre l'aperçu et l'application."""
    etat = [[j["id"], _etat(j)] for j in sorted(joueurs, key=lambda j: j["id"])]
    h = hashlib.sha256(contenu)
    h.update(json.dumps([etat, sorted(historises)], sort_keys=True, ensure_ascii=False).encode())
    return h.hexdigest()[:32]
