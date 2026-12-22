"""Feuille de rencontre en .xlsx (lot 14) : équipes, joueurs et ordre des parties de la formule de l'équipe, à remplir au
bord des tables. Les parties lisent les noms dans la liste des joueurs : un nom changé là change partout, et le score
s'additionne seul.

Ni points ni classement : les données de la FFTT ne sortent pas de l'application. L'adversaire et la date viennent souvent
de son calendrier, d'où la mention de source."""
import io
from datetime import date
from typing import Dict, NamedTuple, Optional, Sequence, Tuple

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.worksheet import Worksheet

import push


class Formule(NamedTuple):
    a: str  # lettres des joueurs de chaque équipe
    x: str
    parties: Tuple[str, ...]  # « AX » : A contre X ; « Double »


def _formule(a: str, x: str, ordre: str) -> Formule:
    return Formule(a, x, tuple("Double" if p == "2" else p for p in ordre.split()))


# Règlements sportifs de la FFTT 2026-2027, I.203 : ordre des parties, par nombre de joueurs et de parties (2 : un double)
FORMULES: Dict[Tuple[int, int], Formule] = {
    (2, 5): _formule("AB", "XY", "AX BY 2 AY BX"),
    (3, 10): _formule("ABC", "XYZ", "AX BY CZ BX 2 AZ CY BZ CX AY"),
    (3, 9): _formule("ABC", "XYZ", "AX BY CZ BX AZ CY BZ CX AY"),
    (4, 14): _formule("ABCD", "WXYZ", "AW BX CY DZ AX BW DY CZ 2 2 AY CW DX BZ"),
    (4, 18): _formule("ABCD", "WXYZ", "AW BX CY DZ AX BW DY CZ 2 2 DW CX AZ BY CW DX AY BZ"),
    (6, 20): _formule("ABCDEF", "XYZRST", "AX DR BY ES CZ FT BX 2 AZ ER CY DT 2 FS BZ ET CX FR AY DS"),
}
HABITUELLES = {2: 5, 3: 10, 6: 20}  # sinon 14

ENCRE, GRIS, FOND = "FF1B2333", "FF6B7688", "FFE8EDF6"
_trait = Side(style="thin", color="FFB4BECD")
CADRE = Border(left=_trait, right=_trait, top=_trait, bottom=_trait)
LARGEURS = {"A": 5, "B": 9, "C": 27, "D": 6.5, "E": 6.5, "F": 6.5, "G": 6.5, "H": 6.5, "I": 27, "J": 7, "K": 7}
MANCHES = "DEFGH"


def formule(joueurs: int, parties: Optional[int] = None) -> Formule:
    """Celle de l'équipe : son nombre de joueurs, et de parties d'après les rencontres déjà jouées dans sa poule."""
    n = joueurs if joueurs in (2, 3, 4, 6) else 4
    return FORMULES.get((n, parties or 0)) or FORMULES[(n, HABITUELLES.get(n, 14))]


def _ecrire(ws: Worksheet, ref: str, v, calcul: bool = False, gras: bool = False, taille: int = 11, couleur: str = ENCRE,
            centre: bool = False, cadre: bool = False, fond: bool = False):
    c = ws[ref]
    c.value = v
    if isinstance(v, str) and not calcul:
        c.data_type = "s"  # un nom qui commence par « = » reste un texte
    c.font = Font(name="Calibri", size=taille, bold=gras, color=couleur)
    c.alignment = Alignment(horizontal="center" if centre else "left", vertical="center")
    if cadre:
        c.border = CADRE
    if fond:
        c.fill = PatternFill("solid", fgColor=FOND)


def _quand(r: dict) -> str:
    j = date.fromisoformat(r["date"])
    return f"{('Lundi', 'Mardi', 'Mercredi', 'Jeudi', 'Vendredi', 'Samedi', 'Dimanche')[j.weekday()]} {j:%d/%m/%Y}" + (
        f" à {r['heure']}" if r["heure"] else "")


