"""Tests automatisés hors-ligne du Volet Cybersécurité (EXIF, GPS, détection robot)."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from src.securite.analyse_robot import detecter_robots
from src.securite.exif_cleaner import lister_photos_gps, nettoyer_exif
from src.stockage import initialiser_base, ouvrir_connexion


def test_nettoyer_exif_supprime_toutes_les_metadonnees(tmp_path: Path):
    """Vérifie qu'aucune métadonnée EXIF ne subsiste après nettoyage d'une image."""
    img_avec_exif = tmp_path / "photo_brute.jpg"
    img_propre = tmp_path / "photo_propre.jpg"

    img = Image.new("RGB", (64, 64), color=(120, 180, 220))
    exif = img.getexif()
    exif[271] = "Samsung"          # Make
    exif[272] = "Galaxy S24"       # Model
    exif[306] = "2026:11:10 10:00:00"  # DateTime
    img.save(img_avec_exif, format="JPEG", exif=exif)

    # Contrôle préalable : l'image source contient bien des EXIF
    with Image.open(img_avec_exif) as avant:
        assert len(avant.getexif()) >= 3

    nettoyer_exif(img_avec_exif, img_propre)

    # Contrôle final : plus aucune métadonnée EXIF ne subsiste
    with Image.open(img_propre) as apres:
        assert len(apres.getexif()) == 0
        assert apres.size == (64, 64)


def test_lister_photos_gps_filtre_uniquement_images_avec_coordonnees(tmp_path: Path):
    db = tmp_path / "vigie_test.db"
    initialiser_base(db)

    with ouvrir_connexion(db) as conn:
        conn.execute(
            """
            INSERT INTO annonces (annonce, titre, partenaire, prix_saisi, url, date_collecte)
            VALUES ('A001', 'Livre Test', 'Librairie Akwa', 5000, 'http://x/a1', '2026-11-30')
            """
        )
        conn.execute(
            """
            INSERT INTO images (url, annonce, chemin, appareil, gps_lat, gps_lon, date_maj)
            VALUES
                ('http://x/img1.jpg', 'A001', 'data/images/1.jpg', 'iPhone 15', 4.0511, 9.7679, '2026-11-30'),
                ('http://x/img2.jpg', 'A001', 'data/images/2.jpg', 'Canon', NULL, NULL, '2026-11-30')
            """
        )

    gps = lister_photos_gps(db)
    assert len(gps) == 1
    assert gps[0]["annonce"] == "A001"
    assert gps[0]["partenaire"] == "Librairie Akwa"
    assert gps[0]["appareil"] == "iPhone 15"
    assert gps[0]["latitude"] == 4.0511


def test_detecter_robots_signale_robot_et_aucun_humain(tmp_path: Path):
    log = tmp_path / "acces.log"
    lignes = [
        # Visiteur humain normal (4 requêtes lentes)
        '41.202.10.1 - - [14/Nov/2026:10:00:01 +0100] "GET / HTTP/1.1" 200 1200 "-" "Mozilla/5.0 Chrome/141"',
        '41.202.10.1 - - [14/Nov/2026:10:00:10 +0100] "GET /annonces/?page=1 HTTP/1.1" 200 3200 "-" "Mozilla/5.0 Chrome/141"',
        '41.202.10.1 - - [14/Nov/2026:10:00:12 +0100] "GET /images/a/p1-400.jpg HTTP/1.1" 200 15000 "-" "Mozilla/5.0 Chrome/141"',
        '41.202.10.1 - - [14/Nov/2026:10:00:30 +0100] "GET /annonce/livre-1 HTTP/1.1" 200 2200 "-" "Mozilla/5.0 Chrome/141"',
    ]
    # Robot agressif aspirant /images/originaux/ (40 requêtes en 1 minute)
    for i in range(40):
        lignes.append(
            f'154.72.172.84 - - [14/Nov/2026:11:05:{i % 60:02d} +0100] '
            f'"GET /images/originaux/p{i}.jpg HTTP/1.1" 200 80000 "-" "Mozilla/5.0 Chrome/141"'
        )
    log.write_text("\n".join(lignes) + "\n", encoding="utf-8")

    res = detecter_robots(log)
    assert len(res["robots_detectes"]) == 1
    assert res["robots_detectes"][0]["ip"] == "154.72.172.84"
    assert res["robots_detectes"][0]["nb_adresses_interdites"] == 40
    assert res["nb_visiteurs_non_signales"] == 1