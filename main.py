"""Point d'entrée unique de la plateforme Vigie Wouri Marketplace."""

from __future__ import annotations

import argparse
from pathlib import Path

from src.config import charger_config, creer_dossiers
from src.stockage import initialiser_base


def executer_plateforme(reset: bool = False) -> None:
    """Initialise l'environnement puis enchaîne les étapes de la Vigie."""
    config = charger_config()
    creer_dossiers(config)

    chemin_db = Path(config.chemin_db)
    if reset and chemin_db.exists():
        chemin_db.unlink()

    initialiser_base(chemin_db)
    print(f"[Vigie Wouri] Groupe actif : {config.code_groupe}")
    print(f"[Vigie Wouri] Base SQLite prête : {chemin_db}")
    print("[Vigie Wouri] Socle initialisé. Les missions 2 à 6 seront branchées ici au fur et à mesure.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Vigie Wouri Marketplace (Groupe 4)")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Supprime la base SQLite existante avant de réinitialiser une base vide.",
    )
    args = parser.parse_args()
    executer_plateforme(reset=args.reset)


if __name__ == "__main__":
    main()
