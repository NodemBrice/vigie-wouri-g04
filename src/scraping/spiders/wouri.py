"""Spider Scrapy pour la Mission 2 : annonces, fiches, photos srcset, partenaires et jetons."""

from __future__ import annotations

import json
import re
from datetime import date
from urllib.parse import urlparse

import scrapy

from src.config import Config, charger_config
from src.scraping.models import parser_srcset


def _extraire_entier(texte: str | None) -> int:
    chiffres = re.sub(r"[^\d]", "", texte or "")
    return int(chiffres) if chiffres else 0


def _chemin_url(url: str) -> str:
    p = urlparse(url)
    return p.path + (f"?{p.query}" if p.query else "")


class WouriMarketplaceSpider(scrapy.Spider):
    """Collecte paginée de la place de marché et des pages partenaires."""

    name = "wouri_marketplace"

    def __init__(
        self,
        vigie_config: Config | None = None,
        client_collecte=None,
        max_pages: int | None = None,
        *args,
        **kwargs,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.vigie_config = vigie_config or charger_config()
        self.client_collecte = client_collecte
        self.max_pages = int(max_pages) if max_pages is not None else None
        self.jour = date.today().isoformat()
        self._pages_vues = 0

    async def start(self):
        base = self.vigie_config.base_url
        yield scrapy.Request(f"{base}/annonces/?page=1", callback=self.parse_liste_annonces)
        yield scrapy.Request(f"{base}/partenaires/", callback=self.parse_liste_partenaires)

    def _yield_controle(self, response):
        jeton = response.css('meta[name="wouri-controle"]::attr(content)').get()
        if jeton:
            return {
                "_type": "controle",
                "chemin": _chemin_url(response.url),
                "jeton": jeton.strip(),
                "jour": self.jour,
                "source": "scrapy",
            }
        return None

    def parse_liste_annonces(self, response):
        self._pages_vues += 1
        ctrl = self._yield_controle(response)
        if ctrl:
            yield ctrl

        for href in response.css("ul.annonces li.carte h2 a::attr(href)").getall():
            yield response.follow(href, callback=self.parse_annonce)

        if self.max_pages is not None and self._pages_vues >= self.max_pages:
            return

        suivant = response.css('nav.pagination a[rel="next"]::attr(href)').get()
        if suivant:
            yield response.follow(suivant, callback=self.parse_liste_annonces)

    def parse_annonce(self, response):
        ctrl = self._yield_controle(response)
        if ctrl:
            yield ctrl

        annonce_id = (response.css("article.annonce::attr(data-id)").get() or "").strip()
        json_ld_brut = (response.css('script[type="application/ld+json"]::text').get() or "").strip()

        ld: dict = {}
        if json_ld_brut:
            try:
                ld = json.loads(json_ld_brut)
            except json.JSONDecodeError:
                ld = {}

        if not annonce_id and ld.get("sku"):
            annonce_id = str(ld["sku"]).strip()

        titre = (ld.get("name") or response.css("article.annonce h1::text").get() or "").strip()
        isbn = str(ld.get("isbn") or "").strip()
        if not isbn:
            for tr in response.css("table.details tr"):
                cle = (tr.css("th::text").get() or "").strip().lower()
                if cle == "isbn":
                    isbn = (tr.css("td::text").get() or "").strip()

        offers = ld.get("offers") if isinstance(ld.get("offers"), dict) else {}
        prix_saisi = int(offers["price"]) if offers.get("price") is not None else _extraire_entier(
            response.css("article.annonce p.prix::text").get()
        )
        etat = str(offers.get("itemCondition") or "").strip()
        if not etat:
            etat_txt = response.css("article.annonce p.etat::text").get() or ""
            etat = etat_txt.replace("État :", "").strip()

        seller = offers.get("seller") if isinstance(offers.get("seller"), dict) else {}
        partenaire = str(seller.get("name") or response.css("article.annonce p.vendeur a::text").get() or "").strip()
        description = (response.css("article.annonce p.description::text").get() or "").strip()

        # Extraction de toutes les photos et de toutes les tailles du srcset
        photos: list[dict] = []
        vus: set[tuple[str, int]] = set()
        for img in response.css("article.annonce img"):
            src = img.attrib.get("src")
            srcset = img.attrib.get("srcset")
            for ph in parser_srcset(srcset, response.url, annonce_id, src_fallback=src):
                cle = (ph["url"], ph["largeur"])
                if cle not in vus:
                    vus.add(cle)
                    photos.append(ph)

        yield {
            "_type": "annonce",
            "annonce": annonce_id,
            "titre": titre,
            "isbn": isbn,
            "partenaire": partenaire,
            "prix_saisi": prix_saisi,
            "etat": etat,
            "description": description,
            "url": response.url,
            "json_ld": json_ld_brut,
            "date_collecte": self.jour,
            "photos": photos,
        }

    def parse_liste_partenaires(self, response):
        ctrl = self._yield_controle(response)
        if ctrl:
            yield ctrl

        for href in response.css("ul.partenaires li a::attr(href)").getall():
            yield response.follow(href, callback=self.parse_partenaire)

    def parse_partenaire(self, response):
        ctrl = self._yield_controle(response)
        if ctrl:
            yield ctrl

        partenaire_id = (response.css("section.partenaire::attr(data-id)").get() or "").strip()
        nom = (response.css("section.partenaire h1::text").get() or "").strip()
        adresse = (response.css("section.partenaire p.adresse::text").get() or "").strip()
        ville = adresse.split(",")[-1].strip() if "," in adresse else adresse

        # Le paragraphe de description est le <p> sans attribut class dans section.partenaire
        description = ""
        for p in response.css("section.partenaire > p"):
            if not p.attrib.get("class"):
                description = "".join(p.css("::text").getall()).strip()
                break

        yield {
            "_type": "partenaire",
            "partenaire": partenaire_id or nom,
            "nom": nom,
            "ville": ville,
            "url": response.url,
            "description": description,
            "date_collecte": self.jour,
        }