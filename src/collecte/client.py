"""Mission 1 : module commun de collecte HTTP responsable (synchrone et asynchrone)."""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import AsyncIterator, Callable
from urllib.robotparser import RobotFileParser

import httpx2

from src.config import (
    DELAI_MIN_ERREUR_SECONDES,
    MAX_CONCURRENCE_COMMONS,
    MAX_CONCURRENCE_WOURI,
    Config,
    charger_config,
)
from src.stockage import enregistrer_requete, initialiser_base

journal = logging.getLogger("vigie.collecte")


class UrlInterditeRobots(PermissionError):
    """Levée lorsqu'une URL est interdite par le fichier robots.txt de Wouri."""


def lire_retry_after(
    reponse: httpx2.Response,
    delai_min: float = DELAI_MIN_ERREUR_SECONDES,
) -> float:
    """Extrait le délai d'attente depuis l'en-tête Retry-After (ou delai_min si absent)."""
    valeur = reponse.headers.get("Retry-After")
    if not valeur:
        return delai_min

    valeur = valeur.strip()
    try:
        return max(0.0, float(valeur))
    except ValueError:
        pass

    try:
        date_cible = parsedate_to_datetime(valeur)
        if date_cible.tzinfo is None:
            date_cible = date_cible.replace(tzinfo=timezone.utc)
        ecart = (date_cible - datetime.now(timezone.utc)).total_seconds()
        return max(0.0, ecart)
    except (TypeError, ValueError):
        return delai_min


class GestionnaireRobots:
    """Lit et applique les règles du fichier robots.txt pour le site Wouri."""

    def __init__(self, url_robots: str) -> None:
        self.url_robots = url_robots
        self._parser = RobotFileParser()
        self._parser.set_url(url_robots)
        self.charge = False

    def charger_depuis_texte(self, contenu: str) -> None:
        """Analyse le contenu texte d'un robots.txt déjà téléchargé."""
        self._parser.parse(contenu.splitlines())
        self.charge = True

    def est_autorisee(self, url: str, user_agent: str) -> bool:
        """Indique si l'URL est autorisée pour le User-Agent donné."""
        if not self.charge:
            return True
        return self._parser.can_fetch(user_agent, url)

    def verifier_ou_lever(self, url: str, user_agent: str) -> None:
        """Lève UrlInterditeRobots si l'URL est interdite par robots.txt."""
        if not self.est_autorisee(url, user_agent):
            journal.warning("Requête refusée par robots.txt : %s", url)
            raise UrlInterditeRobots(f"URL interdite par robots.txt : {url}")

    def delai_crawl(self, user_agent: str) -> float:
        """Retourne le Crawl-delay défini dans robots.txt (0.0 si absent)."""
        if not self.charge:
            return 0.0
        delai = self._parser.crawl_delay(user_agent)
        return float(delai) if delai is not None else 0.0


def _user_agent_pour_source(config: Config, source: str) -> str:
    if source == "commons":
        return config.user_agent_commons
    return config.user_agent_wouri


