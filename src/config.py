"""Configuration centralisée et chargement des variables d'environnement."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

RACINE_PROJET = Path(__file__).resolve().parent.parent

MAX_CONCURRENCE_WOURI = 2
MAX_CONCURRENCE_COMMONS = 3
DELAI_MIN_ERREUR_SECONDES = 5.0


@dataclass(frozen=True)
class Config:
    """Paramètres globaux de la plateforme Vigie Wouri."""

    base_url: str
    code_groupe: str
    password: str
    contact_email: str
    tesseract_cmd: str
    racine_projet: Path = RACINE_PROJET

    @property
    def user_agent_wouri(self) -> str:
        """Retourne le User-Agent officiel imposé pour le site Wouri."""
        return f"VigieWouri/1.0 (+{self.code_groupe}; {self.contact_email})"

    @property
    def user_agent_commons(self) -> str:
        """Retourne un User-Agent conforme à la politique API de Wikimedia Commons."""
        return f"VigieWouri/1.0 (+https://github.com/vigie-wouri; {self.contact_email})"

    @property
    def dossier_data(self) -> Path:
        return self.racine_projet / "data"

    @property
    def dossier_captures(self) -> Path:
        return self.dossier_data / "captures"

    @property
    def dossier_images(self) -> Path:
        return self.dossier_data / "images"

    @property
    def dossier_commons(self) -> Path:
        return self.dossier_data / "commons"

    @property
    def dossier_miniatures(self) -> Path:
        return self.dossier_data / "miniatures"

    @property
    def dossier_journaux(self) -> Path:
        return self.dossier_data / "journaux"

    @property
    def dossier_db(self) -> Path:
        return self.racine_projet / "db"

    @property
    def chemin_db(self) -> Path:
        return self.dossier_db / "vigie.db"

    @property
    def dossier_logs(self) -> Path:
        return self.racine_projet / "logs"

    @property
    def dossier_rapports(self) -> Path:
        return self.racine_projet / "rapports"

    @property
    def dossier_sauvegardes(self) -> Path:
        return self.racine_projet / "sauvegardes"


def charger_config(chemin_env: Path | None = None) -> Config:
    """Charge la configuration depuis le fichier .env puis les variables d'environnement."""
    fichier_env = chemin_env or (RACINE_PROJET / ".env")
    if fichier_env.exists():
        load_dotenv(dotenv_path=fichier_env, override=False)

    return Config(
        base_url=os.getenv("WOURI_BASE_URL", "http://127.0.0.1:8000").rstrip("/"),
        code_groupe=os.getenv("WOURI_GROUPE", "G04").strip(),
        password=os.getenv("WOURI_PASSWORD", "vigie2026").strip(),
        contact_email=os.getenv("CONTACT_EMAIL", "contact@exemple.com").strip(),
        tesseract_cmd=os.getenv(
            "TESSERACT_CMD", r"C:\Program Files\Tesseract-OCR\tesseract.exe"
        ).strip(),
    )


def creer_dossiers(config: Config) -> None:
    """Crée les répertoires de travail nécessaires s'ils n'existent pas."""
    dossiers = (
        config.dossier_data,
        config.dossier_captures,
        config.dossier_images,
        config.dossier_commons,
        config.dossier_miniatures,
        config.dossier_journaux,
        config.dossier_db,
        config.dossier_logs,
        config.dossier_rapports,
        config.dossier_sauvegardes,
    )
    for dossier in dossiers:
        dossier.mkdir(parents=True, exist_ok=True)
