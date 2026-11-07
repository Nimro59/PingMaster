"""Règles FFTT partagées par les routeurs (classement des joueurs)."""

# ---------------------------------------------------------------------------
# Barème officiel FFTT de calcul des points (coefficient 1)
# ---------------------------------------------------------------------------
# (écart minimum, gain victoire normale, perte défaite normale,
#  gain victoire anormale « perf », perte défaite anormale « contre »)
BAREME_FFTT = [
    (500, 0.0, 0.0, 40.0, 29.0),
    (400, 0.5, 0.0, 28.0, 20.0),
    (300, 1.0, 0.5, 22.0, 16.0),
    (200, 2.0, 1.0, 17.0, 12.5),
    (150, 3.0, 2.0, 13.0, 10.0),
    (100, 4.0, 3.0, 10.0, 8.0),
    (50, 5.0, 4.0, 8.0, 7.0),
    (25, 5.5, 4.5, 7.0, 6.0),
    (0, 6.0, 5.0, 6.0, 5.0),
]


def calculer_points_fftt(points_vainqueur: float, points_perdant: float):
    """Renvoie (points gagnés par le vainqueur, points perdus par le perdant).

    Victoire « normale » : le vainqueur avait autant ou plus de points que le perdant.
    Victoire « anormale » (perf / contre) : le vainqueur avait moins de points.
    """
    ecart = abs(points_vainqueur - points_perdant)
    anormale = points_vainqueur < points_perdant
    for minimum, gain_n, perte_n, gain_a, perte_a in BAREME_FFTT:
        if ecart >= minimum:
            return (gain_a, perte_a) if anormale else (gain_n, perte_n)
    return 0.0, 0.0
