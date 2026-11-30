"""Tests automatisés hors-ligne de la Mission 2 (Scrapy, Pydantic, srcset, SQLite)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from scrapy.exceptions import DropItem
from scrapy.http import HtmlResponse

from src.scraping.models import parser_srcset
from src.scraping.pipelines import SQLitePipeline, ValidationPydanticPipeline
from src.scraping.spiders.wouri import WouriMarketplaceSpider
from src.stockage import initialiser_base, ouvrir_connexion

HTML_ANNONCE = """<!DOCTYPE html>
<html lang="fr">
<head>
  <meta name="wouri-controle" content="a1b2c3d4e5f60708">
  <script type="application/ld+json">
  {"@context":"https://schema.org","@type":"Product","name":"Le Chant du Wouri","sku":"A001",
   "isbn":"978-2-1234-5678-9","offers":{"@type":"Offer","price":8500,"priceCurrency":"XAF",
   "itemCondition":"bon état","seller":{"@type":"Organization","name":"Librairie Akwa"}}}
  </script>
</head>
<body>
  <article class="annonce" data-id="A001">
    <img class="photo-principale" src="/images/a/p01-800.jpg"
         srcset="/images/a/p01-400.jpg 400w, /images/a/p01-800.jpg 800w, /images/a/p01-1200.jpg 1200w">
    <h1>Le Chant du Wouri</h1>
    <p class="prix">Prix : 8 500 FCFA</p>
    <p class="etat">État : bon état</p>
    <p class="vendeur">Vendu par <a href="/partenaire/librairie-akwa">Librairie Akwa</a> (Douala)</p>
    <p class="description">Exemplaire propre.</p>
  </article>
</body>
</html>"""

HTML_PARTENAIRE = """<!DOCTYPE html>
<html lang="fr">
<head><meta name="wouri-controle" content="1122334455667788"></head>
<body>
  <section class="partenaire" data-id="P01">
    <h1>Librairie Akwa</h1>
    <p class="adresse">Akwa, Douala</p>
    <p class="depuis">Partenaire depuis le 2026-09-01</p>
    <p>Spécialiste littérature camerounaise.</p>
  </section>
</body>
</html>"""


def test_parser_srcset_extrait_toutes_les_largeurs():
    photos = parser_srcset(
        "/images/a/p01-400.jpg 400w, /images/a/p01-800.jpg 800w, /images/a/p01-1200.jpg 1200w",
        "http://127.0.0.1:8000/annonce/test",
        "A001",
        src_fallback="/images/a/p01-800.jpg",
    )
    assert [p["largeur"] for p in photos] == [400, 800, 1200]
    assert all(p["annonce"] == "A001" for p in photos)


def test_spider_parse_annonce_et_partenaire_hors_ligne():
    spider = WouriMarketplaceSpider()
    resp_a = HtmlResponse(url="http://127.0.0.1:8000/annonce/le-chant-du-wouri", body=HTML_ANNONCE, encoding="utf-8")
    items_a = list(spider.parse_annonce(resp_a))
    assert items_a[0]["_type"] == "controle"
    assert items_a[0]["jeton"] == "a1b2c3d4e5f60708"
    assert items_a[1]["_type"] == "annonce"
    assert items_a[1]["prix_saisi"] == 8500
    assert len(items_a[1]["photos"]) == 3

    resp_p = HtmlResponse(url="http://127.0.0.1:8000/partenaire/librairie-akwa", body=HTML_PARTENAIRE, encoding="utf-8")
    items_p = list(spider.parse_partenaire(resp_p))
    assert items_p[1]["_type"] == "partenaire"
    assert items_p[1]["ville"] == "Douala"


def test_validation_pydantic_rejette_et_journalise(tmp_path: Path):
    rejets = tmp_path / "rejets.jsonl"
    pipe = ValidationPydanticPipeline(chemin_rejets=rejets)
    with pytest.raises(DropItem):
        pipe.process_item(
            {
                "_type": "annonce",
                "annonce": "A999",
                "titre": "Invalide",
                "isbn": "123",
                "partenaire": "P01",
                "prix_saisi": -500,
                "url": "http://127.0.0.1:8000/annonce/invalide",
                "date_collecte": "2026-11-30",
            }
        )
    assert pipe.nb_rejets == 1
    lignes = rejets.read_text(encoding="utf-8").splitlines()
    assert len(lignes) == 1
    assert json.loads(lignes[0])["type_item"] == "annonce"


def test_sqlite_pipeline_est_idempotent(tmp_path: Path):
    db = tmp_path / "test_vigie.db"
    initialiser_base(db)
    val = ValidationPydanticPipeline(chemin_rejets=tmp_path / "rejets.jsonl")
    sql = SQLitePipeline(chemin_db=db)
    sql.open_spider()

    spider = WouriMarketplaceSpider()
    resp_a = HtmlResponse(url="http://127.0.0.1:8000/annonce/le-chant-du-wouri", body=HTML_ANNONCE, encoding="utf-8")

    # Deux passages identiques le même jour -> aucun doublon
    for _ in range(2):
        for brut in spider.parse_annonce(resp_a):
            sql.process_item(val.process_item(brut))

    with ouvrir_connexion(db) as conn:
        assert conn.execute("SELECT COUNT(*) FROM annonces").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM photos").fetchone()[0] == 3
        assert conn.execute("SELECT COUNT(*) FROM controles").fetchone()[0] == 1