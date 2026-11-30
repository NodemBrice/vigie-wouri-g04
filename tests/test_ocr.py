"""Tests automatisés hors-ligne de la Mission 5 (OCR, extraction prix/jeton, pHash)."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from src.ocr.lecture_captures import (
    PRETRAITEMENTS,
    decider,
    extraire,
    photos_similaires,
    prix_affiche,
)
from src.stockage import initialiser_base, ouvrir_connexion


def test_extraire_prix_page_bandeau_promo_et_jeton_visuel() -> None:
    texte = (
        "PROMO 10 000 FCFA\n"
        "Introduction à Python\n"
        "Prix : 15 000 FCFA\n"
        "Contrôle visuel : A1B2C3D4"
    )
    prix_page, banniere, jeton = extraire(texte)

    assert prix_page == 15000
    assert banniere == 10000
    assert prix_affiche(prix_page, banniere) == 10000
    assert jeton == "A1B2C3D4"


def test_decider_statuts() -> None:
    assert decider(8500, 8500, None) == "conforme"
    assert decider(10000, 15000, None) == "suspect_prix"
    assert decider(8500, 8500, ("A0009", 2)) == "suspect_photo"
    assert decider(None, 8500, None) == "illisible"


def test_photos_similaires_detecte_doublons_phash(tmp_path: Path) -> None:
    chemin_db = tmp_path / "test_ocr.db"
    initialiser_base(chemin_db)

    with ouvrir_connexion(chemin_db) as conn:
        conn.execute(
            """
            INSERT INTO images (url, annonce, phash, date_maj)
            VALUES ('/img/1.jpg', 'A0001', 'ffffffffffffffff', '2026-11-30'),
                   ('/img/2.jpg', 'A0002', 'fffffffffffffffe', '2026-11-30'),
                   ('/img/3.jpg', 'A0003', '0000000000000000', '2026-11-30')
            """
        )
        sim = photos_similaires(conn)

    assert "A0001" in sim and sim["A0001"][0] == "A0002"
    assert "A0002" in sim and sim["A0002"][0] == "A0001"
    assert "A0003" not in sim


def test_pretraitements_fonctionnent_sur_image_test() -> None:
    img = np.full((120, 200, 3), 180, dtype=np.uint8)
    for nom, fn in PRETRAITEMENTS.items():
        res = fn(img)
        assert res is not None and res.size > 0, f"Échec prétraitement {nom}"