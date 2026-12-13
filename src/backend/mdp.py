"""Règles d'un nouveau mot de passe : 8 caractères au moins hors espaces, pas un mot de passe courant ni une suite,
ni l'e-mail, le prénom ou le nom du compte (recommandations ANSSI et NIST : longueur et liste noire, pas de règles
de composition)."""
import re
import unicodedata
from typing import Optional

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
LEET = str.maketrans("@4310$5", "aaeioss")


def _plat(texte: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texte.lower()) if c.isalnum() and not unicodedata.combining(c))


def refus(mdp: str, *personnel: str) -> Optional[str]:
    """Motif du refus d'un nouveau mot de passe, ou None s'il est accepté."""
    if len(mdp.strip()) < MIN:
        return f"Mot de passe trop court : {MIN} caractères au moins, hors espaces."
    plat = _plat(mdp)
    # Le mot sans chiffres ni symboles autour, chiffres-lettres du milieu traduits : « P@ssw0rd! » vaut « password »
    coeur = _plat(re.sub(r"^[\W\d_]+|[\W\d_]+$", "", mdp.lower()).translate(LEET))
    if (len(set(plat)) <= 2 or (plat.isdigit() and len(plat) < 12) or plat in COURANTS or coeur in COURANTS
            or any(plat in s for s in SUITES)):
        return COURANT
    for p in personnel:
        q = _plat((p or "").split("@")[0])
        if len(q) >= 3 and q in plat:
            return "Le mot de passe ne doit contenir ni ton e-mail, ni ton prénom, ni ton nom."
    return None
