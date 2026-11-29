"""Gestion de la base de données SQLite commune à toute la plateforme."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS requetes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    url TEXT NOT NULL,
    statut INTEGER,
    octets INTEGER DEFAULT 0,
    duree_ms REAL DEFAULT 0,
    date TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS annonces (
    annonce TEXT PRIMARY KEY,
    titre TEXT NOT NULL,
    isbn TEXT,
    partenaire TEXT,
    prix_saisi INTEGER NOT NULL,
    etat TEXT,
    description TEXT,
    url TEXT NOT NULL,
    json_ld TEXT,
    date_collecte TEXT NOT NULL,
    actif INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS partenaires (
    partenaire TEXT PRIMARY KEY,
    nom TEXT NOT NULL,
    ville TEXT,
    url TEXT,
    description TEXT,
    date_collecte TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS photos (
    annonce TEXT NOT NULL,
    url TEXT NOT NULL,
    largeur INTEGER DEFAULT 0,
    source_decouverte TEXT DEFAULT 'scrapy',
    PRIMARY KEY (annonce, url, largeur)
);

CREATE TABLE IF NOT EXISTS controles (
    chemin TEXT NOT NULL,
    jeton TEXT NOT NULL,
    jour TEXT NOT NULL,
    source TEXT NOT NULL,
    PRIMARY KEY (chemin, jour, source)
);

CREATE TABLE IF NOT EXISTS captures (
    annonce TEXT NOT NULL,
    chemin TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    date TEXT NOT NULL,
    url TEXT NOT NULL,
    navigateur TEXT NOT NULL,
    PRIMARY KEY (annonce, date)
);

CREATE TABLE IF NOT EXISTS images (
    url TEXT PRIMARY KEY,
    annonce TEXT,
    chemin TEXT,
    etag TEXT,
    content_type TEXT,
    taille_octets INTEGER,
    sha256 TEXT,
    phash TEXT,
    appareil TEXT,
    date_exif TEXT,
    gps_lat REAL,
    gps_lon REAL,
    date_maj TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS commons (
    page_id TEXT PRIMARY KEY,
    ville TEXT NOT NULL,
    titre TEXT NOT NULL,
    url_image TEXT NOT NULL,
    url_description TEXT NOT NULL,
    chemin_local TEXT,
    sha1 TEXT,
    sha256 TEXT,
    largeur INTEGER,
    auteur TEXT,
    licence TEXT NOT NULL,
    obligation_attribution INTEGER DEFAULT 1,
    mention_credit TEXT NOT NULL,
    etag TEXT,
    date_collecte TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS statistiques_partenaire (
    date TEXT NOT NULL,
    cle TEXT NOT NULL,
    valeur TEXT NOT NULL,
    brut_json TEXT,
    PRIMARY KEY (date, cle)
);

CREATE TABLE IF NOT EXISTS verifications (
    annonce TEXT PRIMARY KEY,
    prix_saisi INTEGER NOT NULL,
    prix_lu INTEGER,
    ecart INTEGER,
    statut TEXT NOT NULL,
    methode_ocr TEXT,
    texte_brut TEXT,
    photo_similaire_de TEXT,
    distance_phash INTEGER,
    date_verification TEXT
);

CREATE TABLE IF NOT EXISTS executions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date_debut TEXT NOT NULL,
    date_fin TEXT,
    statut TEXT NOT NULL,
    details_json TEXT
);
"""


def horodatage_iso() -> str:
    """Retourne l'horodatage UTC courant au format ISO 8601."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ouvrir_connexion(chemin_db: Path | str) -> sqlite3.Connection:
    """Ouvre une connexion SQLite avec Row factory et clés étrangères activées."""
    chemin = Path(chemin_db)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    connexion = sqlite3.connect(chemin)
    connexion.row_factory = sqlite3.Row
    connexion.execute("PRAGMA foreign_keys = ON;")
    return connexion


def initialiser_base(chemin_db: Path | str) -> None:
    """Crée toutes les tables SQLite si elles n'existent pas encore."""
    with ouvrir_connexion(chemin_db) as conn:
        conn.executescript(SCHEMA_SQL)


def enregistrer_requete(
    chemin_db: Path | str,
    source: str,
    url: str,
    statut: int | None,
    octets: int = 0,
    duree_ms: float = 0.0,
    date: str | None = None,
) -> None:
    """Enregistre une requête HTTP dans la table requetes."""
    horodatage = date or horodatage_iso()
    with ouvrir_connexion(chemin_db) as conn:
        conn.execute(
            """
            INSERT INTO requetes (source, url, statut, octets, duree_ms, date)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (source, url, statut, octets, duree_ms, horodatage),
        )


def enregistrer_controle(
    chemin_db: Path | str,
    chemin: str,
    jeton: str,
    jour: str,
    source: str,
) -> None:
    """Enregistre un jeton de contrôle de manière idempotente (sans doublon par jour/source)."""
    with ouvrir_connexion(chemin_db) as conn:
        conn.execute(
            """
            INSERT INTO controles (chemin, jeton, jour, source)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(chemin, jour, source) DO UPDATE SET
                jeton = excluded.jeton
            """,
            (chemin, jeton, jour, source),
        )
