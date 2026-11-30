"""Lanceur de la Mission 2 (Scrapy) appelable depuis main.py ou en CLI."""

from __future__ import annotations

import argparse

from scrapy.crawler import CrawlerProcess

from src.config import MAX_CONCURRENCE_WOURI, Config, charger_config, creer_dossiers
from src.scraping.spiders.wouri import WouriMarketplaceSpider
from src.stockage import initialiser_base, ouvrir_connexion


def executer_collecte_scrapy(
    config: Config | None = None,
    max_pages: int | None = None,
) -> dict[str, int]:
    """Lance le spider Scrapy et retourne les compteurs stockés en base SQLite."""
    cfg = config or charger_config()
    creer_dossiers(cfg)
    initialiser_base(cfg.chemin_db)

    settings = {
        "LOG_LEVEL": "WARNING",
        "CONCURRENT_REQUESTS": MAX_CONCURRENCE_WOURI,
        # robots.txt, Crawl-delay et Retry-After sont gérés par ClientCollecte (Mission 1)
        "ROBOTSTXT_OBEY": False,
        "DOWNLOADER_MIDDLEWARES": {
            "src.scraping.middlewares.CollecteResponsableMiddleware": 543,
        },
        "ITEM_PIPELINES": {
            "src.scraping.pipelines.ValidationPydanticPipeline": 100,
            "src.scraping.pipelines.SQLitePipeline": 200,
        },
    }

    process = CrawlerProcess(settings=settings)
    process.crawl(WouriMarketplaceSpider, vigie_config=cfg, max_pages=max_pages)
    process.start()

    with ouvrir_connexion(cfg.chemin_db) as conn:
        return {
            "annonces": conn.execute("SELECT COUNT(*) FROM annonces").fetchone()[0],
            "partenaires": conn.execute("SELECT COUNT(*) FROM partenaires").fetchone()[0],
            "photos": conn.execute("SELECT COUNT(*) FROM photos").fetchone()[0],
            "controles": conn.execute("SELECT COUNT(*) FROM controles WHERE source = 'scrapy'").fetchone()[0],
            "requetes": conn.execute("SELECT COUNT(*) FROM requetes WHERE source = 'wouri'").fetchone()[0],
        }


def main() -> None:
    parser = argparse.ArgumentParser(description="Mission 2 — Collecte Scrapy Wouri Marketplace")
    parser.add_argument("--max-pages", type=int, default=None, help="Limiter le nombre de pages (test rapide)")
    args = parser.parse_args()
    stats = executer_collecte_scrapy(max_pages=args.max_pages)
    print("[Mission 2 Scrapy] Terminé :", stats)


if __name__ == "__main__":
    main()