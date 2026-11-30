"""Modèles Pydantic et utilitaires de parsing pour la Mission 2 (Scrapy)."""

from __future__ import annotations

import re
from urllib.parse import urljoin

from pydantic import BaseModel, Field, field_validator


class PhotoModel(BaseModel):
    """Photo d'une annonce avec sa largeur (issue de src / srcset)."""

    annonce: str = Field(..., min_length=1)
    url: str = Field(..., min_length=1)
    largeur: int = Field(default=0, ge=0)
    source_decouverte: str = Field(default="scrapy")


class AnnonceModel(BaseModel):
    """Annonce validée de Wouri Marketplace (correspond à la table `annonces`)."""

    annonce: str = Field(..., min_length=1)
    titre: str = Field(..., min_length=1)
    isbn: str = Field(default="")
    partenaire: str = Field(..., min_length=1)
    prix_saisi: int = Field(..., gt=0)
    etat: str = Field(default="")
    description: str = Field(default="")
    url: str = Field(..., min_length=1)
    json_ld: str = Field(default="")
    date_collecte: str = Field(..., min_length=10)
    photos: list[PhotoModel] = Field(default_factory=list)

    @field_validator("isbn")
    @classmethod
    def valider_isbn(cls, v: str) -> str:
        if not v:
            return ""
        propre = re.sub(r"[^0-9Xx-]", "", v).strip()
        if len(propre.replace("-", "")) not in (10, 13):
            raise ValueError(f"ISBN invalide : {v!r}")
        return propre


class PartenaireModel(BaseModel):
    """Libraire partenaire validé (correspond à la table `partenaires`)."""

    partenaire: str = Field(..., min_length=1)
    nom: str = Field(..., min_length=1)
    ville: str = Field(default="")
    url: str = Field(..., min_length=1)
    description: str = Field(default="")
    date_collecte: str = Field(..., min_length=10)


class ControleModel(BaseModel):
    """Jeton de contrôle HTML (correspond à la table `controles`)."""

    chemin: str = Field(..., min_length=1)
    jeton: str = Field(..., min_length=6)
    jour: str = Field(..., min_length=10)
    source: str = Field(default="scrapy")


def parser_srcset(
    srcset_str: str | None,
    base_url: str,
    annonce_id: str,
    src_fallback: str | None = None,
) -> list[dict]:
    """Parse un attribut HTML srcset (ex: '/img-400.jpg 400w, /img-800.jpg 800w')."""
    resultats: dict[tuple[str, int], dict] = {}

    if srcset_str:
        for entree in srcset_str.split(","):
            morceaux = entree.strip().split()
            if not morceaux:
                continue
            url_abs = urljoin(base_url, morceaux[0].strip())
            largeur = 0
            if len(morceaux) >= 2:
                m = re.match(r"(\d+)w$", morceaux[1].strip())
                if m:
                    largeur = int(m.group(1))
            if largeur == 0:
                m_url = re.search(r"-(\d+)\.(?:jpe?g|png|webp)$", url_abs, re.IGNORECASE)
                if m_url:
                    largeur = int(m_url.group(1))
            resultats[(url_abs, largeur)] = {
                "annonce": annonce_id,
                "url": url_abs,
                "largeur": largeur,
                "source_decouverte": "scrapy",
            }

    if src_fallback:
        url_abs = urljoin(base_url, src_fallback.strip())
        m_url = re.search(r"-(\d+)\.(?:jpe?g|png|webp)$", url_abs, re.IGNORECASE)
        largeur = int(m_url.group(1)) if m_url else 0
        resultats.setdefault(
            (url_abs, largeur),
            {
                "annonce": annonce_id,
                "url": url_abs,
                "largeur": largeur,
                "source_decouverte": "scrapy",
            },
        )

    return sorted(resultats.values(), key=lambda p: (p["largeur"], p["url"]))