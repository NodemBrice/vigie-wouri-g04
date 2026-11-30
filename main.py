"""Mission 6 : point d'entrée unique et orchestrateur tolérant aux pannes."""

from __future__ import annotations

import argparse
import importlib
import json
import logging
import subprocess
import sys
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


def _etape_mission_2_scrapy(cfg: Config, max_pages: int | None = None) -> None:
    """Lance Scrapy dans un sous-processus pour éviter tout conflit Twisted / asyncio."""
    cmd = [sys.executable, "-m", "src.scraping.runner"]
    if max_pages is not None:
        cmd.extend(["--max-pages", str(max_pages)])
    resultat = subprocess.run(cmd, cwd=cfg.racine_projet, check=False)
    if resultat.returncode != 0:
        raise RuntimeError(f"Mission 2 (Scrapy) a échoué avec le code {resultat.returncode}")


def _etape_mission_3_playwright(cfg: Config, limite: int | None = None) -> None:
    """Lance les captures Playwright et la collecte des statistiques partenaire."""
    from src.navigateur.captures import executer_captures
    from src.navigateur.partenaire import executer_partenaire

    executer_captures(config=cfg, limite=limite)
    executer_partenaire(config=cfg)


def _etape_mission_4_wouri(cfg: Config, limite: int | None = None) -> None:
    """Lance le téléchargement asynchrone des images Wouri (ETag/304, pHash, EXIF)."""
    from src.images.wouri import executer_wouri

    executer_wouri(config=cfg, limite=limite)


def _etape_mission_4_commons(cfg: Config, limite_par_ville: int = 10) -> None:
    """Lance la collecte Wikimedia Commons (miniatures <= 800 px sous licences autorisées)."""
    from src.images.commons import executer_commons

    executer_commons(config=cfg, limite=limite_par_ville)
    
def _etape_mission_5_ocr(cfg: Config) -> None:
    """Exécute la lecture OCR des prix des annonces."""
    from src.ocr.lecture_captures import verifier_tout

    verifier_tout()


def _etape_volet_ia(cfg: Config) -> None:
    """Évalue les prétraitements OCR et les performances de détection."""
    from src.ocr.Volet_IA import verifier_tout

    verifier_tout(config=cfg)    


def _etape_volet_cyber(cfg: Config) -> dict[str, Any]:
    """Télécharge et analyse le journal du 14 novembre + liste les photos avec GPS."""
    from src.securite.analyse_robot import detecter_robots, telecharger_journal_14_novembre
    from src.securite.exif_cleaner import lister_photos_gps

    chemin_log = cfg.dossier_journaux / "acces-2026-11-14.log"
    if not chemin_log.exists():
        chemin_log = telecharger_journal_14_novembre(cfg)

    detection = detecter_robots(chemin_log)
    photos_gps = lister_photos_gps(cfg.chemin_db)
    return {
        "nb_robots_detectes": len(detection.get("robots_detectes", [])),
        "nb_visiteurs_non_signales": detection.get("nb_visiteurs_non_signales", 0),
        "nb_photos_gps": len(photos_gps),
    }



def _construire_etapes_par_defaut(
    logger: logging.Logger,
    rapide: bool = False,
) -> list[tuple[str, EtapeFn]]:
    """Assemble toutes les missions dans l'ordre du pipeline."""

    etapes: list[tuple[str, EtapeFn]] = [
        (
            "mission_2_scrapy",
            lambda c: _etape_mission_2_scrapy(
                c, max_pages=1 if rapide else None
            ),
        ),
        (
            "mission_3_playwright",
            lambda c: _etape_mission_3_playwright(
                c, limite=3 if rapide else None
            ),
        ),
        (
            "mission_4_images_wouri",
            lambda c: _etape_mission_4_wouri(
                c, limite=5 if rapide else None
            ),
        ),
        (
            "mission_4_wikimedia",
            lambda c: _etape_mission_4_commons(
                c, limite_par_ville=2 if rapide else 10
            ),
        ),

        # Mission 5 : lecture OCR
        ("mission_5_ocr", _etape_mission_5_ocr),

        # Volet IA : évaluation OCR et détection
        ("volet_ia", _etape_volet_ia),

        # Cybersécurité
        ("volet_cybersecurite", _etape_volet_cyber),
    ]

    return etapes


    # Mission 5 (OCR) : branchée automatiquement dès que src.ocr.runner existe
    try:
        mod_ocr = importlib.import_module("src.ocr.runner")
        fn_ocr = getattr(mod_ocr, "executer", None)
        if callable(fn_ocr):
            etapes.append(("mission_5_ocr", fn_ocr))
        else:
            logger.info("Étape mission_5_ocr : src.ocr.runner sans fonction executer(), ignorée.")
    except ModuleNotFoundError:
        logger.info("Étape mission_5_ocr : en attente de la PR de Membre 4 (src.ocr.runner).")

    etapes.append(("volet_cybersecurite", _etape_volet_cyber))
    return etapes


def executer_plateforme(
    config: Config | None = None,
    reset: bool = False,
    avec_purge: bool = False,
    rapide: bool = False,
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

    logger.info(
        "=== Démarrage Vigie Wouri (groupe=%s, exec=#%s, rapide=%s) ===",
        cfg.code_groupe,
        id_execution,
        rapide,
    )

    etapes = (
        etapes_personnalisees
        if etapes_personnalisees is not None
        else _construire_etapes_par_defaut(logger, rapide=rapide)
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
    parser.add_argument(
        "--rapide",
        action="store_true",
        help="Mode test rapide sur un petit échantillon (1 page, 3 captures, 5 images, 2 Commons/ville).",
    )
    args = parser.parse_args()
    executer_plateforme(reset=args.reset, avec_purge=args.purge, rapide=args.rapide)


if __name__ == "__main__":
    main()