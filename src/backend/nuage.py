"""Stockage des photos chez Cloudinary (décision de Gabriel du 12/11/2026).

Variable d'environnement, relue à chaque appel :
- CLOUDINARY_URL : « cloudinary://<clé API>:<secret API>@<nom du cloud> » (tableau de bord Cloudinary → API Keys).

Les photos sont envoyées en accès « authenticated » : elles ne sont servies que par des liens signés, que seule l'API sait
fabriquer (non devinables, impossibles à lister ou à transformer par un tiers). Réduites à 1600 px à l'envoi.
Fonctions remplacées dans les tests (aucun appel réseau).
"""
import io
import os
from typing import Optional, Tuple
from urllib.parse import urlparse

import cloudinary
import cloudinary.uploader

DOSSIER = "pingmaster"
ENVOI = [{"width": 1600, "height": 1600, "crop": "limit", "quality": "auto:good"}]
MINI = [{"width": 480, "height": 480, "crop": "fill", "gravity": "auto", "quality": "auto"}]
GRANDE = [{"width": 1600, "height": 1600, "crop": "limit", "quality": "auto"}]


def _config() -> bool:
    url = (os.getenv("CLOUDINARY_URL") or "").strip()
    if not url.startswith("cloudinary://"):
        return False
    u = urlparse(url)
    if not (u.username and u.password and u.hostname):
        return False
    cloudinary.config(cloud_name=u.hostname, api_key=u.username, api_secret=u.password, secure=True)
    return True


def actif() -> bool:
    return _config()


def envoyer(contenu: bytes, club_id: int) -> dict:
    """Envoie la photo ; renvoie public_id, version, width, height, bytes (réponse de Cloudinary)."""
    if not _config():
        raise RuntimeError("CLOUDINARY_URL absente")
    return cloudinary.uploader.upload(io.BytesIO(contenu), resource_type="image", type="authenticated",
                                      folder=f"{DOSSIER}/club{club_id}", unique_filename=True, overwrite=False,
                                      transformation=ENVOI)


def supprimer(public_id: str):
    if _config():
        cloudinary.uploader.destroy(public_id, resource_type="image", type="authenticated", invalidate=True)


def liens(public_id: str, version: Optional[int]) -> Tuple[str, str]:
    """(miniature carrée, grande image), liens signés."""
    if not _config():
        return "", ""
    img = cloudinary.CloudinaryImage(public_id)
    opts = {"type": "authenticated", "sign_url": True, "secure": True, "format": "jpg"}
    if version:
        opts["version"] = version
    return img.build_url(transformation=MINI, **opts), img.build_url(transformation=GRANDE, **opts)
