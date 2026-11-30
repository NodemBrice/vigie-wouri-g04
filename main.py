"""Mission 6 : point d'entrée unique et orchestrateur tolérant aux pannes."""

from __future__ import annotations

import argparse
import importlib
import json
import logging
import time
from pathlib import Path
from typing import Any, Callable

from src.config import Config, charger_config, creer_dossiers
from src.exploitation.asi import (
    configurer_journalisation,
    envoyer_alerte_echec,
    generer_miniatures,
    mesurer_economies_304,
    mesurer_stockage,
    purger_fichiers,
    sauvegarder_base,
)
from src.exploitation.rapport import generer_rapport_html
from src.stockage import horodatage_iso, initialiser_base, ouvrir_connexion

EtapeFn = Callable[[Config], Any]

ETAPES_MISSIONS: list[tuple[str, str]] = [
    ("mission_2_scrapy", "src.scraping.runner"),
    ("mission_3_playwright", "src.navigateur.runner"),
    ("mission_4_images_wouri", "src.images.wouri"),
    ("mission_4_wikimedia", "src.images.commons"),
    ("mission_5_ocr", "src.ocr.runner"),
    ("volet_cybersecurite", "src.securite.runner"),
]


def _construire_etapes_par_defaut(logger: logging.Logger) -> list[tuple[str, EtapeFn]]:
    """Charge dynamiquement les modules des missions disponibles sans bloquer si absents."""
    etapes: list[tuple[str, EtapeFn]] = []
    for nom_etape, nom_module in ETAPES_MISSIONS:
        try:
            module = importlib.import_module(nom_module)
            fonction = getattr(module, "executer", None)
            if callable(fonction):
                etapes.append((nom_etape, fonction))
            else:
                logger.info("Étape %s : module %s sans fonction executer(), ignorée.", nom_etape, nom_module)
        except ModuleNotFoundError:
            logger.info("Étape %s : en attente du module %s.", nom_etape, nom_module)
    return etapes


def executer_plateforme(
    config: Config | None = None,
    reset: bool = False,
    avec_purge: bool = False,
    etapes_personnalisees: list[tuple[str, EtapeFn]] | None = None,
) -> dict[str, Any]:
    """Enchaîne toutes les étapes de la Vigie sans qu'un échec n'interrompe les suivantes."""
    cfg = config or charger_config()
    creer_dossiers(cfg)
    logger = configurer_journalisation(cfg.dossier_logs)

    chemin_db = Path(cfg.chemin_db)
    if reset and chemin_db.exists():
        chemin_db.unlink()
        logger.info("Base SQLite réinitialisée (--reset) : %s", chemin_db)

    initialiser_base(chemin_db)
    date_debut = horodatage_iso()

    with ouvrir_connexion(chemin_db) as conn:
        cur = conn.execute(
            "INSERT INTO executions (date_debut, statut) VALUES (?, ?)",
            (date_debut, "en_cours"),
        )
        id_execution = cur.lastrowid

    logger.info("=== Démarrage Vigie Wouri (groupe=%s, exec=#%s) ===", cfg.code_groupe, id_execution)

    etapes = (
        etapes_personnalisees
        if etapes_personnalisees is not None
        else _construire_etapes_par_defaut(logger)
    )

    erreurs: list[dict[str, str]] = []
    durees: dict[str, float] = {}

    def lancer_etape(nom: str, fn: EtapeFn) -> Any:
        debut = time.perf_counter()
        try:
            logger.info("Début étape : %s", nom)
            resultat = fn(cfg)
            durees[nom] = round(time.perf_counter() - debut, 3)
            logger.info("Fin étape : %s (%.2fs)", nom, durees[nom])
            return resultat
        except Exception as exc:
            durees[nom] = round(time.perf_counter() - debut, 3)
            logger.exception("Échec étape %s : %s", nom, exc)
            erreurs.append({"etape": nom, "message": str(exc)})
            return None

    # 1. Exécution des missions métier (2 à 5 + Cyber)
    for nom_etape, fn_etape in etapes:
        lancer_etape(nom_etape, fn_etape)

    # 2. Étapes ASI (miniatures, purge optionnelle, sauvegarde, rapport)
    lancer_etape(
        "asi_miniatures",
        lambda c: generer_miniatures(c.dossier_captures, c.dossier_miniatures),
    )

    if avec_purge:
        lancer_etape(
            "asi_purge",
            lambda c: purger_fichiers(c.chemin_db, c.dossier_captures),
        )

    lancer_etape(
        "asi_sauvegarde",
        lambda c: sauvegarder_base(c.chemin_db, c.dossier_sauvegardes),
    )

    stats_stockage = mesurer_stockage(cfg)
    stats_304 = mesurer_economies_304(cfg.chemin_db, depuis_iso=date_debut)

    chemin_rapport = lancer_etape(
        "mission_6_rapport",
        lambda c: generer_rapport_html(
            c,
            erreurs=erreurs,
            durees_etapes=durees,
            stats_stockage=stats_stockage,
            stats_304=stats_304,
        ),
    )

    fichier_alerte = envoyer_alerte_echec(cfg.dossier_logs, erreurs, cfg.code_groupe)
    statut_final = "partiel" if erreurs else "ok"
    date_fin = horodatage_iso()

    details = {
        "durees_etapes": durees,
        "stockage": stats_stockage,
        "economies_304": stats_304,
        "nb_erreurs": len(erreurs),
        "rapport": str(chemin_rapport) if chemin_rapport else None,
        "alerte": str(fichier_alerte) if fichier_alerte else None,
    }

    with ouvrir_connexion(chemin_db) as conn:
        conn.execute(
            """
            UPDATE executions
            SET date_fin = ?, statut = ?, details_json = ?
            WHERE id = ?
            """,
            (date_fin, statut_final, json.dumps(details, ensure_ascii=False), id_execution),
        )

    logger.info(
        "=== Fin Vigie Wouri (statut=%s, erreurs=%d, rapport=%s) ===",
        statut_final,
        len(erreurs),
        chemin_rapport,
    )
    return {
        "id_execution": id_execution,
        "statut": statut_final,
        "erreurs": erreurs,
        "durees": durees,
        "rapport": chemin_rapport,
        "alerte": fichier_alerte,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Vigie Wouri Marketplace — Orchestrateur")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Supprime la base SQLite existante avant de relancer sur une base vide.",
    )
    parser.add_argument(
        "--purge",
        action="store_true",
        help="Exécute aussi la purge des captures > 30 jours et des annonces retirées.",
    )
    args = parser.parse_args()
    executer_plateforme(reset=args.reset, avec_purge=args.purge)


if __name__ == "__main__":
    main()