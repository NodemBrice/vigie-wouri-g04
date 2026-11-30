"""Volet Cybersécurité : suppression des métadonnées EXIF et inventaire des photos avec GPS."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from src.config import charger_config
from src.stockage import ouvrir_connexion


def nettoyer_exif(chemin_source: Path | str, chemin_destination: Path | str | None = None) -> Path:
    """Retire toutes les métadonnées EXIF/ICC/commentaires d'une image avant republication."""
    src = Path(chemin_source)
    dst = Path(chemin_destination) if chemin_destination else src
    dst.parent.mkdir(parents=True, exist_ok=True)

    with Image.open(src) as img:
        mode = img.mode
        taille = img.size
        donnees = list(img.getdata())
        propre = Image.new(mode, taille)
        propre.putdata(donnees)

        fmt = (img.format or dst.suffix.lstrip(".") or "JPEG").upper()
        if fmt == "JPG":
            fmt = "JPEG"
        if fmt == "JPEG" and propre.mode not in ("RGB", "L"):
            propre = propre.convert("RGB")

        save_kwargs = {"quality": 92} if fmt == "JPEG" else {}
        propre.save(dst, format=fmt, **save_kwargs)

    return dst


def lister_photos_gps(chemin_db: Path | str | None = None) -> list[dict]:
    """Retourne les photos contenant une position GPS : annonce, partenaire, latitude, longitude, appareil."""
    db = Path(chemin_db) if chemin_db else charger_config().chemin_db
    with ouvrir_connexion(db) as conn:
        lignes = conn.execute(
            """
            SELECT
                i.annonce,
                COALESCE(a.partenaire, 'inconnu') AS partenaire,
                i.gps_lat AS latitude,
                i.gps_lon AS longitude,
                COALESCE(i.appareil, 'inconnu') AS appareil,
                i.url,
                i.chemin
            FROM images i
            LEFT JOIN annonces a ON a.annonce = i.annonce
            WHERE i.gps_lat IS NOT NULL AND i.gps_lon IS NOT NULL
            ORDER BY i.annonce, i.url
            """
        ).fetchall()
    return [dict(r) for r in lignes]