def classeur(r: dict, e: dict, joueurs: Sequence[dict], parties: Optional[int]) -> bytes:
    """La rencontre r de l'équipe e. joueurs : composition dans l'ordre (nom, prenom, licence s'il faut l'écrire). L'équipe
    qui reçoit a les lettres A, B, C… ; le tirage au sort peut les échanger."""
    f = formule(e["nb_joueurs"], parties)
    wb = Workbook()
    ws = wb.active
    ws.title = f"Journée {r['journee']}"
    for colonne, largeur in LARGEURS.items():
        ws.column_dimensions[colonne].width = largeur
    ws.sheet_view.showGridLines = False
    ws.page_setup.paperSize, ws.page_setup.fitToHeight = ws.PAPERSIZE_A4, 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_margins.left = ws.page_margins.right = 0.4

    _ecrire(ws, "A1", "Feuille de rencontre", gras=True, taille=18)
    ws.row_dimensions[1].height = 28
    genre = "féminin" if e["championnat"] == "feminin" else "masculin"
    poule = f", poule {e['poule']}" if e["poule"] else ""
    _ecrire(ws, "A2", f"Championnat {genre}, {e['division'] or 'division à préciser'}{poule}, phase {e['phase']}, "
                      f"journée {r['journee']}")
    _ecrire(ws, "A3", _quand(r))
    _ecrire(ws, "A4", f"Lieu : {r['adresse'] or r['lieu'] or ''}")

    noms = [f"{j['nom'].upper()} {j['prenom']}" for j in joueurs]
    licences = [j.get("licence") or "" for j in joueurs]
    cotes = [(f.a, "C", e["nom"], noms, licences), (f.x, "I", r["adversaire"], [], [])]
    if not r["domicile"]:
        (la, ca, *nous), (lx, cx, *eux) = cotes
        cotes = [(la, ca, *eux), (lx, cx, *nous)]
    cases: Dict[str, str] = {}
    for (lettres, colonne, equipe, siens, numeros), lettre, numero in zip(cotes, ("B", "H"), ("D", "J")):
        _ecrire(ws, f"{lettre}6", equipe, gras=True, taille=13)
        _ecrire(ws, f"{lettre}7", "", cadre=True, fond=True)
        _ecrire(ws, f"{colonne}7", "Joueur", gras=True, cadre=True, fond=True)
        ws.merge_cells(f"{numero}7:{'G' if numero == 'D' else 'K'}7")
        _ecrire(ws, f"{numero}7", "N° de licence", gras=True, cadre=True, fond=True)
        for i, x in enumerate(lettres):
            n = 8 + i
            _ecrire(ws, f"{lettre}{n}", x, gras=True, centre=True, cadre=True, fond=True)
            _ecrire(ws, f"{colonne}{n}", siens[i] if i < len(siens) else "", cadre=True)
            ws.merge_cells(f"{numero}{n}:{'G' if numero == 'D' else 'K'}{n}")
            _ecrire(ws, f"{numero}{n}", numeros[i] if i < len(numeros) else "", cadre=True)
            cases[x] = f"${colonne}${n}"

    n = 9 + len(f.a)
    for colonne, titre in zip("ABCDEFGHIJK", ("N°", "Partie", "", "1", "2", "3", "4", "5", "", "Pts A", "Pts X")):
        _ecrire(ws, f"{colonne}{n}", titre, gras=True, centre=colonne not in "CI", cadre=True, fond=True)
    premiere = n + 1
    for i, p in enumerate(f.parties):
        n = premiere + i
        double = p == "Double"
        _ecrire(ws, f"A{n}", i + 1, centre=True, cadre=True, couleur=GRIS)
        _ecrire(ws, f"B{n}", p if double else f"{p[0]} - {p[1]}", centre=True, gras=True, cadre=True)
        for colonne, lettre in (("C", p[0]), ("I", p[1])):
            _ecrire(ws, f"{colonne}{n}", "" if double else f'=IF({cases[lettre]}="","",{cases[lettre]})', calcul=not double,
                    cadre=True)
        for colonne in (*MANCHES, "J", "K"):
            _ecrire(ws, f"{colonne}{n}", None, centre=True, cadre=True)
        ws.row_dimensions[n].height = 19
    derniere, n = n, n + 1
    _ecrire(ws, f"I{n}", "Score final", gras=True, cadre=True, fond=True)
    for colonne in "JK":
        _ecrire(ws, f"{colonne}{n}", f"=SUM({colonne}{premiere}:{colonne}{derniere})", calcul=True, gras=True, taille=13,
                centre=True, cadre=True, fond=True)
    for i, texte in enumerate(("Points d'une partie : 1 au vainqueur. Manches : 11-7, 9-11…",
                               "Lettres au tirage au sort : change les noms dans les listes du haut, les parties suivent.")):
        _ecrire(ws, f"A{n + 2 + i}", texte, taille=9, couleur=GRIS)
    n += 5
    for colonne, texte in (("A", "Capitaine A"), ("D", "Juge-arbitre"), ("I", "Capitaine X")):
        _ecrire(ws, f"{colonne}{n}", texte, gras=True)
    _ecrire(ws, f"A{n + 4}", "Réserves ou réclamations :", gras=True)
    _ecrire(ws, f"A{n + 7}", f"Équipes et calendrier : FFTT {push.maintenant().year}", taille=9, couleur=GRIS)
    ws.print_area = f"A1:K{n + 7}"
    sortie = io.BytesIO()
    wb.save(sortie)
    return sortie.getvalue()