class ClientCollecte:
    """Client HTTP synchrone responsable (Wouri et Wikimedia Commons)."""

    def __init__(
        self,
        config: Config | None = None,
        timeout: float = 20.0,
        transport: httpx2.BaseTransport | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        clock_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        self.config = config or charger_config()
        initialiser_base(self.config.chemin_db)

        self._sleep = sleep_fn
        self._clock = clock_fn
        self._robots = GestionnaireRobots(f"{self.config.base_url}/robots.txt")

        self._semaphores = {
            "wouri": threading.Semaphore(MAX_CONCURRENCE_WOURI),
            "commons": threading.Semaphore(MAX_CONCURRENCE_COMMONS),
        }
        self._verrous_delai = {
            "wouri": threading.Lock(),
            "commons": threading.Lock(),
        }
        self._prochaine_requete: dict[str, float] = {"wouri": 0.0, "commons": 0.0}

        self._client = httpx2.Client(
            timeout=timeout,
            transport=transport,
            follow_redirects=True,
        )

    def __enter__(self) -> ClientCollecte:
        return self

    def __exit__(self, *args: object) -> None:
        self.fermer()

    def fermer(self) -> None:
        self._client.close()

    def charger_robots(self) -> None:
        """Télécharge /robots.txt sur le site Wouri avant la première requête."""
        if self._robots.charge:
            return

        url_robots = self._robots.url_robots
        headers = {"User-Agent": self.config.user_agent_wouri}
        debut = self._clock()
        reponse = self._client.get(url_robots, headers=headers)
        duree_ms = round((self._clock() - debut) * 1000, 2)

        enregistrer_requete(
            self.config.chemin_db,
            source="wouri",
            url=url_robots,
            statut=reponse.status_code,
            octets=len(reponse.content),
            duree_ms=duree_ms,
        )

        if reponse.status_code == 200:
            self._robots.charger_depuis_texte(reponse.text)
            journal.info(
                "robots.txt chargé (Crawl-delay=%.2fs)",
                self._robots.delai_crawl(self.config.user_agent_wouri),
            )
        else:
            self._robots.charger_depuis_texte("")

    def _attendre_creneau(self, source: str) -> None:
        """Applique le Crawl-delay ou un délai Retry-After programmé pour la source."""
        verrou = self._verrous_delai[source]
        with verrou:
            maintenant = self._clock()
            attente = self._prochaine_requete[source] - maintenant
            if attente > 0:
                self._sleep(attente)
                maintenant = self._clock()

            delai_crawl = (
                self._robots.delai_crawl(self.config.user_agent_wouri)
                if source == "wouri"
                else 0.0
            )
            self._prochaine_requete[source] = max(
                self._prochaine_requete[source],
                maintenant + delai_crawl,
            )

    def _programmer_attente(self, source: str, secondes: float) -> None:
        """Force la requête suivante sur cette source à attendre au moins `secondes`."""
        verrou = self._verrous_delai[source]
        with verrou:
            cible = self._clock() + secondes
            if cible > self._prochaine_requete[source]:
                self._prochaine_requete[source] = cible

    def requete(
        self,
        methode: str,
        url: str,
        source: str = "wouri",
        headers: dict[str, str] | None = None,
        params: dict[str, object] | None = None,
        data: dict[str, object] | None = None,
        reessayer: bool = True,
        max_tentatives: int = 3,
    ) -> httpx2.Response:
        """Exécute une requête HTTP responsable, journalisée en base SQLite."""
        if source not in self._semaphores:
            raise ValueError(f"Source inconnue : {source} (attendu 'wouri' ou 'commons')")

        user_agent = _user_agent_pour_source(self.config, source)
        if source == "wouri":
            self.charger_robots()
            self._robots.verifier_ou_lever(url, user_agent)

        entetes = dict(headers or {})
        entetes.setdefault("User-Agent", user_agent)

        nb_essais = max_tentatives if reessayer else 1
        derniere_reponse: httpx2.Response | None = None

        for tentative in range(1, nb_essais + 1):
            self._attendre_creneau(source)
            with self._semaphores[source]:
                debut = self._clock()
                reponse = self._client.request(
                    methode,
                    url,
                    headers=entetes,
                    params=params,
                    data=data,
                )
                duree_ms = round((self._clock() - debut) * 1000, 2)

            enregistrer_requete(
                self.config.chemin_db,
                source=source,
                url=str(reponse.request.url),
                statut=reponse.status_code,
                octets=len(reponse.content),
                duree_ms=duree_ms,
            )
            derniere_reponse = reponse

            if reponse.status_code in (429, 503):
                delai = lire_retry_after(reponse, DELAI_MIN_ERREUR_SECONDES)
                if not reponse.headers.get("Retry-After"):
                    delai = max(delai, DELAI_MIN_ERREUR_SECONDES * tentative)
                journal.warning(
                    "HTTP %s sur %s : attente programmée de %.1fs (essai %d/%d)",
                    reponse.status_code,
                    url,
                    delai,
                    tentative,
                    nb_essais,
                )
                self._programmer_attente(source, delai)
                if tentative < nb_essais:
                    continue
            return reponse

        assert derniere_reponse is not None
        return derniere_reponse

    def get(
        self,
        url: str,
        source: str = "wouri",
        headers: dict[str, str] | None = None,
        params: dict[str, object] | None = None,
        reessayer: bool = True,
        max_tentatives: int = 3,
    ) -> httpx2.Response:
        """Raccourci pour une requête GET responsable."""
        return self.requete(
            "GET",
            url,
            source=source,
            headers=headers,
            params=params,
            reessayer=reessayer,
            max_tentatives=max_tentatives,
        )


class ClientCollecteAsync:
    """Client HTTP asynchrone responsable (asyncio + httpx2), prêt pour la Mission 4."""

    def __init__(
        self,
        config: Config | None = None,
        timeout: float = 30.0,
        transport: httpx2.AsyncBaseTransport | None = None,
        sleep_fn: Callable[[float], object] = asyncio.sleep,
        clock_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        self.config = config or charger_config()
        initialiser_base(self.config.chemin_db)

        self._sleep = sleep_fn
        self._clock = clock_fn
        self._robots = GestionnaireRobots(f"{self.config.base_url}/robots.txt")

        self._semaphores = {
            "wouri": asyncio.Semaphore(MAX_CONCURRENCE_WOURI),
            "commons": asyncio.Semaphore(MAX_CONCURRENCE_COMMONS),
        }
        self._verrous_delai = {
            "wouri": asyncio.Lock(),
            "commons": asyncio.Lock(),
        }
        self._prochaine_requete: dict[str, float] = {"wouri": 0.0, "commons": 0.0}

        self._client = httpx2.AsyncClient(
            timeout=timeout,
            transport=transport,
            follow_redirects=True,
        )

    async def __aenter__(self) -> ClientCollecteAsync:
        return self

    async def __aexit__(self, *args: object) -> None:
        await self.fermer()

    async def fermer(self) -> None:
        await self._client.aclose()

    async def charger_robots(self) -> None:
        """Télécharge /robots.txt sur le site Wouri avant la première requête."""
        if self._robots.charge:
            return

        url_robots = self._robots.url_robots
        headers = {"User-Agent": self.config.user_agent_wouri}
        debut = self._clock()
        reponse = await self._client.get(url_robots, headers=headers)
        duree_ms = round((self._clock() - debut) * 1000, 2)

        enregistrer_requete(
            self.config.chemin_db,
            source="wouri",
            url=url_robots,
            statut=reponse.status_code,
            octets=len(reponse.content),
            duree_ms=duree_ms,
        )

        if reponse.status_code == 200:
            self._robots.charger_depuis_texte(reponse.text)
        else:
            self._robots.charger_depuis_texte("")

    async def _attendre_creneau(self, source: str) -> None:
        verrou = self._verrous_delai[source]
        async with verrou:
            maintenant = self._clock()
            attente = self._prochaine_requete[source] - maintenant
            if attente > 0:
                await self._sleep(attente)
                maintenant = self._clock()

            delai_crawl = (
                self._robots.delai_crawl(self.config.user_agent_wouri)
                if source == "wouri"
                else 0.0
            )
            self._prochaine_requete[source] = max(
                self._prochaine_requete[source],
                maintenant + delai_crawl,
            )

    async def _programmer_attente(self, source: str, secondes: float) -> None:
        verrou = self._verrous_delai[source]
        async with verrou:
            cible = self._clock() + secondes
            if cible > self._prochaine_requete[source]:
                self._prochaine_requete[source] = cible

    async def get(
        self,
        url: str,
        source: str = "wouri",
        headers: dict[str, str] | None = None,
        params: dict[str, object] | None = None,
        reessayer: bool = True,
        max_tentatives: int = 3,
    ) -> httpx2.Response:
        """Exécute un GET asynchrone responsable avec gestion 429/503."""
        if source not in self._semaphores:
            raise ValueError(f"Source inconnue : {source}")

        user_agent = _user_agent_pour_source(self.config, source)
        if source == "wouri":
            await self.charger_robots()
            self._robots.verifier_ou_lever(url, user_agent)

        entetes = dict(headers or {})
        entetes.setdefault("User-Agent", user_agent)
        nb_essais = max_tentatives if reessayer else 1
        derniere_reponse: httpx2.Response | None = None

        for tentative in range(1, nb_essais + 1):
            await self._attendre_creneau(source)
            async with self._semaphores[source]:
                debut = self._clock()
                reponse = await self._client.get(url, headers=entetes, params=params)
                duree_ms = round((self._clock() - debut) * 1000, 2)

            enregistrer_requete(
                self.config.chemin_db,
                source=source,
                url=str(reponse.request.url),
                statut=reponse.status_code,
                octets=len(reponse.content),
                duree_ms=duree_ms,
            )
            derniere_reponse = reponse

            if reponse.status_code in (429, 503):
                delai = lire_retry_after(reponse, DELAI_MIN_ERREUR_SECONDES)
                if not reponse.headers.get("Retry-After"):
                    delai = max(delai, DELAI_MIN_ERREUR_SECONDES * tentative)
                await self._programmer_attente(source, delai)
                if tentative < nb_essais:
                    continue
            return reponse

        assert derniere_reponse is not None
        return derniere_reponse

    @asynccontextmanager
    async def stream_get(
        self,
        url: str,
        source: str = "wouri",
        headers: dict[str, str] | None = None,
    ) -> AsyncIterator[httpx2.Response]:
        """Téléchargement en streaming par blocs (utile pour les images en Mission 4)."""
        if source not in self._semaphores:
            raise ValueError(f"Source inconnue : {source}")

        user_agent = _user_agent_pour_source(self.config, source)
        if source == "wouri":
            await self.charger_robots()
            self._robots.verifier_ou_lever(url, user_agent)

        entetes = dict(headers or {})
        entetes.setdefault("User-Agent", user_agent)

        await self._attendre_creneau(source)
        async with self._semaphores[source]:
            debut = self._clock()
            async with self._client.stream("GET", url, headers=entetes) as reponse:
                if reponse.status_code in (429, 503):
                    delai = lire_retry_after(reponse, DELAI_MIN_ERREUR_SECONDES)
                    await self._programmer_attente(source, delai)
                try:
                    yield reponse
                finally:
                    duree_ms = round((self._clock() - debut) * 1000, 2)
                    enregistrer_requete(
                        self.config.chemin_db,
                        source=source,
                        url=str(reponse.request.url),
                        statut=reponse.status_code,
                        octets=reponse.num_bytes_downloaded,
                        duree_ms=duree_ms,
                    )