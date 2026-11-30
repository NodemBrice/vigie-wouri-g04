"""Middleware Scrapy qui route toutes les requêtes via ClientCollecte (Mission 1)."""

from __future__ import annotations

import logging

from scrapy import signals
from scrapy.exceptions import IgnoreRequest
from scrapy.http import HtmlResponse

from src.collecte.client import ClientCollecte, UrlInterditeRobots
from src.config import Config, charger_config

journal = logging.getLogger("vigie.scraping.middleware")


class CollecteResponsableMiddleware:
    """Délègue les requêtes Scrapy au module commun ClientCollecte (Mission 1)."""

    def __init__(self, config: Config | None = None, client: ClientCollecte | None = None) -> None:
        self.config = config or charger_config()
        self.client = client or ClientCollecte(config=self.config)
        self._client_externe = client is not None

    @classmethod
    def from_crawler(cls, crawler):
        config = getattr(crawler.spider, "vigie_config", None) or charger_config()
        client = getattr(crawler.spider, "client_collecte", None)
        mw = cls(config=config, client=client)
        crawler.signals.connect(mw.spider_closed, signal=signals.spider_closed)
        return mw

    def process_request(self, request):
        try:
            reponse = self.client.requete(
                request.method,
                request.url,
                source="wouri",
            )
        except UrlInterditeRobots as exc:
            journal.warning("Requête ignorée (robots.txt) : %s", exc)
            raise IgnoreRequest(str(exc)) from exc

        return HtmlResponse(
            url=str(reponse.url),
            status=reponse.status_code,
            headers=dict(reponse.headers),
            body=reponse.content,
            request=request,
            encoding="utf-8",
        )

    def spider_closed(self, spider):
        if not self._client_externe:
            self.client.fermer()