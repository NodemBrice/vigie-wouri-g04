"""Tests hors-ligne de la configuration et du schéma SQLite commun."""

from __future__ import annotations

from pathlib import Path

from src.config import Config
from src.stockage import (
    enregistrer_controle,
    enregistrer_requete,
    initialiser_base,
    ouvrir_connexion,
)


def _colonnes_table(chemin_db: Path, nom_table: str) -> set[str]:
    with ouvrir_connexion(chemin_db) as conn:
        lignes = conn.execute(f"PRAGMA table_info({nom_table})").fetchall()
    return {ligne["name"] for ligne in lignes}


def test_initialiser_base_cree_tables_et_colonnes_imposees(tmp_path: Path) -> None:
    chemin_db = tmp_path / "test_vigie.db"
    initialiser_base(chemin_db)

    with ouvrir_connexion(chemin_db) as conn:
        tables = {
            ligne["name"]
            for ligne in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }

    attendues = {
        "requetes",
        "annonces",
        "partenaires",
        "photos",
        "controles",
        "captures",
        "images",
        "commons",
        "statistiques_partenaire",
        "verifications",
        "executions",
    }
    assert attendues.issubset(tables)

    assert {"source", "url", "statut", "octets", "duree_ms", "date"}.issubset(
        _colonnes_table(chemin_db, "requetes")
    )
    assert {"annonce", "url", "largeur"}.issubset(_colonnes_table(chemin_db, "photos"))
    assert {"chemin", "jeton", "jour", "source"}.issubset(
        _colonnes_table(chemin_db, "controles")
    )
    assert {"annonce", "chemin", "sha256", "date", "url", "navigateur"}.issubset(
        _colonnes_table(chemin_db, "captures")
    )
    assert {"annonce", "prix_saisi", "prix_lu", "ecart", "statut"}.issubset(
        _colonnes_table(chemin_db, "verifications")
    )


def test_enregistrer_controle_est_idempotent_par_jour(tmp_path: Path) -> None:
    chemin_db = tmp_path / "test_idempotent.db"
    initialiser_base(chemin_db)

    enregistrer_controle(chemin_db, "/annonce/1", "abc123", "2026-11-29", "html")
    enregistrer_controle(chemin_db, "/annonce/1", "xyz999", "2026-11-29", "html")
    enregistrer_requete(chemin_db, "wouri", "http://127.0.0.1:8000/", 200, 1200, 15.5)

    with ouvrir_connexion(chemin_db) as conn:
        controles = conn.execute("SELECT * FROM controles").fetchall()
        requetes = conn.execute("SELECT * FROM requetes").fetchall()

    assert len(controles) == 1
    assert controles[0]["jeton"] == "xyz999"
    assert len(requetes) == 1
    assert requetes[0]["statut"] == 200


def test_user_agents_config() -> None:
    cfg = Config(
        base_url="http://127.0.0.1:8000",
        code_groupe="G04",
        password="secret",
        contact_email="brice@exemple.com",
        tesseract_cmd="tesseract",
    )
    assert cfg.user_agent_wouri == "VigieWouri/1.0 (+G04; brice@exemple.com)"
    assert "brice@exemple.com" in cfg.user_agent_commons
