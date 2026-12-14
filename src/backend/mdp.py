"""Règles d'un nouveau mot de passe : 8 caractères au moins hors espaces, pas un mot de passe courant ni une suite,
ni un mot de passe construit sur l'e-mail, le prénom ou le nom du compte (recommandations ANSSI et NIST : longueur et
liste noire, pas de règles de composition)."""
import re
import unicodedata
from typing import List, Optional, Set

MIN = 8
# Mots de passe les plus fréquents des fuites publiques (français et anglais) et mots du club, comparés sans accents,
# sans casse, sans ponctuation et sans les chiffres placés autour : « Soleil2026! » vaut « soleil »
COURANTS = set("""
password passw0rd motdepasse azerty qwerty qwertz azertyuiop qwertyuiop abc abcd abcdef abcdefgh iloveyou jetaime
soleil bonjour salut coucou doudou loulou chouchou nounours marseille paris lyon france football tennis pingpong
tennisdetable raquette ouroux jsouroux chalon saone bourgogne club admin administrateur welcome bienvenue secret
princesse princess sunshine dragon monkey master shadow letmein trustno superman batman starwars pokemon minecraft
fortnite naruto chocolat camille thomas nicolas julien marie maman papa famille bebe amour toto titi tata
""".split())
SUITES = ("01234567890", "09876543210", "abcdefghijklmnopqrstuvwxyz", "azertyuiopqsdfghjklmwxcvbn", "qwertyuiopasdfghjklzxcvbnm")
COURANT = "Mot de passe trop courant ou trop simple : choisis-en un plus difficile à deviner."
PERSO = "Mot de passe trop proche de ton e-mail, de ton prénom ou de ton nom : ajoute des mots sans rapport avec toi."
LEET = str.maketrans("@4310$5", "aaeioss")
# Nombres (une année, une date) et chiffres placés autour : ils ne comptent pas dans ce qui reste sans le prénom
NOMBRES = r"\d{2,}|^\d|\d$"


def _plat(texte: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texte.lower()) if c.isalnum() and not unicodedata.combining(c))


def _mots(texte: str) -> List[str]:
    """Suites de lettres et suites de chiffres, sans accents ni casse, coupées aussi à la majuscule d'un mot accolé :
    « Léa-2010 » donne lea et 2010, « XLéaChat » x, lea et chat."""
    sans = "".join(c for c in unicodedata.normalize("NFKD", texte) if not unicodedata.combining(c))
    sans = re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", sans)
    return re.findall(r"[^\W\d_]+|\d+", sans.lower())


def _courant(mdp: str) -> bool:
    plat = _plat(mdp)
    # Le mot sans chiffres ni symboles autour, chiffres-lettres du milieu traduits : « P@ssw0rd! » vaut « password »
    coeur = _plat(re.sub(r"^[\W\d_]+|[\W\d_]+$", "", mdp.lower()).translate(LEET))
    return (len(set(plat)) <= 2 or (plat.isdigit() and len(plat) < 12) or plat in COURANTS or coeur in COURANTS
            or any(plat in s for s in SUITES))


def _debut(mot: str, mots: Set[str]) -> int:
    """Longueur du plus long début de `mot` fait uniquement de mots personnels mis bout à bout (« lealea » dans
    « lealeachat ») : découpage en temps linéaire, sans expression régulière (prénom et nom sont choisis par
    l'utilisateur)."""
    fin = [True] + [False] * len(mot)
    for i in range(1, len(mot) + 1):
        fin[i] = any(len(m) <= i and fin[i - len(m)] and mot.startswith(m, i - len(m)) for m in mots)
    return max(i for i, f in enumerate(fin) if f)


def _sans_perso(mdp: str, personnel) -> str:
    """Le mot de passe aplati, privé de l'e-mail (partie locale), du prénom et du nom. Ses mots faits seulement de ces
    mots personnels sont retirés (« Léa-2010 », « LeaLea »), comme leur début ou leur fin quand ils en comptent 3
    caractères ou plus (« LeaChat », « ChatLea ») ; un mot personnel de 4 caractères ou plus l'est aussi où qu'il soit
    (« supercamille »). Un plus court reste au milieu d'un mot ordinaire : ni Léa dans « Aléatoire », ni Eva dans
    « Cheval »."""
    entiers = [_plat(p.split("@")[0]) for p in personnel if p]
    mots = set(entiers) | {a + b for a in entiers for b in entiers if a != b}
    mots |= {m for p in personnel if p for m in _mots(p.split("@")[0])}
    mots = {m for m in mots if len(m) >= 2}
    inverses = {m[::-1] for m in mots}
    reste = ""
    for m in _mots(mdp):
        debut = _debut(m, mots)
        if debut == len(m):
            continue
        m = m[debut:] if debut >= 3 else m
        fin = _debut(m[::-1], inverses)
        reste += m[:len(m) - fin] if fin >= 3 else m
    for m in sorted((m for m in mots if len(m) >= 4), key=len, reverse=True):
        reste = reste.replace(m, "")
    return reste


def refus(mdp: str, *personnel: str) -> Optional[str]:
    """Motif du refus d'un nouveau mot de passe, ou None s'il est accepté. Il peut contenir le prénom ou le nom, mais ce
    qui reste sans eux doit lui-même compter 8 caractères sans ses nombres (« Léa-Chat-2010a » ne laisse que « chata » :
    une année se devine comme le prénom), et ne pas être courant."""
    if len(mdp.strip()) < MIN:
        return f"Mot de passe trop court : {MIN} caractères au moins, hors espaces."
    if _courant(mdp):
        return COURANT
    reste = _sans_perso(mdp, personnel)
    if reste != _plat(mdp) and (len(re.sub(NOMBRES, "", reste)) < MIN or _courant(reste)):
        return PERSO
    return None
