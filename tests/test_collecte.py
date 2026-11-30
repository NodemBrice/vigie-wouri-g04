"""Tests automatisés hors-ligne de la Mission 1 (sans serveur démarré)."""

from __future__ import annotations

import asyncio
from pathlib import Path

import httpx2
import pytest

from src.collecte.client import (
    ClientCollecte,
    ClientCollecteAsync,
    UrlInterditeRobots,
)
from src.config import Config
from src.stockage import ouvrir_connexion

ROBOTS_EXEMPLE = """User-agent: *
Disallow: /recherche
Disallow: /images/originaux/
Crawl-delay: 1

User-agent: GPTBot
Disallow: /
"""


class HorlogeFictive:
    """Simule le temps et enregistre les attentes pour des tests rapides et fiables."""

    def __init__(self) -> None:
        self.temps = 100.0
        self.attentes: list[float] = []

    def now(self) -> float:
        return self.temps

    def sleep(self, secondes: float) -> None:
        self.attentes.append(secondes)
        self.temps += secondes

    async def async_sleep(self, secondes: float) -> None:
        self.attentes.append(secondes)
        self.temps += secondes


def _config_test(tmp_path: Path) -> Config:
    return Config(
        base_url="http://127.0.0.1:8000",
        code_groupe="G04",
        password="secret",
        contact_email="brice@exemple.com",
        tesseract_cmd="tesseract",
        racine_projet=tmp_path,
    )


def test_url_interdite_robots_jamais_demandee(tmp_path: Path) -> None:
    """Vérifie qu'une adresse interdite par robots.txt n'est jamais envoyée."""
    urls_appelees: list[str] = []

    def faux_serveur(requete: httpx2.Request) -> httpx2.Response:
        urls_appelees.append(str(requete.url))
        if requete.url.path == "/robots.txt":
            return httpx2.Response(200, text=ROBOTS_EXEMPLE)
        return httpx2.Response(200, text="OK")

    horloge = HorlogeFictive()
    with ClientCollecte(
        config=_config_test(tmp_path),
        transport=httpx2.MockTransport(faux_serveur),
        sleep_fn=horloge.sleep,
        clock_fn=horloge.now,
    ) as client:
        with pytest.raises(UrlInterditeRobots):
            client.get("http://127.0.0.1:8000/recherche?q=python", source="wouri")

        with pytest.raises(UrlInterditeRobots):
            client.get("http://127.0.0.1:8000/images/originaux/photo1.jpg", source="wouri")

    # Seul /robots.txt a été demandé : aucune URL interdite n'a atteint le serveur !
    assert urls_appelees == ["http://127.0.0.1:8000/robots.txt"]


def test_reponse_429_retarde_requete_suivante_retry_after(tmp_path: Path) -> None:
    """Vérifie qu'une 429 avec Retry-After: 4 retarde bien la requête suivante de 4s."""
    appels_annonce = 0

    def faux_serveur(requete: httpx2.Request) -> httpx2.Response:
        nonlocal appels_annonce
        if requete.url.path == "/robots.txt":
            return httpx2.Response(200, text=ROBOTS_EXEMPLE)
        appels_annonce += 1
        if appels_annonce == 1:
            return httpx2.Response(429, headers={"Retry-After": "4"}, text="Trop vite")
        return httpx2.Response(200, text="Annonce OK")

    horloge = HorlogeFictive()
    with ClientCollecte(
        config=_config_test(tmp_path),
        transport=httpx2.MockTransport(faux_serveur),
        sleep_fn=horloge.sleep,
        clock_fn=horloge.now,
    ) as client:
        reponse = client.get("http://127.0.0.1:8000/annonce/1", source="wouri")

    assert reponse.status_code == 200
    assert appels_annonce == 2
    assert any(delai >= 4.0 for delai in horloge.attentes)


def test_reponse_429_sans_retry_after_attend_au_moins_5_secondes(tmp_path: Path) -> None:
    """En l'absence de Retry-After après un 429/503, le délai est d'au moins 5s."""
    appels = 0

    def faux_serveur(requete: httpx2.Request) -> httpx2.Response:
        nonlocal appels
        if requete.url.path == "/robots.txt":
            return httpx2.Response(200, text=ROBOTS_EXEMPLE)
        appels += 1
        if appels == 1:
            return httpx2.Response(503, text="Indisponible")
        return httpx2.Response(200, text="Rétabli")

    horloge = HorlogeFictive()
    with ClientCollecte(
        config=_config_test(tmp_path),
        transport=httpx2.MockTransport(faux_serveur),
        sleep_fn=horloge.sleep,
        clock_fn=horloge.now,
    ) as client:
        reponse = client.get("http://127.0.0.1:8000/annonce/2", source="wouri")

    assert reponse.status_code == 200
    assert any(delai >= 5.0 for delai in horloge.attentes)


def test_user_agent_et_journalisation_sqlite(tmp_path: Path) -> None:
    """Vérifie le User-Agent envoyé et l'enregistrement dans la table requetes."""
    ua_recus: dict[str, str] = {}

    def faux_serveur(requete: httpx2.Request) -> httpx2.Response:
        ua_recus[str(requete.url)] = requete.headers.get("User-Agent", "")
        if requete.url.path == "/robots.txt":
            return httpx2.Response(200, text=ROBOTS_EXEMPLE)
        return httpx2.Response(200, text="contenu de test")

    cfg = _config_test(tmp_path)
    horloge = HorlogeFictive()
    with ClientCollecte(
        config=cfg,
        transport=httpx2.MockTransport(faux_serveur),
        sleep_fn=horloge.sleep,
        clock_fn=horloge.now,
    ) as client:
        client.get("http://127.0.0.1:8000/annonces", source="wouri")
        client.get("https://commons.wikimedia.org/w/api.php", source="commons")

    assert ua_recus["http://127.0.0.1:8000/annonces"] == "VigieWouri/1.0 (+G04; brice@exemple.com)"
    assert "brice@exemple.com" in ua_recus["https://commons.wikimedia.org/w/api.php"]

    with ouvrir_connexion(cfg.chemin_db) as conn:
        lignes = conn.execute("SELECT source, url, statut, octets FROM requetes").fetchall()

    assert len(lignes) == 3  # robots.txt + /annonces + commons
    assert {l["source"] for l in lignes} == {"wouri", "commons"}


def test_async_concurrence_max_3_commons(tmp_path: Path) -> None:
    """Vérifie que ClientCollecteAsync ne dépasse jamais 3 requêtes simultanées sur Commons."""
    en_cours = 0
    pic_simultane = 0

    async def faux_serveur_async(requete: httpx2.Request) -> httpx2.Response:
        nonlocal en_cours, pic_simultane
        en_cours += 1
        pic_simultane = max(pic_simultane, en_cours)
        await asyncio.sleep(0.05)
        en_cours -= 1
        return httpx2.Response(200, text="ok")

    async def scenario() -> None:
        horloge = HorlogeFictive()
        async with ClientCollecteAsync(
            config=_config_test(tmp_path),
            transport=httpx2.MockTransport(faux_serveur_async),
            sleep_fn=horloge.async_sleep,
            clock_fn=horloge.now,
        ) as client:
            taches = [
                client.get(f"https://commons.wikimedia.org/w/api.php?p={i}", source="commons")
                for i in range(6)
            ]
            reponses = await asyncio.gather(*taches)
            assert all(r.status_code == 200 for r in reponses)

    asyncio.run(scenario())
    assert 1 <= pic_simultane <= 3